import secrets
from datetime import datetime, timedelta, timezone

from conftest import Browser, device_post, unpack

from ctx_server import remote_reminders
from ctx_server.extensions import db
from ctx_server.models import (
    DeviceOperation,
    DeviceReminderSettings,
    RemoteReminder,
    RemoteReminderDelivery,
    RemoteReminderSchedule,
    now,
)


def share(owner, member, username, permissions, *, device_id=None, group_id=None):
    created = unpack(
        owner.post(
            "/shares",
            {
                "username": username,
                "device_id": device_id,
                "group_id": group_id,
                "permissions": permissions,
            },
        ),
        201,
    )
    unpack(member.post(f"/shares/{created['id']}/accept"))
    return created["id"]


def put_settings(browser, device_id, config):
    return browser.client.put(
        f"/api/v1/devices/{device_id}/reminder-settings",
        json=config,
        headers={"X-CSRF-Token": browser.csrf},
    )


def send_with_preview(browser, reminder, *, endpoint="/reminders"):
    preview = unpack(browser.post("/reminders/preview", reminder))
    body = {
        "request_id": secrets.token_hex(16),
        "preview_token": preview["preview_token"],
        "reminder": reminder,
    }
    return unpack(browser.post(endpoint, body), 201), preview, body


def test_per_device_settings_isolation_and_batch_apply(app, owner):
    dev_a, _, _ = owner.pair()
    dev_b, _, _ = owner.pair()
    outsider = Browser(app, "outsider")

    default_a = unpack(owner.get(f"/devices/{dev_a}/reminder-settings"))
    assert default_a["customized"] is False
    assert default_a["config"]["display_mode"] == "course_bar"

    cfg_a = {
        "display_mode": "fullscreen",
        "duration_seconds": 20,
        "audio": {
            "soundEnabled": True,
            "sound": "double",
            "soundVolume": 90,
            "ttsEnabled": True,
            "ttsVolume": 75,
            "edgeEnabled": True,
            "edgeVoice": "zh-CN-YunxiNeural",
            "voice": "",
            "rate": 0.2,
            "pitch": -0.1,
        },
    }
    saved_a = unpack(put_settings(owner, dev_a, cfg_a))
    assert saved_a["customized"] is True and saved_a["config"]["display_mode"] == "fullscreen"
    assert unpack(owner.get(f"/devices/{dev_b}/reminder-settings"))["config"]["display_mode"] == "course_bar"
    assert outsider.get(f"/devices/{dev_a}/reminder-settings").status_code == 404
    assert put_settings(outsider, dev_a, cfg_a).status_code == 404

    assert put_settings(owner, dev_a, {"display_mode": "invalid"}).status_code == 422
    assert put_settings(owner, dev_a, {"duration_seconds": 301}).status_code == 422
    assert put_settings(owner, dev_a, {"audio": {"sound": "custom"}}).status_code == 422

    applied = unpack(
        owner.post("/reminders/settings/apply", {"config": cfg_a, "device_ids": [dev_a, dev_b]})
    )
    assert applied["updated_count"] == 2
    assert unpack(owner.get(f"/devices/{dev_b}/reminder-settings"))["config"] == cfg_a

    # Editing B after batch copy keeps A independent.
    cfg_b = {**cfg_a, "display_mode": "tray", "duration_seconds": 5}
    unpack(put_settings(owner, dev_b, cfg_b))
    assert unpack(owner.get(f"/devices/{dev_a}/reminder-settings"))["config"]["display_mode"] == "fullscreen"


