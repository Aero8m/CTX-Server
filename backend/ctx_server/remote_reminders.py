"""Independent remote reminders with per-device settings, schedules, and legacy downgrade."""

import hashlib
import re
import secrets
from datetime import date, datetime, time, timedelta, timezone
from typing import Annotated, Literal
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from flask import g
from pydantic import Field, field_validator, model_validator
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError

from . import sharing
from .errors import APIError
from .extensions import db
from .models import (
    Account,
    Device,
    DeviceOperation,
    DeviceReminderSettings,
    DeviceTelemetry,
    RemoteReminder,
    RemoteReminderDelivery,
    RemoteReminderSchedule,
    iso,
    now,
    uid,
)
from .schemas import ID, Text, Wire, canonical, nonblank, valid_date, valid_time
from .security import digest, lock_device, rate_limit
from .services import audit, resolve_targets

DisplayMode = Literal["course_bar", "tray", "both", "fullscreen"]
SoundName = Literal["bell", "soft", "double"]
EdgeVoice = Literal[
    "zh-CN-XiaoxiaoNeural",
    "zh-CN-XiaoyiNeural",
    "zh-CN-YunxiNeural",
    "zh-CN-YunjianNeural",
    "zh-CN-YunyangNeural",
]
SendMode = Literal["immediate", "once", "recurring"]
DeliveryStatus = Literal["pending", "delivered", "applied", "expired", "failed", "canceled"]
DeliveryMode = Literal["rich", "legacy"]

MAX_SCHEDULES_PER_ACCOUNT = 50
MAX_PENDING_PER_DEVICE = 100
DOWNGRADED_REASON = "旧版客户端不支持提示音、TTS 或全屏，已自动降级为纯文本托盘通知"

try:
    ZoneInfo("Asia/Shanghai")
    _HAS_TZDATA = True
except ZoneInfoNotFoundError:
    _HAS_TZDATA = False


def _resolve_zone(name: str, utc_offset: int | None = None):
    cleaned = (name or "").strip()
    if cleaned == "UTC":
        return timezone.utc
    offset_match = re.fullmatch(r"UTC([+-])(\d{2}):(\d{2})", cleaned)
    if offset_match:
        sign = 1 if offset_match.group(1) == "+" else -1
        hours, minutes = int(offset_match.group(2)), int(offset_match.group(3))
        if hours > 14 or minutes >= 60 or (hours == 14 and minutes > 0):
            raise ValueError("时区偏移超出范围")
        return timezone(timedelta(seconds=sign * (hours * 3600 + minutes * 60)))
    try:
        return ZoneInfo(cleaned)
    except (ZoneInfoNotFoundError, ValueError):
        if (
            not _HAS_TZDATA
            and utc_offset is not None
            and re.fullmatch(r"[A-Za-z_]+(?:/[A-Za-z0-9_+-]+)+", cleaned)
        ):
            return timezone(timedelta(seconds=utc_offset))
        raise ValueError("无效的时区") from None


def _valid_local_datetime(value: str) -> str:
    if not re.fullmatch(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}", value):
        raise ValueError("定时时间必须为无时区的 YYYY-MM-DDTHH:mm:ss")
    datetime.fromisoformat(value)
    return value


class DeviceReminderAudio(Wire):
    soundEnabled: bool = False
    sound: SoundName = "bell"
    soundVolume: Annotated[int, Field(ge=0, le=100)] = 80
    ttsEnabled: bool = False
    ttsVolume: Annotated[int, Field(ge=0, le=100)] = 80
    edgeEnabled: bool = True
    edgeVoice: EdgeVoice = "zh-CN-XiaoxiaoNeural"
    voice: Text = ""
    rate: Annotated[float, Field(ge=-1, le=1)] = 0
    pitch: Annotated[float, Field(ge=-1, le=1)] = 0


class DeviceReminderConfig(Wire):
    display_mode: DisplayMode = "course_bar"
    duration_seconds: Annotated[int, Field(ge=1, le=300)] = 8
    audio: DeviceReminderAudio = Field(default_factory=DeviceReminderAudio)


class DeviceReminderSettingsView(Wire):
    device_id: str
    device_name: str
    online: bool
    remote_reminders_supported: bool
    customized: bool
    config: DeviceReminderConfig
    updated_at: str | None


class DeviceReminderSettingsApply(Wire):
    config: DeviceReminderConfig
    device_ids: Annotated[list[ID], Field(max_length=1000)] = Field(default_factory=list)
    group_ids: Annotated[list[ID], Field(max_length=1000)] = Field(default_factory=list)


class DeviceReminderSettingsApplyView(Wire):
    updated_count: int
    device_ids: list[str]


class ScheduleSpec(Wire):
    timezone: Annotated[str, Field(min_length=1, max_length=128)] = "UTC"
    utc_offset: Annotated[int, Field(ge=-50400, le=50400)] | None = None
    scheduled_at: str | None = None
    time_of_day: str | None = None
    weekdays: Annotated[list[Annotated[int, Field(ge=1, le=7)]], Field(min_length=1, max_length=7)] | None = None
    end_date: str | None = None

    @field_validator("scheduled_at")
    @classmethod
    def check_scheduled_at(cls, value):
        return _valid_local_datetime(value) if value is not None else value

    @field_validator("time_of_day")
    @classmethod
    def check_time_of_day(cls, value):
        return valid_time(value) if value is not None else value

    @field_validator("end_date")
    @classmethod
    def check_end_date(cls, value):
        return valid_date(value) if value is not None else value

    @model_validator(mode="after")
    def check_zone(self):
        _resolve_zone(self.timezone, self.utc_offset)
        if self.weekdays is not None and len(set(self.weekdays)) != len(self.weekdays):
            raise ValueError("重复星期不能包含重复项")
        return self


