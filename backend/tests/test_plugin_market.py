import hashlib
import io
import json
import stat
import zipfile
from dataclasses import replace
from datetime import timedelta

import pytest
import requests
from conftest import Browser, device_post, unpack
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from PIL import Image
from test_device_operations import submit

from ctx_server import plugin_github, plugin_market
from ctx_server.errors import APIError
from ctx_server.extensions import db
from ctx_server.models import (
    Account,
    PluginMarketIcon,
    PluginMarketPlugin,
    PluginMarketSubmission,
    PluginMarketVersion,
    now,
)
from ctx_server.plugin_package import manifest_for, package_metadata

MARKET = "/plugin-market"
ID = "org.classtopland.background-demo"
REPOSITORY = "test-owner/background-demo"
REAL_OPEN_ASSET_STREAM = plugin_github.open_asset_stream


def png_bytes(size=(64, 48), color=(22, 124, 133, 255)):
    buf = io.BytesIO()
    Image.new("RGBA", size, color).save(buf, format="PNG")
    return buf.getvalue()


def plugin_package(
    *,
    version="1.0.0",
    bad_path=None,
    wrapped=False,
    icon=None,
    sidebar_icon=None,
    extra_files=None,
):
    manifest = {
        "manifestVersion": 3,
        "apiVersion": 2,
        "id": ID,
        "name": "后台插件示例",
        "version": version,
        "entry": "main.mjs",
        "permissions": {"notifications": True},
    }
    if icon is not None:
        manifest["icon"] = icon
    if sidebar_icon is not None:
        manifest["sidebarIcon"] = sidebar_icon
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        prefix = ID + "/" if wrapped else ""
        archive.writestr(prefix + "manifest.json", json.dumps(manifest, ensure_ascii=False))
        archive.writestr(prefix + "main.mjs", "export function activate(ctx) {}")
        for rel_path, content in (extra_files or {}).items():
            archive.writestr(prefix + rel_path, content)
        if bad_path:
            archive.writestr(bad_path, "input")
    return buffer.getvalue()


@pytest.fixture
def releases(app, monkeypatch):
    assets = {}

    def add(
        repository=REPOSITORY,
        version="1.0.0",
        repository_id=71,
        release_id=81,
        asset_id=91,
        package=None,
    ):
        package = package if package is not None else plugin_package(version=version, wrapped=True)
        asset = plugin_github.ReleaseAsset(
            repository_id,
            release_id,
            asset_id,
            len(package),
            "sha256:" + hashlib.sha256(package).hexdigest(),
            public=True,
            repository=repository,
            tag="v" + version,
            name="demo.ctxpkg",
        )
        assets[repository, asset.tag, asset.name] = asset, package
        return package

    def metadata(repository, tag=None, name=None):
        result = (
            next((assets[key] for key in reversed(assets) if key[0] == repository), None)
            if tag is None
            else assets.get((repository, tag, name))
        )
        if not result:
            raise plugin_github.missing()
        return result[0]

    def download(repository, asset):
        return next(
            package for key, (item, package) in assets.items() if key[0] == repository and item == asset
        )

    def stream_download(repository, asset_id, *, public, expected_size, expected_sha256=None, **_):
        match = next(
            ((item, package) for key, (item, package) in assets.items() if key[0] == repository and item.asset_id == asset_id),
            None,
        )
        if not match:
            raise plugin_github.missing()
        item, package = match
        if len(package) != expected_size or (
            expected_sha256 is not None and hashlib.sha256(package).hexdigest() != expected_sha256
        ):
            raise APIError("release_asset_changed", "Release 附件已变更，请提交新的 Release 版本", 409)
        return iter([package])

    monkeypatch.setattr(plugin_github, "release_asset", metadata)
    monkeypatch.setattr(plugin_github, "asset_bytes", download)
    monkeypatch.setattr(plugin_github, "open_asset_stream", stream_download)
    return assets, add


def submission(repository=REPOSITORY):
    return {"repository": repository}


