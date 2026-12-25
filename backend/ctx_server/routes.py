import time

from flask import Blueprint, Response, current_app, g, jsonify, request, stream_with_context
from sqlalchemy import delete, func, select, text
from sqlalchemy.exc import OperationalError

from . import operations as ops
from . import plugin_market as market
from . import remote_reminders as reminders
from . import schemas as s
from . import screens, sharing
from . import services as service
from .errors import APIError
from .extensions import db
from .models import (
    Assignment,
    BrowserSession,
    Device,
    DeviceGroup,
    DeviceShare,
    PairingCode,
    PublishedVersion,
    Release,
    Resource,
    now,
)
from .security import (
    account_required,
    authenticate_device,
    csrf_required,
    device_required,
    digest,
    issue_session,
    lock_account,
    owned,
    rate_limit,
)

api = Blueprint("api", __name__)


def body(schema):
    return s.parse(schema, request.get_json())


def ok(value=None, status=200):
    return jsonify(data=value if value is not None else {}), status


def paginated(stmt, serialize):
    try:
        page, size = int(request.args.get("page", "1")), int(request.args.get("page_size", "20"))
        if page < 1 or not 1 <= size <= 100:
            raise ValueError
    except ValueError:
        raise APIError("validation_error", "分页参数无效", 422) from None
    total = db.session.scalar(select(func.count()).select_from(stmt.order_by(None).subquery()))
    items = db.session.scalars(stmt.limit(size).offset((page - 1) * size)).all()
    return ok({"items": [serialize(item) for item in items], "total": total, "page": page, "page_size": size})


@api.get(market.PREFIX + "/catalog")
def plugin_market_catalog():
    query = request.args.get("q", "").strip()
    if len(query) > 128:
        raise APIError("validation_error", "插件搜索词不能超过 128 个字符", 422)
    return paginated(market.catalog(query), market.listing)


@api.get(market.PREFIX + "/catalog/<plugin_id>")
def plugin_market_detail(plugin_id):
    return ok(market.detail(plugin_id))


@api.get(market.PREFIX + "/catalog/<plugin_id>/versions/<version>/download")
def plugin_market_download(plugin_id, version):
    rate_limit("plugin_market_download", 20)
    chunks, size = market.download(plugin_id, version)
    return plugin_package_response(chunks, plugin_id, version, size)


@api.get(market.PREFIX + "/catalog/<plugin_id>/releases/<object_id>/download")
def plugin_market_release_download(plugin_id, object_id):
    rate_limit("plugin_market_download", 20)
    chunks, version, size = market.download_release(plugin_id, object_id)
    return plugin_package_response(chunks, plugin_id, version, size)


@api.get(market.PREFIX + "/catalog/<plugin_id>/releases/<object_id>/icon")
def plugin_market_release_icon(plugin_id, object_id):
    return Response(market.release_icon(plugin_id, object_id), mimetype="image/png")


def plugin_package_response(chunks, plugin_id, version, size):
    return Response(
        stream_with_context(chunks),
        mimetype="application/octet-stream",
        headers={
            "Content-Length": str(size),
            "Content-Disposition": f'attachment; filename="{plugin_id}-{version}.ctxpkg"',
            "X-Accel-Buffering": "no",
        },
    )


@api.get(market.PREFIX + "/submissions")
@account_required
def plugin_market_submissions():
    return paginated(market.submissions_query(g.account), market.submission_view)


@api.get(market.PREFIX + "/submissions/<object_id>/icon")
@account_required
def plugin_market_submission_icon(object_id):
    return Response(market.submission_icon(g.account, object_id), mimetype="image/png")


@api.post(market.PREFIX + "/submissions")
@account_required
def plugin_market_submit():
    rate_limit("plugin_market_submit", 10, 3600, g.account.id)
    rate_limit("plugin_market_submit_ip", 30, 3600)
    entry, created = market.submit_release(g.account.id, body(market.PluginMarketSubmit))
    return ok(market.submission_view(entry), 201 if created else 200)


