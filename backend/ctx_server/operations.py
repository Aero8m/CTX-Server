"""Device telemetry, direct timetable edits and the durable operation queue."""

import hashlib
import json
import secrets
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import g
from pydantic import Field, ValidationError, field_validator, model_validator
from sqlalchemy import select, update

from . import automation, plugin_market, sharing
from .errors import APIError
from .extensions import db
from .models import (
    Assignment,
    DeviceChannel,
    DeviceOperation,
    DeviceTelemetry,
    PublishedVersion,
    Receipt,
    iso,
    now,
)
from .schemas import (
    ID,
    Course,
    NativeProfile,
    PluginId,
    Positive,
    Wire,
    canonical,
    nonblank,
    resolve_profile,
    valid_date,
    valid_plugin_id,
)
from .security import digest, lock_device
from .services import audit

Action = Literal[
    "reschedule",
    "clear",
    "swap",
    "substitute",
    "restore",
    "notify",
    "run_rule",
    "restart_app",
    "activate_cloud",
    "shutdown_system",
    "restart_system",
    "update_app",
    "install_plugin",
]
Status = Literal[
    "pending", "blocked", "applied", "conflict", "expired", "failed", "accepted", "restarting",
    "updating", "up_to_date", "running",
]
PENDING = ("pending", "blocked")
ACTIVE_UPDATE = ("pending", "updating")
SCHEDULE_ACTIONS = sharing.SCHEDULE
POWER_ACTIONS = ("shutdown_system", "restart_system")
WeekId = Annotated[str, Field(max_length=128)]


class BuildInfo(Wire):
    id: Annotated[str, Field(max_length=100)] = ""
    commit: Annotated[str, Field(max_length=64)] = ""
    type: Annotated[str, Field(max_length=64)] = ""
    built_at: Annotated[str, Field(max_length=64)] = ""


class MonitorInfo(Wire):
    name: Annotated[str, Field(max_length=256)]
    primary: bool = False


class PluginState(Wire):
    id: Annotated[str, Field(max_length=128)]
    running: bool


class SoftwareUpdateTelemetry(Wire):
    build_number: Positive
    automatic_updates: bool
    instance_id: ID


class RuleInfo(Wire):
    id: Annotated[str, Field(min_length=1, max_length=128)]
    name: str
    risks: list[str]


class Telemetry(Wire):
    rule_session: ID | None = None
    rule_hashes: Annotated[list[Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]], Field(max_length=1000)] = Field(default_factory=list)
    build: BuildInfo = Field(default_factory=BuildInfo)
    profile_id: Annotated[str, Field(max_length=128)] = ""
    calendar: NativeProfile | None = None
    timezone: Annotated[str, Field(max_length=128)] = ""
    utc_offset: Annotated[int, Field(ge=-50400, le=50400)] = 0
    monitors: Annotated[list[MonitorInfo], Field(max_length=64)] = Field(default_factory=list)
    plugins: Annotated[list[PluginState], Field(max_length=256)] = Field(default_factory=list)
    cloud_profile_active: bool = False
    screen_preview: bool = False
    screen_frames: bool = False
    screen_snapshots: bool = False
    power_control: bool = False
    boot_id: ID | None = None
    software_update: SoftwareUpdateTelemetry | None = None
    plugin_install_grant: ID | None = None
    remote_reminders: bool | None = None

    @field_validator("calendar", mode="before")
    @classmethod
    def supported_calendar(cls, value):
        if value is None:
            return None
        try:
            return NativeProfile.model_validate(value)
        except ValidationError:
            # Legacy desktop files can exceed the API's calendar limits. The
            # remaining telemetry and independent operations still work.
            return None


class DatePoint(Wire):
    date: str
    week_id: WeekId = ""
    period: Annotated[int, Field(ge=0, lt=1000)] | None = None
    _date = field_validator("date")(valid_date)


class PluginInstall(Wire):
    plugin_id: PluginId
    release_id: ID

    _plugin_id = field_validator("plugin_id")(valid_plugin_id)


class PluginInstallPackage(plugin_market.PluginMarketDownload):
    id: ID
    package_version: str