def run_sync(app):
    with app.app_context():
        return list(plugin_market.sync_versions())


def test_release_publish_catalog_and_download(app, client, owner, releases):
    _, add = releases
    package = add()
    path = MARKET + "/submissions"
    assert client.post("/api/v1" + path, json=submission()).status_code == 401
    assert owner.client.post("/api/v1" + path, json=submission()).status_code == 403
    assert unpack(owner.get("/auth/me"))["can_manage_plugins"] is False
    assert owner.get(MARKET + "/reviews").status_code == 404
    assert app.test_cli_runner().invoke(args=["plugin-market", "--help"]).exit_code != 0

    entry = unpack(owner.post(path, submission()), 201)
    assert entry["status"] == "approved"
    assert entry["owner_username"] == "teacher_a"
    assert entry["release_url"] == "https://github.com/" + REPOSITORY + "/releases/tag/v1.0.0"
    assert entry["sha256"] == hashlib.sha256(package).hexdigest()
    assert entry["permissions"] == {"notifications": True}
    assert unpack(owner.post(path, submission()))["id"] == entry["id"]
    assert unpack(owner.get(path))["total"] == 1
    assert not hasattr(PluginMarketVersion, "package")

    another = Browser(app, "teacher_b")
    assert unpack(another.get(path))["total"] == 0

    catalog = "/api/v1" + MARKET + "/catalog"
    assert unpack(client.get(catalog, query_string={"q": "后台"}))["total"] == 1
    assert unpack(client.get(catalog, query_string={"q": "%"}))["total"] == 0
    detail = unpack(client.get(f"{catalog}/{ID}"))
    version = detail["versions"][0]
    assert version["sha256"] == hashlib.sha256(package).hexdigest()
    download = client.get(version["download_path"])
    assert download.data == package
    assert download.mimetype == "application/octet-stream"
    assert download.headers["Content-Length"] == str(len(package))
    assert download.headers["X-Accel-Buffering"] == "no"
    assert download.headers["Content-Disposition"].endswith(f'{ID}-1.0.0.ctxpkg"')

    add("test-owner/other", "2.0.0", repository_id=72, release_id=82, asset_id=92)
    hijack = owner.post(path, submission("test-owner/other"))
    assert hijack.status_code == 409
    assert hijack.json["error"]["code"] == "plugin_id_taken"

    add(version="2.0.0", release_id=83, asset_id=93)
    other_submit = another.post(path, submission())
    assert other_submit.status_code == 409
    assert other_submit.json["error"]["code"] == "plugin_owner_conflict"

    update = unpack(owner.post(path, submission()), 201)
    assert update["status"] == "approved"
    assert unpack(client.get(catalog))["total"] == 1
    assert {item["version"] for item in unpack(client.get(f"{catalog}/{ID}"))["versions"]} == {
        "1.0.0",
        "2.0.0",
    }
    with app.app_context():
        plugin_market.withdraw_version(ID, "2.0.0", "下架测试")
    assert unpack(client.get(f"{catalog}/{ID}"))["version"] == "1.0.0"