class RemoteReminderRequest(Wire):
    title: Annotated[str, Field(max_length=100)] = ""
    message: Annotated[str, Field(min_length=1, max_length=1000)]
    tts_text: Text = ""
    ttl_minutes: Annotated[int, Field(ge=1, le=1440)] = 15
    send_mode: SendMode = "immediate"
    schedule: ScheduleSpec | None = None
    device_ids: Annotated[list[ID], Field(max_length=1000)] = Field(default_factory=list)
    group_ids: Annotated[list[ID], Field(max_length=1000)] = Field(default_factory=list)

    _message = field_validator("message")(nonblank)

    @model_validator(mode="after")
    def check_schedule(self):
        if self.send_mode == "immediate":
            if self.schedule is not None:
                raise ValueError("立即发送不应包含定时配置")
        elif self.schedule is None:
            raise ValueError("定时或周期发送必须填写时间配置")
        elif self.send_mode == "once":
            if not self.schedule.scheduled_at:
                raise ValueError("定时单次发送必须填写发送时间")
            if self.schedule.time_of_day or self.schedule.weekdays or self.schedule.end_date:
                raise ValueError("定时单次发送不支持周期字段")
        else:
            if not self.schedule.time_of_day or not self.schedule.weekdays:
                raise ValueError("周期发送必须填写时刻和星期")
            if self.schedule.scheduled_at:
                raise ValueError("周期发送不应包含单次发送时间")
        return self


class RemoteReminderSend(Wire):
    request_id: ID
    preview_token: Annotated[str, Field(min_length=64, max_length=64)]
    reminder: RemoteReminderRequest


class RemoteReminderScheduleEdit(Wire):
    enabled: bool | None = None
    title: Annotated[str, Field(max_length=100)] | None = None
    message: Annotated[str, Field(min_length=1, max_length=1000)] | None = None
    tts_text: Text | None = None
    ttl_minutes: Annotated[int, Field(ge=1, le=1440)] | None = None
    schedule: ScheduleSpec | None = None

    @field_validator("message")
    @classmethod
    def check_message(cls, value):
        return nonblank(value) if value is not None else value

    @model_validator(mode="after")
    def check_schedule_fields(self):
        if self.schedule is not None:
            if not self.schedule.time_of_day or not self.schedule.weekdays or self.schedule.scheduled_at:
                raise ValueError("周期规则必须填写时刻和星期，且不能包含单次发送时间")
        return self


class RemoteReminderPreferences(Wire):
    title: Annotated[str, Field(max_length=100)] = ""
    message: Text = ""
    tts_text: Text = ""
    ttl_minutes: Annotated[int, Field(ge=1, le=1440)] = 15
    send_mode: SendMode = "immediate"
    timezone: Annotated[str, Field(max_length=128)] = "UTC"
    utc_offset: Annotated[int, Field(ge=-50400, le=50400)] | None = None
    time_of_day: str = "08:00:00"
    weekdays: list[Annotated[int, Field(ge=1, le=7)]] = Field(default_factory=lambda: [1, 2, 3, 4, 5])
    device_ids: list[ID] = Field(default_factory=list)
    group_ids: list[ID] = Field(default_factory=list)


class RemoteReminderPreferencesView(Wire):
    preferences: RemoteReminderPreferences | None


class PreviewRichDevice(Wire):
    id: str
    name: str
    online: bool
    config: DeviceReminderConfig


class PreviewDowngradedDevice(Wire):
    id: str
    name: str
    online: bool
    legacy_ready: bool
    reason: str


class RemoteReminderPreview(Wire):
    preview_token: str
    send_mode: SendMode
    available_at: str
    expires_at: str | None
    devices: list[PreviewRichDevice]
    downgraded: list[PreviewDowngradedDevice]


class DeliveryCounts(Wire):
    pending: int = 0
    delivered: int = 0
    applied: int = 0
    expired: int = 0
    failed: int = 0
    canceled: int = 0


class RemoteReminderDeliveryView(Wire):
    id: str
    device_id: str
    device_name: str
    mode: DeliveryMode
    status: DeliveryStatus
    reason: str
    settings_snapshot: DeviceReminderConfig
    operation_id: str | None = None
    dispatched_at: str | None
    updated_at: str


class RemoteReminderView(Wire):
    id: str
    schedule_id: str | None
    send_mode: SendMode
    title: str
    message: str
    tts_text: str
    available_at: str
    expires_at: str
    created_at: str
    counts: DeliveryCounts
    deliveries: list[RemoteReminderDeliveryView] | None = None


class RemoteReminderScheduleView(Wire):
    id: str
    title: str
    message: str
    tts_text: str
    ttl_minutes: int
    target_device_ids: list[str]
    target_count: int
    timezone: str
    time_of_day: str
    weekdays: list[int]
    end_date: str | None
    enabled: bool
    next_run_at: str | None
    last_run_at: str | None
    created_at: str
    updated_at: str


class RemoteReminderCancelView(Wire):
    id: str
    canceled_count: int


class RemoteReminderPollRequest(Wire):
    audio_supported: bool = True
    tts_supported: bool = True
    edge_tts_supported: bool = True


class DeviceRemoteReminderPayload(Wire):
    delivery_id: str
    reminder_id: str
    title: str
    message: str
    tts_text: str
    display_mode: DisplayMode
    duration_seconds: int
    audio: DeviceReminderAudio
    expires_at: str


class RemoteReminderPollView(Wire):
    reminder: DeviceRemoteReminderPayload | None
    poll_after_seconds: int


class RemoteReminderResult(Wire):
    status: Literal["applied", "failed", "expired"]
    reason: Annotated[str, Field(max_length=1000)] = ""


class RemoteReminderResultView(Wire):
    id: str
    status: DeliveryStatus
    reason: str
    updated_at: str


def _default_config() -> dict:
    return DeviceReminderConfig().model_dump()


def _config_from_record(record: DeviceReminderSettings | None) -> dict:
    if record is None:
        return _default_config()
    return DeviceReminderConfig(
        display_mode=record.display_mode,
        duration_seconds=record.duration_seconds,
        audio=DeviceReminderAudio.model_validate(record.audio),
    ).model_dump()