class OperationRequest(Wire):
    action: Action
    rule_id: Annotated[str, Field(min_length=1, max_length=128)] | None = None
    first: DatePoint | None = None
    second: DatePoint | None = None
    source_week: WeekId = ""
    source_weekday: Annotated[int, Field(ge=1, le=7)] | None = None
    subject: Annotated[str, Field(max_length=100)] = ""
    message: Annotated[str, Field(max_length=1000)] = ""
    plugin: PluginInstall | None = None

    @model_validator(mode="after")
    def check_args(self):
        if (self.action == "run_rule") != bool(self.rule_id):
            raise ValueError("手动执行需要选择一条已发布规则")
        if (self.action == "install_plugin") != (self.plugin is not None):
            raise ValueError("安装插件操作需要选择插件市场发布版本")
        if self.action in SCHEDULE_ACTIONS and self.first is None:
            raise ValueError("请选择目标日期")
        if self.action == "swap" and (
            not self.second or self.first.period is None or self.second.period is None
        ):
            raise ValueError("请选择两节课")
        if self.action == "reschedule" and (not self.source_week or self.source_weekday is None):
            raise ValueError("请选择调休来源日")
        if self.action == "substitute" and (self.first.period is None or not self.subject.strip()):
            raise ValueError("请选择课程和代课科目")
        if self.action == "notify":
            nonblank(self.message)
        return self

    def wire_payload(self):
        return self.model_dump(exclude={k for k in ("plugin", "rule_id") if getattr(self, k) is None})


class SaveOperation(Wire):
    confirm_risk: bool = False
    request_id: ID
    preview_token: Annotated[str, Field(min_length=64, max_length=64)]
    operation: OperationRequest


class OperationResult(Wire):
    status: Literal["running", "blocked", "applied", "conflict", "expired", "failed", "accepted", "updating", "up_to_date"]
    reason: Annotated[str, Field(max_length=1000)] = ""
    boot_id: ID | None = None
    target_build: Positive | None = None


class CalendarDay(Wire):
    special: bool
    source_id: str
    source_weekday: int
    source_classes: list[Course]
    classes: list[Course]
    error: bool


class DateChange(Wire):
    date: str
    week_id: str
    before: CalendarDay
    after: CalendarDay


class OperationPreview(Wire):
    rule: RuleInfo | None = None
    preview_token: str
    profile_id: str
    changes: list[DateChange]


class OperationView(Wire):
    id: str
    action: Action
    status: Status
    reason: str
    dates: list[str]
    created_at: str
    updated_at: str
    target_build: Positive | None = None
    installed_build: Positive | None = None
    plugin: PluginInstall | None = None
    plugin_package: PluginInstallPackage | None = None


class DeviceOperationsView(Wire):
    rules: list[RuleInfo] = Field(default_factory=list)
    telemetry: Telemetry | None
    reported_at: str | None
    operations: list[OperationView]
    power_available: bool
    screen_available: bool
    update_available: bool
    plugin_install_available: bool = False


class DeviceTask(OperationView):
    rule_hash: str | None = None
    rule_session: ID | None = None
    operation: OperationRequest
    profile_id: str
    changes: list[DateChange]
    expires_at: str


class TaskPollView(Wire):
    task: DeviceTask | None
    screen_enabled: bool = False


def _device_zone(snapshot):
    try:
        return ZoneInfo(snapshot["timezone"])
    except (ZoneInfoNotFoundError, ValueError):
        return timezone(timedelta(seconds=snapshot["utc_offset"]))


def _courses(courses):
    return sorted(courses, key=lambda c: c["startTime"])


def _source(profile, week_id, weekday):
    return next(
        (
            d
            for w in profile["schedules"]
            if w["id"] == week_id
            for d in w["daySchedules"]
            if d["enableDay"] == weekday
        ),
        None,
    )


def _day(calendar, point):
    profile = calendar["profile"]
    result = resolve_profile(calendar, point.date, point.week_id)
    special = bool(result.get("special"))
    weekday = date.fromisoformat(point.date).isoweekday()
    if special:
        override = next(o for o in profile["dateOverrides"] if o["date"] == point.date)
        weekday = override["sourceWeekday"]
    week_id = result.get("schedule_id", "")
    source = _source(profile, week_id, weekday)
    return {
        "special": special,
        "source_id": week_id,
        "source_weekday": weekday,
        "source_classes": _courses(source["classes"]) if source else [],
        "classes": result["classes"],
        "error": bool(result.get("error")),
    }


def _special(week_id, weekday, source, classes):
    return {
        "special": True,
        "source_id": week_id,
        "source_weekday": weekday,
        "source_classes": _courses(source["classes"]),
        "classes": classes,
        "error": False,
    }


