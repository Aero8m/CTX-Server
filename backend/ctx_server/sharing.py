"""Access to devices is derived from accepted invitations and current membership."""

from typing import get_args

from flask import g
from sqlalchemy import func, or_, select

from .errors import APIError
from .extensions import db
from .models import Account, Audit, Device, DeviceGroup, DeviceOperation, DeviceShare, ScreenSession, iso, now
from .schemas import Permission
from .security import lock_account, owned, rate_limit

ALL = frozenset(get_args(Permission))
SCHEDULE = ("reschedule", "clear", "swap", "substitute", "restore")


def missing():
    raise APIError("not_found", "对象不存在", 404)


def lock_owners(device_ids=(), group_ids=(), accounts=()):
    # Ownership never changes. Lock all participants in the same order before
    # re-reading group membership / grants, including for cross-owner releases.
    ids = {g.account.id, *accounts}
    for model, targets in ((Device, device_ids), (DeviceGroup, group_ids)):
        if targets:
            ids.update(db.session.scalars(select(model.account_id).where(model.id.in_(targets))))
    for account_id in sorted(ids):
        if not lock_account(account_id, allow_inactive=True).active:
            missing()


def _match(target):
    if isinstance(target, DeviceGroup) or target is DeviceGroup:
        return DeviceShare.group_id == target.id
    condition = DeviceShare.device_id == target.id
    if target is Device or target.group_id:
        condition |= DeviceShare.group_id == target.group_id
    return condition


def visible(model, scope="all"):
    mine = model.account_id == g.account.id
    if scope == "owned":
        return select(model).where(mine)
    if scope not in ("all", "shared"):
        raise APIError("validation_error", "设备范围无效", 422)
    shared = (
        select(DeviceShare.id)
        .join(Account, Account.id == DeviceShare.owner_id)
        .where(
            _match(model),
            DeviceShare.owner_id == model.account_id,
            Account.active.is_(True),
            DeviceShare.recipient_id == g.account.id,
            DeviceShare.status == "accepted",
        )
        .exists()
    )
    if model is Device:
        shared &= Device.revoked_at.is_(None)
    return select(model).where(shared if scope == "shared" else mine | shared)


def grants(target, recipient_id):
    rows = db.session.execute(
        select(DeviceShare.device_id, DeviceShare.permissions).where(
            _match(target),
            DeviceShare.owner_id == target.account_id,
            DeviceShare.recipient_id == recipient_id,
            DeviceShare.status == "accepted",
        )
    )
    permissions, sources = set(), set()
    for device_id, assigned in rows:
        sources.add("device" if device_id else "group")
        permissions.update(assigned)
    if permissions.intersection(SCHEDULE):
        permissions.add("view_calendar")
    return permissions, sources


def _effective(target):
    if target.account_id == g.account.id:
        return ALL, set()
    if isinstance(target, Device) and target.revoked_at:
        missing()
    owner = db.session.get(Account, target.account_id)
    if not owner or not owner.active:
        missing()
    allowed, sources = grants(target, g.account.id)
    if not allowed:
        missing()
    return allowed, sources


def permissions(target, required=()):
    allowed, _ = _effective(target)
    if not allowed.issuperset(required):
        missing()
    return allowed


def device(device_id, *required, lock=False):
    if lock:
        lock_owners([device_id])
    item = db.session.get(Device, device_id, with_for_update=lock, populate_existing=lock)
    if not item:
        missing()
    permissions(item, required)
    return item


def group(group_id):
    item = db.session.get(DeviceGroup, group_id)
    if not item:
        missing()
    permissions(item)
    return item


def access(target):
    mine = target.account_id == g.account.id
    allowed, sources = _effective(target)
    count = 0
    if mine:
        count = db.session.scalar(
            select(func.count(func.distinct(DeviceShare.recipient_id))).where(
                _match(target),
                DeviceShare.status == "accepted",
            )
        )
    return {
        "is_owner": mine,
        "owner_username": db.session.get(Account, target.account_id).username,
        "permissions": sorted(allowed),
        "share_sources": sorted(sources),
        "share_count": count,
    }


