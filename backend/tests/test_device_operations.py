import io
import secrets
from copy import deepcopy
from datetime import timedelta

from conftest import DISPLAY, PROFILE, Browser, device_post, unpack
from ctx_server import services
from ctx_server.extensions import db
from ctx_server.models import Device, ScreenSession, now
from ctx_server.schemas import canonical
from ctx_server.screens import _frame_path
from PIL import Image


def submit(owner, device, operation):
    path = f"/devices/{device}/operations"
    preview = unpack(owner.post(path + "/preview", operation))
    body = {
        "operation": operation,
        "preview_token": preview["preview_token"],
        "request_id": secrets.token_hex(16),
    }
    return unpack(owner.post(path, body), 201), body


def test_device_direct_swap_and_receipts(app, owner, client):
    device, token, _ = owner.pair()
    other_device, other_token, _ = owner.pair()
    outsider = Browser(app, "outsider")
    calendar = deepcopy(PROFILE)
    monday = calendar["profile"]["schedules"][0]["daySchedules"][0]
    tuesday = deepcopy(monday)
    tuesday.update(name="星期二", enableDay=2)
    tuesday["classes"][0]["subject"] = "数学"
    calendar["profile"]["schedules"][0]["daySchedules"].append(tuesday)
    calendar["profile"]["subjects"].append({"name": "数学", "simplifiedName": "", "teacher": ""})
    monday_date = now().date() + timedelta(days=7 - now().weekday())
    tuesday_date = monday_date + timedelta(days=1)
    telemetry = {"calendar": calendar, "profile_id": "local", "timezone": "UTC"}
    assert unpack(device_post(client, token, "operations/poll", telemetry))["task"] is None
    request = {
        "action": "swap",
        "first": {"date": str(monday_date), "period": 0},
        "second": {"date": str(tuesday_date), "period": 0},
    }
    task, body = submit(owner, device, request)
    path = f"/devices/{device}/operations"
    assert unpack(owner.post(path, body), 201)["id"] == task["id"]
    assert outsider.get(path).status_code == 404
    overlap = {"action": "clear", "first": {"date": str(monday_date)}}
    preview = unpack(owner.post(path + "/preview", overlap))
    blocked = owner.post(
        path,
        {
            "request_id": secrets.token_hex(16),
            "operation": overlap,
            "preview_token": preview["preview_token"],
        },
    )
    assert blocked.status_code == 409 and blocked.json["error"]["code"] == "operation_pending"
    delivered = unpack(device_post(client, token, "operations/poll", telemetry))["task"]
    assert [row["after"]["classes"][0]["subject"] for row in delivered["changes"]] == ["数学", "语文"]
    result_path = f"operations/{task['id']}/result"
    assert device_post(client, other_token, result_path, {"status": "applied"}).status_code == 404
    assert unpack(device_post(client, token, result_path, {"status": "blocked"}))["status"] == "blocked"
    assert unpack(device_post(client, token, "operations/poll", telemetry))["task"]["id"] == task["id"]
    assert unpack(device_post(client, token, result_path, {"status": "applied"}))["status"] == "applied"
    assert unpack(device_post(client, token, result_path, {"status": "applied"}))["status"] == "applied"
    assert unpack(device_post(client, token, "operations/poll", telemetry))["task"] is None
    assert unpack(owner.get(f"/devices/{other_device}/operations"))["operations"] == []


def test_profile_v2_with_display_v2_selects_only_compatible_devices(owner, client):
    supported, token, _ = owner.pair()
    legacy, _, _ = owner.pair()
    unpack(
        device_post(
            client, token, "sync", {"supported_formats": {"profile": [1, 2], "display_config": [1, 2]}}
        )
    )
    display = owner.resource("display_config", DISPLAY | {"schema_version": 2})
    resources = [owner.resource(), display]
    request = {
        "device_ids": [supported, legacy],
        "regular_profile": True,
        "resources": [{"id": item["id"], "revision": item["revision"]} for item in resources],
    }
    preview = unpack(owner.post("/releases/preview", request))
    assert [item["id"] for item in preview["devices"]] == [supported]
    assert preview["excluded"][0]["id"] == legacy
    versions = {item["kind"]: item["content"] for item in preview["versions"]}
    assert versions["profile"]["version"] == 2 and "dateOverrides" not in versions["profile"]["profile"]
    assert versions["display_config"] == display["content"]
    released = unpack(
        owner.post(
            "/releases",
            request,
            **{
                "Idempotency-Key": "regular",
                "X-Preview-Token": preview["preview_token"],
            },
        ),
        201,
    )
    assert {target["device_id"] for target in released["targets"]} == {supported}