def _is_online(device: Device) -> bool:
    return bool(
        not device.revoked_at
        and device.last_seen_at
        and device.last_seen_at > now() - timedelta(seconds=90)
    )


def _supports_rich(telemetry: DeviceTelemetry | None) -> bool:
    return bool(telemetry and telemetry.snapshot.get("remote_reminders") is True)


def _legacy_text(title: str, message: str) -> str:
    combined = f"{title.strip()}：{message}" if title.strip() else message
    return combined[:1000]


def _next_recurring_run(
    tz_name: str, time_of_day: str, weekdays: list[int], end_date: date | None, after_utc: datetime
) -> datetime | None:
    zone = _resolve_zone(tz_name, 0 if not _HAS_TZDATA else None)
    target_time = time.fromisoformat(time_of_day)
    allowed_days = set(weekdays)
    aware_after = after_utc.replace(tzinfo=timezone.utc)
    local_after = aware_after.astimezone(zone)
    start_day = local_after.date()
    for offset in range(0, 370):
        day = start_day + timedelta(days=offset)
        if end_date is not None and day > end_date:
            return None
        if day.isoweekday() not in allowed_days:
            continue
        candidate_local = datetime.combine(day, target_time, tzinfo=zone)
        candidate_utc = candidate_local.astimezone(timezone.utc).replace(tzinfo=None)
        if candidate_utc > after_utc:
            return candidate_utc
    return None


def _schedule_next_run_with_offset(schedule: ScheduleSpec, after_utc: datetime) -> datetime | None:
    zone = _resolve_zone(schedule.timezone, schedule.utc_offset)
    target_time = time.fromisoformat(schedule.time_of_day)
    allowed_days = set(schedule.weekdays)
    end = date.fromisoformat(schedule.end_date) if schedule.end_date else None
    local_after = after_utc.replace(tzinfo=timezone.utc).astimezone(zone)
    start_day = local_after.date()
    for offset in range(0, 370):
        day = start_day + timedelta(days=offset)
        if end is not None and day > end:
            return None
        if day.isoweekday() not in allowed_days:
            continue
        candidate_utc = datetime.combine(day, target_time, tzinfo=zone).astimezone(timezone.utc).replace(tzinfo=None)
        if candidate_utc > after_utc:
            return candidate_utc
    return None


def _save_preferences(request: RemoteReminderRequest):
    previous = g.account.reminder_preferences or {}
    prefs = {
        "title": request.title,
        "message": request.message,
        "tts_text": request.tts_text,
        "ttl_minutes": request.ttl_minutes,
        "send_mode": request.send_mode,
        "timezone": request.schedule.timezone if request.schedule else previous.get("timezone", "UTC"),
        "utc_offset": (
            request.schedule.utc_offset if request.schedule else previous.get("utc_offset")
        ),
        "time_of_day": (
            request.schedule.time_of_day
            if request.schedule and request.schedule.time_of_day
            else previous.get("time_of_day", "08:00:00")
        ),
        "weekdays": (
            sorted(request.schedule.weekdays)
            if request.schedule and request.schedule.weekdays
            else previous.get("weekdays", [1, 2, 3, 4, 5])
        ),
        "device_ids": sorted(set(request.device_ids)),
        "group_ids": sorted(set(request.group_ids)),
    }
    g.account.reminder_preferences = RemoteReminderPreferences.model_validate(prefs).model_dump()


def get_preferences():
    raw = g.account.reminder_preferences
    if not raw:
        return {"preferences": None}
    return {"preferences": RemoteReminderPreferences.model_validate(raw).model_dump()}


def _settings_view(device: Device, record: DeviceReminderSettings | None, telemetry: DeviceTelemetry | None):
    return {
        "device_id": device.id,
        "device_name": device.name,
        "online": _is_online(device),
        "remote_reminders_supported": _supports_rich(telemetry),
        "customized": record is not None,
        "config": _config_from_record(record),
        "updated_at": iso(record.updated_at) if record else None,
    }


def _upsert_settings(device_id: str, config: DeviceReminderConfig, actor_id: str):
    record = db.session.get(DeviceReminderSettings, device_id, with_for_update=True)
    audio = config.audio.model_dump()
    if record is None:
        record = DeviceReminderSettings(
            device_id=device_id,
            display_mode=config.display_mode,
            duration_seconds=config.duration_seconds,
            audio=audio,
            updated_by=actor_id,
            updated_at=now(),
        )
        db.session.add(record)
    else:
        record.display_mode = config.display_mode
        record.duration_seconds = config.duration_seconds
        record.audio = audio
        record.updated_by = actor_id
        record.updated_at = now()
    return record


def get_settings(device_id: str):
    device = sharing.device(device_id, "notify")
    record = db.session.get(DeviceReminderSettings, device.id)
    telemetry = db.session.get(DeviceTelemetry, device.id)
    return _settings_view(device, record, telemetry)


def save_settings(device_id: str, config: DeviceReminderConfig):
    rate_limit("reminder-settings", 60, 60, g.account.id)
    device = sharing.device(device_id, "notify", lock=True)
    if device.revoked_at:
        raise APIError("device_revoked", "教室连接已撤销", 409)
    record = _upsert_settings(device.id, config, g.account.id)
    db.session.flush()
    audit("reminder.settings_update", device.id, device_id=device.id)
    telemetry = db.session.get(DeviceTelemetry, device.id)
    return _settings_view(device, record, telemetry)


def apply_settings(payload: DeviceReminderSettingsApply):
    rate_limit("reminder-settings", 60, 60, g.account.id)
    sharing.lock_owners(payload.device_ids, payload.group_ids)
    devices = resolve_targets(payload, {"notify"})
    for device in devices:
        _upsert_settings(device.id, payload.config, g.account.id)
    db.session.flush()
    ids = [device.id for device in devices]
    audit("reminder.settings_batch_apply", None, device_ids=ids, count=len(ids))
    return {"updated_count": len(ids), "device_ids": ids}