def _invalid(message):
    raise APIError("invalid_operation", message, 422)


def _changes(calendar, operation):
    profile = calendar["profile"]
    first = operation.first
    before = _day(calendar, first)
    next_days = []
    if operation.action == "restore":
        if not before["special"]:
            _invalid("该日期没有临时安排")
        regular = {**calendar, "profile": {**profile, "dateOverrides": []}}
        after = _day(regular, first)
    elif operation.action == "reschedule":
        source = _source(profile, operation.source_week, operation.source_weekday)
        if source is None:
            _invalid("来源日课表已不存在")
        after = _special(operation.source_week, operation.source_weekday, source, _courses(source["classes"]))
    else:
        source = _source(profile, before["source_id"], before["source_weekday"])
        if before["error"] or source is None:
            _invalid("请选择该日期有效的来源周课表")
        classes = [dict(course) for course in before["classes"]]
        if operation.action == "clear":
            classes = []
        elif first.period >= len(classes):
            _invalid("所选节次不存在")
        elif operation.action == "substitute":
            if operation.subject not in {subject["name"] for subject in profile["subjects"]}:
                _invalid("代课科目不在当前档案中")
            classes[first.period]["subject"] = operation.subject
        elif operation.action == "swap":
            second = operation.second
            other = _day(calendar, second)
            same_day = first.date == second.date
            if same_day and (first.period == second.period or before != other):
                _invalid("同一天请选择相同来源课表中的两节不同课程")
            other_source = _source(profile, other["source_id"], other["source_weekday"])
            if other["error"] or other_source is None or second.period >= len(other["classes"]):
                _invalid("第二个日期的来源课表或节次无效")
            other_classes = classes if same_day else [dict(course) for course in other["classes"]]
            left, right = classes[first.period], other_classes[second.period]
            if left["subject"] == right["subject"]:
                _invalid("两节课的科目相同")
            left["subject"], right["subject"] = right["subject"], left["subject"]
            if not same_day:
                next_days.append(
                    {
                        "date": second.date,
                        "week_id": second.week_id,
                        "before": other,
                        "after": _special(
                            other["source_id"], other["source_weekday"], other_source, other_classes
                        ),
                    }
                )
        after = _special(before["source_id"], before["source_weekday"], source, classes)
    if before == after:
        _invalid("课表没有变化")
    return [{"date": first.date, "week_id": first.week_id, "before": before, "after": after}, *next_days]


def _operation_device(device_id, action, *, lock=False):
    device = sharing.device(device_id, action, lock=lock)
    if device.revoked_at:
        raise APIError("device_revoked", "教室连接已撤销", 409)
    return device


def _power_available(device, telemetry):
    return bool(
        not device.revoked_at
        and telemetry
        and telemetry.snapshot.get("power_control")
        and telemetry.reported_at > now() - timedelta(seconds=90)
    )


def _update_unavailable(device, telemetry):
    cutoff = now() - timedelta(seconds=90)
    if device.revoked_at:
        return "教室连接已撤销"
    if not device.last_seen_at or device.last_seen_at <= cutoff:
        return "设备离线，请等待设备上线后再远程更新"
    if not telemetry or telemetry.reported_at <= cutoff or not telemetry.snapshot.get("software_update"):
        return "当前设备尚未上报远程更新能力"
    return ""


def _active_update(device_id):
    return (
        DeviceOperation.device_id == device_id,
        DeviceOperation.payload["operation"]["action"].as_string() == "update_app",
        DeviceOperation.status.in_(ACTIVE_UPDATE),
    )


def _ensure_update_idle(device_id):
    if db.session.scalar(
        select(DeviceOperation.id)
        .where(*_active_update(device_id), DeviceOperation.expires_at > now())
        .limit(1)
    ):
        raise APIError("operation_pending", "该设备还有未完成的更新任务", 409)


