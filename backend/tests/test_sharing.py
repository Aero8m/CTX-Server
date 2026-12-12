import io
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from conftest import DISPLAY, PROFILE, Browser, device_post, unpack
from PIL import Image
from test_device_operations import submit
from test_workflow import make_receipt

from ctx_server.extensions import db
from ctx_server.models import DeviceOperation, ScreenSession
from ctx_server.screens import _frame_path


def share(owner, member, rights, **target):
    invite = unpack(owner.post("/shares", {**target, "username": "Teacher_B", "permissions": rights}), 201)
    path = "/shares/" + invite["id"]
    assert unpack(member.post(path + "/accept"))["status"] == "accepted"
    return path


def remove(browser, path):
    return browser.client.delete("/api/v1" + path, headers={"X-CSRF-Token": browser.csrf})


def test_invite_and_owner_boundaries(app, owner):
    member = Browser(app, "teacher_b")
    outsider = Browser(app, "other")
    device, _, _ = owner.pair()
    path = "/devices/" + device
    body = {"username": "teacher_b", "device_id": device, "permissions": ["rename_device"]}
    for patch in (
        {"username": "teacher_a"},
        {"username": "missing"},
        {"permissions": ["share"]},
        {"group_id": device},
        {"permissions": []},
    ):
        assert owner.post("/shares", body | patch).status_code == 422
    item = unpack(owner.post("/shares", body), 201)
    invitation = "/shares/" + item["id"]
    assert owner.post("/shares", body).status_code == 409
    assert unpack(member.get("/shares?status=pending"))["items"] == [item]
    assert unpack(member.get("/devices"))["total"] == 0
    assert member.get(path).status_code == 404
    assert outsider.get(invitation).status_code == 404
    assert outsider.post(invitation + "/accept").status_code == 404
    assert owner.post(invitation + "/accept").status_code == 404
    unpack(member.post(invitation + "/reject"))
    invitation = share(owner, member, ["rename_device"], device_id=device)
    assert unpack(member.patch(path, {"name": "新名称"}))["name"] == "新名称"
    assert member.patch(path, {"group_id": None}).status_code == 404
    assert member.post(path + "/pairing-code").status_code == 404
    assert member.post(path + "/revoke").status_code == 404
    assert member.post("/shares", body | {"username": "other"}).status_code == 404
    assert member.patch(invitation, {"permissions": ["screen"]}).status_code == 404
    assert remove(member, invitation).status_code == 404
    unpack(member.post(invitation + "/leave"))
    assert member.get(path).status_code == 404
    pending = unpack(owner.post("/shares", body), 201)
    unpack(remove(owner, "/shares/" + pending["id"]))
    assert member.post("/shares/" + pending["id"] + "/accept").status_code == 404


def test_dynamic_groups_union_and_cleanup(app, owner, client):
    member = Browser(app, "teacher_b")
    group = unpack(owner.post("/groups", {"name": "年级"}), 201)["id"]
    share(owner, member, ["notify", "swap"], group_id=group)
    device, secret, _ = owner.pair(group)
    path = "/devices/" + device
    direct = share(owner, member, ["notify", "rename_device"], device_id=device)
    assert unpack(member.get("/devices?scope=owned"))["total"] == 0
    assert unpack(member.get("/devices?scope=shared&group_id=" + group))["total"] == 1
    assert unpack(owner.get(path))["share_count"] == 1
    assert unpack(member.get("/groups"))["items"][0]["is_owner"] is False
    assert member.post("/pairing-codes", {"name": "test", "group_id": group}).status_code == 404
    assert set(unpack(member.get(path))["permissions"]) == {
        "notify",
        "rename_device",
        "swap",
        "view_calendar",
    }
    unpack(device_post(client, secret, "operations/poll", {"calendar": PROFILE, "profile_id": "test"}))
    assert unpack(member.get(path + "/calendar?date=2026-12-14"))["classes"][0]["subject"] == "语文"
    assert (
        member.post(
            path + "/operations/preview", {"action": "restore", "first": {"date": "2026-12-14"}}
        ).status_code
        == 404
    )
    task, _ = submit(member, device, {"action": "notify", "message": "1"})
    unpack(owner.patch(path, {"group_id": None}))
    assert unpack(member.get(path))["share_sources"] == ["device"]
    assert unpack(member.get(path + "/operations"))["telemetry"] == {}
    assert member.get(path + "/calendar?date=2026-12-14").status_code == 404
    assert unpack(owner.get(path + "/operations/" + task["id"]))["status"] == "pending"
    unpack(owner.patch(direct, {"permissions": ["rename_device"]}))
    assert unpack(owner.get(path + "/operations/" + task["id"]))["status"] == "failed"
    unpack(owner.patch(path, {"group_id": group}))
    second, _, _ = owner.pair(group)
    assert unpack(member.get("/devices"))["total"] == 2
    unpack(remove(owner, "/groups/" + group))
    assert member.get("/devices/" + second).status_code == 404
    assert unpack(member.get(path))["permissions"] == ["rename_device"]
    unpack(owner.post(path + "/revoke"))
    assert unpack(member.get("/shares"))["total"] == 0