def _create_legacy_operation(delivery: RemoteReminderDelivery, reminder: RemoteReminder, actor_id: str):
    task = DeviceOperation(
        actor_id=actor_id,
        device_id=delivery.device_id,
        request_id=uid(),
        payload={
            "operation": {"action": "notify", "message": _legacy_text(reminder.title, reminder.message)},
            "profile_id": "",
            "changes": [],
        },
        expires_at=reminder.expires_at,
    )
    db.session.add(task)
    db.session.flush()
    delivery.operation_id = task.id
    return task


def _actor_can_notify(actor_id: str, device: Device) -> bool:
    if device.revoked_at:
        return False
    account = db.session.get(Account, actor_id)
    if not account or not account.active:
        return False
    if device.account_id == actor_id:
        return True
    allowed, _ = sharing.grants(device, actor_id)
    return "notify" in allowed


def _prepare(request: RemoteReminderRequest, *, lock: bool = False):
    devices = resolve_targets(request, {"notify"})
    current = now()
    if request.send_mode == "immediate":
        available_at = current
        expires_at = available_at + timedelta(minutes=request.ttl_minutes)
    elif request.send_mode == "once":
        zone = _resolve_zone(request.schedule.timezone, request.schedule.utc_offset)
        local_dt = datetime.fromisoformat(request.schedule.scheduled_at).replace(tzinfo=zone)
        available_at = local_dt.astimezone(timezone.utc).replace(tzinfo=None)
        if available_at <= current:
            raise APIError("validation_error", "定时发送时间必须晚于当前时间", 422)
        if available_at > current + timedelta(days=365):
            raise APIError("validation_error", "定时发送时间不能超过 365 天", 422)
        expires_at = available_at + timedelta(minutes=request.ttl_minutes)
    else:
        available_at = _schedule_next_run_with_offset(request.schedule, current)
        if available_at is None:
            raise APIError("validation_error", "周期规则在结束日期前没有可执行的时间", 422)
        expires_at = None

    rich_devices, downgraded = [], []
    plan = []
    for device in devices:
        telemetry = db.session.get(DeviceTelemetry, device.id)
        settings_record = db.session.get(DeviceReminderSettings, device.id)
        settings = _config_from_record(settings_record)
        online = _is_online(device)
        if _supports_rich(telemetry):
            rich_devices.append({"id": device.id, "name": device.name, "online": online, "config": settings})
            plan.append({"device": device, "mode": "rich", "settings": settings, "legacy_ready": False})
        else:
            legacy_ready = telemetry is not None
            reason = DOWNGRADED_REASON if legacy_ready else DOWNGRADED_REASON + "（该设备尚未上报运行状态）"
            downgraded.append(
                {
                    "id": device.id,
                    "name": device.name,
                    "online": online,
                    "legacy_ready": legacy_ready,
                    "reason": reason,
                }
            )
            plan.append({"device": device, "mode": "legacy", "settings": settings, "legacy_ready": legacy_ready})

    signature_payload = {
        "account_id": g.account.id,
        "request": request.model_dump(),
        "targets": [
            {
                "id": item["device"].id,
                "mode": item["mode"],
                "settings": item["settings"],
                "legacy_ready": item["legacy_ready"],
            }
            for item in plan
        ],
    }
    token = digest("remote_reminder:" + canonical(signature_payload))
    return plan, rich_devices, downgraded, available_at, expires_at, token


def preview(request: RemoteReminderRequest):
    sharing.lock_owners(request.device_ids, request.group_ids)
    _, rich_devices, downgraded, available_at, expires_at, token = _prepare(request)
    return {
        "preview_token": token,
        "send_mode": request.send_mode,
        "available_at": iso(available_at),
        "expires_at": iso(expires_at),
        "devices": rich_devices,
        "downgraded": downgraded,
    }


def _delivery_view(delivery: RemoteReminderDelivery, device_names: dict[str, str]):
    return {
        "id": delivery.id,
        "device_id": delivery.device_id,
        "device_name": device_names.get(delivery.device_id, delivery.device_id),
        "mode": delivery.mode,
        "status": delivery.status,
        "reason": delivery.reason,
        "settings_snapshot": DeviceReminderConfig.model_validate(delivery.settings_snapshot).model_dump(),
        "operation_id": delivery.operation_id,
        "dispatched_at": iso(delivery.dispatched_at),
        "updated_at": iso(delivery.updated_at),
    }


def _reminder_view(reminder: RemoteReminder, *, include_deliveries: bool = False, device_filter: str | None = None):
    stmt = select(RemoteReminderDelivery).where(RemoteReminderDelivery.reminder_id == reminder.id)
    if device_filter:
        stmt = stmt.where(RemoteReminderDelivery.device_id == device_filter)
    deliveries = list(db.session.scalars(stmt.order_by(RemoteReminderDelivery.created_at, RemoteReminderDelivery.id)))
    counts = DeliveryCounts()
    for d in deliveries:
        if hasattr(counts, d.status):
            setattr(counts, d.status, getattr(counts, d.status) + 1)
    view = {
        "id": reminder.id,
        "schedule_id": reminder.schedule_id,
        "send_mode": reminder.send_mode,
        "title": reminder.title,
        "message": reminder.message,
        "tts_text": reminder.tts_text,
        "available_at": iso(reminder.available_at),
        "expires_at": iso(reminder.expires_at),
        "created_at": iso(reminder.created_at),
        "counts": counts.model_dump(),
    }
    if include_deliveries:
        visible_ids = set(db.session.scalars(sharing.visible(Device).with_only_columns(Device.id)))
        visible_deliveries = [d for d in deliveries if d.device_id in visible_ids]
        device_names = {
            d.id: d.name
            for d in db.session.scalars(select(Device).where(Device.id.in_([x.device_id for x in visible_deliveries])))
        } if visible_deliveries else {}
        view["deliveries"] = [_delivery_view(d, device_names) for d in visible_deliveries]
    return view


