"""Single screenshots stored temporarily in a directory shared by Flask workers."""

import io
import os
import tempfile
import threading
from datetime import timedelta
from pathlib import Path
from typing import Annotated, Literal

from flask import current_app, g
from PIL import Image
from pydantic import Field, field_validator
from sqlalchemy import select

from . import sharing
from .errors import APIError
from .extensions import db
from .models import Audit, Device, DeviceTelemetry, ScreenSession, iso, now
from .schemas import Wire, nonblank
from .security import digest, lock_account, lock_device
from .services import audit

MAX_DURATION = timedelta(seconds=30)
MAX_FRAME_BYTES = 2 * 1024 * 1024
frame_files = threading.Lock()


class ScreenOpen(Wire):
    monitor: Annotated[str, Field(max_length=256)]
    _name = field_validator("monitor")(nonblank)


class ScreenDeviceStop(Wire):
    reason: Literal["desktop_unavailable", "monitor_unavailable", "capture_failed", "upload_failed"]


class ScreenView(Wire):
    id: str
    monitor: str
    closed: bool
    reason: str


class ScreenTarget(Wire):
    id: str
    monitor: str


class ScreenPollView(Wire):
    session: ScreenTarget | None


def _frame_path(session_id):
    instance = digest("screen-frames:" + str(current_app.config["SQLALCHEMY_DATABASE_URI"]))[:24]
    return Path(tempfile.gettempdir()) / f"ctx-screen-{instance}" / f"{session_id}.frame"


def _view(session):
    return {
        "id": session.id,
        "monitor": session.monitor,
        "closed": session.closed_at is not None,
        "reason": session.reason,
    }


def _close(session, reason, account_id):
    if session.closed_at is not None:
        return
    session.closed_at, session.reason = now(), reason
    with frame_files:
        try:
            _frame_path(session.id).unlink(missing_ok=True)
        except OSError:
            current_app.logger.warning("Could not clear the temporary screen frame")
    db.session.add(
        Audit(
            account_id=account_id,
            action="device.screen_closed",
            object_id=session.id,
            detail={
                "device_id": session.device_id,
                "actor_id": session.actor_id or account_id,
                "started_at": iso(session.created_at),
                "ended_at": iso(session.closed_at),
            },
        )
    )


def _check(session, device):
    if device.revoked_at:
        _close(session, "device_revoked", device.account_id)
    elif session.created_at + MAX_DURATION <= now():
        _close(session, "session_expired", device.account_id)
    return session.closed_at is None


def _active(device):
    result = db.session.scalar(
        select(ScreenSession)
        .where(
            ScreenSession.device_id == device.id,
            ScreenSession.closed_at.is_(None),
        )
        .order_by(ScreenSession.created_at.desc())
        .limit(1)
        .with_for_update()
    )
    return result if result and _check(result, device) else None


def purge_device_frames(device_id):
    session_ids = db.session.scalars(select(ScreenSession.id).where(ScreenSession.device_id == device_id)).all()
    with frame_files:
        try:
            for session_id in session_ids:
                _frame_path(session_id).unlink(missing_ok=True)
        except OSError:
            raise APIError("frame_storage_unavailable", "暂时无法清理设备截图，请重试撤销", 503) from None


def close_replaced_device(device):
    session = _active(device)
    if session:
        _close(session, "device_repaired", device.account_id)


def close_for_permission_loss(session):
    # The owner lock is held; keep closing audits on that account like device stops.
    _close(session, "permission_revoked", db.session.get(Device, session.device_id).account_id)


def start(device_id, payload):
    device = sharing.device(device_id, "screen", lock=True)
    telemetry = db.session.get(DeviceTelemetry, device.id)
    if (
        device.revoked_at
        or not device.last_seen_at
        or device.last_seen_at + timedelta(seconds=90) <= now()
        or not telemetry
        or not telemetry.snapshot.get("screen_snapshots")
    ):
        raise APIError("screen_unavailable", "等待支持截屏的 Windows 客户端上线", 409)
    if payload.monitor not in {screen["name"] for screen in telemetry.snapshot["monitors"]}:
        raise APIError("monitor_unavailable", "所选显示器已断开或不存在", 409)
    if _active(device):
        raise APIError("screen_in_use", "该设备正在处理截屏请求", 409)
    session = ScreenSession(
        device_id=device.id, actor_id=g.account.id, viewer_id=g.browser_session.id,
        monitor=payload.monitor, viewing=True
    )
    db.session.add(session)
    db.session.flush()
    audit("device.screen_opened", session.id, device_id=device.id, started_at=iso(session.created_at))
    return _view(session)