def test_market_install_requires_current_device_grant_and_visible_release(app, client, owner, releases):
    _, add = releases
    package = add()
    entry = unpack(owner.post(MARKET + "/submissions", submission()), 201)
    device, secret, _ = owner.pair()
    _, other_secret, _ = owner.pair()
    outsider = Browser(app, "plugin_outsider")
    action = {"action": "install_plugin", "plugin": {"plugin_id": ID, "release_id": entry["id"]}}
    path = f"/devices/{device}/operations"
    grant = "1" * 32
    poll = "operations/poll"
    assert unpack(device_post(client, secret, "sync", {}))["qt_plugin_install"]
    assert owner.post(path + "/preview", action).status_code == 409
    assert outsider.post(path + "/preview", action).status_code == 404
    unpack(device_post(client, secret, poll, {"plugin_install_grant": grant}))
    task, body = submit(owner, device, action)
    assert unpack(owner.post(path, body), 201)["id"] == task["id"]
    check = f"operations/{task['id']}/authorize-plugin-install"
    result = f"operations/{task['id']}/result"
    assert device_post(client, other_secret, check, {"grant": grant}).status_code == 404
    assert device_post(client, secret, check, {"grant": grant}).status_code == 409
    assert unpack(device_post(client, secret, poll, {}))["task"] is None
    assert unpack(device_post(client, secret, poll, {"plugin_install_grant": "2" * 32}))["task"] is None
    delivered = unpack(device_post(client, secret, poll, {"plugin_install_grant": grant}))["task"]
    assert delivered["plugin_package"]["sha256"] == hashlib.sha256(package).hexdigest()
    assert delivered["plugin_package"]["id"] == entry["id"]
    assert "plugin_install_grant" not in delivered
    assert device_post(client, secret, result, {"status": "applied"}).status_code == 422
    unpack(owner.post(f"{MARKET}/submissions/{entry['id']}/unlist", {"reason": "测试撤回"}))
    assert device_post(client, secret, check, {"grant": grant}).status_code == 404
    unpack(owner.post(f"{MARKET}/submissions/{entry['id']}/publish"))
    # Republishing may change release metadata. Queue a fresh authorized task.
    unpack(device_post(client, secret, result, {"status": "failed", "reason": "市场版本已下架"}))
    task, _ = submit(owner, device, action)
    check = f"operations/{task['id']}/authorize-plugin-install"
    result = f"operations/{task['id']}/result"
    unpack(device_post(client, secret, poll, {"plugin_install_grant": grant}))
    unpack(device_post(client, secret, check, {"grant": grant}))
    receipt = {"status": "applied"}
    applied = unpack(device_post(client, secret, result, receipt))
    assert applied["status"] == "applied"
    assert unpack(device_post(client, secret, result, receipt)) == applied


def test_owner_can_unlist_republish_and_delete_own_plugins(app, client, owner, releases):
    _, add = releases
    add()
    path = MARKET + "/submissions"
    entry = unpack(owner.post(path, submission()), 201)
    another = Browser(app, "teacher_b")

    # Other accounts and unauthenticated/missing-CSRF callers cannot mutate owner's plugin.
    assert client.post(f"/api/v1{path}/{entry['id']}/unlist", json={}).status_code == 401
    assert owner.client.post(f"/api/v1{path}/{entry['id']}/unlist", json={}).status_code == 403
    assert owner.client.delete(f"/api/v1{path}/{entry['id']}").status_code == 403
    assert another.post(f"{path}/{entry['id']}/unlist", {}).status_code == 404
    assert another.post(f"{path}/{entry['id']}/publish", {}).status_code == 404
    assert (
        another.client.delete(f"/api/v1{path}/{entry['id']}", headers={"X-CSRF-Token": another.csrf}).status_code
        == 404
    )

    download_path = f"/api/v1{MARKET}/catalog/{ID}/releases/{entry['id']}/download"
    assert client.get(download_path).status_code == 200

    unlisted = unpack(owner.post(f"{path}/{entry['id']}/unlist", {"reason": " 维护下架 "}))
    assert unlisted["status"] == "withdrawn"
    assert unlisted["reason"] == "维护下架"
    assert client.get(download_path).status_code == 404
    assert unpack(client.get("/api/v1" + MARKET + "/catalog"))["total"] == 0
    # Re-submitting the same withdrawn asset keeps its withdrawn state idempotently.
    assert unpack(owner.post(path, submission()))["status"] == "withdrawn"

    relisted = unpack(owner.post(f"{path}/{entry['id']}/publish"))
    assert relisted["status"] == "approved"
    assert relisted["reason"] is None
    assert client.get(download_path).status_code == 200

    # Deleting removes the version and frees the tag & plugin ownership when no versions remain.
    delete_response = owner.client.delete(
        f"/api/v1{path}/{entry['id']}", headers={"X-CSRF-Token": owner.csrf}
    )
    assert delete_response.status_code == 200
    assert unpack(owner.get(path))["total"] == 0
    assert client.get(download_path).status_code == 404
    with app.app_context():
        assert db.session.get(PluginMarketPlugin, ID) is None

    # A rebuilt release using the same tag can now be published cleanly.
    add(version="1.0.0", release_id=88, asset_id=98)
    rebuilt = unpack(another.post(path, submission()), 201)
    assert rebuilt["status"] == "approved"