def _schedule_view(schedule: RemoteReminderSchedule):
    return {
        "id": schedule.id,
        "title": schedule.title,
        "message": schedule.message,
        "tts_text": schedule.tts_text,
        "ttl_minutes": schedule.ttl_minutes,
        "target_device_ids": list(schedule.target_device_ids),
        "target_count": len(schedule.target_device_ids),
        "timezone": schedule.timezone,
        "time_of_day": schedule.time_of_day,
        "weekdays": list(schedule.weekdays),
        "end_date": schedule.end_date.isoformat() if schedule.end_date else None,
        "enabled": schedule.enabled,
        "next_run_at": iso(schedule.next_run_at),
        "last_run_at": iso(schedule.last_run_at),
        "created_at": iso(schedule.created_at),
        "updated_at": iso(schedule.updated_at),
    }


def _expire_deliveries(device_id: str | None = None, reminder_id: str | None = None):
    current = now()
    stmt = (
        select(RemoteReminderDelivery)
        .join(RemoteReminder, RemoteReminder.id == RemoteReminderDelivery.reminder_id)
        .where(
            RemoteReminderDelivery.status.in_(("pending", "delivered")),
            RemoteReminder.expires_at <= current,
        )
    )
    if device_id:
        stmt = stmt.where(RemoteReminderDelivery.device_id == device_id)
    if reminder_id:
        stmt = stmt.where(RemoteReminderDelivery.reminder_id == reminder_id)
    for delivery in db.session.scalars(stmt.with_for_update()):
        delivery.status = "expired"
        delivery.reason = delivery.reason or "有效期已过"
        delivery.updated_at = current
        if delivery.operation_id:
            task = db.session.get(DeviceOperation, delivery.operation_id, with_for_update=True)
            if task and task.status in ("pending", "blocked"):
                task.status, task.reason, task.updated_at = "expired", "有效期已过", current


def send(payload: RemoteReminderSend):
    request = payload.reminder
    if request.send_mode == "recurring":
        raise APIError("validation_error", "周期发送请使用周期计划接口", 422)
    rate_limit("reminder-send", 30, 60, g.account.id)
    sharing.lock_owners(request.device_ids, request.group_ids)
    previous = db.session.scalar(
        select(RemoteReminder).where(
            RemoteReminder.actor_id == g.account.id,
            RemoteReminder.request_id == payload.request_id,
        )
    )
    if previous:
        if (
            previous.send_mode != request.send_mode
            or previous.title != request.title
            or previous.message != request.message
            or previous.tts_text != request.tts_text
        ):
            raise APIError("idempotency_conflict", "该请求 ID 已用于另一条提醒", 409)
        return _reminder_view(previous, include_deliveries=True)

    plan, _, _, available_at, expires_at, token = _prepare(request, lock=True)
    if not secrets.compare_digest(token, payload.preview_token):
        raise APIError("preview_changed", "设备名单、能力或提醒设置已变化，请重新预览", 409)

    current = now()
    for item in plan:
        if item["mode"] != "rich":
            continue
        device = item["device"]
        _expire_deliveries(device_id=device.id)
        pending_count = len(
            list(
                db.session.scalars(
                    select(RemoteReminderDelivery.id).where(
                        RemoteReminderDelivery.device_id == device.id,
                        RemoteReminderDelivery.mode == "rich",
                        RemoteReminderDelivery.status == "pending",
                    )
                )
            )
        )
        if pending_count >= MAX_PENDING_PER_DEVICE:
            raise APIError("reminder_limit", f"设备「{device.name}」待发送提醒过多", 409)

    reminder = RemoteReminder(
        actor_id=g.account.id,
        request_id=payload.request_id,
        send_mode=request.send_mode,
        title=request.title,
        message=request.message,
        tts_text=request.tts_text,
        available_at=available_at,
        expires_at=expires_at,
    )
    db.session.add(reminder)
    db.session.flush()
    for item in plan:
        device = item["device"]
        delivery = RemoteReminderDelivery(
            reminder_id=reminder.id,
            device_id=device.id,
            mode=item["mode"],
            settings_snapshot=item["settings"],
            status="pending",
            reason=DOWNGRADED_REASON if item["mode"] == "legacy" else "",
            updated_at=current,
        )
        db.session.add(delivery)
        db.session.flush()
        if item["mode"] == "legacy" and available_at <= current:
            _create_legacy_operation(delivery, reminder, g.account.id)
    _save_preferences(request)
    audit(
        "reminder.send",
        reminder.id,
        send_mode=request.send_mode,
        target_count=len(plan),
        device_ids=[item["device"].id for item in plan],
    )
    return _reminder_view(reminder, include_deliveries=True)