def _session(session_id, *, lock=True):
    statement = select(ScreenSession).where(ScreenSession.id == session_id)
    return db.session.scalar(statement.with_for_update() if lock else statement)


def _viewer_session(session_id, *, lock=True):
    session = _session(session_id, lock=False)
    if not session or session.viewer_id != g.browser_session.id:
        raise APIError("not_found", "截屏请求不存在", 404)
    device = sharing.device(session.device_id, "screen", lock=lock)
    if lock:
        session = db.session.get(ScreenSession, session_id, populate_existing=True, with_for_update=True)
        if not session:
            sharing.missing()
    return session, device


def stop_viewer(session_id):
    session, device = _viewer_session(session_id)
    if _check(session, device):
        reason = "captured" if _frame_path(session.id).is_file() else "viewer_closed"
        _close(session, reason, device.account_id)
    return _view(session)


def poll():
    device = lock_device()
    session = _active(device)
    if not session or not session.viewing or _frame_path(session.id).is_file():
        return {"session": None}
    telemetry = db.session.get(DeviceTelemetry, device.id)
    if not telemetry or not telemetry.snapshot.get("screen_snapshots"):
        return {"session": None}
    return {"session": {"id": session.id, "monitor": session.monitor}}


def stop_device(session_id, stop):
    device = lock_device()
    session = _session(session_id)
    if not session or session.device_id != device.id:
        raise APIError("not_found", "截屏请求不存在", 404)
    if _check(session, device) and not _frame_path(session.id).is_file():
        _close(session, stop.reason, device.account_id)
    return _view(session)


def _pending(session):
    return session.viewing and session.closed_at is None and now() < session.created_at + MAX_DURATION


def upload_frame(session_id, jpeg):
    device = lock_device()
    session = _session(session_id)
    if not session or session.device_id != device.id:
        raise APIError("not_found", "截屏请求不存在", 404)
    if not _pending(session):
        raise APIError("screen_closed", "截屏请求已结束", 409)
    path = _frame_path(session.id)
    if path.is_file():
        return
    try:
        if len(jpeg) > MAX_FRAME_BYTES or not jpeg.endswith(b"\xff\xd9"):
            raise ValueError
        with Image.open(io.BytesIO(jpeg), formats=["JPEG"]) as image:
            if not (0 < image.width <= 1920 and 0 < image.height <= 1080):
                raise ValueError
    except (ValueError, OSError, Image.DecompressionBombError):
        raise APIError("invalid_frame", "截图必须是有效的 JPEG，最大 1920×1080、2 MiB", 422) from None

    with frame_files:
        temporary = None
        try:
            path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
                temporary = Path(stream.name)
                stream.write(jpeg)
            try:
                os.link(temporary, path)
            except FileExistsError:
                return
        except OSError:
            raise APIError("frame_storage_unavailable", "暂时无法接收截图", 503) from None
        finally:
            if temporary is not None:
                try:
                    temporary.unlink(missing_ok=True)
                except OSError:
                    current_app.logger.warning("Could not clear a temporary screen upload")


def read_frame(session_id):
    session, device = _viewer_session(session_id, lock=False)
    if device.revoked_at:
        raise APIError("device_revoked", "设备纳管已撤销", 409)
    if not _pending(session):
        code = session.reason or "session_expired"
        raise APIError(code, "截屏请求已结束", 409)
    path = _frame_path(session.id)
    with frame_files:
        try:
            return path.read_bytes()
        except FileNotFoundError:
            return None


def cleanup_expired():
    sessions = db.session.execute(
        select(ScreenSession.id, Device.account_id)
        .select_from(ScreenSession)
        .join(Device)
        .where(
            ScreenSession.closed_at.is_(None),
            ScreenSession.created_at <= now() - MAX_DURATION,
        )
        .order_by(Device.account_id, ScreenSession.id)
    ).all()
    for session_id, account_id in sessions:
        lock_account(account_id)
        session = _session(session_id)
        if session:
            _check(session, db.session.get(Device, session.device_id))