def _rules(device, telemetry):
    if not telemetry or telemetry.reported_at <= now() - timedelta(seconds=75):
        return
    state = telemetry.snapshot
    if not state.get("rule_session") or not state.get("cloud_profile_active") or not state.get("rule_hashes"):
        return
    channel = db.session.get(DeviceChannel, (device.id, "profile"))
    if not channel or not channel.applied_version_id:
        return
    version = db.session.get(PublishedVersion, channel.applied_version_id)
    profile = json.loads(version.payload)["profile"]
    # Regular timetable updates without a rule field leave the previous rules active.
    if version.format_version in (2, 4) and not profile.keys() & {"automationRules", "reminderRules"}:
        previous = select(PublishedVersion.payload, PublishedVersion.format_version).join(
            Assignment, Assignment.version_id == PublishedVersion.id
        ).join(Receipt, Receipt.assignment_id == Assignment.id).where(
            Assignment.device_id == device.id, Assignment.kind == "profile",
            Assignment.generation < channel.applied_generation, Receipt.result == "applied",
        ).order_by(Assignment.generation.desc())
        for payload, fmt in db.session.execute(previous.execution_options(yield_per=1)):
            profile = json.loads(payload)["profile"]
            if fmt in (1, 3) or profile.keys() & {"automationRules", "reminderRules"}:
                break
    hashes = set(state.get("rule_hashes", []))
    for rule in profile.get("automationRules", profile.get("reminderRules", [])):
        if not rule["enabled"]:
            continue
        rule.setdefault("automation", {"version": 1, "event": "schedule", "legacy": True,
                                       "steps": [{"type": "notify", "a": rule["text"]}]})
        fingerprint = hashlib.sha256(canonical(rule).encode()).hexdigest()
        if fingerprint in hashes:
            yield {"id": rule["id"], "name": rule["name"], "risks": automation.risks(rule)}, fingerprint


def _prepare(device, operation):
    telemetry = db.session.get(DeviceTelemetry, device.id)
    action = operation.action
    grant = None
    if action in POWER_ACTIONS:
        if not _power_available(device, telemetry):
            raise APIError("power_unavailable", "等待支持电源操作的 Windows 客户端上线", 409)
    elif action == "update_app":
        if reason := _update_unavailable(device, telemetry):
            raise APIError("update_unavailable", reason, 409)
    elif action == "install_plugin":
        grant = _plugin_install_grant(device, telemetry)
        if not grant:
            raise APIError("plugin_install_unavailable", "等待设备上线并在本机授权静默安装", 409)
    elif telemetry is None:
        raise APIError("unsupported_operation", "等待新版客户端连接并上报设备状态", 409)
    changes, profile_id = [], ""
    expires_at = now() + timedelta(minutes=2)
    if action in SCHEDULE_ACTIONS:
        snapshot = telemetry.snapshot
        profile_id = snapshot.get("profile_id", "")
        if not profile_id or snapshot.get("calendar") is None:
            raise APIError("calendar_unavailable", "设备尚未上报生效课表", 409)
        changes = _changes(snapshot["calendar"], operation)
        zone = _device_zone(snapshot)
        earliest = min(date.fromisoformat(change["date"]) for change in changes)
        if earliest < datetime.now(zone).date():
            _invalid("请选择设备当地的今天或未来日期")
        if earliest == date.max:
            _invalid("目标日期超出可用范围")
        expires_at = datetime.combine(earliest + timedelta(days=1), time.min, zone)
        expires_at = expires_at.astimezone(timezone.utc).replace(tzinfo=None)
    request = operation.wire_payload()
    body = {"operation": request, "profile_id": profile_id, "changes": changes}
    if action == "run_rule":
        match = next((pair for pair in _rules(device, telemetry) if pair[0]["id"] == operation.rule_id), None)
        if not match:
            raise APIError("rule_unavailable", "设备离线或规则已变更、停用，请刷新", 409)
        info, fingerprint = match
        if info["risks"]:
            sharing.permissions(device, {"publish_risky"})
        body.update(rule=info, rule_hash=fingerprint, profile_id=telemetry.snapshot["profile_id"],
                    rule_session=telemetry.snapshot["rule_session"])
        expires_at = now() + timedelta(seconds=70)
    if grant:
        body["plugin_package"] = plugin_market.install_release(operation.plugin.plugin_id, operation.plugin.release_id)
        body["plugin_install_grant"] = grant
        expires_at = now() + timedelta(minutes=10)
    preview = {"device": device.id, **body}
    if action in ("update_app", "install_plugin"):
        preview["credential_hash"] = device.credential_hash
    token = digest("operation:" + canonical(preview))
    return body, token, expires_at


def _plugin_install_grant(device, telemetry):
    cutoff = now() - timedelta(seconds=90)
    if (not device.revoked_at and device.last_seen_at and device.last_seen_at > cutoff
            and telemetry and telemetry.reported_at > cutoff):
        return telemetry.snapshot.get("plugin_install_grant")
    return None