@api.post(market.PREFIX + "/submissions/<object_id>/publish")
@account_required
def plugin_market_publish(object_id):
    rate_limit("plugin_market_submit", 10, 3600, g.account.id)
    rate_limit("plugin_market_submit_ip", 30, 3600)
    return ok(market.submission_view(market.publish_submission(g.account, object_id)))


@api.post(market.PREFIX + "/submissions/<object_id>/unlist")
@account_required
def plugin_market_unlist(object_id):
    payload = s.parse(market.PluginMarketUnlist, request.get_json(silent=True) or {})
    return ok(market.submission_view(market.unlist_submission(g.account, object_id, payload.reason)))


@api.delete(market.PREFIX + "/submissions/<object_id>")
@account_required
def plugin_market_delete(object_id):
    market.delete_submission(g.account, object_id)
    return ok()


@api.get("/health/live")
def live():
    return ok({"status": "ok"})


@api.get("/health/ready")
def ready():
    attempts = current_app.config["DATABASE_STARTUP_ATTEMPTS"]
    for attempt in range(attempts):
        try:
            db.session.execute(text("SELECT 1"))
            # A responding DB without schema is not ready to serve requests.
            db.session.execute(select(1).select_from(BrowserSession).limit(1))
            return ok({"status": "ready"})
        except OperationalError:
            db.session.rollback()
            if attempt + 1 == attempts:
                raise APIError("database_unavailable", "数据库或迁移未就绪", 503) from None
            time.sleep(0.2 * (attempt + 1))


@api.get("/auth/csrf")
def csrf():
    rate_limit("csrf", 60)
    if g.browser_session:
        token = digest("csrf:" + request.cookies[current_app.config["SESSION_COOKIE_NAME"]])
        g.browser_session.csrf_hash = digest(token)
    else:
        token = issue_session()
    return ok({"csrf_token": token, "authenticated": bool(g.account)})


@api.get("/auth/captcha")
def captcha():
    return ok(service.create_captcha())


@api.post("/auth/register")
def register():
    csrf_required()
    return ok(service.register(body(s.Credentials)), 201)


@api.post("/auth/login")
def login():
    csrf_required()
    return ok(service.login(body(s.Credentials)))


@api.get("/auth/me")
@account_required
def me():
    return ok(service.account_dict(g.account))


@api.post("/auth/appearance")
@account_required
def update_appearance():
    appearance = body(s.ConsoleAppearance)
    g.account.console_color = appearance.color.lower()
    g.account.console_mode = appearance.mode
    return ok()


@api.post("/auth/logout")
@account_required
def logout():
    db.session.delete(g.browser_session)
    g.clear_cookie = True
    return ok()


@api.post("/auth/password")
@account_required
def password():
    service.change_password(body(s.PasswordChange))
    return ok()


@api.get("/shares")
@account_required
def shares():
    direction = request.args.get("direction", "received")
    if direction not in ("sent", "received"):
        raise APIError("validation_error", "共享方向无效", 422)
    participant = DeviceShare.owner_id if direction == "sent" else DeviceShare.recipient_id
    stmt = select(DeviceShare).where(participant == g.account.id)
    if status := request.args.get("status"):
        stmt = stmt.where(DeviceShare.status == status)
    return paginated(stmt.order_by(DeviceShare.created_at.desc(), DeviceShare.id), sharing.view)


@api.post("/shares")
@account_required
def create_share():
    return ok(sharing.invite(body(s.ShareInvite)), 201)


@api.get("/shares/<object_id>")
@account_required
def share_detail(object_id):
    return ok(sharing.view(sharing.get_share(object_id)))


@api.patch("/shares/<object_id>")
@account_required
def edit_share(object_id):
    return ok(sharing.change(object_id, "edit", body(s.ShareEdit)))


@api.post("/shares/<object_id>/accept")
@account_required
def accept_share(object_id):
    return ok(sharing.change(object_id, "accept"))


