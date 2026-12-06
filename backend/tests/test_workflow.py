import hashlib
import io
import secrets

from conftest import Browser, device_post, unpack
from PIL import Image
from sqlalchemy import func, select
from test_device_operations import submit

from ctx_server import create_app
from ctx_server.extensions import db
from ctx_server.models import (
    Assignment,
    Audit,
    Device,
    DeviceChannel,
    DeviceOperation,
    DeviceTelemetry,
    PairingCode,
    PublishedVersion,
    Receipt,
    Release,
    ScreenSession,
)
from ctx_server.screens import _frame_path


def make_receipt(target, result="applied", attempt=1, reason=""):
    return {k: target[k] for k in ("assignment_id", "kind", "generation", "version_id")} | {
        "attempt": attempt,
        "result": result,
        "reason": reason,
    }


def test_full_workflow_and_restart(app, owner, client):
    device_id, secret, claim = owner.pair()
    retry = unpack(client.post("/api/v1/device/pair", json=claim), 201)
    assert retry["device_id"] == device_id
    conflict = {**claim, "device_secret": secrets.token_urlsafe(32), "claim_id": secrets.token_hex(16)}
    assert client.post("/api/v1/device/pair", json=conflict).status_code == 409
    profile, display = owner.resource(), owner.resource("display_config")
    release, body, headers = owner.release([profile, display], [device_id])
    assert unpack(owner.post("/releases", body, **headers), 201)["id"] == release["id"]
    synced = unpack(device_post(client, secret, "sync", {"client_version": "test/1"}))
    assert synced["sync_after_seconds"] in range(20, 31)
    for kind, target in synced["channels"].items():
        assert target["generation"] == 1
        download = client.get(target["download_url"], headers={"Authorization": "Bearer " + secret})
        assert hashlib.sha256(download.data).hexdigest() == target["sha256"]
        receipt = make_receipt(
            target,
            "blocked" if kind == "profile" else "applied",
            reason="local_edit" if kind == "profile" else "",
        )
        assert device_post(client, secret, "receipts", receipt).status_code == 200
        assert unpack(device_post(client, secret, "receipts", receipt))["duplicate"]
    detail = unpack(owner.get("/devices/" + device_id))
    assert detail["online"]
    assert {c["kind"]: c["status"] for c in detail["channels"]} == {
        "profile": "blocked",
        "display_config": "applied",
    }
    profile_target = synced["channels"]["profile"]
    assert device_post(client, secret, "receipts", make_receipt(profile_target, attempt=2)).status_code == 200
    restarted = create_app({**app.config, "SQLALCHEMY_ENGINE_OPTIONS": {}})
    resumed = unpack(device_post(restarted.test_client(), secret, "sync", {}))
    assert resumed["channels"]["profile"]["applied_version_id"] == profile_target["version_id"]


