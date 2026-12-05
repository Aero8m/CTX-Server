import hashlib
import io
import json
import stat
import zipfile
from dataclasses import replace
from datetime import timedelta

import pytest
import requests
from conftest import Browser, unpack
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from ctx_server import plugin_github
from ctx_server.errors import APIError
from ctx_server.extensions import db
from ctx_server.models import Account, PluginMarketSubmission, PluginMarketVersion, now
from ctx_server.plugin_package import manifest_for

MARKET = "/plugin-market"
ID = "org.classtopland.background-demo"
REPOSITORY = "test-owner/background-demo"


def plugin_package(*, version="1.0.0", bad_path=None, wrapped=False):
    manifest = {
        "manifestVersion": 3,
        "apiVersion": 2,
        "id": ID,
        "name": "后台插件示例",
        "version": version,
        "entry": "main.mjs",
        "permissions": {"notifications": True},
    }
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        prefix = ID + "/" if wrapped else ""
        archive.writestr(prefix + "manifest.json", json.dumps(manifest, ensure_ascii=False))
        archive.writestr(prefix + "main.mjs", "export function activate(ctx) {}")
        if bad_path:
            archive.writestr(bad_path, "input")
    return buffer.getvalue()


@pytest.fixture
def releases(app, monkeypatch):
    assets = {}

    def add(repository=REPOSITORY, version="1.0.0", repository_id=71, release_id=81, asset_id=91):
        package = plugin_package(version=version, wrapped=True)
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

    monkeypatch.setattr(plugin_github, "release_asset", metadata)
    monkeypatch.setattr(plugin_github, "asset_bytes", download)
    return assets, add


def submission(repository=REPOSITORY):
    return {"repository": repository}


def cli(app, *args, exit_code=0):
    result = app.test_cli_runner().invoke(args=["plugin-market", *args])
    assert result.exit_code == exit_code, (result.output, result.exception)
    return result.output


def test_release_submission_review_catalog_and_download(app, client, owner, releases):
    _, add = releases
    package = add()
    path = MARKET + "/submissions"
    assert client.post("/api/v1" + path, json=submission()).status_code == 401
    assert owner.client.post("/api/v1" + path, json=submission()).status_code == 403
    entry = unpack(owner.post(path, submission()), 201)
    assert entry["status"] == "pending"
    assert unpack(owner.post(path, submission()))["id"] == entry["id"]
    assert unpack(owner.get(path))["total"] == 1
    another = Browser(app, "teacher_b")
    assert unpack(another.get(path))["total"] == 0
    catalog = "/api/v1" + MARKET + "/catalog"
    assert unpack(client.get(catalog))["items"] == []
    assert entry["id"] in cli(app, "pending")
    cli(app, "approve", entry["id"])
    assert unpack(owner.get(path))["items"][0]["status"] == "approved"
    assert unpack(client.get(catalog, query_string={"q": "后台"}))["total"] == 1
    assert unpack(client.get(catalog, query_string={"q": "%"}))["total"] == 0
    detail = unpack(client.get(f"{catalog}/{ID}"))
    version = detail["versions"][0]
    assert version["sha256"] == hashlib.sha256(package).hexdigest()
    download = client.get(version["download_path"])
    assert download.data == package
    assert download.mimetype == "application/octet-stream"
    assert download.headers["Content-Disposition"].endswith(f'{ID}-1.0.0.ctxpkg"')

    add("test-owner/other", "2.0.0", repository_id=72, release_id=82, asset_id=92)
    hijack = owner.post(path, submission("test-owner/other"))
    assert hijack.status_code == 409
    assert hijack.json["error"]["code"] == "plugin_id_taken"
    add(version="2.0.0", release_id=83, asset_id=93)
    update = unpack(another.post(path, submission()), 201)
    cli(app, "approve", update["id"])
    assert unpack(client.get(catalog))["total"] == 1
    assert {item["version"] for item in unpack(client.get(f"{catalog}/{ID}"))["versions"]} == {
        "1.0.0",
        "2.0.0",
    }
    cli(app, "unlist", ID, "v2.0.0", "--reason", "下架测试")
    assert unpack(client.get(f"{catalog}/{ID}"))["version"] == "1.0.0"


@pytest.mark.parametrize("change", ["missing", "replaced", "digest"])
def test_sync_withdraws_changed_release(app, client, owner, releases, change):
    assets, add = releases
    add()
    entry = unpack(owner.post(MARKET + "/submissions", submission()), 201)
    cli(app, "approve", entry["id"])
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
    cli(app, "sync")
    assert client.get(path).status_code == 404
    assert unpack(owner.get(MARKET + "/submissions"))["items"][0]["status"] == "withdrawn"