@api.post("/shares/<object_id>/reject")
@account_required
def reject_share(object_id):
    return ok(sharing.change(object_id, "reject"))


@api.post("/shares/<object_id>/leave")
@account_required
def leave_share(object_id):
    return ok(sharing.change(object_id, "leave"))


@api.delete("/shares/<object_id>")
@account_required
def revoke_share(object_id):
    return ok(sharing.change(object_id, "revoke"))


@api.get("/groups")
@account_required
def groups():
    return paginated(
        sharing.visible(DeviceGroup, request.args.get("scope", "all"))
        .order_by(DeviceGroup.created_at.desc(), DeviceGroup.id),
        service.group_dict,
    )


@api.post("/groups")
@account_required
def create_group():
    payload = body(s.Named)
    lock_account(g.account.id)
    group = DeviceGroup(account_id=g.account.id, name=payload.name)
    db.session.add(group)
    db.session.flush()
    service.audit("group.create", group.id)
    return ok(service.group_dict(group), 201)


@api.patch("/groups/<object_id>")
@account_required
def edit_group(object_id):
    payload = body(s.Named)
    lock_account(g.account.id)
    group = owned(DeviceGroup, object_id, lock=True)
    group.name = payload.name
    service.audit("group.rename", group.id)
    return ok(service.group_dict(group))


@api.delete("/groups/<object_id>")
@account_required
def delete_group(object_id):
    lock_account(g.account.id)
    group = owned(DeviceGroup, object_id, lock=True)
    db.session.execute(delete(DeviceShare).where(DeviceShare.group_id == group.id))
    sharing.reconcile(select(Device.id).where(Device.group_id == group.id))
    for model in (Device, PairingCode):
        for item in db.session.scalars(select(model).where(model.group_id == group.id)):
            item.group_id = None
    db.session.flush()
    db.session.delete(group)
    service.audit("group.delete", group.id)
    return ok()


@api.get("/devices")
@account_required
def devices():
    stmt = sharing.visible(Device, request.args.get("scope", "all"))
    if group_id := request.args.get("group_id"):
        sharing.group(group_id)
        stmt = stmt.where(Device.group_id == group_id)
    if name := request.args.get("q"):
        stmt = stmt.where(Device.name.contains(name, autoescape=True))
    if request.args.get("revoked") == "false":
        stmt = stmt.where(Device.revoked_at.is_(None))
    return paginated(stmt.order_by(Device.created_at.desc(), Device.id), service.device_dict)


@api.get("/devices/<object_id>")
@account_required
def device_detail(object_id):
    return ok(service.device_dict(sharing.device(object_id), detail=True))


@api.patch("/devices/<object_id>")
@account_required
def edit_device(object_id):
    payload = body(s.DeviceEdit)
    device = sharing.device(object_id, "rename_device", lock=True)
    if "group_id" in payload.model_fields_set and device.account_id != g.account.id:
        sharing.missing()
    if payload.name is not None:
        device.name = payload.name
    if "group_id" in payload.model_fields_set:
        if payload.group_id:
            owned(DeviceGroup, payload.group_id)
        device.group_id = payload.group_id
        sharing.reconcile([device.id])
    service.audit("device.update", device.id)
    return ok(service.device_dict(device))


@api.post("/devices/<object_id>/revoke")
@account_required
def revoke_device(object_id):
    service.revoke_device(object_id)
    return ok()


@api.post("/devices/<object_id>/pairing-code")
@account_required
def create_repair_pairing(object_id):
    rate_limit("create-pairing", 30, 600, g.account.id)
    return ok(service.create_repair_pairing(object_id), 201)


@api.get("/pairing-codes")
@account_required
def pairing_codes():
    return paginated(
        select(PairingCode)
        .where(PairingCode.account_id == g.account.id)
        .order_by(PairingCode.created_at.desc(), PairingCode.id),
        service.pairing_dict,
    )