def preview(device_id, operation):
    body, token, _ = _prepare(_operation_device(device_id, operation.action), operation)
    if operation.action == "update_app":
        _ensure_update_idle(device_id)
    return {"preview_token": token, **({"rule": body["rule"]} if "rule" in body else {}), "profile_id": body["profile_id"], "changes": body["changes"]}


def _expire(device_id):
    db.session.execute(
        update(DeviceOperation).where(
            DeviceOperation.device_id == device_id, DeviceOperation.status.in_((*PENDING, "running")),
            DeviceOperation.dispatched_at.is_not(None), DeviceOperation.expires_at <= now(),
            DeviceOperation.payload["operation"]["action"].as_string() == "run_rule",
        ).values(status="expired", reason="未收到最终回执，执行结果未知", updated_at=now())
    )
    db.session.execute(
        update(DeviceOperation)
        .where(
            DeviceOperation.device_id == device_id,
            DeviceOperation.status.in_(PENDING),
            DeviceOperation.expires_at <= now(),
        )
        .values(status="expired", reason="有效期已过", updated_at=now())
    )
    from . import remote_reminders

    remote_reminders.sync_expired_legacy(device_id)
    db.session.execute(
        update(DeviceOperation)
        .where(
            DeviceOperation.device_id == device_id,
            DeviceOperation.status == "restarting",
            DeviceOperation.expires_at <= now(),
        )
        .values(
            status="accepted", reason="Windows 已接受重启请求，客户端未在确认时限内重新签到", updated_at=now()
        )
    )
    db.session.execute(
        update(DeviceOperation)
        .where(
            DeviceOperation.device_id == device_id,
            DeviceOperation.status == "updating",
            DeviceOperation.expires_at <= now(),
        )
        .values(status="expired", reason="客户端未在时限内确认更新结果", updated_at=now())
    )


def stop_updates(device_id, reason):
    db.session.execute(
        update(DeviceOperation)
        .where(*_active_update(device_id), DeviceOperation.expires_at > now())
        .values(status="failed", reason=reason, updated_at=now())
    )


def _view(task):
    view = {
        "id": task.id,
        "action": task.payload["operation"]["action"],
        "dates": [change["date"] for change in task.payload["changes"]],
        "status": task.status,
        "reason": task.reason,
        "created_at": iso(task.created_at),
        "updated_at": iso(task.updated_at),
    }
    if view["action"] == "update_app":
        for key in ("target_build", "installed_build"):
            if key in task.payload:
                view[key] = task.payload[key]
    if view["action"] == "install_plugin":
        view["plugin"] = task.payload["operation"]["plugin"]
        view["plugin_package"] = task.payload["plugin_package"]
    return view


def enqueue(device_id, request):
    device = _operation_device(device_id, request.operation.action, lock=True)
    previous = db.session.scalar(
        select(DeviceOperation).where(
            DeviceOperation.device_id == device.id,
            DeviceOperation.request_id == request.request_id,
        )
    )
    if previous:
        if (previous.actor_id or device.account_id) != g.account.id:
            sharing.missing()
        if previous.payload["operation"] != request.operation.wire_payload():
            raise APIError("idempotency_conflict", "该请求 ID 已用于另一项操作", 409)
        if request.operation.action == "update_app":
            _expire(device.id)
        return _view(previous)
    body, token, expires_at = _prepare(device, request.operation)
    if body.get("rule", {}).get("risks") and not request.confirm_risk:
        raise APIError("risk_confirmation", "请确认高风险规则", 422)
    if not secrets.compare_digest(token, request.preview_token):
        message = (
            "设备连接、规则或市场发布已变化，请重新预览"
            if request.operation.action in ("update_app", "install_plugin", "run_rule") else "设备课表已变化，请重新预览"
        )
        raise APIError("preview_changed", message, 409)
    _expire(device.id)
    if request.operation.action == "update_app":
        _ensure_update_idle(device.id)
    dates = {change["date"] for change in body["changes"]}
    active = db.session.scalars(
        select(DeviceOperation).where(
            DeviceOperation.device_id == device.id,
            DeviceOperation.status.in_(PENDING),
        )
    ).all()
    if len(active) >= 100:
        raise APIError("operation_limit", "该设备待执行任务过多", 409)
    if any(dates.intersection(_view(task)["dates"]) for task in active):
        raise APIError("operation_pending", "同一设备的该日期还有待执行的调课", 409)
    if request.operation.action in POWER_ACTIONS:
        if any(task.payload["operation"]["action"] in POWER_ACTIONS for task in active) or db.session.scalar(
            select(DeviceOperation.id)
            .where(DeviceOperation.device_id == device.id, DeviceOperation.status == "restarting")
            .limit(1)
        ):
            raise APIError("operation_pending", "该设备还有待执行的电源操作", 409)
    task = DeviceOperation(
        actor_id=g.account.id,
        device_id=device.id,
        request_id=request.request_id,
        payload=body,
        expires_at=expires_at,
    )
    db.session.add(task)
    db.session.flush()
    audit(
        "device.operation",
        task.id,
        device_id=device.id,
        action_type=request.operation.action,
        dates=sorted(dates),
    )
    return _view(task)


