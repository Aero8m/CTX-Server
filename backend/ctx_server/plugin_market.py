"""Market submissions and reviewed copies of immutable plugin package bytes."""

import hashlib
import secrets
from datetime import timedelta
from typing import Annotated, Literal
from urllib.parse import quote

from flask import current_app
from pydantic import Field, field_validator, model_validator
from sqlalchemy import func, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import aliased
from werkzeug.security import generate_password_hash

from . import plugin_github as github
from .errors import APIError
from .extensions import db
from .models import Account, PluginMarketPlugin, PluginMarketSubmission, PluginMarketVersion, iso, now
from .plugin_package import manifest_for
from .schemas import Wire

PREFIX = "/plugin-market"
VERIFY_TTL = timedelta(minutes=15)
ReviewStatus = Literal["pending", "approved", "rejected", "withdrawn"]


class PluginMarketSubmit(Wire):
    repository: Annotated[str, Field(pattern=f"^{github.REPOSITORY_PATTERN}$")]

    @field_validator("repository")
    @classmethod
    def valid_repository(cls, value):
        if value.split("/")[1] in (".", ".."):
            raise ValueError("仓库需使用 owner/name 格式")
        return value


class PluginMarketSubmissionView(Wire):
    id: str
    repository: str
    tag: str
    asset: str
    plugin_id: str
    version: str
    name: str
    status: ReviewStatus
    reason: str | None
    created_at: str


class PluginMarketListing(Wire):
    plugin_id: str
    name: str
    version: str
    release_version: str
    author: str
    description: str


class PluginMarketDownload(Wire):
    version: str
    size: int
    sha256: str
    download_path: str
    published_at: str


class PluginMarketReleaseDownload(PluginMarketDownload):
    id: str
    package_version: str


class PluginMarketDetail(PluginMarketListing):
    permissions: dict
    manifest_version: Literal[3]
    api_version: Literal[2]
    versions: list[PluginMarketDownload]
    releases: list[PluginMarketReleaseDownload]


class PluginMarketCatalogView(Wire):
    items: list[PluginMarketListing]
    total: int
    page: int
    page_size: int


class PluginMarketSubmissionsView(Wire):
    items: list[PluginMarketSubmissionView]
    total: int
    page: int
    page_size: int


class PluginMarketReview(Wire):
    decision: Literal["approve", "reject", "unlist"]
    reason: Annotated[str, Field(max_length=500)] = ""

    @model_validator(mode="after")
    def require_reason(self):
        self.reason = self.reason.strip()
        if self.decision != "approve" and not self.reason:
            raise ValueError("请填写拒绝或下架原因")
        return self


class PluginMarketReviewView(PluginMarketSubmissionView):
    release_url: str
    sha256: str
    permissions: dict


class PluginMarketReviewsView(PluginMarketSubmissionsView):
    items: list[PluginMarketReviewView]


def can_review(account):
    return account.active and account.id == current_app.config["PLUGIN_MARKET_ADMIN_ID"]


def require_reviewer(account):
    if not can_review(account):
        raise APIError("plugin_market_review_forbidden", "没有插件市场审核权限", 403)


def bootstrap_admin():
    account_id = current_app.config["PLUGIN_MARKET_ADMIN_ID"]
    if not account_id or db.session.get(Account, account_id):
        return
    username = "market_admin_" + secrets.token_hex(8)
    password = secrets.token_urlsafe(24)
    db.session.add(
        Account(
            id=account_id, username=username, password_hash=generate_password_hash(password, method="scrypt")
        )
    )
    try:
        db.session.commit()
    except IntegrityError:
        db.session.rollback()
        # Another startup may have created the same configured account.
        if not db.session.get(Account, account_id):
            raise
        return
    print(
        f"Plugin market admin created: id={account_id} username={username} initial_password={password}",
        flush=True,
    )


def review_queue(status):
    if status not in ("pending", "approved", "rejected", "withdrawn"):
        raise APIError("validation_error", "审核状态无效", 422)
    return (
        select(PluginMarketSubmission)
        .where(PluginMarketSubmission.status == status)
        .order_by(PluginMarketSubmission.created_at.desc(), PluginMarketSubmission.id.desc())
    )