def test_device_repair_rotates_credential_and_preserves_assignment(owner, client):
    device_id, secret, original_claim = owner.pair()
    device_path = f"/devices/{device_id}"
    group = unpack(owner.post("/groups", {"name": "重新配对测试组"}), 201)
    renamed = "同一间教室"
    unpack(owner.patch(device_path, {"name": renamed, "group_id": group["id"]}))
    release, _, _ = owner.release([owner.resource()], [device_id])
    target = unpack(device_post(client, secret, "sync", {}))["channels"]["profile"]
    assert device_post(client, secret, "receipts", make_receipt(target, attempt=2)).status_code == 200
    unpack(device_post(client, secret, "operations/poll", {
        "screen_snapshots": True, "monitors": [{"name": "显示器", "primary": True}],
    }))
    screenshot = unpack(owner.post(device_path + "/screen", {"monitor": "显示器"}), 201)

    code = unpack(owner.post(device_path + "/pairing-code"), 201)
    assert code["target_device_id"] == device_id and code["device_id"] is None
    assert device_post(client, secret, "sync", {}).status_code == 200
    claim = {**original_claim, "code": code["code"], "claim_id": secrets.token_hex(16)}
    path = "/api/v1/device/pair"
    assert client.post(path, json=claim).json["error"]["code"] == "credential_reused"
    claim["device_secret"] = secrets.token_urlsafe(32)
    assert unpack(client.post(path, json=claim), 201) == {"device_id": device_id, "name": renamed}
    assert unpack(client.post(path, json=claim), 201)["device_id"] == device_id
    assert client.post(path, json=claim | {"claim_id": secrets.token_hex(16)}).status_code == 409
    assert client.post(path, json=original_claim).status_code == 409
    assert device_post(client, secret, "sync", {}).status_code == 401
    assert device_post(client, secret, "receipts", make_receipt(target, attempt=3)).status_code == 401
    assert owner.get(f"/screen/{screenshot['id']}/frame").json["error"]["code"] == "device_repaired"
    assert not unpack(owner.get(device_path))["online"]
    current = unpack(device_post(client, claim["device_secret"], "sync", {}))["channels"]["profile"]
    assert (current["assignment_id"], current["generation"], current["attempt"]) == (
        target["assignment_id"], target["generation"], 2,
    )
    assert device_post(client, claim["device_secret"], "receipts", make_receipt(current, attempt=3)).status_code == 200
    detail = unpack(owner.get(device_path))
    assert detail["online"] and detail["group_id"] == group["id"] and detail["name"] == renamed
    assert {receipt["attempt"] for receipt in detail["receipts"]} == {2, 3}
    assert unpack(owner.get(f"/releases/{release['id']}"))["targets"][0]["device_id"] == device_id
    assert unpack(owner.get("/devices"))["total"] == 1


def test_revoke_deletes_device_history_and_preserves_shared_release(app, owner, client):
    device_id, secret, original_claim = owner.pair()
    surviving_id, surviving_secret, _ = owner.pair()
    device_path = f"/devices/{device_id}"
    other = Browser(app, "repair_other")
    assert other.post(device_path + "/revoke").status_code == 404
    release, _, _ = owner.release([owner.resource()], [device_id, surviving_id])
    target = unpack(device_post(client, secret, "sync", {}))["channels"]["profile"]
    unpack(device_post(client, secret, "receipts", make_receipt(target)))
    unpack(device_post(client, secret, "operations/poll", {
        "screen_snapshots": True, "monitors": [{"name": "显示器", "primary": True}],
    }))
    task, _ = submit(owner, device_id, {"action": "notify", "message": "测试"})
    screen = unpack(owner.post(device_path + "/screen", {"monitor": "显示器"}), 201)
    jpeg = io.BytesIO()
    Image.new("RGB", (2, 2)).save(jpeg, "JPEG")
    response = client.post(f"/api/v1/device/screen/{screen['id']}/frame", data=jpeg.getvalue(),
                           headers={"Authorization": "Bearer " + secret, "Content-Type": "image/jpeg"})
    assert response.status_code < 300
    with app.app_context():
        frame = _frame_path(screen["id"])
    assert frame.is_file()
    code_path = device_path + "/pairing-code"
    first = unpack(owner.post(code_path), 201)
    latest = unpack(owner.post(code_path), 201)
    linked_codes = {
        code["id"] for code in unpack(owner.get("/pairing-codes"))["items"]
        if device_id in (code["device_id"], code["target_device_id"])
    }
    assert {first["id"], latest["id"]} < linked_codes
    assert unpack(owner.post(device_path + "/revoke")) == {}
    assert device_post(client, secret, "sync", {}).status_code == 401
    assert owner.get(device_path).status_code == 404
    assert owner.post(code_path).status_code == 404
    assert owner.get(f"/screen/{screen['id']}/frame").status_code == 404
    assert not frame.exists()
    for code in (original_claim["code"], first["code"], latest["code"]):
        assert client.post("/api/v1/device/pair", json=original_claim | {"code": code}).status_code == 422
    with app.app_context():
        assert db.session.get(Device, device_id) is None
        for model in (Assignment, Receipt, DeviceChannel, DeviceOperation, DeviceTelemetry, ScreenSession):
            assert db.session.scalar(select(func.count()).select_from(model).where(model.device_id == device_id)) == 0
        assert db.session.scalar(select(func.count()).select_from(PairingCode).where(PairingCode.id.in_(linked_codes))) == 0
        assert db.session.scalar(select(func.count()).select_from(Audit).where(
            Audit.object_id.in_(linked_codes | {device_id, task["id"], screen["id"]})
            | (Audit.detail["device_id"].as_string() == device_id)
        )) == 0
    remaining = unpack(owner.get(f"/releases/{release['id']}"))
    assert remaining["target_count"] == 1
    assert [row["device_id"] for row in remaining["targets"]] == [surviving_id]
    assert unpack(device_post(client, surviving_secret, "sync", {}))["channels"]["profile"]["version_id"] == target["version_id"]
    assert owner.pair()[0] != device_id