def detail(device_id):
    device = sharing.device(device_id)
    allowed = sharing.permissions(device)
    telemetry = db.session.get(DeviceTelemetry, device.id)
    snapshot = None
    if telemetry:
        keys = set()
        if "view_telemetry" in allowed:
            keys.update(telemetry.snapshot.keys() - {"plugin_install_grant", "calendar", "profile_id", "rule_session", "rule_hashes"})
        if "view_calendar" in allowed:
            keys.update(("calendar", "profile_id", "timezone", "utc_offset", "cloud_profile_active"))
        if "screen" in allowed:
            keys.update(("monitors", "screen_snapshots"))
        if "activate_cloud" in allowed:
            keys.add("cloud_profile_active")
        if "update_app" in allowed:
            keys.add("software_update")
        if keys or allowed.intersection(("notify", "restart_app")):
            snapshot = {k: v for k, v in telemetry.snapshot.items() if k in keys}
    _expire(device.id)
    stmt = select(DeviceOperation).where(DeviceOperation.device_id == device.id)
    if "view_operations" not in allowed:
        stmt = stmt.where(DeviceOperation.actor_id == g.account.id,
                          DeviceOperation.payload["operation"]["action"].as_string().in_(sorted(allowed)))
    tasks = db.session.scalars(stmt.order_by(DeviceOperation.created_at.desc(), DeviceOperation.id.desc()).limit(30))
    return {
        "rules": [info for info, _ in _rules(device, telemetry)] if "run_rule" in allowed else [],
        "telemetry": snapshot,
        "reported_at": iso(telemetry.reported_at) if telemetry and "view_telemetry" in allowed else None,
        "power_available": bool(allowed.intersection(POWER_ACTIONS)) and _power_available(device, telemetry),
        "screen_available": bool("screen" in allowed and telemetry and telemetry.snapshot.get("screen_snapshots")),
        "update_available": "update_app" in allowed and not _update_unavailable(device, telemetry),
        "plugin_install_available": "install_plugin" in allowed and bool(_plugin_install_grant(device, telemetry)),
        "operations": [_view(task) for task in tasks],
    }


def operation_detail(device_id, task_id):
    device = sharing.device(device_id)
    allowed = sharing.permissions(device)
    _expire(device_id)
    task = db.session.get(DeviceOperation, task_id)
    if not task or task.device_id != device_id:
        sharing.missing()
    if "view_operations" not in allowed and (
        task.actor_id != g.account.id or task.payload["operation"]["action"] not in allowed
    ):
        sharing.missing()
    return _view(task)


def calendar_day(device_id, when, selected_id):
    device = sharing.device(device_id, "view_calendar")
    telemetry = db.session.get(DeviceTelemetry, device.id)
    calendar = telemetry.snapshot.get("calendar") if telemetry else None
    if not calendar:
        raise APIError("calendar_unavailable", "设备尚未上报生效课表", 409)
    return resolve_profile(calendar, when, selected_id)