def review_view(entry):
    return {
        **submission_view(entry),
        "release_url": f"https://github.com/{entry.repository}/releases/tag/{quote(entry.tag, safe='')}",
        "sha256": entry.sha256,
        "permissions": entry.manifest["permissions"],
    }


def moderate(submission_id, review):
    if review.decision == "approve":
        approve(submission_id)
    elif review.decision == "reject":
        reject(submission_id, review.reason)
    else:
        version = db.session.scalar(
            select(PluginMarketVersion).where(PluginMarketVersion.submission_id == submission_id)
        )
        if not version:
            raise not_visible()
        withdraw_version(version.plugin_id, version.version, review.reason)
    return db.session.get(PluginMarketSubmission, submission_id)


def submission_view(entry):
    return {
        "id": entry.id,
        "repository": entry.repository,
        "tag": entry.tag,
        "asset": entry.asset,
        "plugin_id": entry.plugin_id,
        "version": entry.tag,
        "name": entry.manifest["name"],
        "status": entry.status,
        "reason": entry.reason,
        "created_at": iso(entry.created_at),
    }


def listing(entry):
    return {
        "plugin_id": entry.plugin_id,
        "version": entry.version,
        "release_version": entry.tag,
        "author": entry.repository.split("/", 1)[0],
        "name": entry.manifest["name"],
        "description": entry.manifest["description"][:500],
    }


def not_visible():
    return APIError("plugin_market_not_found", "插件或版本当前不可下载", 404)


def visible(version=PluginMarketVersion):
    return (
        version.active.is_(True),
        version.verified_at >= now() - VERIFY_TTL,
        PluginMarketSubmission.source_public.is_(True)
        | func.lower(PluginMarketSubmission.repository).in_(github.private_repositories()),
    )


def catalog(query):
    newer = aliased(PluginMarketVersion)
    latest = (
        select(newer.version)
        .join(PluginMarketSubmission, PluginMarketSubmission.id == newer.submission_id)
        .where(
            newer.plugin_id == PluginMarketVersion.plugin_id,
            *visible(newer),
        )
        .order_by(newer.published_at.desc(), newer.version.desc())
        .limit(1)
        .correlate(PluginMarketVersion)
        .scalar_subquery()
    )
    stmt = (
        select(PluginMarketSubmission)
        .join(PluginMarketVersion, PluginMarketVersion.submission_id == PluginMarketSubmission.id)
        .where(
            *visible(),
            PluginMarketVersion.version == latest,
        )
        .order_by(PluginMarketVersion.published_at.desc(), PluginMarketVersion.plugin_id)
    )
    if query:
        name = PluginMarketSubmission.manifest["name"].as_string()
        stmt = stmt.where(
            name.icontains(query, autoescape=True)
            | PluginMarketSubmission.plugin_id.icontains(query, autoescape=True)
        )
    return stmt


def detail(plugin_id):
    rows = db.session.execute(
        select(PluginMarketVersion, PluginMarketSubmission)
        .join(PluginMarketSubmission)
        .where(
            PluginMarketVersion.plugin_id == plugin_id,
            *visible(),
        )
        .order_by(PluginMarketVersion.published_at.desc(), PluginMarketVersion.version.desc())
    ).all()
    if not rows:
        raise not_visible()
    entry = rows[0][1]
    versions, releases = [], []
    base_path = f"/api/v1{PREFIX}/catalog/{plugin_id}"
    for version, submission in rows:
        package = {
            "size": submission.size,
            "sha256": submission.sha256,
            "published_at": iso(version.published_at),
        }
        # Older clients use manifest versions both as URLs and for install-time checks.
        if version.version == submission.version:
            versions.append(
                {
                    **package,
                    "version": version.version,
                    "download_path": f"{base_path}/versions/{version.version}/download",
                }
            )
        releases.append(
            {
                **package,
                "id": submission.id,
                "version": submission.tag,
                "package_version": submission.version,
                "download_path": f"{base_path}/releases/{submission.id}/download",
            }
        )
    return {
        **listing(entry),
        "description": entry.manifest["description"],
        "permissions": entry.manifest["permissions"],
        "manifest_version": 3,
        "api_version": 2,
        "versions": versions,
        "releases": releases,
    }