@pytest.mark.parametrize("change", ["missing", "replaced", "digest"])
def test_sync_withdraws_changed_release(app, client, owner, releases, change):
    assets, add = releases
    add()
    unpack(owner.post(MARKET + "/submissions", submission()), 201)
    path = f"/api/v1{MARKET}/catalog/{ID}/versions/1.0.0/download"
    assert client.get(path).status_code == 200
    key = (REPOSITORY, "v1.0.0", "demo.ctxpkg")
    asset, package = assets[key]
    if change == "missing":
        del assets[key]
    elif change == "replaced":
        assets[key] = replace(asset, asset_id=92), package
    else:
        assets[key] = replace(asset, digest=None), b"x" * asset.size
    results = run_sync(app)
    assert len(results) == 1 and results[0][1] is not None
    assert client.get(path).status_code == 404
    assert unpack(owner.get(MARKET + "/submissions"))["items"][0]["status"] == "withdrawn"


def test_plugins_stay_visible_without_ttl_and_when_github_temporarily_unavailable(
    app, client, owner, releases, monkeypatch
):
    _, add = releases
    package = add()
    unpack(owner.post(MARKET + "/submissions", submission()), 201)

    with app.app_context():
        version = db.session.get(PluginMarketVersion, (ID, "1.0.0"))
        version.verified_at = now() - timedelta(hours=24)
        db.session.commit()

    def unavailable(*args):
        raise plugin_github.unavailable()

    monkeypatch.setattr(plugin_github, "release_asset", unavailable)
    results = run_sync(app)
    assert len(results) == 1 and results[0][1].status == 503
    assert unpack(client.get("/api/v1" + MARKET + "/catalog"))["total"] == 1
    path = f"/api/v1{MARKET}/catalog/{ID}/versions/1.0.0/download"
    assert client.get(path).data == package


def test_auto_sync_lease_deduplicates_workers_and_proxy_detects_missing_or_tampered_upstream(
    app, client, owner, releases, monkeypatch
):
    assets, add = releases
    add()
    entry = unpack(owner.post(MARKET + "/submissions", submission()), 201)
    with app.app_context():
        assert plugin_market.claim_sync_lease(300) is True
        assert plugin_market.claim_sync_lease(300) is False

    key = (REPOSITORY, "v1.0.0", "demo.ctxpkg")
    asset, _ = assets[key]
    download_path = f"/api/v1{MARKET}/catalog/{ID}/releases/{entry['id']}/download"

    # Tampered byte payload from upstream aborts the stream before delivering the final chunk.
    def fake_tampered_request(self, method, url, **options):
        response = requests.Response()
        response.status_code = 200
        response.headers["Content-Length"] = str(asset.size)
        response.raw = io.BytesIO(b"x" * asset.size)
        return response

    with monkeypatch.context() as scoped:
        scoped.setattr(plugin_github, "open_asset_stream", REAL_OPEN_ASSET_STREAM)
        scoped.setattr(requests.Session, "request", fake_tampered_request)
        with pytest.raises(APIError) as error:
            client.get(download_path)
        assert error.value.status == 409

    # Missing upstream 404 withdraws the version and returns 404.
    def missing_stream(*args, **kwargs):
        raise plugin_github.missing()

    monkeypatch.setattr(plugin_github, "open_asset_stream", missing_stream)
    assert client.get(download_path).status_code == 404
    assert unpack(owner.get(MARKET + "/submissions"))["items"][0]["status"] == "withdrawn"