@api.post("/pairing-codes")
@account_required
def create_pairing():
    rate_limit("create-pairing", 30, 600, g.account.id)
    return ok(service.create_pairing(body(s.PairCodeCreate)), 201)


@api.post("/pairing-codes/<object_id>/revoke")
@account_required
def revoke_pairing(object_id):
    lock_account(g.account.id)
    record = owned(PairingCode, object_id, lock=True)
    record.revoked_at = record.revoked_at or now()
    service.audit("pairing.revoke", record.id)
    return ok(service.pairing_dict(record))


@api.post("/device/pair")
def pair_device():
    return ok(service.claim_pairing(body(s.PairClaim)), 201)


@api.get("/resources")
@account_required
def resources():
    stmt = select(Resource).where(Resource.account_id == g.account.id)
    if kind := request.args.get("kind"):
        if kind not in service.KINDS:
            raise APIError("validation_error", "资源类型无效", 422)
        stmt = stmt.where(Resource.kind == kind)
    stmt = stmt.where(Resource.archived.is_(request.args.get("archived") == "true"))
    if name := request.args.get("q"):
        stmt = stmt.where(Resource.name.contains(name, autoescape=True))
    return paginated(
        stmt.order_by(Resource.updated_at.desc(), Resource.id),
        lambda r: service.resource_dict(r, include_content=False),
    )


@api.post("/resources")
@api.post("/resources/import")
@account_required
def create_resource():
    return ok(service.create_resource(body(s.ResourceCreate)), 201)


@api.post("/resources/validate")
@account_required
def validate_resource():
    payload = body(s.ResourceValidate)
    content, warnings = s.normalize_content(payload.kind, payload.content)
    return ok({"content": content, "warnings": warnings})


@api.get("/resources/<object_id>")
@account_required
def resource_detail(object_id):
    return ok(service.resource_dict(owned(Resource, object_id)))


@api.patch("/resources/<object_id>")
@account_required
def edit_resource(object_id):
    return ok(service.edit_resource(object_id, body(s.ResourceEdit)))


@api.get("/resources/<object_id>/content")
@account_required
def resource_content(object_id):
    resource = owned(Resource, object_id)
    return Response(
        s.canonical(resource.content),
        mimetype="application/json",
        headers={"Content-Disposition": f'attachment; filename="{resource.id}.json"'},
    )


@api.get("/resources/<object_id>/preview")
@account_required
def resource_preview(object_id):
    resource = owned(Resource, object_id)
    if resource.kind != "profile":
        raise APIError("validation_error", "仅档案支持日期预览", 422)
    return ok(s.resolve_profile(resource.content, request.args.get("date"), request.args.get("schedule_id")))


@api.post("/releases/preview")
@account_required
def preview_release():
    return ok(service.preview_release(body(s.ReleaseRequest)))


@api.post("/releases")
@account_required
def publish():
    return ok(
        service.publish(
            body(s.ReleaseRequest),
            request.headers.get("Idempotency-Key"),
            request.headers.get("X-Preview-Token"),
            confirmed=request.headers.get("X-Confirm-Risk") == "yes",
        ),
        201,
    )


@api.get("/releases")
@account_required
def releases():
    stmt = select(Release).where(Release.account_id == g.account.id)
    if device_id := request.args.get("device_id"):
        sharing.device(device_id)
        stmt = stmt.where(
            Release.id.in_(select(Assignment.release_id).where(Assignment.device_id == device_id))
        )
    return paginated(stmt.order_by(Release.created_at.desc(), Release.id), service.release_dict)


@api.get("/releases/<object_id>")
@account_required
def release_detail(object_id):
    return ok(service.release_dict(owned(Release, object_id), detail=True))


@api.post("/releases/<object_id>/rollback/preview")
@account_required
def preview_rollback(object_id):
    return ok(service.preview_release(body(s.RollbackRequest), object_id))


