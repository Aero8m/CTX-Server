import secrets
import threading
from datetime import timedelta

import pytest
import requests
from conftest import DISPLAY, device_post, unpack
from werkzeug.serving import make_server

from ctx_server.extensions import db
from ctx_server.models import Device, now
from ctx_server.simulator import DeviceClient


@pytest.fixture
def server(app):
    server = make_server("127.0.0.1", 0, app, threaded=True)
    worker = threading.Thread(target=server.serve_forever, daemon=True)
    worker.start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    worker.join(timeout=5)


def test_simulator_block_save_failure_lost_receipt_and_restart(server, owner, tmp_path):
    code = unpack(owner.post("/pairing-codes", {"name": "模拟设备"}), 201)["code"]
    device = DeviceClient(server, tmp_path / "device")
    device_id = device.pair(code)["device_id"]
    profile, display = owner.resource(), owner.resource("display_config", DISPLAY | {
        "schema_version": 2, "windowInterceptionConfig": {"rules": []},
        "pluginConfig": {"plugins": {"org.example.clock": {"enabled": True}}},
    })
    owner.release([profile, display], [device_id])
    device.tick(block=True)
    assert "profile" not in device.state["applied"]
    assert "display_config" in device.state["applied"]
    assert b'"schema_version":2' in (tmp_path / "device" / "display_config.json").read_bytes()
    device.tick(fail_save=True)
    assert "profile" not in device.state["applied"]
    device.tick(drop_receipt=True)
    applied_file = (tmp_path / "device" / "profile.json").read_bytes()
    assert device.state["pending_receipts"]
    restarted = DeviceClient(server, tmp_path / "device")
    restarted.tick(repeat=True)
    assert not restarted.state["pending_receipts"]
    assert (tmp_path / "device" / "profile.json").read_bytes() == applied_file
    assert (
        next(c for c in unpack(owner.get("/devices/" + device_id))["channels"] if c["kind"] == "profile")[
            "status"
        ]
        == "applied"
    )
    with pytest.raises(requests.ConnectionError):
        restarted.tick(offline=True)
    assert (tmp_path / "device" / "profile.json").read_bytes() == applied_file
    owner.post(f"/devices/{device_id}/revoke")
    with pytest.raises(PermissionError):
        restarted.tick()
    replacement_code = unpack(owner.post("/pairing-codes", {"name": "重新绑定"}), 201)["code"]
    old_secret = restarted.state["device_secret"]
    replacement_id = restarted.pair(replacement_code)["device_id"]
    assert replacement_id != device_id
    assert restarted.state["device_secret"] != old_secret
    assert not restarted.state["applied"]
    assert (tmp_path / "device" / "profile.json").read_bytes() == applied_file
    owner.release([profile], [replacement_id])
    restarted.tick()
    assert restarted.state["applied"]["profile"]["generation"] == 1


def test_simulator_reports_remote_update_after_restart(server, owner, tmp_path):
    code = unpack(owner.post("/pairing-codes", {"name": "模拟更新设备"}), 201)["code"]
    device = DeviceClient(server, tmp_path, available_build=2)
    device_id = device.pair(code)["device_id"]
    path = f"/devices/{device_id}/operations"
    device.tick()

    def submit_update():
        operation = {"action": "update_app"}
        preview = unpack(owner.post(path + "/preview", operation))
        task = unpack(owner.post(path, {
            "operation": operation,
            "preview_token": preview["preview_token"],
            "request_id": secrets.token_hex(16),
        }), 201)
        return f"{path}/{task['id']}"

    detail = submit_update()
    device.tick(drop_receipt=True)
    assert unpack(owner.get(detail))["status"] == "pending"
    device.tick(repeat=True)
    assert unpack(owner.get(detail))["status"] == "updating"
    device = DeviceClient(server, tmp_path, available_build=2)
    with pytest.raises(requests.ConnectionError):
        device.tick(offline=True)
    device.tick(repeat=True)
    assert unpack(owner.get(detail))["installed_build"] == 2
    assert unpack(owner.get(detail))["status"] == "applied"
    assert unpack(owner.get(path))["telemetry"]["software_update"]["automatic_updates"] is False
    detail = submit_update()
    device.tick()
    assert unpack(owner.get(detail))["status"] == "up_to_date"

    device = DeviceClient(server, tmp_path, available_build=3, fail_update=True)
    detail = submit_update()
    device.tick()
    device.tick()
    result = unpack(owner.get(detail))
    assert result["status"] == "failed" and result["reason"] == "模拟安装失败"
    assert device.state["build_number"] == 2