def test_unavailable_source_expires_and_pending_can_be_rejected(app, client, owner, releases, monkeypatch):
    _, add = releases
    add()
    entry = unpack(owner.post(MARKET + "/submissions", submission()), 201)
    cli(app, "approve", entry["id"])
    add(version="2.0.0", release_id=82, asset_id=92)
    second = unpack(owner.post(MARKET + "/submissions", submission()), 201)
    cli(app, "reject", second["id"], "--reason", "示例")
    statuses = {row["version"]: row["status"] for row in unpack(owner.get(MARKET + "/submissions"))["items"]}
    assert statuses == {"v1.0.0": "approved", "v2.0.0": "rejected"}

    def unavailable(*args):
        raise plugin_github.unavailable()

    monkeypatch.setattr(plugin_github, "release_asset", unavailable)
    cli(app, "sync", exit_code=1)
    path = f"/api/v1{MARKET}/catalog/{ID}/versions/1.0.0/download"
    assert client.get(path).status_code == 200
    with app.app_context():
        version = db.session.get(PluginMarketVersion, (ID, "1.0.0"))
        version.verified_at = now() - timedelta(minutes=16)
        db.session.commit()
    assert client.get(path).status_code == 404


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


def test_web_review_is_restricted_to_configured_account(app, client, owner, releases):
    _, add = releases
    add()
    reviewer = Browser(app, "operator")
    app.config["PLUGIN_MARKET_ADMIN_ID"] = reviewer.account_id
    assert unpack(reviewer.get("/auth/me"))["can_review_plugins"] is True
    assert unpack(owner.get("/auth/me"))["can_review_plugins"] is False
    entry = unpack(owner.post(MARKET + "/submissions", submission()), 201)
    reviews = MARKET + "/reviews"
    decision = reviews + "/" + entry["id"]
    assert client.get("/api/v1" + reviews).status_code == 401
    assert owner.get(reviews).status_code == 403
    assert owner.post(decision, {"decision": "approve"}).status_code == 403
    assert reviewer.client.post("/api/v1" + decision, json={"decision": "approve"}).status_code == 403
    item = unpack(reviewer.get(reviews))["items"][0]
    assert item["id"] == entry["id"]
    assert item["release_url"] == "https://github.com/" + REPOSITORY + "/releases/tag/v1.0.0"
    assert item["permissions"] == {"notifications": True}
    assert reviewer.post(decision, {"decision": "reject", "reason": "  "}).status_code == 422
    assert unpack(reviewer.post(decision, {"decision": "approve"}))["status"] == "approved"
    assert unpack(reviewer.get(reviews + "?status=approved"))["total"] == 1
    assert (
        unpack(reviewer.post(decision, {"decision": "unlist", "reason": " 停止维护 "}))["reason"]
        == "停止维护"
    )
    assert unpack(owner.get(MARKET + "/submissions"))["items"][0]["status"] == "withdrawn"
    add(version="2.0.0", release_id=82, asset_id=92)
    another = unpack(owner.post(MARKET + "/submissions", submission()), 201)
    assert (
        unpack(reviewer.post(reviews + "/" + another["id"], {"decision": "reject", "reason": "请修订"}))[
            "status"
        ]
        == "rejected"
    )
    app.config["PLUGIN_MARKET_ADMIN_ID"] = owner.account_id
    assert reviewer.get(reviews).status_code == 403
    assert owner.get(reviews).status_code == 200


def test_bootstrap_creates_login_and_prints_credentials_once(app, client, owner):
    assert not cli(app, "bootstrap-admin")
    app.config["PLUGIN_MARKET_ADMIN_ID"] = owner.account_id
    assert not cli(app, "bootstrap-admin")
    assert unpack(owner.get("/auth/me"))["can_review_plugins"] is True
    new_id = "24" * 16
    app.config["PLUGIN_MARKET_ADMIN_ID"] = new_id
    output = cli(app, "bootstrap-admin")
    assert f"id={new_id}" in output
    _, _, credentials = output.partition(" username=")
    username, _, password = credentials.strip().partition(" initial_password=")
    with app.app_context():
        account = db.session.get(Account, new_id)
        assert account.username == username
        assert account.password_hash != password
    csrf = unpack(client.get("/api/v1/auth/csrf"))["csrf_token"]
    account = unpack(
        client.post(
            "/api/v1/auth/login",
            json={"username": username, "password": password},
            headers={"X-CSRF-Token": csrf},
        )
    )["account"]
    assert account["id"] == new_id
    assert account["can_review_plugins"] is True
    assert not cli(app, "bootstrap-admin")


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
    cli(app, "approve", entry["id"])
    with app.app_context():
        db.session.get(PluginMarketSubmission, entry["id"]).source_public = None
        db.session.commit()
    catalog = "/api/v1" + MARKET + "/catalog"
    assert unpack(client.get(catalog))["total"] == 0
    cli(app, "sync")
    assert unpack(client.get(catalog))["total"] == 1