@api.post("/releases/<object_id>/rollback")
@account_required
def rollback_release(object_id):
    return ok(
        service.publish(
            body(s.RollbackRequest),
            request.headers.get("Idempotency-Key"),
            request.headers.get("X-Preview-Token"),
            object_id,
            confirmed=request.headers.get("X-Confirm-Risk") == "yes",
        ),
        201,
    )


@api.get("/versions/<object_id>/content")
def version_content(object_id):
    if request.headers.get("Authorization"):
        device = authenticate_device()
        version = db.session.scalar(
            select(PublishedVersion)
            .join(Assignment, Assignment.version_id == PublishedVersion.id)
            .where(
                PublishedVersion.id == object_id,
                Assignment.device_id == device.id,
            )
            .limit(1)
        )
        if not version:
            raise APIError("not_found", "版本不存在", 404)
        if version.kind == "profile" and version.format_version >= 3 and version.format_version not in (
            device.supported_formats or {}
        ).get("profile", []):
            raise APIError("unsupported_format", "设备不支持此自动化版本", 422)
        if version.kind == "display_config":
            formats = (device.supported_formats or {}).get("display_config", [])
            if version.format_version not in service.DISPLAY_FORMATS or (
                version.format_version >= service.DISPLAY_UPDATE_FORMAT
                and not service.display_required_formats(version.format_version, version.payload).issubset(formats)
            ):
                raise APIError("unsupported_format", "设备不支持此展示配置版本", 422)
    else:
        if not g.account:
            raise APIError("unauthenticated", "请先登录", 401)
        version = owned(PublishedVersion, object_id)
    return Response(
        version.payload.encode("utf-8"),
        mimetype="application/json",
        headers={
            "X-Content-SHA256": version.sha256,
            "ETag": '"' + version.sha256 + '"',
            "Content-Disposition": f'attachment; filename="{version.id}.json"',
        },
    )


@api.post("/device/sync")
@device_required
def device_sync():
    return ok(service.sync_device(body(s.SyncRequest)))


@api.post("/device/receipts")
@device_required
def device_receipt():
    return ok(service.receive_receipt(body(s.ReceiptRequest)))


@api.get("/devices/<object_id>/operations")
@account_required
def device_operations(object_id):
    return ok(ops.detail(object_id))


@api.get("/devices/<object_id>/operations/<operation_id>")
@account_required
def device_operation(object_id, operation_id):
    return ok(ops.operation_detail(object_id, operation_id))


@api.get("/devices/<object_id>/calendar")
@account_required
def device_calendar(object_id):
    return ok(ops.calendar_day(object_id, request.args.get("date", ""), request.args.get("schedule_id")))


@api.post("/devices/<object_id>/operations/preview")
@account_required
def preview_operation(object_id):
    return ok(ops.preview(object_id, body(ops.OperationRequest)))


@api.post("/devices/<object_id>/operations")
@account_required
def enqueue_operation(object_id):
    return ok(ops.enqueue(object_id, body(ops.SaveOperation)), 201)


@api.post("/device/operations/poll")
@device_required
def poll_operation():
    return ok(ops.poll(body(ops.Telemetry)))


@api.post("/device/operations/<object_id>/result")
@device_required
def operation_result(object_id):
    return ok(ops.result(object_id, body(ops.OperationResult)))


@api.post("/device/operations/<object_id>/authorize-plugin-install")
@device_required
def authorize_plugin_install(object_id):
    return ok(ops.authorize_plugin_install(object_id, body(ops.PluginInstallAuthorization).grant))


@api.post("/devices/<object_id>/screen")
@account_required
def open_screen(object_id):
    return ok(screens.start(object_id, body(screens.ScreenOpen)), 201)


@api.get("/screen/<object_id>/frame")
@account_required
def get_screen_frame(object_id):
    jpeg = screens.read_frame(object_id)
    if jpeg is None:
        return Response(status=204)
    return Response(jpeg, mimetype="image/jpeg")


@api.post("/screen/<object_id>/stop")
@account_required
def stop_screen(object_id):
    return ok(screens.stop_viewer(object_id))