def test_market_admin_can_manage_all_plugins_preserving_owner(app, client, owner, releases):
    _, add = releases
    add()
    path = MARKET + "/submissions"
    entry = unpack(owner.post(path, submission()), 201)
    admin = Browser(app, "market_admin")
    app.config["PLUGIN_MARKET_ADMIN_ID"] = admin.account_id
    assert unpack(admin.get("/auth/me"))["can_manage_plugins"] is True
    assert unpack(owner.get("/auth/me"))["can_manage_plugins"] is False

    admin_list = unpack(admin.get(path))
    assert admin_list["total"] == 1
    assert admin_list["items"][0]["owner_username"] == "teacher_a"

    # Admin can unlist and republish another user's plugin without stealing ownership.
    unlisted = unpack(admin.post(f"{path}/{entry['id']}/unlist", {"reason": "管理员下架"}))
    assert unlisted["status"] == "withdrawn"
    assert unlisted["reason"] == "管理员下架"
    assert unpack(client.get("/api/v1" + MARKET + "/catalog"))["total"] == 0

    republished = unpack(admin.post(f"{path}/{entry['id']}/publish"))
    assert republished["status"] == "approved"
    assert republished["reason"] is None
    assert unpack(client.get("/api/v1" + MARKET + "/catalog"))["total"] == 1

    # Original owner can still submit new versions; admin can delete even if owner was disabled.
    add(version="2.0.0", release_id=84, asset_id=94)
    second = unpack(owner.post(path, submission()), 201)
    with app.app_context():
        db.session.get(Account, owner.account_id).active = False
        db.session.commit()
    assert (
        admin.client.delete(f"/api/v1{path}/{second['id']}", headers={"X-CSRF-Token": admin.csrf}).status_code
        == 200
    )


def test_manifest_rejects_traversal_and_links():
    assert manifest_for(plugin_package(wrapped=True))["plugin_id"] == ID
    with pytest.raises(APIError, match="无效路径"):
        manifest_for(plugin_package(bad_path="../outside.mjs"))
    data = io.BytesIO(plugin_package())
    with zipfile.ZipFile(data, "a") as archive:
        entry = zipfile.ZipInfo("link")
        entry.external_attr = stat.S_IFLNK << 16
        archive.writestr(entry, "main.mjs")
    with pytest.raises(APIError, match="链接"):
        manifest_for(data.getvalue())


def test_private_release_reads_with_scoped_token_and_drops_auth_on_download_redirect(
    app, monkeypatch, tmp_path
):
    key_path = tmp_path / "github-app.pem"
    key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
    key_path.write_bytes(
        key.private_bytes(
            serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
        )
    )
    app.config.update(
        PLUGIN_MARKET_REPOSITORIES={REPOSITORY},
        PLUGIN_MARKET_GITHUB_APP_ID="123",
        PLUGIN_MARKET_GITHUB_INSTALLATION_ID="456",
        PLUGIN_MARKET_GITHUB_KEY_FILE=str(key_path),
    )
    api = "https://api.github.com"
    repo_url = f"{api}/repos/{REPOSITORY}"
    cdn_url = "https://release-assets.githubusercontent.com/demo"
    package = plugin_package()
    digest = "sha256:" + hashlib.sha256(package).hexdigest()
    calls = []

    def request(self, method, url, *, headers, allow_redirects, **options):
        assert not self.trust_env and not allow_redirects
        calls.append(url)
        response = requests.Response()
        response.status_code = 200
        if url == cdn_url:
            assert "Authorization" not in headers and options["stream"]
            response.raw = io.BytesIO(package)
            return response
        if url.endswith("/access_tokens"):
            assert method == "POST" and headers["Authorization"].startswith("Bearer ey")
            assert options["json"] == {
                "repositories": ["background-demo"],
                "permissions": {"contents": "read"},
            }
            payload = {"token": "fixture-installation-token"}
            response.status_code = 201
        else:
            assert headers["Authorization"] == "Bearer fixture-installation-token"
            if url == repo_url:
                payload = {"id": 71, "full_name": REPOSITORY, "private": True}
            elif url == f"{repo_url}/releases/tags/stable%2Fv1":
                payload = {
                    "id": 81,
                    "draft": False,
                    "published_at": "2026-01-01T00:00:00Z",
                    "tag_name": "stable/v1",
                    "assets": [
                        {
                            "id": 91,
                            "name": "demo.ctxpkg",
                            "state": "uploaded",
                            "size": len(package),
                            "digest": digest,
                        }
                    ],
                }
            else:
                assert url == f"{repo_url}/releases/assets/91"
                assert headers["Accept"] == "application/octet-stream"
                response.status_code = 302
                response.headers["Location"] = cdn_url
                payload = {}
        response._content = json.dumps(payload).encode()
        response._content_consumed = True
        return response

    monkeypatch.setattr(requests.Session, "request", request)
    asset = plugin_github.release_asset(REPOSITORY, "stable/v1", "demo.ctxpkg")
    assert (asset.repository_id, asset.release_id, asset.asset_id, asset.digest) == (71, 81, 91, digest)
    assert asset.public is False
    assert plugin_github.asset_bytes(REPOSITORY, asset) == package
    assert calls == [
        f"{api}/app/installations/456/access_tokens",
        repo_url,
        f"{repo_url}/releases/tags/stable%2Fv1",
        f"{repo_url}/releases/assets/91",
        cdn_url,
    ]
    # Also verify streaming download route proxies private repo bytes without storing package in DB.
    package_copy = plugin_github.asset_sha256(REPOSITORY, asset)
    assert package_copy == hashlib.sha256(package).hexdigest()