def reconcile(device_ids, recipient_id=None):
    """Called after a grant/membership change while holding the owner's lock."""
    from . import remote_reminders
    from .screens import close_for_permission_loss

    db.session.flush()
    remaining = {}

    def allowed(item):
        key = item.device_id, item.actor_id
        if key not in remaining:
            target = db.session.get(Device, item.device_id)
            remaining[key] = ALL if item.actor_id == target.account_id else grants(target, item.actor_id)[0]
        return remaining[key]

    for model in (DeviceOperation, ScreenSession):
        stmt = select(model).where(model.device_id.in_(device_ids), model.actor_id.is_not(None))
        if recipient_id:
            stmt = stmt.where(model.actor_id == recipient_id)
        if model is DeviceOperation:
            stmt = stmt.where(model.dispatched_at.is_(None), model.status.in_(("pending", "blocked")))
        else:
            stmt = stmt.where(model.closed_at.is_(None))
        for item in db.session.scalars(stmt.with_for_update()):
            if model is ScreenSession:
                if "screen" not in allowed(item):
                    close_for_permission_loss(item)
            elif item.payload["operation"]["action"] not in allowed(item) or (
                item.payload.get("rule", {}).get("risks") and "publish_risky" not in allowed(item)
            ):
                item.status, item.reason, item.updated_at = "failed", "共享权限已收回，任务已取消", now()
    remote_reminders.reconcile_permissions(device_ids, recipient_id)


def view(share):
    target = (
        db.session.get(Device, share.device_id)
        if share.device_id
        else db.session.get(DeviceGroup, share.group_id)
    )
    if not target:
        missing()
    return {
        "id": share.id,
        "device_id": share.device_id,
        "group_id": share.group_id,
        "target_name": target.name,
        "permissions": share.permissions,
        "status": share.status,
        "owner_username": db.session.get(Account, share.owner_id).username,
        "recipient_username": db.session.get(Account, share.recipient_id).username,
        "created_at": iso(share.created_at),
        "accepted_at": iso(share.accepted_at),
        "updated_at": iso(share.updated_at),
    }


def _audit(share, action):
    db.session.add(
        Audit(
            action="share." + action,
            account_id=g.account.id,
            object_id=share.id,
            detail={
                "device_id": share.device_id,
                "group_id": share.group_id,
                "owner_id": share.owner_id,
                "recipient_id": share.recipient_id,
                "permissions": share.permissions,
            },
        )
    )


def invite(payload):
    rate_limit("share-invite", 30, 600, g.account.id)
    recipient = db.session.scalar(
        select(Account).where(
            Account.username == payload.username.lower(),
            Account.active.is_(True),
        )
    )
    if not recipient or recipient.id == g.account.id:
        raise APIError("invalid_recipient", "请输入其他有效账号的用户名", 422)
    lock_owners(accounts=[recipient.id])
    if payload.device_id:
        if owned(Device, payload.device_id).revoked_at:
            raise APIError("device_revoked", "已撤销设备无法共享", 409)
    else:
        owned(DeviceGroup, payload.group_id)
    target = (
        DeviceShare.device_id == payload.device_id
        if payload.device_id
        else DeviceShare.group_id == payload.group_id
    )
    if db.session.scalar(select(DeviceShare.id).where(target, DeviceShare.recipient_id == recipient.id)):
        raise APIError("share_exists", "已邀请该成员，请在共享管理中查看或修改权限", 409)
    share = DeviceShare(
        owner_id=g.account.id,
        recipient_id=recipient.id,
        device_id=payload.device_id,
        group_id=payload.group_id,
        permissions=payload.permissions,
    )
    db.session.add(share)
    db.session.flush()
    _audit(share, "invite")
    return view(share)


def get_share(share_id):
    share = db.session.scalar(
        select(DeviceShare).where(
            DeviceShare.id == share_id,
            or_(DeviceShare.owner_id == g.account.id, DeviceShare.recipient_id == g.account.id),
        )
    )
    if not share:
        missing()
    return share


def change(share_id, action, payload=None):
    original = get_share(share_id)
    # The owner can remove a disabled recipient. Recipients can leave a disabled owner's share.
    if action in ("leave", "reject"):
        ids = sorted({original.owner_id, g.account.id})
        for account_id in ids:
            lock_account(account_id, allow_inactive=True)
    else:
        lock_owners(accounts=[original.owner_id])
    share = db.session.get(DeviceShare, share_id, populate_existing=True, with_for_update=True)
    if not share or g.account.id != (share.owner_id if action in ("edit", "revoke") else share.recipient_id):
        missing()
    if action in ("accept", "reject", "leave") and share.status != (
        "accepted" if action == "leave" else "pending"
    ):
        raise APIError("share_state", "邀请状态已变化，请刷新", 409)
    if action == "accept":
        share.status, share.accepted_at = "accepted", now()
    elif action == "edit":
        share.permissions = payload.permissions
    elif action in ("reject", "leave", "revoke"):
        db.session.delete(share)
    else:
        raise ValueError("Unknown sharing action")
    _audit(share, action)
    db.session.flush()
    if action != "accept" and share.status == "accepted":
        targets = (
            [share.device_id]
            if share.device_id
            else select(Device.id).where(Device.group_id == share.group_id)
        )
        reconcile(targets, share.recipient_id)
    return view(share) if action in ("accept", "edit") else {}