def test_mixed_rich_and_legacy_downgrade_with_snapshot_and_preferences(app, owner, client):
    dev_a, tok_a, _ = owner.pair()
    dev_b, tok_b, _ = owner.pair()
    dev_old, tok_old, _ = owner.pair()

    # Advertise rich capability on A via reminders/poll and on B via operations/poll.
    assert unpack(device_post(client, tok_a, "sync", {}))["qt_remote_reminders"] is True
    assert unpack(device_post(client, tok_a, "reminders/poll", {}))["reminder"] is None
    unpack(device_post(client, tok_b, "operations/poll", {"remote_reminders": True}))
    unpack(device_post(client, tok_old, "operations/poll", {}))

    cfg_a = {
        "display_mode": "fullscreen",
        "duration_seconds": 15,
        "audio": {"soundEnabled": True, "sound": "bell", "ttsEnabled": True, "edgeVoice": "zh-CN-XiaoxiaoNeural"},
    }
    unpack(put_settings(owner, dev_a, cfg_a))

    req = {
        "title": "放学提醒",
        "message": "请整理桌面并关闭门窗",
        "tts_text": "请大家整理桌面",
        "ttl_minutes": 20,
        "send_mode": "immediate",
        "device_ids": [dev_a, dev_b, dev_old],
    }
    # Preview drift protection when device settings change before submit.
    stale_preview = unpack(owner.post("/reminders/preview", req))
    unpack(put_settings(owner, dev_b, {"display_mode": "both", "duration_seconds": 12}))
    drift = owner.post(
        "/reminders",
        {"request_id": secrets.token_hex(16), "preview_token": stale_preview["preview_token"], "reminder": req},
    )
    assert drift.status_code == 409 and drift.json["error"]["code"] == "preview_changed"

    created, preview, send_body = send_with_preview(owner, req)
    assert {d["id"] for d in preview["devices"]} == {dev_a, dev_b}
    assert [d["id"] for d in preview["downgraded"]] == [dev_old]
    assert unpack(owner.post("/reminders", send_body), 201)["id"] == created["id"]

    # Preferences persist send-form fields cross-browser without device audio settings.
    prefs = unpack(owner.get("/reminders/preferences"))["preferences"]
    assert prefs["title"] == "放学提醒" and prefs["tts_text"] == "请大家整理桌面"
    assert "display_mode" not in prefs and "audio" not in prefs

    # Changing A's settings after sending must not mutate the historical delivery snapshot.
    unpack(put_settings(owner, dev_a, {"display_mode": "tray", "duration_seconds": 4}))

    polled_a = unpack(device_post(client, tok_a, "reminders/poll", {}))
    assert 5 <= polled_a["poll_after_seconds"] <= 10
    rem_a = polled_a["reminder"]
    assert rem_a["display_mode"] == "fullscreen" and rem_a["duration_seconds"] == 15
    assert rem_a["audio"]["soundEnabled"] is True and rem_a["audio"]["ttsEnabled"] is True
    assert unpack(device_post(client, tok_a, "reminders/poll", {}))["reminder"] is None

    res_a = unpack(
        device_post(client, tok_a, f"reminders/{rem_a['delivery_id']}/result", {"status": "applied", "reason": "tts_fallback: 当前离线"})
    )
    assert res_a["status"] == "applied" and "tts_fallback" in res_a["reason"]
    assert device_post(client, tok_a, f"reminders/{rem_a['delivery_id']}/result", {"status": "failed"}).status_code == 409

    # Legacy device receives downgraded plain-text notify task via operations/poll.
    old_task = unpack(device_post(client, tok_old, "operations/poll", {}))["task"]
    assert old_task["action"] == "notify"
    assert old_task["operation"]["message"] == "放学提醒：请整理桌面并关闭门窗"
    unpack(device_post(client, tok_old, f"operations/{old_task['id']}/result", {"status": "applied"}))

    detail = unpack(owner.get(f"/reminders/{created['id']}"))
    by_dev = {d["device_id"]: d for d in detail["deliveries"]}
    assert by_dev[dev_a]["settings_snapshot"]["display_mode"] == "fullscreen"
    assert by_dev[dev_a]["status"] == "applied"
    assert by_dev[dev_b]["settings_snapshot"]["display_mode"] == "both"
    assert by_dev[dev_b]["status"] == "pending"
    assert by_dev[dev_old]["mode"] == "legacy" and by_dev[dev_old]["status"] == "applied"

    # Cancel undispatched delivery for B only.
    canceled = unpack(owner.post(f"/reminders/{created['id']}/cancel?device_id={dev_b}"))
    assert canceled["canceled_count"] == 1
    assert unpack(device_post(client, tok_b, "reminders/poll", {}))["reminder"] is None