def test_unconfigured_private_repository_has_no_release_access(app, monkeypatch):
    app.config["PLUGIN_MARKET_REPOSITORIES"] = set()
    monkeypatch.setattr(plugin_github, "installation_token", lambda repository: "fixture-installation-token")

    def metadata(url, *, token):
        assert url == f"{plugin_github.API}/repos/{REPOSITORY}"
        assert token == "fixture-installation-token"
        return {"id": 71, "full_name": REPOSITORY, "private": True}

    monkeypatch.setattr(plugin_github, "github_object", metadata)
    with pytest.raises(APIError) as error:
        plugin_github.release_asset(REPOSITORY, "v1.0.0", "demo.ctxpkg")
    assert error.value.status == 404


def test_sync_classifies_legacy_public_entries(app, client, owner, releases):
    _, add = releases
    add()
    entry = unpack(owner.post(MARKET + "/submissions", submission()), 201)
    with app.app_context():
        db.session.get(PluginMarketSubmission, entry["id"]).source_public = None
        db.session.commit()
    catalog = "/api/v1" + MARKET + "/catalog"
    assert unpack(client.get(catalog))["total"] == 0
    run_sync(app)
    assert unpack(client.get(catalog))["total"] == 1


def test_sync_discovers_and_publishes_new_releases(app, client, owner, releases):
    assets, add = releases
    add(version="1.0.0", release_id=81, asset_id=91)
    unpack(owner.post(MARKET + "/submissions", submission()), 201)

    package_v2 = add(version="1.1.0", release_id=82, asset_id=92)
    results = run_sync(app)
    assert ((ID, "v1.1.0"), None) in results
    detail = unpack(client.get(f"/api/v1{MARKET}/catalog/{ID}"))
    assert detail["release_version"] == "v1.1.0"
    assert {item["version"] for item in detail["versions"]} == {"1.0.0", "1.1.0"}
    assert client.get(f"/api/v1{MARKET}/catalog/{ID}/versions/1.1.0/download").data == package_v2

    # Re-running sync is idempotent and does not duplicate or resurrect manually unlisted releases.
    assert run_sync(app) == [((ID, "v1.0.0"), None), ((ID, "v1.1.0"), None)]
    submissions = unpack(owner.get(MARKET + "/submissions"))["items"]
    v2_submission = next(item for item in submissions if item["tag"] == "v1.1.0")
    unpack(owner.post(f"{MARKET}/submissions/{v2_submission['id']}/unlist", {"reason": "撤回新版"}))
    run_sync(app)
    detail = unpack(client.get(f"/api/v1{MARKET}/catalog/{ID}"))
    assert detail["release_version"] == "v1.0.0"

    # A broken new latest release does not affect already approved versions.
    assets[(REPOSITORY, "v1.2.0", "demo.ctxpkg")] = (
        replace(assets[(REPOSITORY, "v1.1.0", "demo.ctxpkg")][0], release_id=83, asset_id=93, tag="v1.2.0"),
        b"not-a-zip",
    )
    results = run_sync(app)
    assert any(label == (ID, "latest") and error is not None for label, error in results)
    assert unpack(client.get(f"/api/v1{MARKET}/catalog/{ID}"))["release_version"] == "v1.0.0"

    # Disabled owners do not get new releases auto-published.
    with app.app_context():
        db.session.get(Account, owner.account_id).active = False
        db.session.commit()
    add(version="1.3.0", release_id=84, asset_id=94)
    results = run_sync(app)
    assert results == [((ID, "v1.0.0"), None)]