def create_schedule(payload: RemoteReminderSend):
    request = payload.reminder
    if request.send_mode != "recurring":
        raise APIError("validation_error", "请使用立即或定时单次发送接口", 422)
    rate_limit("reminder-schedule", 30, 600, g.account.id)
    sharing.lock_owners(request.device_ids, request.group_ids)
    previous = db.session.scalar(
        select(RemoteReminderSchedule).where(
            RemoteReminderSchedule.actor_id == g.account.id,
            RemoteReminderSchedule.request_id == payload.request_id,
        )
    )
    if previous:
        if (
            previous.title != request.title
            or previous.message != request.message
            or previous.tts_text != request.tts_text
        ):
            raise APIError("idempotency_conflict", "该请求 ID 已用于另一条周期计划", 409)
        return _schedule_view(previous)

    existing_count = len(
        list(
            db.session.scalars(
                select(RemoteReminderSchedule.id).where(RemoteReminderSchedule.actor_id == g.account.id)
            )
        )
    )
    if existing_count >= MAX_SCHEDULES_PER_ACCOUNT:
        raise APIError("schedule_limit", f"每个账号最多保存 {MAX_SCHEDULES_PER_ACCOUNT} 条周期计划", 409)

    plan, _, _, next_run, _, token = _prepare(request, lock=True)
    if not secrets.compare_digest(token, payload.preview_token):
        raise APIError("preview_changed", "设备名单、能力或提醒设置已变化，请重新预览", 409)

    spec = request.schedule
    zone_key = spec.timezone
    if not _HAS_TZDATA and zone_key != "UTC" and spec.utc_offset is not None:
        # Preserve an exact offset representation when the host lacks IANA tzdata.
        try:
            ZoneInfo(zone_key)
        except (ZoneInfoNotFoundError, ValueError):
            sign = "+" if spec.utc_offset >= 0 else "-"
            total_min = abs(spec.utc_offset) // 60
            zone_key = f"UTC{sign}{total_min // 60:02d}:{total_min % 60:02d}"

    schedule = RemoteReminderSchedule(
        actor_id=g.account.id,
        request_id=payload.request_id,
        title=request.title,
        message=request.message,
        tts_text=request.tts_text,
        ttl_minutes=request.ttl_minutes,
        target_device_ids=[item["device"].id for item in plan],
        timezone=zone_key,
        time_of_day=spec.time_of_day,
        weekdays=sorted(spec.weekdays),
        end_date=date.fromisoformat(spec.end_date) if spec.end_date else None,
        enabled=True,
        next_run_at=next_run,
        updated_at=now(),
    )
    db.session.add(schedule)
    db.session.flush()
    _save_preferences(request)
    audit("reminder.schedule_create", schedule.id, target_count=len(plan), device_ids=schedule.target_device_ids)
    return _schedule_view(schedule)


def list_schedules_query(device_id: str | None = None):
    if device_id:
        sharing.device(device_id, "notify")
    materialize_due_schedules(actor_id=g.account.id)
    stmt = select(RemoteReminderSchedule).where(RemoteReminderSchedule.actor_id == g.account.id)
    return stmt.order_by(RemoteReminderSchedule.created_at.desc(), RemoteReminderSchedule.id)


def list_schedules_filtered(device_id: str | None = None):
    items = list(db.session.scalars(list_schedules_query(device_id)))
    if device_id:
        items = [item for item in items if device_id in (item.target_device_ids or [])]
    return items


def edit_schedule(schedule_id: str, payload: RemoteReminderScheduleEdit):
    schedule = db.session.scalar(
        select(RemoteReminderSchedule)
        .where(RemoteReminderSchedule.id == schedule_id, RemoteReminderSchedule.actor_id == g.account.id)
        .with_for_update()
    )
    if not schedule:
        sharing.missing()
    if payload.title is not None:
        schedule.title = payload.title
    if payload.message is not None:
        schedule.message = payload.message
    if payload.tts_text is not None:
        schedule.tts_text = payload.tts_text
    if payload.ttl_minutes is not None:
        schedule.ttl_minutes = payload.ttl_minutes
    recompute = False
    if payload.schedule is not None:
        spec = payload.schedule
        zone_key = spec.timezone
        if not _HAS_TZDATA and zone_key != "UTC" and spec.utc_offset is not None:
            try:
                ZoneInfo(zone_key)
            except (ZoneInfoNotFoundError, ValueError):
                sign = "+" if spec.utc_offset >= 0 else "-"
                total_min = abs(spec.utc_offset) // 60
                zone_key = f"UTC{sign}{total_min // 60:02d}:{total_min % 60:02d}"
        schedule.timezone = zone_key
        schedule.time_of_day = spec.time_of_day
        schedule.weekdays = sorted(spec.weekdays)
        schedule.end_date = date.fromisoformat(spec.end_date) if spec.end_date else None
        recompute = True
    if payload.enabled is not None:
        schedule.enabled = payload.enabled
        recompute = recompute or payload.enabled
    if recompute and schedule.enabled:
        next_run = _next_recurring_run(
            schedule.timezone, schedule.time_of_day, schedule.weekdays, schedule.end_date, now()
        )
        if next_run is None:
            schedule.enabled = False
        schedule.next_run_at = next_run
    elif not schedule.enabled:
        schedule.next_run_at = None
    schedule.updated_at = now()
    audit("reminder.schedule_update", schedule.id)
    return _schedule_view(schedule)


def delete_schedule(schedule_id: str):
    schedule = db.session.scalar(
        select(RemoteReminderSchedule)
        .where(RemoteReminderSchedule.id == schedule_id, RemoteReminderSchedule.actor_id == g.account.id)
        .with_for_update()
    )
    if not schedule:
        sharing.missing()
    db.session.delete(schedule)
    audit("reminder.schedule_delete", schedule_id)


def list_reminders_query(device_id: str | None = None):
    if device_id:
        sharing.device(device_id, "notify")
    materialize_due_schedules(actor_id=g.account.id)
    _expire_deliveries(device_id=device_id)
    stmt = select(RemoteReminder).where(RemoteReminder.actor_id == g.account.id)
    if device_id:
        stmt = stmt.where(
            RemoteReminder.id.in_(
                select(RemoteReminderDelivery.reminder_id).where(
                    RemoteReminderDelivery.device_id == device_id
                )
            )
        )
    return stmt.order_by(RemoteReminder.created_at.desc(), RemoteReminder.id)


def detail(reminder_id: str, device_id: str | None = None):
    reminder = db.session.scalar(
        select(RemoteReminder).where(
            RemoteReminder.id == reminder_id,
            RemoteReminder.actor_id == g.account.id,
        )
    )
    if not reminder:
        sharing.missing()
    _expire_deliveries(reminder_id=reminder.id)
    return _reminder_view(reminder, include_deliveries=True, device_filter=device_id)