def test_once_scheduled_and_recurring_materialization_and_cleanup(app, owner, client):
    dev_rich, tok_rich, _ = owner.pair()
    dev_old, tok_old, _ = owner.pair()
    unpack(device_post(client, tok_rich, "reminders/poll", {}))
    unpack(device_post(client, tok_old, "operations/poll", {}))

    future_local = (datetime.now(timezone.utc) + timedelta(minutes=10)).strftime("%Y-%m-%dT%H:%M:%S")
    past_local = (datetime.now(timezone.utc) - timedelta(minutes=1)).strftime("%Y-%m-%dT%H:%M:%S")
    assert (
        owner.post(
            "/reminders/preview",
            {
                "message": "过去",
                "send_mode": "once",
                "schedule": {"timezone": "UTC", "scheduled_at": past_local},
                "device_ids": [dev_rich],
            },
        ).status_code
        == 422
    )
    once_req = {
        "message": "定时提醒",
        "send_mode": "once",
        "schedule": {"timezone": "UTC", "scheduled_at": future_local},
        "device_ids": [dev_rich, dev_old],
    }
    once_created, _, _ = send_with_preview(owner, once_req)
    # Not due yet: neither rich nor legacy should see it, and no legacy op exists yet.
    assert unpack(device_post(client, tok_rich, "reminders/poll", {}))["reminder"] is None
    assert unpack(device_post(client, tok_old, "operations/poll", {}))["task"] is None
    with app.app_context():
        assert db.session.query(DeviceOperation).count() == 0
        rec = db.session.get(RemoteReminder, once_created["id"])
        rec.available_at = now() - timedelta(seconds=5)
        rec.expires_at = now() + timedelta(minutes=10)
        db.session.commit()
    assert unpack(device_post(client, tok_rich, "reminders/poll", {}))["reminder"]["message"] == "定时提醒"
    assert unpack(device_post(client, tok_old, "operations/poll", {}))["task"]["action"] == "notify"

    # Recurring schedule reads latest device settings when materializing and deduplicates repeats.
    rec_req = {
        "title": "周期",
        "message": "眼保健操",
        "send_mode": "recurring",
        "ttl_minutes": 15,
        "schedule": {"timezone": "UTC", "time_of_day": "10:00:00", "weekdays": [1, 2, 3, 4, 5, 6, 7]},
        "device_ids": [dev_rich],
    }
    sched, _, _ = send_with_preview(owner, rec_req, endpoint="/reminders/schedules")
    unpack(put_settings(owner, dev_rich, {"display_mode": "fullscreen", "duration_seconds": 30}))
    with app.app_context():
        record = db.session.get(RemoteReminderSchedule, sched["id"])
        record.next_run_at = now() - timedelta(seconds=5)
        db.session.commit()
        remote_reminders.materialize_due_schedules(device_id=dev_rich)
        remote_reminders.materialize_due_schedules(device_id=dev_rich)
        db.session.commit()
        assert db.session.query(RemoteReminder).filter_by(schedule_id=sched["id"]).count() == 1
    polled = unpack(device_post(client, tok_rich, "reminders/poll", {}))["reminder"]
    assert polled["message"] == "眼保健操" and polled["display_mode"] == "fullscreen"

    # Toggle and delete schedule.
    assert unpack(owner.patch(f"/reminders/schedules/{sched['id']}", {"enabled": False}))["enabled"] is False
    assert owner.client.delete(
        f"/api/v1/reminders/schedules/{sched['id']}", headers={"X-CSRF-Token": owner.csrf}
    ).status_code == 200


def test_share_revocation_and_device_revoke_cleanup(app, owner, client):
    member = Browser(app, "teacher_b")
    dev_rich, tok_rich, _ = owner.pair()
    dev_old, tok_old, _ = owner.pair()
    unpack(device_post(client, tok_rich, "reminders/poll", {}))
    unpack(device_post(client, tok_old, "operations/poll", {}))
    grant_rich = share(owner, member, "teacher_b", ["notify"], device_id=dev_rich)
    grant_old = share(owner, member, "teacher_b", ["notify"], device_id=dev_old)

    created, _, _ = send_with_preview(member, {"message": "共享提醒", "device_ids": [dev_rich, dev_old]})
    unpack(
        owner.client.delete(f"/api/v1/shares/{grant_rich}", headers={"X-CSRF-Token": owner.csrf})
    )
    unpack(
        owner.client.delete(f"/api/v1/shares/{grant_old}", headers={"X-CSRF-Token": owner.csrf})
    )
    with app.app_context():
        deliveries = {
            d.device_id: d
            for d in db.session.query(RemoteReminderDelivery).filter_by(reminder_id=created["id"]).all()
        }
        assert deliveries[dev_rich].status == "canceled"
        assert deliveries[dev_old].status == "canceled"
        assert db.session.get(DeviceOperation, deliveries[dev_old].operation_id).status == "failed"

    # Revoking device removes settings and deliveries without FK errors.
    unpack(put_settings(owner, dev_rich, {"display_mode": "tray", "duration_seconds": 10}))
    sched, _, _ = send_with_preview(
        owner,
        {
            "message": "待删设备",
            "send_mode": "recurring",
            "schedule": {"timezone": "UTC", "time_of_day": "09:00:00", "weekdays": [1, 2, 3, 4, 5]},
            "device_ids": [dev_rich],
        },
        endpoint="/reminders/schedules",
    )
    unpack(owner.post(f"/devices/{dev_rich}/revoke"))
    with app.app_context():
        assert db.session.get(DeviceReminderSettings, dev_rich) is None
        assert db.session.query(RemoteReminderDelivery).filter_by(device_id=dev_rich).count() == 0
        updated_sched = db.session.get(RemoteReminderSchedule, sched["id"])
        assert updated_sched.enabled is False and updated_sched.target_device_ids == []