def download(plugin_id, version):
    package = db.session.scalar(
        select(PluginMarketVersion.package)
        .join(PluginMarketSubmission)
        .where(
            PluginMarketVersion.plugin_id == plugin_id,
            PluginMarketVersion.version == version,
            PluginMarketSubmission.version == version,
            *visible(),
        )
    )
    if not package:
        raise not_visible()
    return package


def download_release(plugin_id, submission_id):
    row = db.session.execute(
        select(PluginMarketVersion.package, PluginMarketSubmission.version)
        .join(PluginMarketSubmission)
        .where(
            PluginMarketVersion.plugin_id == plugin_id,
            PluginMarketVersion.submission_id == submission_id,
            *visible(),
        )
    ).one_or_none()
    if not row or not row.package:
        raise not_visible()
    return row.package, row.version


def package_hash(repository, asset):
    package = github.asset_bytes(repository, asset)
    sha256 = hashlib.sha256(package).hexdigest()
    if asset.digest is not None and asset.digest != f"sha256:{sha256}":
        raise changed()
    return package, sha256


def changed():
    return APIError("release_asset_changed", "Release 附件已变更，请提交新的 Release 版本", 409)


def check_ownership(plugin_id, repository_id, *, lock=False):
    owner = db.session.get(PluginMarketPlugin, plugin_id, with_for_update=lock)
    if owner is not None and owner.repository_id != repository_id:
        raise APIError("plugin_id_taken", "插件 ID 已绑定其他仓库", 409)
    registered_id = db.session.scalar(
        select(PluginMarketPlugin.id).where(PluginMarketPlugin.repository_id == repository_id)
    )
    if registered_id is not None and registered_id != plugin_id:
        raise APIError("plugin_repository_taken", "GitHub 仓库已绑定其他插件 ID", 409)
    return owner


def check_release_version(plugin_id, tag):
    existing = db.session.scalar(
        select(PluginMarketVersion.version)
        .join(PluginMarketSubmission)
        .where(PluginMarketVersion.plugin_id == plugin_id, PluginMarketSubmission.tag == tag)
        .limit(1)
    )
    if existing is not None:
        raise APIError(
            "plugin_version_exists", "此 GitHub Release 版本已审核发布，请创建带新标签的 Release", 409
        )


def submit_release(account_id, payload):
    repository = payload.repository.lower()
    asset = github.release_asset(repository)
    existing = select(PluginMarketSubmission).where(
        PluginMarketSubmission.account_id == account_id,
        PluginMarketSubmission.repository_id == asset.repository_id,
        PluginMarketSubmission.asset_id == asset.asset_id,
    )
    entry = db.session.scalar(existing)
    if entry:
        check_asset(entry, asset)
        entry.repository = asset.repository
        return entry, False
    package, sha256 = package_hash(repository, asset)
    manifest = manifest_for(package)
    plugin_id, version = manifest["plugin_id"], manifest["version"]
    check_ownership(plugin_id, asset.repository_id)
    check_release_version(plugin_id, asset.tag)
    entry = PluginMarketSubmission(
        account_id=account_id,
        repository=asset.repository,
        repository_id=asset.repository_id,
        source_public=asset.public,
        release_id=asset.release_id,
        asset_id=asset.asset_id,
        tag=asset.tag,
        asset=asset.name,
        plugin_id=plugin_id,
        version=version,
        manifest=manifest,
        size=asset.size,
        sha256=sha256,
    )
    try:
        with db.session.begin_nested():
            db.session.add(entry)
            db.session.flush()
    except IntegrityError:
        entry = db.session.scalar(existing)
        if not entry:
            raise
        check_asset(entry, asset)
        return entry, False
    return entry, True