def test_shared_release_download_receipt_rollback_isolation(app, owner, client):
    member = Browser(app, "teacher_b")
    group = unpack(owner.post("/groups", {"name": "年级"}), 201)["id"]
    device, secret, _ = owner.pair(group)
    _, wrong, _ = owner.pair()
    path = share(owner, member, ["publish_profile", "publish_display"], group_id=group)
    draft = member.resource()
    auto = member.resource("display_config", DISPLAY | {"schema_version": 4, "automaticUpdates": False})
    assert (
        member.post(
            "/releases/preview",
            {
                "resources": [{"id": auto["id"], "revision": 1}],
                "device_ids": [device],
            },
        ).status_code
        == 404
    )
    release, body, headers = member.release([draft], [device], [group])
    assert release["target_count"] == 1
    url = "/releases/" + release["id"]
    rollback = url + "/rollback"
    targets = {"device_ids": [device]}
    assert member.post(rollback + "/preview", targets).status_code == 404
    unpack(owner.patch(path, {"permissions": ["publish_profile", "rollback"]}))
    preview = unpack(member.post(rollback + "/preview", targets))
    restored = unpack(
        member.post(
            rollback,
            targets,
            **{
                "X-Preview-Token": preview["preview_token"],
                "Idempotency-Key": "restore",
            },
        ),
        201,
    )
    assert restored["targets"][0]["generation"] == 2
    assert owner.get(url).status_code == 404
    assert owner.get("/resources/" + draft["id"]).status_code == 404
    assert owner.post(rollback + "/preview", targets).status_code == 404
    unpack(remove(owner, path))
    assert member.post("/releases", body, **(headers | {"Idempotency-Key": "new"})).status_code == 404
    assert unpack(member.get(url))["targets"] == []
    assert unpack(member.get(url))["versions"] == release["versions"]
    target = unpack(device_post(client, secret, "sync", {}))["channels"]["profile"]
    assert client.get(target["download_url"], headers={"Authorization": "Bearer " + wrong}).status_code == 404
    assert owner.client.get(target["download_url"]).status_code == 404
    assert (
        client.get(target["download_url"], headers={"Authorization": "Bearer " + secret}).status_code == 200
    )
    unpack(device_post(client, secret, "receipts", make_receipt(target)))
    publication = unpack(owner.get("/devices/" + device))["publications"][0]
    assert (publication["publisher"], publication["status"]) == ("teacher_b", "applied")


def test_revoke_screen_and_undispatched_actions(app, owner, client):
    member = Browser(app, "teacher_b")
    device, secret, _ = owner.pair()
    path = "/devices/" + device
    grant = share(owner, member, ["screen", "notify"], device_id=device)
    unpack(device_post(client, secret, "sync", {}))
    telemetry = {
        "screen_snapshots": True,
        "monitors": [{"name": "monitor"}],
        "calendar": PROFILE,
        "plugin_install_grant": "f" * 32,
    }
    unpack(device_post(client, secret, "operations/poll", telemetry))
    details = unpack(member.get(path))
    assert not details["channels"] and not details.get("receipts")
    assert set(unpack(member.get(path + "/operations"))["telemetry"]) == {"monitors", "screen_snapshots"}
    assert member.post(path + "/operations/preview", {"action": "restart_app"}).status_code == 404
    task, _ = submit(member, device, {"action": "notify", "message": "1"})
    unpack(device_post(client, secret, "operations/poll", telemetry))
    pending, body = submit(member, device, {"action": "notify", "message": "2"})
    own, _ = submit(owner, device, {"action": "notify", "message": "3"})
    assert member.get(path + "/operations/" + own["id"]).status_code == 404
    screen = unpack(member.post(path + "/screen", {"monitor": "monitor"}), 201)["id"]
    link = "/screen/" + screen + "/frame"
    jpeg = io.BytesIO()
    Image.new("RGB", (2, 2)).save(jpeg, "JPEG")
    assert (
        client.post(
            "/api/v1/device" + link,
            data=jpeg.getvalue(),
            headers={"Authorization": "Bearer " + secret, "Content-Type": "image/jpeg"},
        ).status_code
        < 300
    )
    assert member.get(link).status_code == 200
    assert owner.get(link).status_code == 404
    unpack(remove(owner, grant))
    assert member.get(link).status_code == 404
    assert member.post(path + "/operations", body).status_code == 404
    with app.app_context():
        assert db.session.get(ScreenSession, screen).closed_at
        assert not _frame_path(screen).exists()
        assert db.session.get(DeviceOperation, pending["id"]).status == "failed"
        assert db.session.get(DeviceOperation, task["id"]).status == "pending"
        assert db.session.get(DeviceOperation, own["id"]).status == "pending"


def test_concurrent_publish_and_revoke(app, owner):
    member = Browser(app, "teacher_b")
    device, _, _ = owner.pair()
    grant = share(owner, member, ["publish_profile"], device_id=device)
    barrier = Barrier(2)

    def publish(actor):
        draft = actor.resource()
        body = {"resources": [{"id": draft["id"], "revision": 1}], "device_ids": [device]}
        preview = unpack(actor.post("/releases/preview", body))
        barrier.wait(timeout=10)
        result = actor.post(
            "/releases",
            body,
            **{
                "X-Preview-Token": preview["preview_token"],
                "Idempotency-Key": draft["id"],
            },
        )
        return unpack(result, 201)["targets"][0]["generation"]

    with ThreadPoolExecutor(max_workers=2) as pool:
        assert sorted(pool.map(publish, [owner, member])) == [1, 2]
        body = {"resources": [{"id": member.resource()["id"], "revision": 1}], "device_ids": [device]}
        preview = unpack(member.post("/releases/preview", body))

        def revoke():
            barrier.wait(timeout=10)
            unpack(remove(owner, grant))

        future = pool.submit(revoke)
        barrier.wait(timeout=10)
        result = member.post(
            "/releases",
            body,
            **{
                "X-Preview-Token": preview["preview_token"],
                "Idempotency-Key": "racing-revoke",
            },
        )
        future.result()
        assert result.status_code in (201, 404)
    channels = unpack(owner.get("/devices/" + device))["channels"]
    generation = next(c["generation"] for c in channels if c["kind"] == "profile")
    assert generation == (3 if result.status_code == 201 else 2)
    assert member.get("/devices/" + device).status_code == 404