def poll(telemetry):
    device = lock_device()
    record = db.session.get(DeviceTelemetry, device.id)
    snapshot = telemetry.model_dump(exclude_none=True)
    if "calendar" in snapshot:
        for key in ("automationRules", "reminderRules"):
            snapshot["calendar"]["profile"].pop(key, None)
    if record is None:
        db.session.add(DeviceTelemetry(device_id=device.id, snapshot=snapshot))
    else:
        if "remote_reminders" not in snapshot and record.snapshot.get("remote_reminders") is True:
            snapshot["remote_reminders"] = True
        record.snapshot = snapshot
        record.reported_at = now()
    from . import remote_reminders

    remote_reminders.materialize_due_schedules(device_id=device.id)
    remote_reminders.ensure_legacy_operations(device.id)
    _expire(device.id)
    restarting = db.session.scalar(
        select(DeviceOperation)
        .where(
            DeviceOperation.device_id == device.id,
            DeviceOperation.status == "restarting",
        )
        .limit(1)
    )
    if (
        restarting
        and telemetry.power_control
        and telemetry.boot_id
        and telemetry.boot_id != restarting.payload["accepted_boot_id"]
    ):
        restarting.status, restarting.reason, restarting.updated_at = (
            "applied",
            "Windows 已重启，客户端已重新签到",
            now(),
        )
    # Qt on an earlier version or an unsupported platform can still process its other tasks.
    queue = select(DeviceOperation).where(
        DeviceOperation.device_id == device.id,
        DeviceOperation.status.in_(PENDING),
    )
    if not telemetry.power_control:
        queue = queue.where(DeviceOperation.payload["operation"]["action"].as_string().not_in(POWER_ACTIONS))
    if telemetry.software_update is None:
        queue = queue.where(DeviceOperation.payload["operation"]["action"].as_string() != "update_app")
    action = DeviceOperation.payload["operation"]["action"].as_string()
    grant = DeviceOperation.payload["plugin_install_grant"].as_string()
    if telemetry.plugin_install_grant:
        queue = queue.where((action != "install_plugin") | (grant == telemetry.plugin_install_grant))
    else:
        queue = queue.where(action != "install_plugin")
    queue = queue.where((action != "run_rule") | DeviceOperation.dispatched_at.is_(None))
    task = db.session.scalar(queue.order_by(DeviceOperation.updated_at, DeviceOperation.id).limit(1))
    if task and task.payload["operation"]["action"] == "run_rule":
        if (not telemetry.rule_session or task.payload["rule_session"] != telemetry.rule_session
                or task.payload["profile_id"] != telemetry.profile_id or not telemetry.cloud_profile_active
                or task.payload["rule_hash"] not in telemetry.rule_hashes):
            task.status, task.reason = "conflict", "设备连接或规则已变化"
            task = None
        else:
            task.reason = "已领取，等待执行结果"
            task.expires_at = now() + timedelta(minutes=15)
    if task and task.dispatched_at is None:
        task.dispatched_at = now()
        if task.payload["operation"]["action"] == "notify":
            remote_reminders.sync_legacy_operation(task)
    return {
        "task": {
            **_view(task),
            **{k: task.payload[k] for k in ("rule_session", "rule_hash") if k in task.payload},
            **{key: task.payload[key] for key in ("operation", "profile_id", "changes")},
            "expires_at": iso(task.expires_at),
        } if task else None,
        "screen_enabled": telemetry.screen_snapshots,
    }


def authorize_plugin_install(task_id, grant):
    device = lock_device()
    task = db.session.scalar(select(DeviceOperation).where(
        DeviceOperation.id == task_id, DeviceOperation.device_id == device.id,
    ).with_for_update())
    if not task or task.payload["operation"]["action"] != "install_plugin":
        raise APIError("not_found", "插件安装任务不存在", 404)
    if not task.dispatched_at or task.status not in PENDING or task.expires_at <= now():
        raise APIError("plugin_install_expired", "安装任务已失效", 409)
    telemetry = db.session.get(DeviceTelemetry, device.id)
    if (task.payload["plugin_install_grant"] != grant or not telemetry
            or telemetry.snapshot.get("plugin_install_grant") != grant):
        raise APIError("plugin_install_unavailable", "设备静默安装授权已变化", 409)
    plugin = task.payload["operation"]["plugin"]
    if plugin_market.install_release(plugin["plugin_id"], plugin["release_id"]) != task.payload["plugin_package"]:
        raise APIError("preview_changed", "市场发布已变化", 409)
    task.payload = {**task.payload, "plugin_install_authorized": True}
    return _view(task)


class PluginInstallAuthorization(Wire):
    grant: ID


