"""Read a nominated Release and its package from GitHub's REST API."""

import base64
import hashlib
import io
import json
import time
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import quote, urlsplit

import requests
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import padding, rsa
from flask import current_app

from .errors import APIError
from .plugin_package import MAX_PACKAGE

API = "https://api.github.com"
ASSET_HOSTS = {
    "release-assets.githubusercontent.com",
    "objects.githubusercontent.com",
    "github-releases.githubusercontent.com",
}
REPOSITORY_PATTERN = r"[A-Za-z0-9][A-Za-z0-9-]{0,38}/[A-Za-z0-9_.-]{1,100}"


def unavailable():
    return APIError("github_unavailable", "暂时无法读取 GitHub Release，请稍后重试", 503)


def missing():
    return APIError("github_release_unavailable", "Release 或指定附件不存在、未发布或已撤回", 404)


@contextmanager
def github_request(method, url, *, token="", accept="application/vnd.github+json", **options):
    headers = {"Accept": accept, "X-GitHub-Api-Version": "2026-03-10", "User-Agent": "CTX-Server"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    try:
        with requests.Session() as session:
            session.trust_env = (
                False  # Do not send local netrc credentials or follow user-configured proxies.
            )
            with session.request(
                method, url, headers=headers, allow_redirects=False, timeout=(3, 5), **options
            ) as response:
                yield response
    except requests.RequestException as error:
        raise unavailable() from error


def github_object(url, *, token="", payload=None):
    with github_request("GET" if payload is None else "POST", url, token=token, json=payload) as response:
        if response.status_code == 404:
            raise missing()
        if response.status_code not in (200, 201):
            raise unavailable()
        try:
            obj = response.json()
        except ValueError as error:
            raise unavailable() from error
        if not isinstance(obj, dict):
            raise unavailable()
        return obj


def base64url(value):
    return base64.urlsafe_b64encode(value).rstrip(b"=")


def private_repositories():
    return current_app.config["PLUGIN_MARKET_REPOSITORIES"]


def installation_token(repository=None):
    app_id = current_app.config["PLUGIN_MARKET_GITHUB_APP_ID"]
    installation = current_app.config["PLUGIN_MARKET_GITHUB_INSTALLATION_ID"]
    key_file = current_app.config["PLUGIN_MARKET_GITHUB_KEY_FILE"]
    if not (app_id or installation or key_file):
        return ""
    if not (app_id.isdecimal() and installation.isdecimal() and key_file):
        raise unavailable()
    cached = current_app.extensions.setdefault("plugin_market_github_tokens", {})
    now = int(time.time())
    if repository in cached and cached[repository][0] > now:
        return cached[repository][1]
    try:
        key = serialization.load_pem_private_key(Path(key_file).read_bytes(), password=None)
        if not isinstance(key, rsa.RSAPrivateKey):
            raise ValueError("GitHub App key is not RSA")
        claims = json.dumps({"iat": now - 60, "exp": now + 540, "iss": app_id}).encode()
        message = base64url(b'{"alg":"RS256","typ":"JWT"}') + b"." + base64url(claims)
        signature = key.sign(message, padding.PKCS1v15(), hashes.SHA256())
    except (OSError, ValueError, TypeError) as error:
        raise unavailable() from error
    jwt = (message + b"." + base64url(signature)).decode("ascii")
    scope = {"permissions": {"contents": "read"}}
    if repository:
        scope["repositories"] = [repository.split("/")[1]]
    try:
        auth = github_object(
            f"{API}/app/installations/{installation}/access_tokens",
            token=jwt,
            payload=scope,
        )
    except APIError as error:
        raise unavailable() from error
    token = auth.get("token")
    if not isinstance(token, str) or not token:
        raise unavailable()
    cached[repository] = (now + 50 * 60, token)
    return token


@dataclass(frozen=True)
class ReleaseAsset:
    repository_id: int
    release_id: int
    asset_id: int
    size: int
    digest: str | None
    public: bool
    repository: str
    tag: str
    name: str


def release_asset(repository, tag=None, asset_name=None):
    repository = repository.lower()
    repo_url = f"{API}/repos/{repository}"
    configured = repository in private_repositories()
    try:
        token = installation_token(repository if configured else None)
    except APIError as error:
        # App configuration only gates access to private repositories.
        token = ""
        try:
            repo = github_object(repo_url)
        except APIError as lookup_error:
            if configured:
                raise error from lookup_error
            raise
    else:
        repo = github_object(repo_url, token=token)
    canonical_repository = repo.get("full_name")
    if not isinstance(canonical_repository, str) or canonical_repository.lower() != repository:
        raise missing()
    private = repo.get("private")
    if not isinstance(private, bool):
        raise unavailable()
    if private and not (configured and token):
        raise missing()
    release_path = "latest" if tag is None else f"tags/{quote(tag, safe='')}"
    release = github_object(f"{repo_url}/releases/{release_path}", token=token)
    release_tag = release.get("tag_name")
    if (
        release.get("draft") is not False
        or not release.get("published_at")
        or not isinstance(release_tag, str)
        or not 1 <= len(release_tag) <= 255
        or (tag is None and release.get("prerelease") is True)
        or (tag is not None and release_tag != tag)
    ):
        raise missing()
    assets = release.get("assets")
    if not isinstance(assets, list):
        raise unavailable()
    asset = next(
        (
            item
            for item in assets
            if isinstance(item, dict)
            and item.get("state") == "uploaded"
            and isinstance(item.get("name"), str)
            and item["name"].lower().endswith(".ctxpkg")
            and (asset_name is None or item["name"] == asset_name)
        ),
        None,
    )
    if asset is None:
        if asset_name is None:
            raise APIError("plugin_release_missing_package", "最新 GitHub Release 没有 .ctxpkg 附件", 422)
        raise missing()
    if len(asset["name"]) > 255:
        raise APIError("invalid_plugin_package", "插件包附件名过长", 422)
    ids = repo.get("id"), release.get("id"), asset.get("id")
    size = asset.get("size")
    if any(type(value) is not int or not 0 < value < 2**63 for value in ids) or type(size) is not int:
        raise unavailable()
    if not 0 < size <= MAX_PACKAGE:
        raise APIError("invalid_plugin_package", "插件包为空或超过 32 MiB", 422)
    digest = asset.get("digest")
    if digest is not None and not isinstance(digest, str):
        raise unavailable()
    return ReleaseAsset(*ids, size, digest, not private, canonical_repository, release_tag, asset["name"])


def open_asset_stream(repository, asset_id, *, public, expected_size, expected_sha256=None, timeout_seconds=120):
    url = f"{API}/repos/{repository}/releases/assets/{asset_id}"
    # Public packages stay accessible through GitHub's anonymous download endpoint.
    token = ""
    if not public:
        repository = repository.lower()
        if repository not in private_repositories():
            raise missing()
        token = installation_token(repository)
    headers = {"Accept": "application/octet-stream", "X-GitHub-Api-Version": "2026-03-10", "User-Agent": "CTX-Server"}
    session = requests.Session()
    session.trust_env = (
        False  # Do not send local netrc credentials or follow user-configured proxies.
    )
    response = None
    start = time.monotonic()
    try:
        for hop in range(2):
            req_headers = {**headers, "Authorization": f"Bearer {token}"} if token else headers
            response = session.request(
                "GET", url, headers=req_headers, allow_redirects=False, timeout=(3, 10), stream=True
            )
            if response.status_code == 404:
                raise missing()
            if response.status_code in (301, 302, 303, 307, 308) and hop == 0:
                url = response.headers.get("Location", "")
                response.close()
                response = None
                try:
                    parsed = urlsplit(url)
                    if (
                        parsed.scheme != "https"
                        or parsed.hostname not in ASSET_HOSTS
                        or parsed.username is not None
                        or parsed.password is not None
                        or parsed.port not in (None, 443)
                    ):
                        raise unavailable()
                except ValueError as error:
                    raise unavailable() from error
                token = ""
                continue
            if response.status_code != 200:
                raise unavailable()
            declared_length = response.headers.get("Content-Length")
            if declared_length is not None:
                try:
                    if int(declared_length) != expected_size:
                        raise APIError("release_asset_changed", "插件包与 Release 声明的大小不符", 409)
                except ValueError as error:
                    raise unavailable() from error
            break
        else:
            raise unavailable()
    except requests.RequestException as error:
        if response is not None:
            response.close()
        session.close()
        raise unavailable() from error
    except BaseException:
        if response is not None:
            response.close()
        session.close()
        raise

    def chunks():
        received = 0
        hasher = hashlib.sha256()
        pending = None
        try:
            for chunk in response.iter_content(64 * 1024):
                if not chunk:
                    continue
                if time.monotonic() - start > timeout_seconds:
                    raise unavailable()
                if received + len(chunk) > expected_size:
                    raise APIError("release_asset_changed", "插件包与 Release 声明的大小不符", 409)
                received += len(chunk)
                hasher.update(chunk)
                if pending is not None:
                    yield pending
                pending = chunk
            if received != expected_size:
                raise APIError("release_asset_changed", "插件包与 Release 声明的大小不符", 409)
            if expected_sha256 is not None and hasher.hexdigest() != expected_sha256:
                raise APIError("release_asset_changed", "Release 附件已变更，请提交新的 Release 版本", 409)
            if pending is not None:
                yield pending
        except requests.RequestException as error:
            raise unavailable() from error
        finally:
            response.close()
            session.close()

    return chunks()


def asset_bytes(repository, asset):
    chunks = open_asset_stream(
        repository,
        asset.asset_id,
        public=asset.public,
        expected_size=asset.size,
        timeout_seconds=15,
    )
    content = io.BytesIO()
    try:
        for chunk in chunks:
            content.write(chunk)
    finally:
        close = getattr(chunks, "close", None)
        if close is not None:
            close()
    return content.getvalue()


def asset_sha256(repository, asset):
    chunks = open_asset_stream(
        repository,
        asset.asset_id,
        public=asset.public,
        expected_size=asset.size,
        timeout_seconds=15,
    )
    hasher = hashlib.sha256()
    try:
        for chunk in chunks:
            hasher.update(chunk)
    finally:
        close = getattr(chunks, "close", None)
        if close is not None:
            close()
    return hasher.hexdigest()
