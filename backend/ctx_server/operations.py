"""Device telemetry, direct timetable edits and the durable operation queue."""

import secrets
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import g
from pydantic import Field, ValidationError, field_validator, model_validator
from sqlalchemy import select, update

from .errors import APIError
from .extensions import db
from .models import Device, DeviceOperation, DeviceTelemetry, iso, now
from .schemas import ID, Course, NativeProfile, Wire, canonical, nonblank, resolve_profile, valid_date
from .security import digest, lock_account, lock_device, owned
from .services import audit

Action = Literal[
    "reschedule",
    "clear",
    "swap",
    "substitute",
    "restore",
    "notify",
    "restart_app",
    "activate_cloud",
    "shutdown_system",
    "restart_system",
]
Status = Literal["pending", "blocked", "applied", "conflict", "expired", "failed", "accepted", "restarting"]
PENDING = ("pending", "blocked")
SCHEDULE_ACTIONS = ("reschedule", "clear", "swap", "substitute", "restore")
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


class Telemetry(Wire):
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


class OperationRequest(Wire):
    action: Action
    first: DatePoint | None = None
    second: DatePoint | None = None
    source_week: WeekId = ""
    source_weekday: Annotated[int, Field(ge=1, le=7)] | None = None
    subject: Annotated[str, Field(max_length=100)] = ""
    message: Annotated[str, Field(max_length=1000)] = ""

    @model_validator(mode="after")
    def check_args(self):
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


class SaveOperation(Wire):
    request_id: ID
    preview_token: Annotated[str, Field(min_length=64, max_length=64)]
    operation: OperationRequest


class OperationResult(Wire):
    status: Literal["blocked", "applied", "conflict", "expired", "failed", "accepted"]
    reason: Annotated[str, Field(max_length=1000)] = ""
    boot_id: ID | None = None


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


class DeviceOperationsView(Wire):
    telemetry: Telemetry | None
    reported_at: str | None
    operations: list[OperationView]
    power_available: bool
    screen_available: bool


class DeviceTask(OperationView):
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


def _owned_device(device_id):
    device = owned(Device, device_id)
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


def _prepare(device, operation):
    telemetry = db.session.get(DeviceTelemetry, device.id)
    action = operation.action
    if action in POWER_ACTIONS:
        if not _power_available(device, telemetry):
            raise APIError("power_unavailable", "等待支持电源操作的 Windows 客户端上线", 409)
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
    request = operation.model_dump()
    body = {"operation": request, "profile_id": profile_id, "changes": changes}
    token = digest("operation:" + canonical({"device": device.id, **body}))
    return body, token, expires_at


def preview(device_id, operation):
    body, token, _ = _prepare(_owned_device(device_id), operation)
    return {"preview_token": token, "profile_id": body["profile_id"], "changes": body["changes"]}


def _expire(device_id):
    db.session.execute(
        update(DeviceOperation)
        .where(
            DeviceOperation.device_id == device_id,
            DeviceOperation.status.in_(PENDING),
            DeviceOperation.expires_at <= now(),
        )
        .values(status="expired", reason="有效期已过", updated_at=now())
    )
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


def _view(task):
    return {
        "id": task.id,
        "action": task.payload["operation"]["action"],
        "dates": [change["date"] for change in task.payload["changes"]],
        "status": task.status,
        "reason": task.reason,
        "created_at": iso(task.created_at),
        "updated_at": iso(task.updated_at),
    }


def enqueue(device_id, request):
    lock_account(g.account.id)
    device = _owned_device(device_id)
    previous = db.session.scalar(
        select(DeviceOperation).where(
            DeviceOperation.device_id == device.id,
            DeviceOperation.request_id == request.request_id,
        )
    )
    if previous:
        if previous.payload["operation"] != request.operation.model_dump():
            raise APIError("idempotency_conflict", "该请求 ID 已用于另一项操作", 409)
        return _view(previous)
    body, token, expires_at = _prepare(device, request.operation)
    if not secrets.compare_digest(token, request.preview_token):
        raise APIError("preview_changed", "设备课表已变化，请重新预览", 409)
    _expire(device.id)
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
    device = owned(Device, device_id)
    telemetry = db.session.get(DeviceTelemetry, device.id)
    _expire(device.id)
    tasks = db.session.scalars(
        select(DeviceOperation)
        .where(DeviceOperation.device_id == device.id)
        .order_by(
            DeviceOperation.created_at.desc(),
            DeviceOperation.id.desc(),
        )
        .limit(30)
    )
    return {
        "telemetry": telemetry.snapshot if telemetry else None,
        "reported_at": iso(telemetry.reported_at) if telemetry else None,
        "power_available": _power_available(device, telemetry),
        "screen_available": bool(telemetry and telemetry.snapshot.get("screen_snapshots")),
        "operations": [_view(task) for task in tasks],
    }


def calendar_day(device_id, when, selected_id):
    device = owned(Device, device_id)
    telemetry = db.session.get(DeviceTelemetry, device.id)
    calendar = telemetry.snapshot.get("calendar") if telemetry else None
    if not calendar:
        raise APIError("calendar_unavailable", "设备尚未上报生效课表", 409)
    return resolve_profile(calendar, when, selected_id)


def poll(telemetry):
    device = lock_device()
    record = db.session.get(DeviceTelemetry, device.id)
    snapshot = telemetry.model_dump(exclude_none=True)
    if record is None:
        db.session.add(DeviceTelemetry(device_id=device.id, snapshot=snapshot))
    else:
        record.snapshot = snapshot
        record.reported_at = now()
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
    task = db.session.scalar(queue.order_by(DeviceOperation.updated_at, DeviceOperation.id).limit(1))
    if task and task.dispatched_at is None:
        task.dispatched_at = now()
    return {
        "task": {**_view(task), **task.payload, "expires_at": iso(task.expires_at)} if task else None,
        "screen_enabled": telemetry.screen_snapshots,
    }


def result(task_id, receipt):
    device = lock_device()
    task = db.session.get(DeviceOperation, task_id)
    if task is None or task.device_id != device.id:
        raise APIError("not_found", "操作不存在", 404)
    action = task.payload["operation"]["action"]
    if receipt.status == "accepted":
        if action not in POWER_ACTIONS or not task.dispatched_at:
            raise APIError("invalid_receipt", "仅已领取的 Windows 电源任务可回报系统已接受", 422)
        if task.status in ("accepted", "restarting", "applied"):
            return _view(task)
    late_success = (
        task.status == "expired" and receipt.status in ("applied", "accepted") and task.dispatched_at
    )
    if task.status not in PENDING and not late_success:
        if (task.status == receipt.status and task.reason == receipt.reason) or task.status == "expired":
            return _view(task)
        raise APIError("receipt_conflict", "该操作已有最终回执", 409)
    status = receipt.status
    if status == "accepted" and action == "restart_system" and receipt.boot_id:
        status = "restarting"
        task.payload = {**task.payload, "accepted_boot_id": receipt.boot_id}
        task.expires_at = now() + timedelta(minutes=5)
    task.status, task.reason, task.updated_at = status, receipt.reason, now()
    return _view(task)