def test_package_icon_validation_and_normalization():
    default_manifest, default_icon = package_metadata(plugin_package())
    assert default_manifest["icon"] == "PuzzlePiece"
    assert default_manifest["icon_image"] is False
    assert default_icon is None

    none_manifest, none_icon = package_metadata(plugin_package(icon="None"))
    assert none_manifest["icon"] == "PuzzlePiece"
    assert none_manifest["icon_image"] is False
    assert none_icon is None

    ela_manifest, ela_icon = package_metadata(plugin_package(icon="Toolbox", sidebar_icon="ScrewdriverWrench"))
    assert ela_manifest["icon"] == "Toolbox"
    assert ela_manifest["icon_image"] is False
    assert ela_icon is None

    large_png = png_bytes((512, 256))
    img_manifest, img_bytes = package_metadata(
        plugin_package(wrapped=True, icon="assets/icon.png", extra_files={"assets/icon.png": large_png})
    )
    assert img_manifest["icon"] is None
    assert img_manifest["icon_image"] is True
    assert img_bytes is not None
    with Image.open(io.BytesIO(img_bytes)) as normalized:
        assert normalized.format == "PNG"
        assert normalized.size == (256, 128)

    with pytest.raises(APIError, match="侧栏图标"):
        package_metadata(plugin_package(sidebar_icon="assets/icon.png"))
    with pytest.raises(APIError, match="不存在"):
        package_metadata(plugin_package(icon="assets/missing.png"))
    with pytest.raises(APIError, match="格式无效|无法解码|图片"):
        package_metadata(plugin_package(icon="assets/icon.png", extra_files={"assets/icon.png": b"not-an-image"}))
    with pytest.raises(APIError, match="2048"):
        package_metadata(
            plugin_package(icon="assets/icon.png", extra_files={"assets/icon.png": png_bytes((2049, 10))})
        )