def _update_result(task, receipt):
    timestamp = now()
    if task.status in ACTIVE_UPDATE and task.expires_at <= timestamp:
        task.reason = "客户端未在时限内确认更新结果" if task.status == "updating" else "有效期已过"
        task.status, task.updated_at = "expired", timestamp
    if task.status == "expired":
        return _view(task)
    status, target = receipt.status, receipt.target_build
    if not task.dispatched_at or receipt.boot_id or status not in ("updating", "up_to_date", "applied", "failed"):
        raise APIError("invalid_receipt", "更新回执无效或任务尚未领取", 422)
    if (status in ("updating", "up_to_date")) != (target is not None):
        raise APIError("invalid_receipt", "开始更新或确认已是最新版时必须提供目标 Build", 422)
    if task.status == status and task.reason == receipt.reason and (
        target is None or target == task.payload.get("target_build")
    ):
        return _view(task)
    if task.status not in ACTIVE_UPDATE or (status in ("updating", "up_to_date") and task.status != "pending"):
        raise APIError("receipt_conflict", "更新任务已开始或已有最终回执", 409)

    if status != "failed":
        record = db.session.get(DeviceTelemetry, task.device_id)
        running = record.snapshot.get("software_update") if record else None
        if not running or record.reported_at <= timestamp - timedelta(seconds=90):
            raise APIError("invalid_receipt", "请先上报当前运行的 Build 与进程标识", 422)
        build = running["build_number"]
        if status == "updating":
            if target <= build:
                raise APIError("invalid_receipt", "目标 Build 必须高于当前 Build", 422)
            task.payload = {
                **task.payload, "target_build": target, "update_instance_id": running["instance_id"]
            }
            task.expires_at = timestamp + timedelta(minutes=30)
        elif status == "up_to_date":
            if target > build:
                raise APIError("invalid_receipt", "当前 Build 尚未达到目标 Build", 422)
            task.payload = {**task.payload, "target_build": target, "installed_build": build}
        else:
            if (
                task.status != "updating"
                or running["instance_id"] == task.payload["update_instance_id"]
                or build < task.payload["target_build"]
            ):
                raise APIError("invalid_receipt", "应用重启并上报达到目标 Build 后才能确认更新成功", 422)
            task.payload = {**task.payload, "installed_build": build}
    task.status, task.reason, task.updated_at = status, receipt.reason, timestamp
    return _view(task)


def result(task_id, receipt):
    device = lock_device()
    task = db.session.scalar(
        select(DeviceOperation).where(
            DeviceOperation.id == task_id, DeviceOperation.device_id == device.id
        ).with_for_update()
    )
    if task is None:
        raise APIError("not_found", "操作不存在", 404)
    action = task.payload["operation"]["action"]
    if receipt.status == "running":
        if action != "run_rule" or not task.dispatched_at:
            raise APIError("invalid_receipt", "任务未领取或不支持运行回执", 422)
        if task.status == "pending":
            task.status, task.reason, task.updated_at = "running", "规则已启动", now()
        return _view(task)
    if action == "run_rule" and (not task.dispatched_at or receipt.status not in ("applied", "conflict", "failed")):
        raise APIError("invalid_receipt", "无效的规则执行回执", 422)
    if action == "update_app":
        return _update_result(task, receipt)
    if action == "install_plugin" and (
        not task.dispatched_at or receipt.boot_id
        or (receipt.status == "applied" and not task.payload.get("plugin_install_authorized"))
    ):
        raise APIError("invalid_receipt", "安装任务未领取或尚未获准执行", 422)
    if receipt.status in ("updating", "up_to_date") or receipt.target_build is not None:
        raise APIError("invalid_receipt", "该回执仅适用于远程更新任务", 422)
    if receipt.status == "accepted":
        if action not in POWER_ACTIONS or not task.dispatched_at:
            raise APIError("invalid_receipt", "仅已领取的 Windows 电源任务可回报系统已接受", 422)
        if task.status in ("accepted", "restarting", "applied"):
            return _view(task)
    late_success = (
        task.status == "expired" and receipt.status in ("applied", "accepted") and task.dispatched_at
    )
    if task.status not in (*PENDING, "running") and not late_success:
        if (task.status == receipt.status and task.reason == receipt.reason) or task.status == "expired":
            return _view(task)
        raise APIError("receipt_conflict", "该操作已有最终回执", 409)
    status = receipt.status
    if status == "accepted" and action == "restart_system" and receipt.boot_id:
        status = "restarting"
        task.payload = {**task.payload, "accepted_boot_id": receipt.boot_id}
        task.expires_at = now() + timedelta(minutes=5)
    task.status, task.reason, task.updated_at = status, receipt.reason, now()
    if action == "notify":
        from . import remote_reminders

        remote_reminders.sync_legacy_operation(task)
    return _view(task)