def test_isolation_on_all_object_types_and_downloads(app, owner, client):
    other = Browser(app, "teacher_b")
    device_id, secret, _ = owner.pair()
    other_id, other_secret, _ = other.pair()
    group = unpack(owner.post("/groups", {"name": "一班"}), 201)
    resource = owner.resource()
    release, _, _ = owner.release([resource], [device_id])
    for path in (
        f"/devices/{device_id}",
        f"/resources/{resource['id']}",
        f"/releases/{release['id']}",
        f"/resources/{resource['id']}/content",
        f"/versions/{release['versions'][0]['id']}/content",
    ):
        assert other.get(path).status_code == 404
    assert other.patch(f"/devices/{other_id}", {"group_id": group["id"]}).status_code == 404
    assert (
        client.get(
            f"/api/v1/versions/{release['versions'][0]['id']}/content",
            headers={"Authorization": "Bearer " + other_secret},
        ).status_code
        == 404
    )
    assert (
        other.post(
            "/releases/preview",
            {"resources": [{"id": resource["id"], "revision": 1}], "device_ids": [other_id]},
        ).status_code
        == 404
    )
    assert (
        device_post(
            client, secret, "receipts", make_receipt(release["targets"][0] | {"assignment_id": "f" * 32})
        ).status_code
        == 404
    )
    assert client.get("/api/v1/devices", headers={"Authorization": "Bearer " + secret}).status_code == 401


def test_revisions_preview_change_and_atomic_failure(app, owner):
    device_id, _, _ = owner.pair()
    resource = owner.resource()
    body = {"resources": [{"id": resource["id"], "revision": 1}], "device_ids": [device_id]}
    preview = unpack(owner.post("/releases/preview", body))
    assert owner.patch(f"/resources/{resource['id']}", {"revision": 1, "name": "改名"}).status_code == 200
    assert owner.patch(f"/resources/{resource['id']}", {"revision": 1, "name": "冲突"}).status_code == 409
    assert (
        owner.post(
            "/releases", body, **{"Idempotency-Key": "test", "X-Preview-Token": preview["preview_token"]}
        ).status_code
        == 409
    )
    body["resources"][0]["revision"] = 2
    body["device_ids"].append("f" * 32)
    assert owner.post("/releases/preview", body).status_code == 404
    with app.app_context():
        assert db.session.scalar(select(func.count()).select_from(Release)) == 0
        assert db.session.scalar(select(func.count()).select_from(PublishedVersion)) == 0


def test_group_snapshot_preview_and_rollback(app, owner):
    group = unpack(owner.post("/groups", {"name": "高一"}), 201)
    first_id, _, _ = owner.pair(group["id"])
    resource = owner.resource()
    release, body, _ = owner.release([resource], group_ids=[group["id"]])
    preview = unpack(owner.post("/releases/preview", body))
    second_id, _, _ = owner.pair(group["id"])
    assert (
        owner.post(
            "/releases", body, **{"Idempotency-Key": "changed", "X-Preview-Token": preview["preview_token"]}
        ).status_code
        == 409
    )
    with app.app_context():
        assert db.session.get(DeviceChannel, (second_id, "profile")).generation == 0
    original = unpack(owner.get("/releases/" + release["id"]))
    assert original["target_count"] == 1
    rollback_body = {"device_ids": [first_id, second_id], "note": "恢复"}
    path = "/releases/" + release["id"] + "/rollback"
    preview = unpack(owner.post(path + "/preview", rollback_body))
    rollback = unpack(
        owner.post(
            path,
            rollback_body,
            **{"Idempotency-Key": "rollback-1", "X-Preview-Token": preview["preview_token"]},
        ),
        201,
    )
    assert rollback["id"] != release["id"]
    assert rollback["rollback_of"] == release["id"]
    assert rollback["versions"][0]["sha256"] == release["versions"][0]["sha256"]
    assert {t["device_id"]: t["generation"] for t in rollback["targets"]} == {first_id: 2, second_id: 1}