@api.post("/device/screen/poll")
@device_required
def poll_screen():
    return ok(screens.poll())


@api.post("/device/screen/<object_id>/frame")
@device_required
def upload_screen_frame(object_id):
    if request.mimetype != "image/jpeg":
        raise APIError("invalid_frame", "截图必须使用 image/jpeg", 415)
    request.max_content_length = screens.MAX_FRAME_BYTES
    screens.upload_frame(object_id, request.get_data(cache=False))
    return Response(status=204)


@api.post("/device/screen/<object_id>/stop")
@device_required
def stop_device_screen(object_id):
    return ok(screens.stop_device(object_id, body(screens.ScreenDeviceStop)))


@api.get("/devices/<object_id>/reminder-settings")
@account_required
def device_reminder_settings(object_id):
    return ok(reminders.get_settings(object_id))


@api.put("/devices/<object_id>/reminder-settings")
@account_required
def save_device_reminder_settings(object_id):
    return ok(reminders.save_settings(object_id, body(reminders.DeviceReminderConfig)))


@api.post("/reminders/settings/apply")
@account_required
def apply_reminder_settings():
    return ok(reminders.apply_settings(body(reminders.DeviceReminderSettingsApply)))


@api.get("/reminders/preferences")
@account_required
def reminder_preferences():
    return ok(reminders.get_preferences())


@api.post("/reminders/preview")
@account_required
def preview_reminder():
    return ok(reminders.preview(body(reminders.RemoteReminderRequest)))


@api.post("/reminders")
@account_required
def send_reminder():
    return ok(reminders.send(body(reminders.RemoteReminderSend)), 201)


@api.get("/reminders")
@account_required
def list_reminders():
    device_id = request.args.get("device_id") or None
    return paginated(
        reminders.list_reminders_query(device_id),
        lambda item: reminders._reminder_view(item, include_deliveries=bool(device_id), device_filter=device_id),
    )


@api.get("/reminders/<object_id>")
@account_required
def reminder_detail(object_id):
    device_id = request.args.get("device_id") or None
    return ok(reminders.detail(object_id, device_id))


@api.post("/reminders/<object_id>/cancel")
@account_required
def cancel_reminder(object_id):
    device_id = request.args.get("device_id") or None
    return ok(reminders.cancel(object_id, device_id))


@api.get("/reminders/schedules")
@account_required
def list_reminder_schedules():
    try:
        page, size = int(request.args.get("page", "1")), int(request.args.get("page_size", "20"))
        if page < 1 or not 1 <= size <= 100:
            raise ValueError
    except ValueError:
        raise APIError("validation_error", "分页参数无效", 422) from None
    device_id = request.args.get("device_id") or None
    items = reminders.list_schedules_filtered(device_id)
    start = (page - 1) * size
    return ok({
        "items": [reminders._schedule_view(item) for item in items[start : start + size]],
        "total": len(items),
        "page": page,
        "page_size": size,
    })


@api.post("/reminders/schedules")
@account_required
def create_reminder_schedule():
    return ok(reminders.create_schedule(body(reminders.RemoteReminderSend)), 201)


@api.patch("/reminders/schedules/<object_id>")
@account_required
def edit_reminder_schedule(object_id):
    return ok(reminders.edit_schedule(object_id, body(reminders.RemoteReminderScheduleEdit)))


@api.delete("/reminders/schedules/<object_id>")
@account_required
def delete_reminder_schedule(object_id):
    reminders.delete_schedule(object_id)
    return ok()


@api.post("/device/reminders/poll")
@device_required
def poll_reminder():
    return ok(reminders.poll(body(reminders.RemoteReminderPollRequest)))


@api.post("/device/reminders/<object_id>/result")
@device_required
def reminder_result(object_id):
    return ok(reminders.result(object_id, body(reminders.RemoteReminderResult)))


@api.get("/openapi.json")
def openapi():
    from .contracts import build_openapi

    return jsonify(build_openapi())