def test_withdrawn_display_format_stays_downloadable_as_history(owner, client, monkeypatch):
    device, token, _ = owner.pair()
    content = {"schema_version": 3, "courseBarConfig": {"componentSpacing": 0}}
    invalid = owner.post("/resources", {"kind": "display_config", "name": "旧配置", "content": content})
    assert invalid.status_code == 422

    with monkeypatch.context() as previous_version:
        previous_version.setattr(services, "DISPLAY_FORMATS", (1, 2, 3))
        previous_version.setattr(services, "normalize_content", lambda _kind, value: (value, []))
        release, _, _ = owner.release([owner.resource("display_config", content)], [device])
    version_id = release["versions"][0]["id"]

    sync = unpack(device_post(client, token, "sync", {"supported_formats": {"display_config": [1, 2, 3]}}))
    target = sync["channels"]["display_config"]
    assert not target["compatible"] and target["download_url"] is None
    path = f"/versions/{version_id}/content"
    assert client.get("/api/v1" + path, headers={"Authorization": f"Bearer {token}"}).status_code == 422
    assert owner.get(path).data == canonical(content).encode()
    preview = owner.post(f"/releases/{release['id']}/rollback/preview", {"device_ids": [device]})
    assert preview.status_code == 422 and preview.json["error"]["code"] == "unsupported_format"


def test_power_tasks_use_paired_client_and_confirm_system_reboot(owner, client):
    device, token, _ = owner.pair()
    _, other_token, _ = owner.pair()
    first, second = secrets.token_hex(16), secrets.token_hex(16)
    path = f"/devices/{device}/operations"
    assert unpack(device_post(client, token, "sync", {}))["qt_power"]
    assert not unpack(owner.get(path))["power_available"]
    assert owner.post(path + "/preview", {"action": "restart_system"}).status_code == 409
    assert owner.post(f"/devices/{device}/power-credential").status_code == 404
    assert device_post(client, token, "power/poll", {"boot_id": first}).status_code == 404
    polling = "operations/poll"
    before = {"power_control": True, "boot_id": first}
    unpack(device_post(client, token, polling, before))
    assert unpack(owner.get(path))["power_available"]
    task, _ = submit(owner, device, {"action": "restart_system"})
    receipt = f"operations/{task['id']}/result"
    accepted = {"boot_id": first, "status": "accepted"}
    assert device_post(client, other_token, receipt, accepted).status_code == 404
    assert unpack(device_post(client, token, polling, {}))["task"] is None
    assert device_post(client, token, receipt, accepted).status_code == 422
    assert unpack(device_post(client, token, polling, before))["task"]["id"] == task["id"]
    assert unpack(device_post(client, token, receipt, accepted))["status"] == "restarting"
    assert unpack(device_post(client, token, polling, before))["task"] is None
    assert unpack(owner.get(path))["operations"][0]["status"] == "restarting"
    unpack(device_post(client, token, polling, {"power_control": True, "boot_id": second}))
    assert unpack(owner.get(path))["operations"][0]["status"] == "applied"
    assert unpack(device_post(client, token, receipt, accepted))["status"] == "applied"

    shutdown, _ = submit(owner, device, {"action": "shutdown_system"})
    assert (
        unpack(device_post(client, token, polling, {"power_control": True}))["task"]["id"] == shutdown["id"]
    )
    assert (
        unpack(device_post(client, token, f"operations/{shutdown['id']}/result", {"status": "accepted"}))[
            "status"
        ]
        == "accepted"
    )
    unpack(owner.post(f"/devices/{device}/revoke"))
    assert device_post(client, token, polling, before).status_code == 401