def cancel(reminder_id: str, device_id: str | None = None):
    reminder = db.session.scalar(
        select(RemoteReminder).where(
            RemoteReminder.id == reminder_id,
            RemoteReminder.actor_id == g.account.id,
        )
    )
    if not reminder:
        sharing.missing()
    current = now()
    stmt = select(RemoteReminderDelivery).where(
        RemoteReminderDelivery.reminder_id == reminder.id,
        RemoteReminderDelivery.status == "pending",
        RemoteReminderDelivery.dispatched_at.is_(None),
    )
    if device_id:
        stmt = stmt.where(RemoteReminderDelivery.device_id == device_id)
    canceled = 0
    for delivery in db.session.scalars(stmt.with_for_update()):
        delivery.status, delivery.reason, delivery.updated_at = "canceled", "发送者已取消", current
        if delivery.operation_id:
            task = db.session.get(DeviceOperation, delivery.operation_id, with_for_update=True)
            if task and task.dispatched_at is None and task.status in ("pending", "blocked"):
                task.status, task.reason, task.updated_at = "failed", "发送者已取消", current
        canceled += 1
    audit("reminder.cancel", reminder.id, canceled=canceled)
    return {"id": reminder.id, "canceled_count": canceled}


def materialize_due_schedules(device_id: str | None = None, actor_id: str | None = None):
    current = now()
    stmt = select(RemoteReminderSchedule).where(
        RemoteReminderSchedule.enabled.is_(True),
        RemoteReminderSchedule.next_run_at.is_not(None),
        RemoteReminderSchedule.next_run_at <= current,
    )
    if actor_id:
        stmt = stmt.where(RemoteReminderSchedule.actor_id == actor_id)
    candidates = list(db.session.scalars(stmt.order_by(RemoteReminderSchedule.next_run_at, RemoteReminderSchedule.id)))
    for candidate in candidates:
        if device_id and device_id not in (candidate.target_device_ids or []):
            continue
        schedule = db.session.scalar(
            select(RemoteReminderSchedule)
            .where(RemoteReminderSchedule.id == candidate.id)
            .execution_options(populate_existing=True)
            .with_for_update()
        )
        if not schedule or not schedule.enabled or not schedule.next_run_at or schedule.next_run_at > current:
            continue
        slot = schedule.next_run_at
        ttl = timedelta(minutes=schedule.ttl_minutes)
        if slot + ttl > current:
            actor = db.session.get(Account, schedule.actor_id)
            if actor and actor.active:
                det_req = hashlib.sha256(f"{schedule.id}:{slot.isoformat()}".encode()).hexdigest()[:32]
                try:
                    with db.session.begin_nested():
                        reminder = RemoteReminder(
                            actor_id=schedule.actor_id,
                            request_id=det_req,
                            schedule_id=schedule.id,
                            scheduled_for=slot,
                            send_mode="recurring",
                            title=schedule.title,
                            message=schedule.message,
                            tts_text=schedule.tts_text,
                            available_at=slot,
                            expires_at=slot + ttl,
                        )
                        db.session.add(reminder)
                        db.session.flush()
                        for target_id in schedule.target_device_ids or []:
                            device = db.session.get(Device, target_id)
                            if not device or not _actor_can_notify(schedule.actor_id, device):
                                continue
                            telemetry = db.session.get(DeviceTelemetry, device.id)
                            settings = _config_from_record(db.session.get(DeviceReminderSettings, device.id))
                            mode = "rich" if _supports_rich(telemetry) else "legacy"
                            delivery = RemoteReminderDelivery(
                                reminder_id=reminder.id,
                                device_id=device.id,
                                mode=mode,
                                settings_snapshot=settings,
                                status="pending",
                                reason=DOWNGRADED_REASON if mode == "legacy" else "",
                                updated_at=current,
                            )
                            db.session.add(delivery)
                            db.session.flush()
                            if mode == "legacy":
                                _create_legacy_operation(delivery, reminder, schedule.actor_id)
                except IntegrityError:
                    pass
        schedule.last_run_at = slot
        next_run = _next_recurring_run(
            schedule.timezone,
            schedule.time_of_day,
            schedule.weekdays,
            schedule.end_date,
            max(slot, current),
        )
        schedule.next_run_at = next_run
        if next_run is None:
            schedule.enabled = False
        schedule.updated_at = current


def ensure_legacy_operations(device_id: str):
    """Create deferred legacy notify tasks once a scheduled 'once' reminder becomes due."""
    current = now()
    _expire_deliveries(device_id=device_id)
    rows = db.session.execute(
        select(RemoteReminderDelivery, RemoteReminder)
        .join(RemoteReminder, RemoteReminder.id == RemoteReminderDelivery.reminder_id)
        .where(
            RemoteReminderDelivery.device_id == device_id,
            RemoteReminderDelivery.mode == "legacy",
            RemoteReminderDelivery.status == "pending",
            RemoteReminderDelivery.operation_id.is_(None),
            RemoteReminder.available_at <= current,
            RemoteReminder.expires_at > current,
        )
        .order_by(RemoteReminder.available_at, RemoteReminderDelivery.id)
    ).all()
    device = db.session.get(Device, device_id)
    if not device:
        return
    for delivery, reminder in rows:
        if not _actor_can_notify(reminder.actor_id, device):
            delivery.status, delivery.reason, delivery.updated_at = "canceled", "共享权限已收回，提醒已取消", current
            continue
        _create_legacy_operation(delivery, reminder, reminder.actor_id)


def sync_legacy_operation(task: DeviceOperation):
    delivery = db.session.scalar(
        select(RemoteReminderDelivery)
        .where(RemoteReminderDelivery.operation_id == task.id)
        .with_for_update()
    )
    if not delivery:
        return
    if task.status in ("pending", "blocked"):
        if task.dispatched_at and delivery.status == "pending":
            delivery.status = "delivered"
            delivery.dispatched_at = task.dispatched_at
            delivery.updated_at = now()
        return
    mapped = {
        "applied": "applied",
        "failed": "failed",
        "expired": "expired",
        "conflict": "failed",
    }.get(task.status)
    if not mapped:
        return
    delivery.status = mapped
    if task.reason:
        delivery.reason = task.reason
    elif mapped == "applied" and not delivery.reason:
        delivery.reason = DOWNGRADED_REASON
    delivery.updated_at = now()