def check_asset(entry, asset):
    if (entry.repository_id, entry.release_id, entry.asset_id, entry.size, entry.tag, entry.asset) != (
        asset.repository_id,
        asset.release_id,
        asset.asset_id,
        asset.size,
        asset.tag,
        asset.name,
    ) or asset.digest not in (None, f"sha256:{entry.sha256}"):
        raise changed()


def refresh_asset(entry):
    asset = github.release_asset(entry.repository, entry.tag, entry.asset)
    check_asset(entry, asset)
    return asset


def pending(submission_id, *, lock=False):
    stmt = select(PluginMarketSubmission).where(PluginMarketSubmission.id == submission_id)
    if lock:
        stmt = stmt.with_for_update().execution_options(populate_existing=True)
    entry = db.session.scalar(stmt)
    if not entry:
        raise APIError("not_found", "找不到投稿", 404)
    if entry.status != "pending":
        raise APIError("plugin_submission_reviewed", "此投稿已处理", 409)
    return entry


def approve(submission_id):
    entry = pending(submission_id)
    asset = refresh_asset(entry)
    package, sha256 = package_hash(entry.repository, asset)
    if sha256 != entry.sha256:
        raise changed()
    entry = pending(submission_id, lock=True)
    owner = check_ownership(entry.plugin_id, entry.repository_id, lock=True)
    check_release_version(entry.plugin_id, entry.tag)
    if owner is None:
        db.session.add(PluginMarketPlugin(id=entry.plugin_id, repository_id=entry.repository_id))
        db.session.flush()
    version_key = entry.version
    if db.session.get(PluginMarketVersion, (entry.plugin_id, version_key)):
        version_key = "release-" + hashlib.sha256(entry.tag.encode()).hexdigest()
    db.session.add(
        PluginMarketVersion(
            plugin_id=entry.plugin_id, version=version_key, submission_id=entry.id, package=package
        )
    )
    entry.status = "approved"
    entry.repository = asset.repository
    entry.source_public = asset.public
    db.session.commit()


def reject(submission_id, reason):
    entry = pending(submission_id, lock=True)
    entry.status, entry.reason = "rejected", reason
    db.session.commit()


def unlist(plugin_id, version, reason):
    key = db.session.scalar(
        select(PluginMarketVersion.version)
        .join(PluginMarketSubmission)
        .where(PluginMarketVersion.plugin_id == plugin_id, PluginMarketSubmission.tag == version)
        .order_by(PluginMarketVersion.published_at.desc(), PluginMarketVersion.version.desc())
        .limit(1)
    )
    withdraw_version(plugin_id, key if key is not None else version, reason)


def withdraw_version(plugin_id, version_key, reason):
    row = db.session.get(PluginMarketVersion, (plugin_id, version_key), with_for_update=True)
    if not row:
        raise not_visible()
    if row.active:
        entry = db.session.get(PluginMarketSubmission, row.submission_id)
        row.active, row.package = False, None
        entry.status, entry.reason = "withdrawn", reason
    db.session.commit()


def sync_versions():
    entries = db.session.execute(
        select(PluginMarketVersion.plugin_id, PluginMarketVersion.version, PluginMarketVersion.submission_id)
        .where(PluginMarketVersion.active.is_(True))
        .order_by(PluginMarketVersion.verified_at)
    ).all()
    db.session.rollback()
    for plugin_id, version_key, submission_id in entries:
        entry = db.session.get(PluginMarketSubmission, submission_id)
        if entry.status != "approved":
            db.session.rollback()
            continue
        key = plugin_id, version_key
        label = plugin_id, entry.tag
        try:
            asset = refresh_asset(entry)
            if asset.digest is None and package_hash(entry.repository, asset)[1] != entry.sha256:
                raise changed()
        except APIError as error:
            if error.status in (404, 409, 422):
                withdraw_version(*key, error.message)
            else:
                db.session.rollback()
            yield label, error
            continue
        row = db.session.get(PluginMarketVersion, key, with_for_update=True)
        if row.active:
            row.verified_at = now()
            entry.repository = asset.repository
            entry.source_public = asset.public
        db.session.commit()
        yield label, None