def test_simulator_receives_only_compatible_automatic_update_config(
    app, server, owner, client, tmp_path,
):
    group = unpack(owner.post("/groups", {"name": "测试配置分组"}), 201)["id"]
    code = unpack(owner.post("/pairing-codes", {"name": "支持 v4", "group_id": group}), 201)["code"]
    device = DeviceClient(server, tmp_path, available_build=2)
    device_id = device.pair(code)["device_id"]
    legacy, legacy_token, _ = owner.pair(group)
    unknown, _, _ = owner.pair(group)
    unpack(device_post(client, legacy_token, "sync", {"supported_formats": {"display_config": [1, 2]}}))
    device.tick()
    with app.app_context():
        db.session.get(Device, device_id).last_seen_at = now() - timedelta(minutes=5)
        db.session.commit()

    for version, value in ((1, True), (2, False), (4, None), (4, 1)):
        assert owner.post("/resources/validate", {
            "kind": "display_config",
            "content": DISPLAY | {"schema_version": version, "automaticUpdates": value},
        }).status_code == 422
    v4 = DISPLAY | {"schema_version": 4}
    enabled = owner.resource("display_config", v4 | {"automaticUpdates": True})
    omitted = owner.resource("display_config", v4)
    disabled = owner.resource("display_config", v4 | {"automaticUpdates": False})
    release, body, _ = owner.release([enabled], group_ids=[group])
    assert [target["device_id"] for target in release["targets"]] == [device_id]
    preview = unpack(owner.post("/releases/preview", body))
    assert {item["id"]: item["reason"] for item in preview["excluded"]} == {
        legacy: "unsupported_format", unknown: "unknown_capabilities",
    }

    token = device.state["device_secret"]
    target = unpack(device_post(client, token, "sync", {}))["channels"]["display_config"]
    assert not target["compatible"] and target["download_url"] is None
    version_path = f"/versions/{release['versions'][0]['id']}/content"
    assert client.get("/api/v1" + version_path, headers={"Authorization": f"Bearer {token}"}).status_code == 422
    device.tick()
    assert device.state["automatic_updates"] is True
    owner.release([omitted], [device_id])
    device.tick()
    assert device.state["automatic_updates"] is True
    owner.release([disabled], [device_id])
    device.tick()
    assert device.state["automatic_updates"] is False

    path = f"/releases/{release['id']}/rollback"
    rollback = {"group_ids": [group]}
    preview = unpack(owner.post(path + "/preview", rollback))
    assert [item["id"] for item in preview["devices"]] == [device_id]
    unpack(owner.post(path, rollback, **{
        "Idempotency-Key": secrets.token_hex(16), "X-Preview-Token": preview["preview_token"],
    }), 201)
    device.tick()
    assert device.state["automatic_updates"] is True


def test_simulator_preserves_corrupt_state_and_restricts_origin(tmp_path):
    path = tmp_path / "state.json"
    path.write_text("broken JSON", encoding="utf-8")
    with pytest.raises(ValueError):
        DeviceClient("http://127.0.0.1:5000", tmp_path)
    assert path.read_text() == "broken JSON"
    with pytest.raises(ValueError):
        DeviceClient("http://public.example.com", tmp_path / "other")
    device = DeviceClient("https://ctx.example.com", tmp_path / "secure")
    with pytest.raises(ValueError):
        device.request("GET", "http://ctx.example.com/api/v1/versions/test/content")