def sync_expired_legacy(device_id: str):
    """Reflect expired legacy notify DeviceOperations back to their delivery rows."""
    rows = db.session.execute(
        select(RemoteReminderDelivery, DeviceOperation)
        .join(DeviceOperation, DeviceOperation.id == RemoteReminderDelivery.operation_id)
        .where(
            RemoteReminderDelivery.device_id == device_id,
            RemoteReminderDelivery.status.in_(("pending", "delivered")),
            DeviceOperation.status == "expired",
        )
        .with_for_update()
    ).all()
    current = now()
    for delivery, task in rows:
        delivery.status = "expired"
        delivery.reason = task.reason or "有效期已过"
        delivery.updated_at = current


def reconcile_permissions(device_ids, recipient_id: str | None = None):
    """Cancel undispatched deliveries (and linked legacy operations) after permission loss."""
    current = now()
    stmt = (
        select(RemoteReminderDelivery, RemoteReminder)
        .join(RemoteReminder, RemoteReminder.id == RemoteReminderDelivery.reminder_id)
        .where(
            RemoteReminderDelivery.device_id.in_(device_ids),
            RemoteReminderDelivery.status == "pending",
            RemoteReminderDelivery.dispatched_at.is_(None),
        )
    )
    if recipient_id:
        stmt = stmt.where(RemoteReminder.actor_id == recipient_id)
    for delivery, reminder in db.session.execute(stmt.with_for_update()).all():
        device = db.session.get(Device, delivery.device_id)
        if not device or _actor_can_notify(reminder.actor_id, device):
            continue
        delivery.status, delivery.reason, delivery.updated_at = "canceled", "共享权限已收回，提醒已取消", current
        if delivery.operation_id:
            task = db.session.get(DeviceOperation, delivery.operation_id, with_for_update=True)
            if task and task.dispatched_at is None and task.status in ("pending", "blocked"):
                task.status, task.reason, task.updated_at = "failed", "共享权限已收回，任务已取消", current


def remove_device_references(device_id: str):
    """Remove a revoked device from recurring schedules before deleting the device."""
    for schedule in db.session.scalars(select(RemoteReminderSchedule).with_for_update()):
        targets = list(schedule.target_device_ids or [])
        if device_id in targets:
            remaining = [tid for tid in targets if tid != device_id]
            schedule.target_device_ids = remaining
            if not remaining:
                schedule.enabled = False
                schedule.next_run_at = None
            schedule.updated_at = now()


def cleanup_expired():
    materialize_due_schedules()
    _expire_deliveries()


def poll(request: RemoteReminderPollRequest):
    device = lock_device()
    record = db.session.get(DeviceTelemetry, device.id)
    if record is None:
        db.session.add(DeviceTelemetry(device_id=device.id, snapshot={"remote_reminders": True}))
    elif record.snapshot.get("remote_reminders") is not True:
        record.snapshot = {**record.snapshot, "remote_reminders": True}
    materialize_due_schedules(device_id=device.id)
    _expire_deliveries(device_id=device.id)
    current = now()
    row = db.session.execute(
        select(RemoteReminderDelivery, RemoteReminder)
        .join(RemoteReminder, RemoteReminder.id == RemoteReminderDelivery.reminder_id)
        .where(
            RemoteReminderDelivery.device_id == device.id,
            RemoteReminderDelivery.mode == "rich",
            RemoteReminderDelivery.status == "pending",
            RemoteReminderDelivery.dispatched_at.is_(None),
            RemoteReminder.available_at <= current,
            RemoteReminder.expires_at > current,
        )
        .order_by(RemoteReminder.available_at, RemoteReminderDelivery.id)
        .limit(1)
        .with_for_update()
    ).first()
    payload = None
    if row:
        delivery, reminder = row
        delivery.status = "delivered"
        delivery.dispatched_at = current
        delivery.updated_at = current
        settings = DeviceReminderConfig.model_validate(delivery.settings_snapshot)
        payload = {
            "delivery_id": delivery.id,
            "reminder_id": reminder.id,
            "title": reminder.title,
            "message": reminder.message,
            "tts_text": reminder.tts_text,
            "display_mode": settings.display_mode,
            "duration_seconds": settings.duration_seconds,
            "audio": settings.audio.model_dump(),
            "expires_at": iso(reminder.expires_at),
        }
    return {"reminder": payload, "poll_after_seconds": 5 + secrets.randbelow(6)}


def result(delivery_id: str, receipt: RemoteReminderResult):
    device = lock_device()
    delivery = db.session.scalar(
        select(RemoteReminderDelivery)
        .where(
            RemoteReminderDelivery.id == delivery_id,
            RemoteReminderDelivery.device_id == device.id,
            RemoteReminderDelivery.mode == "rich",
        )
        .with_for_update()
    )
    if not delivery:
        raise APIError("not_found", "提醒投递不存在", 404)
    if not delivery.dispatched_at:
        raise APIError("invalid_receipt", "提醒尚未领取", 422)
    late_success = delivery.status == "expired" and receipt.status == "applied"
    if delivery.status in ("applied", "failed", "expired", "canceled") and not late_success:
        if (delivery.status == receipt.status and delivery.reason == receipt.reason) or delivery.status in (
            "expired",
            "canceled",
        ):
            return {
                "id": delivery.id,
                "status": delivery.status,
                "reason": delivery.reason,
                "updated_at": iso(delivery.updated_at),
            }
        raise APIError("receipt_conflict", "该提醒已有最终回执", 409)
    delivery.status = receipt.status
    delivery.reason = receipt.reason
    delivery.updated_at = now()
    return {
        "id": delivery.id,
        "status": delivery.status,
        "reason": delivery.reason,
        "updated_at": iso(delivery.updated_at),
    }