def test_out_of_order_receipts_format_compatibility_and_revoke(app, owner, client):
    device_id, secret, _ = owner.pair()
    resource = owner.resource()
    first, _, _ = owner.release([resource], [device_id])
    second, _, _ = owner.release([resource], [device_id])
    old, latest = first["targets"][0], second["targets"][0]
    assert device_post(client, secret, "receipts", make_receipt(latest, attempt=3)).status_code == 200
    assert device_post(client, secret, "receipts", make_receipt(latest, "failed", 2)).status_code == 200
    assert device_post(client, secret, "receipts", make_receipt(old, "blocked", 4)).status_code == 200
    detail = unpack(owner.get("/devices/" + device_id))["channels"]
    channel = next(c for c in detail if c["kind"] == "profile")
    assert channel["status"] == "applied" and channel["applied_generation"] == 2
    assert device_post(client, secret, "receipts", make_receipt(latest, "failed", 3)).status_code == 409
    synced = unpack(
        device_post(client, secret, "sync", {"supported_formats": {"profile": [2], "display_config": [1]}})
    )
    assert not synced["channels"]["profile"]["compatible"]
    assert synced["channels"]["profile"]["reason"] == "unsupported_format"
    assert owner.post(f"/devices/{device_id}/revoke").status_code == 200
    assert device_post(client, secret, "sync", {}).status_code == 401


def test_immutable_version_and_archive(app, owner):
    device_id, _, _ = owner.pair()
    resource = owner.resource()
    release, _, _ = owner.release([resource], [device_id])
    assert owner.patch(f"/resources/{resource['id']}", {"revision": 1, "archived": True}).status_code == 200
    assert owner.get(f"/versions/{release['versions'][0]['id']}/content").status_code == 200
    with app.app_context():
        import pytest

        version = db.session.get(PublishedVersion, release["versions"][0]["id"])
        version.payload = "{}"
        with pytest.raises(ValueError, match="immutable"):
            db.session.flush()
        db.session.rollback()


def test_display_v2_publish_compatibility_and_exact_rollback(owner, client):
    from copy import deepcopy

    from conftest import DISPLAY

    device_id, secret, _ = owner.pair()
    content = deepcopy(DISPLAY) | {
        "schema_version": 2,
        "windowInterceptionConfig": {"rules": []},
        "pluginConfig": {"plugins": {"org.example.clock": {"enabled": False}}},
    }
    resource = owner.resource("display_config", content)
    release, _, _ = owner.release([resource], [device_id])
    version = release["versions"][0]
    assert version["format_version"] == 2
    original = owner.get(f"/versions/{version['id']}/content").data
    assert hashlib.sha256(original).hexdigest() == version["sha256"]
    legacy = unpack(device_post(client, secret, "sync", {
        "supported_formats": {"display_config": [1]},
    }))["channels"]["display_config"]
    assert not legacy["compatible"] and legacy["reason"] == "unsupported_format"
    current = unpack(device_post(client, secret, "sync", {
        "supported_formats": {"display_config": [1, 2]},
    }))["channels"]["display_config"]
    assert current["compatible"] and current["format_version"] == 2
    assert device_post(client, secret, "receipts", make_receipt(current)).status_code == 200
    path = f"/releases/{release['id']}/rollback"
    body = {"device_ids": [device_id]}
    preview = unpack(owner.post(path + "/preview", body))
    rollback = unpack(owner.post(path, body, **{
        "Idempotency-Key": "display-v2-rollback", "X-Preview-Token": preview["preview_token"],
    }), 201)
    restored = rollback["versions"][0]
    assert restored["format_version"] == 2
    assert owner.get(f"/versions/{restored['id']}/content").data == original