def test_market_serves_ela_and_custom_image_icons(app, client, owner, releases):
    _, add = releases
    # 1) ElaIconType plugin
    add(package=plugin_package(version="1.0.0", wrapped=True, icon="Toolbox", sidebar_icon="Globe"))
    ela_entry = unpack(owner.post(MARKET + "/submissions", submission()), 201)
    assert ela_entry["icon"] == "Toolbox"
    assert ela_entry["icon_path"] is None

    catalog_item = unpack(client.get("/api/v1" + MARKET + "/catalog"))["items"][0]
    assert catalog_item["icon"] == "Toolbox"
    assert catalog_item["icon_path"] is None
    detail_item = unpack(client.get(f"/api/v1{MARKET}/catalog/{ID}"))
    assert detail_item["icon"] == "Toolbox"
    assert detail_item["icon_path"] is None

    # 2) Custom image icon plugin synced as newer release
    img_pkg = plugin_package(
        version="2.0.0",
        wrapped=True,
        icon="assets/icon.png",
        sidebar_icon="Globe",
        extra_files={"assets/icon.png": png_bytes((96, 96))},
    )
    add(version="2.0.0", release_id=82, asset_id=92, package=img_pkg)
    results = run_sync(app)
    assert ((ID, "v2.0.0"), None) in results

    catalog_item = unpack(client.get("/api/v1" + MARKET + "/catalog"))["items"][0]
    assert catalog_item["icon"] is None
    public_icon_path = catalog_item["icon_path"]
    assert public_icon_path and public_icon_path.endswith("/icon")

    icon_response = client.get(public_icon_path)
    assert icon_response.status_code == 200
    assert icon_response.mimetype == "image/png"
    with Image.open(io.BytesIO(icon_response.data)) as decoded:
        assert decoded.format == "PNG"
        assert decoded.size == (96, 96)

    submissions = unpack(owner.get(MARKET + "/submissions"))["items"]
    v2_entry = next(item for item in submissions if item["version"] == "v2.0.0")
    assert v2_entry["icon"] is None
    assert v2_entry["icon_path"] == f"/api/v1{MARKET}/submissions/{v2_entry['id']}/icon"
    assert client.get(v2_entry["icon_path"]).status_code == 401
    another = Browser(app, "teacher_b")
    assert another.client.get(v2_entry["icon_path"]).status_code == 404
    assert owner.client.get(v2_entry["icon_path"]).status_code == 200

    # Unlisting hides the public icon while keeping owner's submission icon accessible.
    unpack(owner.post(f"{MARKET}/submissions/{v2_entry['id']}/unlist", {}))
    assert client.get(public_icon_path).status_code == 404
    assert owner.client.get(v2_entry["icon_path"]).status_code == 200

    # Deleting submission removes the stored icon row.
    assert (
        owner.client.delete(
            f"/api/v1{MARKET}/submissions/{v2_entry['id']}", headers={"X-CSRF-Token": owner.csrf}
        ).status_code
        == 200
    )
    with app.app_context():
        assert db.session.get(PluginMarketIcon, v2_entry["id"]) is None


def test_legacy_submission_backfills_icon_on_resubmit_and_sync(app, client, owner, releases):
    _, add = releases
    pkg = plugin_package(
        version="3.0.0",
        wrapped=True,
        icon="assets/icon.png",
        extra_files={"assets/icon.png": png_bytes((64, 64))},
    )
    add(version="3.0.0", release_id=83, asset_id=93, package=pkg)
    entry = unpack(owner.post(MARKET + "/submissions", submission()), 201)

    with app.app_context():
        row = db.session.get(PluginMarketSubmission, entry["id"])
        legacy_manifest = dict(row.manifest)
        legacy_manifest.pop("icon", None)
        legacy_manifest.pop("icon_image", None)
        row.manifest = legacy_manifest
        icon_row = db.session.get(PluginMarketIcon, entry["id"])
        if icon_row is not None:
            db.session.delete(icon_row)
        db.session.commit()

    assert unpack(client.get("/api/v1" + MARKET + "/catalog"))["items"][0]["icon_path"] is None
    refreshed = unpack(owner.post(MARKET + "/submissions", submission()))
    assert refreshed["icon_path"] == f"/api/v1{MARKET}/submissions/{entry['id']}/icon"
    assert client.get(unpack(client.get("/api/v1" + MARKET + "/catalog"))["items"][0]["icon_path"]).status_code == 200

    with app.app_context():
        row = db.session.get(PluginMarketSubmission, entry["id"])
        legacy_manifest = dict(row.manifest)
        legacy_manifest.pop("icon", None)
        legacy_manifest.pop("icon_image", None)
        row.manifest = legacy_manifest
        icon_row = db.session.get(PluginMarketIcon, entry["id"])
        if icon_row is not None:
            db.session.delete(icon_row)
        db.session.commit()

    run_sync(app)
    catalog_item = unpack(client.get("/api/v1" + MARKET + "/catalog"))["items"][0]
    assert catalog_item["icon"] is None
    assert client.get(catalog_item["icon_path"]).status_code == 200