def test_device_screenshot_accepts_one_1080p_jpeg_and_cleans_it_up(app, owner, client):
    device, secret, _ = owner.pair()
    _, other_secret, _ = owner.pair()
    outsider = Browser(app, "outsider")
    with app.app_context():
        db.session.get(Device, device).last_seen_at = now()
        db.session.commit()
    monitors = [{"name": "Display 1", "primary": True}]
    assert not unpack(
        device_post(
            client,
            secret,
            "operations/poll",
            {
                "screen_frames": True,
                "monitors": monitors,
            },
        )
    )["screen_enabled"]
    open_path = f"/devices/{device}/screen"
    assert owner.post(open_path, {"monitor": "Display 1"}).status_code == 409
    assert unpack(
        device_post(
            client,
            secret,
            "operations/poll",
            {
                "screen_snapshots": True,
                "monitors": monitors,
            },
        )
    )["screen_enabled"]
    session = unpack(owner.post(open_path, {"monitor": "Display 1"}), 201)
    path = f"/screen/{session['id']}"
    assert owner.post(open_path, {"monitor": "Display 1"}).status_code == 409
    assert outsider.post(path + "/stop").status_code == 404
    assert outsider.get(path + "/frame").status_code == 404

    def jpeg(color, size=(1920, 1080)):
        stream = io.BytesIO()
        Image.new("RGB", size, color).save(stream, format="JPEG")
        return stream.getvalue()

    def upload(data, token=secret):
        return client.post(
            "/api/v1/device" + path + "/frame",
            data=data,
            headers={"Authorization": "Bearer " + token, "Content-Type": "image/jpeg"},
        )

    first, second = jpeg("red"), jpeg("blue")
    assert unpack(device_post(client, other_secret, "screen/poll", {}))["session"] is None
    assert unpack(device_post(client, secret, "screen/poll", {}))["session"] == {
        "id": session["id"],
        "monitor": session["monitor"],
    }
    assert owner.get(path + "/frame").status_code == 204
    assert upload(first, other_secret).status_code == 404
    assert upload(b"not-jpeg").status_code == 422
    assert upload(jpeg("white", (1921, 1080))).status_code == 422
    assert upload(b"x" * (2 * 1024 * 1024 + 1)).status_code == 413
    assert upload(first).status_code == 204
    assert unpack(device_post(client, secret, "screen/poll", {}))["session"] is None
    assert outsider.get(path + "/frame").status_code == 404
    assert upload(second).status_code == 204
    response = owner.get(path + "/frame")
    assert response.status_code == 200 and response.data == first and response.mimetype == "image/jpeg"
    assert response.headers["Cache-Control"] == "no-store"
    with app.app_context():
        stored = _frame_path(session["id"])
    assert unpack(owner.post(path + "/stop"))["reason"] == "captured"
    assert not stored.exists()
    assert owner.get(path + "/frame").status_code == 409 and upload(second).status_code == 409
    assert unpack(device_post(client, secret, "screen/poll", {}))["session"] is None

    session = unpack(owner.post(open_path, {"monitor": "Display 1"}), 201)
    path = f"/screen/{session['id']}"
    device_stop = f"screen/{session['id']}/stop"
    assert unpack(device_post(client, secret, device_stop, {"reason": "desktop_unavailable"}))["closed"]
    failed = owner.get(path + "/frame")
    assert failed.status_code == 409 and failed.json["error"]["code"] == "desktop_unavailable"

    session = unpack(owner.post(open_path, {"monitor": "Display 1"}), 201)
    path = f"/screen/{session['id']}"
    assert upload(first).status_code == 204
    with app.app_context():
        stored = _frame_path(session["id"])
        db.session.get(ScreenSession, session["id"]).created_at = now() - timedelta(seconds=31)
        db.session.commit()
    assert unpack(device_post(client, secret, "screen/poll", {}))["session"] is None
    assert not stored.exists()
    assert unpack(owner.post(path + "/stop"))["reason"] == "session_expired"
