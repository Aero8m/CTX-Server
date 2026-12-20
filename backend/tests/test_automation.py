import hashlib
import secrets

from conftest import DISPLAY, PROFILE, Browser, device_post, unpack
from test_device_operations import submit
from test_sharing import share
from test_workflow import make_receipt

from ctx_server.schemas import ShareEdit, canonical
from ctx_server.sharing import ALL

RULE = dict(
    id="r",
    name="放学",
    enabled=True,
    text="放学了",
    weekdays=[1],
    course=0,
    subject="",
    period=1,
    timing=1,
    time="08:00:00",
    offsetMinutes=5,
)


def profile(**fields):
    return PROFILE | {"profile": PROFILE["profile"] | fields}


def test_migration_and_sound(owner):
    legacy = owner.resource(content=profile(reminderRules=[RULE]))["content"]["profile"]
    assert "reminderRules" not in legacy
    assert legacy["automationRules"][0]["automation"]["steps"][0]["a"] == RULE["text"]
    assert (
        owner.post(
            "/resources/validate",
            {"kind": "profile", "content": profile(reminderRules=[], automationRules=[])},
        ).status_code
        == 422
    )
    for version, sound, result in [(5, "bell", 422), (6, "custom", 422), (6, "soft", 200)]:
        content = DISPLAY | {
            "schema_version": version,
            "reminderConfig": {"audio": {"started": {"sound": sound}}},
        }
        assert (
            owner.post("/resources/validate", {"kind": "display_config", "content": content}).status_code
            == result
        )


def test_rule_publication_and_remote_execution(owner, client):
    device, secret, _ = owner.pair()
    sync = {"supported_formats": {"profile": [1, 2, 3, 4]}}
    unpack(device_post(client, secret, "sync", sync))
    rule = RULE | {"text": "", "automation": {"version": 1, "event": "manual", "steps": [{"type": "beep"}]}}
    resource = owner.resource(content=profile(automationRules=[rule]))
    body = {
        "resources": [{"id": resource["id"], "revision": 1}],
        "regular_profile": True,
        "device_ids": [device],
    }
    for mode in ("preserve", "clear", "replace"):
        body["rules_mode"] = mode
        preview = unpack(owner.post("/releases/preview", body))
        content = preview["versions"][0]["content"]
        assert "dateOverrides" not in content["profile"]
        if mode == "preserve":
            assert not content["profile"].keys() & {"automationRules", "reminderRules"}
        elif mode == "clear":
            assert content["profile"]["reminderRules"] == []
        else:
            assert content["version"] == 4
    headers = {"Idempotency-Key": secrets.token_hex(16), "X-Preview-Token": preview["preview_token"]}
    unpack(owner.post("/releases", body, **headers), 201)
    target = unpack(device_post(client, secret, "sync", sync))["channels"]["profile"]
    unpack(device_post(client, secret, "receipts", make_receipt(target)))
    telemetry = dict(
        rule_session="a" * 32,
        rule_hashes=[hashlib.sha256(canonical(rule).encode()).hexdigest()],
        cloud_profile_active=True,
        profile_id="cloud",
    )

    def poll():
        return unpack(device_post(client, secret, "operations/poll", telemetry))["task"]

    assert not poll()
    operation = {"action": "run_rule", "rule_id": "r"}
    task, _ = submit(owner, device, operation)
    assert poll()["id"] == task["id"]
    assert not poll()
    assert (
        unpack(device_post(client, secret, "operations/" + task["id"] + "/result", {"status": "running"}))[
            "status"
        ]
        == "running"
    )
    unpack(device_post(client, secret, "operations/" + task["id"] + "/result", {"status": "applied"}))
    body["rules_mode"] = "preserve"
    preview = unpack(owner.post("/releases/preview", body))
    headers = {"Idempotency-Key": secrets.token_hex(16), "X-Preview-Token": preview["preview_token"]}
    unpack(owner.post("/releases", body, **headers), 201)
    target = unpack(device_post(client, secret, "sync", sync))["channels"]["profile"]
    unpack(device_post(client, secret, "receipts", make_receipt(target)))
    submit(owner, device, operation)
    telemetry["rule_session"] = "b" * 32
    assert not poll()


def test_nested_risk(app, owner, client):
    assert set(ShareEdit(permissions=list(ALL)).permissions) == ALL
    device, secret, _ = owner.pair()
    unpack(device_post(client, secret, "sync", {"supported_formats": {"profile": [1, 3]}}))
    member = Browser(app, "teacher_b")
    share(owner, member, ["publish_profile"], device_id=device)
    flow = {
        "version": 1,
        "event": "manual",
        "steps": [{"type": "loop", "a": "2", "steps": [{"type": "lock"}]}],
    }
    data = profile(automationRules=[RULE | {"automation": flow}])
    for actor in (member, owner):
        resource = actor.resource(content=data)
        body = {"resources": [{"id": resource["id"], "revision": 1}], "device_ids": [device]}
        response = actor.post("/releases/preview", body)
        if actor == member:
            assert response.status_code in (403, 404)
            continue
        preview = unpack(response)
        assert preview["risks"][0]["actions"] == ["lock"]
        headers = {"Idempotency-Key": secrets.token_hex(16), "X-Preview-Token": preview["preview_token"]}
        assert actor.post("/releases", body, **headers).status_code == 422
        release = unpack(actor.post("/releases", body, **headers, **{"X-Confirm-Risk": "yes"}), 201)
        path = "/releases/" + release["id"] + "/rollback"
        rollback = {"device_ids": [device]}
        restored = unpack(actor.post(path + "/preview", rollback))
        assert restored["risks"] == preview["risks"]
        headers = {"Idempotency-Key": secrets.token_hex(16), "X-Preview-Token": restored["preview_token"]}
        assert actor.post(path, rollback, **headers).status_code == 422
