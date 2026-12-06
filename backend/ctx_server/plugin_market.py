"""Market submissions and metadata for reverse-proxied plugin packages."""

import hashlib
import threading
from datetime import timedelta
from typing import Annotated, Literal
from urllib.parse import quote

from flask import current_app
from pydantic import Field, field_validator
from sqlalchemy import func, select, update
from sqlalchemy.dialects.mysql import insert as mysql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import aliased

from . import plugin_github as github
from .errors import APIError
from .extensions import db
from .models import (
    Account,
    PluginMarketIcon,
    PluginMarketPlugin,
    PluginMarketSubmission,
    PluginMarketVersion,
    RateBucket,
    iso,
    now,
)
from .plugin_package import package_metadata
from .schemas import Wire
from .security import lock_account

PREFIX = "/plugin-market"
SYNC_LEASE_KEY = "plugin_market_sync_lease"
SubmissionStatus = Literal["approved", "withdrawn"]
_sync_lock = threading.Lock()


class PluginMarketSubmit(Wire):
    repository: Annotated[str, Field(pattern=f"^{github.REPOSITORY_PATTERN}$")]

    @field_validator("repository")
    @classmethod
    def valid_repository(cls, value):
        if value.split("/")[1] in (".", ".."):
            raise ValueError("仓库需使用 owner/name 格式")
        return value


class PluginMarketUnlist(Wire):
    reason: Annotated[str, Field(max_length=500)] = ""

    @field_validator("reason")
    @classmethod
    def strip_reason(cls, value):
        return value.strip()


class PluginMarketSubmissionView(Wire):
    id: str
    repository: str
    tag: str
    asset: str
    plugin_id: str
    version: str
    name: str
    icon: str | None = None
    icon_path: str | None = None
    status: SubmissionStatus
    reason: str | None
    release_url: str
    sha256: str
    permissions: dict
    created_at: str
    owner_username: str | None = None


class PluginMarketListing(Wire):
    plugin_id: str
    name: str
    version: str
    release_version: str
    author: str
    description: str
    icon: str | None = None
    icon_path: str | None = None


class PluginMarketDownload(Wire):
    version: str
    size: int
    sha256: str
    download_path: str
    published_at: str


class MarketComponent(Wire):
    id: str
    name: str
    preview_text: str


class PluginMarketReleaseDownload(PluginMarketDownload):
    id: str
    package_version: str
    course_bar_components: list[MarketComponent] | None = None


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


def _icon_fields(entry, *, public):
    manifest = entry.manifest or {}
    if manifest.get("icon_image"):
        path = (
            f"/api/v1{PREFIX}/catalog/{entry.plugin_id}/releases/{entry.id}/icon"
            if public
            else f"/api/v1{PREFIX}/submissions/{entry.id}/icon"
        )
        return {"icon": None, "icon_path": path}
    return {"icon": manifest.get("icon") or "PuzzlePiece", "icon_path": None}


def submission_view(entry):
    return {
        "id": entry.id,
        "repository": entry.repository,
        "tag": entry.tag,
        "asset": entry.asset,
        "plugin_id": entry.plugin_id,
        "version": entry.tag,
        "name": entry.manifest["name"],
        **_icon_fields(entry, public=False),
        "status": entry.status,
        "reason": entry.reason,
        "release_url": f"https://github.com/{entry.repository}/releases/tag/{quote(entry.tag, safe='')}",
        "sha256": entry.sha256,
        "permissions": entry.manifest["permissions"],
        "created_at": iso(entry.created_at),
        "owner_username": entry.account.username if entry.account else None,
    }


def is_admin(account):
    admin_id = current_app.config.get("PLUGIN_MARKET_ADMIN_ID", "")
    return bool(admin_id and account and account.active and account.id == admin_id)


def submissions_query(account):
    stmt = select(PluginMarketSubmission)
    if not is_admin(account):
        stmt = stmt.where(PluginMarketSubmission.account_id == account.id)
    return stmt.order_by(PluginMarketSubmission.created_at.desc(), PluginMarketSubmission.id.desc())


def managed_submission(account, submission_id, *, lock=False):
    stmt = select(PluginMarketSubmission).where(PluginMarketSubmission.id == submission_id)
    if not is_admin(account):
        stmt = stmt.where(PluginMarketSubmission.account_id == account.id)
    if lock:
        stmt = stmt.with_for_update()
    entry = db.session.scalar(stmt)
    if not entry:
        raise APIError("not_found", "对象不存在", 404)
    return entry


def _lock_actor_and_owner(actor_id, owner_id):
    for target_id in sorted({actor_id, owner_id}):
        if target_id == actor_id:
            lock_account(actor_id)
        else:
            db.session.scalar(
                select(Account)
                .where(Account.id == target_id)
                .execution_options(populate_existing=True)
                .with_for_update()
            )


def listing(entry):
    return {
        "plugin_id": entry.plugin_id,
        "version": entry.version,
        "release_version": entry.tag,
        "author": entry.repository.split("/", 1)[0],
        "name": entry.manifest["name"],
        "description": entry.manifest["description"][:500],
        **_icon_fields(entry, public=True),
    }


def not_visible():
    return APIError("plugin_market_not_found", "插件或版本当前不可下载", 404)


def visible(version=PluginMarketVersion):
    return (
        version.active.is_(True),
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
                "course_bar_components": submission.manifest.get("course_bar_components"),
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


def install_release(plugin_id, release_id):
    row = db.session.execute(
        select(PluginMarketSubmission, PluginMarketVersion)
        .join(PluginMarketVersion)
        .where(PluginMarketVersion.plugin_id == plugin_id,
               PluginMarketVersion.submission_id == release_id, *visible())
        .limit(1)
    ).first()
    if not row:
        raise not_visible()
    entry, version = row
    return {
        "id": entry.id, "version": entry.tag, "package_version": entry.version,
        "size": entry.size, "sha256": entry.sha256, "published_at": iso(version.published_at),
        "download_path": f"/api/v1{PREFIX}/catalog/{plugin_id}/releases/{entry.id}/download",
    }


def _download_target(plugin_id, *criteria):
    row = db.session.execute(
        select(
            PluginMarketSubmission.repository,
            PluginMarketSubmission.asset_id,
            PluginMarketSubmission.source_public,
            PluginMarketSubmission.size,
            PluginMarketSubmission.sha256,
            PluginMarketSubmission.version,
            PluginMarketVersion.version.label("version_key"),
        )
        .join(PluginMarketVersion, PluginMarketVersion.submission_id == PluginMarketSubmission.id)
        .where(PluginMarketVersion.plugin_id == plugin_id, *criteria, *visible())
    ).one_or_none()
    if not row:
        raise not_visible()
    return row


def _open_download_stream(plugin_id, target):
    try:
        chunks = github.open_asset_stream(
            target.repository,
            target.asset_id,
            public=bool(target.source_public),
            expected_size=target.size,
            expected_sha256=target.sha256,
        )
    except APIError as error:
        if error.status in (404, 409):
            withdraw_version(plugin_id, target.version_key, error.message)
        raise
    return chunks, target.version, target.size


def download(plugin_id, version):
    target = _download_target(
        plugin_id,
        PluginMarketVersion.version == version,
        PluginMarketSubmission.version == version,
    )
    chunks, _, size = _open_download_stream(plugin_id, target)
    return chunks, size


def download_release(plugin_id, submission_id):
    target = _download_target(plugin_id, PluginMarketVersion.submission_id == submission_id)
    return _open_download_stream(plugin_id, target)


def release_icon(plugin_id, submission_id):
    data = db.session.scalar(
        select(PluginMarketIcon.data)
        .join(PluginMarketSubmission, PluginMarketSubmission.id == PluginMarketIcon.submission_id)
        .join(PluginMarketVersion, PluginMarketVersion.submission_id == PluginMarketSubmission.id)
        .where(
            PluginMarketVersion.plugin_id == plugin_id,
            PluginMarketVersion.submission_id == submission_id,
            *visible(),
        )
    )
    if data is None:
        raise not_visible()
    return data


def submission_icon(account, submission_id):
    entry = managed_submission(account, submission_id)
    data = db.session.scalar(
        select(PluginMarketIcon.data).where(PluginMarketIcon.submission_id == entry.id)
    )
    if data is None:
        raise APIError("not_found", "对象不存在", 404)
    return data


def package_hash(repository, asset):
    package = github.asset_bytes(repository, asset)
    sha256 = hashlib.sha256(package).hexdigest()
    if asset.digest is not None and asset.digest != f"sha256:{sha256}":
        raise changed()
    return package, sha256


def changed():
    return APIError("release_asset_changed", "Release 附件已变更，请提交新的 Release 版本", 409)


def check_ownership(plugin_id, repository_id, account_id=None, *, lock=False):
    owner = db.session.get(PluginMarketPlugin, plugin_id, with_for_update=lock)
    if owner is not None and owner.repository_id != repository_id:
        raise APIError("plugin_id_taken", "插件 ID 已绑定其他仓库", 409)
    registered_id = db.session.scalar(
        select(PluginMarketPlugin.id).where(PluginMarketPlugin.repository_id == repository_id)
    )
    if registered_id is not None and registered_id != plugin_id:
        raise APIError("plugin_repository_taken", "GitHub 仓库已绑定其他插件 ID", 409)
    if account_id is not None:
        other_account = db.session.scalar(
            select(PluginMarketSubmission.account_id)
            .where(
                (PluginMarketSubmission.plugin_id == plugin_id)
                | (PluginMarketSubmission.repository_id == repository_id),
                PluginMarketSubmission.account_id != account_id,
                PluginMarketSubmission.status != "rejected",
            )
            .limit(1)
        )
        if other_account is not None:
            raise APIError("plugin_owner_conflict", "此插件或仓库已由其他账号发布", 409)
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
            "plugin_version_exists",
            "此 GitHub Release 版本已发布，请创建带新标签的 Release，或先删除已有同名版本",
            409,
        )


def _ensure_active_version(entry, owner):
    if owner is None:
        db.session.add(PluginMarketPlugin(id=entry.plugin_id, repository_id=entry.repository_id))
        db.session.flush()
    version = db.session.scalar(
        select(PluginMarketVersion)
        .where(PluginMarketVersion.submission_id == entry.id)
        .with_for_update()
    )
    if version is None:
        check_release_version(entry.plugin_id, entry.tag)
        version_key = entry.version
        if db.session.get(PluginMarketVersion, (entry.plugin_id, version_key)):
            version_key = "release-" + hashlib.sha256(entry.tag.encode()).hexdigest()
        db.session.add(
            PluginMarketVersion(plugin_id=entry.plugin_id, version=version_key, submission_id=entry.id)
        )
    else:
        version.active = True
        version.verified_at = now()


def _backfill_manifest_icon(entry, asset, *, package=None):
    if "icon" in (entry.manifest or {}):
        return
    if package is None:
        package, sha256 = package_hash(entry.repository, asset)
        if sha256 != entry.sha256:
            raise changed()
    manifest, icon_png = package_metadata(package)
    entry.manifest = manifest
    if icon_png is not None and db.session.get(PluginMarketIcon, entry.id) is None:
        db.session.add(PluginMarketIcon(submission_id=entry.id, data=icon_png))


def _refresh_existing_entry(entry, asset):
    check_asset(entry, asset)
    _backfill_manifest_icon(entry, asset)
    entry.repository = asset.repository
    entry.source_public = asset.public
    version = db.session.scalar(select(PluginMarketVersion).where(PluginMarketVersion.submission_id == entry.id))
    if version and version.active:
        version.verified_at = now()
    return entry, False


def _create_approved_submission(
    account_id, asset, plugin_id, version, manifest, sha256, owner, icon_png=None
):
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
        status="approved",
    )
    db.session.add(entry)
    db.session.flush()
    if icon_png is not None:
        db.session.add(PluginMarketIcon(submission_id=entry.id, data=icon_png))
    _ensure_active_version(entry, owner)
    return entry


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
        return _refresh_existing_entry(entry, asset)
    package, sha256 = package_hash(repository, asset)
    manifest, icon_png = package_metadata(package)
    plugin_id, version = manifest["plugin_id"], manifest["version"]
    check_ownership(plugin_id, asset.repository_id, account_id)
    check_release_version(plugin_id, asset.tag)

    lock_account(account_id)
    entry = db.session.scalar(existing)
    if entry:
        return _refresh_existing_entry(entry, asset)
    owner = check_ownership(plugin_id, asset.repository_id, account_id, lock=True)
    check_release_version(plugin_id, asset.tag)
    entry = _create_approved_submission(
        account_id, asset, plugin_id, version, manifest, sha256, owner, icon_png=icon_png
    )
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


def publish_submission(account, submission_id):
    entry = managed_submission(account, submission_id)
    asset = refresh_asset(entry)
    package, sha256 = package_hash(entry.repository, asset)
    if sha256 != entry.sha256:
        raise changed()
    backfill = None
    if "icon" not in (entry.manifest or {}):
        backfill = package_metadata(package)
    _lock_actor_and_owner(account.id, entry.account_id)
    entry = managed_submission(account, submission_id, lock=True)
    owner = check_ownership(entry.plugin_id, entry.repository_id, entry.account_id, lock=True)
    _ensure_active_version(entry, owner)
    if backfill is not None and "icon" not in (entry.manifest or {}):
        entry.manifest = backfill[0]
        if backfill[1] is not None and db.session.get(PluginMarketIcon, entry.id) is None:
            db.session.add(PluginMarketIcon(submission_id=entry.id, data=backfill[1]))
    entry.status = "approved"
    entry.reason = None
    entry.repository = asset.repository
    entry.source_public = asset.public
    return entry


def unlist_submission(account, submission_id, reason=""):
    entry = managed_submission(account, submission_id)
    _lock_actor_and_owner(account.id, entry.account_id)
    entry = managed_submission(account, submission_id, lock=True)
    version = db.session.scalar(
        select(PluginMarketVersion)
        .where(PluginMarketVersion.submission_id == entry.id)
        .with_for_update()
    )
    if version and version.active:
        version.active = False
    entry.status = "withdrawn"
    entry.reason = reason or None
    return entry


def delete_submission(account, submission_id):
    entry = managed_submission(account, submission_id)
    _lock_actor_and_owner(account.id, entry.account_id)
    entry = managed_submission(account, submission_id, lock=True)
    plugin_id = entry.plugin_id
    plugin = db.session.get(PluginMarketPlugin, plugin_id, with_for_update=True)
    version = db.session.scalar(
        select(PluginMarketVersion)
        .where(PluginMarketVersion.submission_id == entry.id)
        .with_for_update()
    )
    if version is not None:
        db.session.delete(version)
        db.session.flush()
    icon = db.session.get(PluginMarketIcon, entry.id)
    if icon is not None:
        db.session.delete(icon)
        db.session.flush()
    db.session.delete(entry)
    db.session.flush()
    has_versions = db.session.scalar(
        select(PluginMarketVersion.version).where(PluginMarketVersion.plugin_id == plugin_id).limit(1)
    )
    has_submissions = db.session.scalar(
        select(PluginMarketSubmission.id).where(PluginMarketSubmission.plugin_id == plugin_id).limit(1)
    )
    if plugin is not None and has_versions is None and has_submissions is None:
        db.session.delete(plugin)


def withdraw_version(plugin_id, version_key, reason):
    row = db.session.get(PluginMarketVersion, (plugin_id, version_key), with_for_update=True)
    if not row:
        raise not_visible()
    if row.active:
        entry = db.session.get(PluginMarketSubmission, row.submission_id)
        row.active = False
        entry.status, entry.reason = "withdrawn", reason
    db.session.commit()


def _sync_latest_release(plugin_id, repository, repository_id, account_id):
    asset = github.release_asset(repository)
    if asset.repository_id != repository_id:
        raise APIError("plugin_id_taken", "插件 ID 已绑定其他仓库", 409)
    already_submitted = db.session.scalar(
        select(PluginMarketSubmission.id)
        .where(
            PluginMarketSubmission.repository_id == asset.repository_id,
            PluginMarketSubmission.asset_id == asset.asset_id,
        )
        .limit(1)
    )
    if already_submitted is not None:
        return None
    existing_tag = db.session.scalar(
        select(PluginMarketVersion.version)
        .join(PluginMarketSubmission)
        .where(PluginMarketVersion.plugin_id == plugin_id, PluginMarketSubmission.tag == asset.tag)
        .limit(1)
    )
    if existing_tag is not None:
        return None
    package, sha256 = package_hash(repository, asset)
    manifest, icon_png = package_metadata(package)
    if manifest["plugin_id"] != plugin_id:
        raise APIError("plugin_id_taken", "新 Release 中的插件 ID 与已上架插件不一致", 409)

    lock_account(account_id)
    already_submitted = db.session.scalar(
        select(PluginMarketSubmission.id)
        .where(
            PluginMarketSubmission.repository_id == asset.repository_id,
            PluginMarketSubmission.asset_id == asset.asset_id,
        )
        .limit(1)
    )
    if already_submitted is not None:
        return None
    owner = check_ownership(plugin_id, asset.repository_id, account_id, lock=True)
    check_release_version(plugin_id, asset.tag)
    _create_approved_submission(
        account_id, asset, plugin_id, manifest["version"], manifest, sha256, owner, icon_png=icon_png
    )
    return asset.tag


def sync_versions():
    entries = db.session.execute(
        select(PluginMarketVersion.plugin_id, PluginMarketVersion.version, PluginMarketVersion.submission_id)
        .where(PluginMarketVersion.active.is_(True))
        .order_by(PluginMarketVersion.verified_at)
    ).all()
    db.session.rollback()
    unavailable_plugins = set()
    for plugin_id, version_key, submission_id in entries:
        entry = db.session.get(PluginMarketSubmission, submission_id)
        if not entry or entry.status != "approved":
            db.session.rollback()
            continue
        key = plugin_id, version_key
        label = plugin_id, entry.tag
        backfill = None
        try:
            asset = refresh_asset(entry)
            if {"icon", "course_bar_components"} - (entry.manifest or {}).keys():
                package, sha256 = package_hash(entry.repository, asset)
                if sha256 != entry.sha256:
                    raise changed()
                backfill = package_metadata(package)
            elif asset.digest is None and github.asset_sha256(entry.repository, asset) != entry.sha256:
                raise changed()
        except APIError as error:
            if error.status in (404, 409, 422):
                withdraw_version(*key, error.message)
            else:
                unavailable_plugins.add(plugin_id)
                db.session.rollback()
            yield label, error
            continue
        row = db.session.get(PluginMarketVersion, key, with_for_update=True)
        if row and row.active:
            row.verified_at = now()
            entry.repository = asset.repository
            entry.source_public = asset.public
            if backfill is not None and {"icon", "course_bar_components"} - (entry.manifest or {}).keys():
                entry.manifest = backfill[0]
                if backfill[1] is not None and db.session.get(PluginMarketIcon, entry.id) is None:
                    db.session.add(PluginMarketIcon(submission_id=entry.id, data=backfill[1]))
        db.session.commit()
        yield label, None

    active_plugins = db.session.execute(
        select(
            PluginMarketSubmission.plugin_id,
            PluginMarketSubmission.repository,
            PluginMarketSubmission.repository_id,
            PluginMarketSubmission.account_id,
        )
        .join(PluginMarketVersion, PluginMarketVersion.submission_id == PluginMarketSubmission.id)
        .join(Account, Account.id == PluginMarketSubmission.account_id)
        .where(
            PluginMarketVersion.active.is_(True),
            PluginMarketSubmission.status == "approved",
            Account.active.is_(True),
        )
        .order_by(PluginMarketVersion.published_at.desc(), PluginMarketSubmission.created_at.desc())
    ).all()
    db.session.rollback()
    seen_plugins = set(unavailable_plugins)
    for plugin_id, repository, repository_id, account_id in active_plugins:
        if plugin_id in seen_plugins:
            continue
        seen_plugins.add(plugin_id)
        try:
            new_tag = _sync_latest_release(plugin_id, repository, repository_id, account_id)
        except APIError as error:
            db.session.rollback()
            yield (plugin_id, "latest"), error
            continue
        if new_tag is not None:
            db.session.commit()
            yield (plugin_id, new_tag), None
        else:
            db.session.rollback()


def claim_sync_lease(interval):
    current = now()
    next_expiry = current + timedelta(seconds=interval)
    with db.engine.begin() as connection:
        values = {"key": SYNC_LEASE_KEY, "hits": 1, "expires_at": current}
        if connection.dialect.name == "mysql":
            stmt = mysql_insert(RateBucket).values(**values).prefix_with("IGNORE")
        else:
            stmt = sqlite_insert(RateBucket).values(**values).on_conflict_do_nothing(index_elements=["key"])
        connection.execute(stmt)
        updated = connection.execute(
            update(RateBucket)
            .where(RateBucket.key == SYNC_LEASE_KEY, RateBucket.expires_at <= current)
            .values(hits=RateBucket.hits + 1, expires_at=next_expiry)
        )
        return updated.rowcount == 1


def ensure_auto_sync(app):
    interval = app.config.get("PLUGIN_MARKET_SYNC_INTERVAL", 0)
    if app.testing or interval <= 0 or app.extensions.get("plugin_market_sync_thread") is not None:
        return
    with _sync_lock:
        if app.extensions.get("plugin_market_sync_thread") is not None:
            return
        stop_event = threading.Event()

        def worker():
            delay = min(5, interval)
            while not stop_event.wait(delay):
                delay = interval
                try:
                    with app.app_context():
                        if claim_sync_lease(interval):
                            for (plugin_id, version), error in sync_versions():
                                if error:
                                    app.logger.warning(
                                        "plugin_market_sync_error plugin_id=%s version=%s status=%s code=%s",
                                        plugin_id,
                                        version,
                                        error.status,
                                        error.code,
                                    )
                        db.session.remove()
                except Exception as error:
                    app.logger.warning("plugin_market_sync_failed type=%s", type(error).__name__)
                    with app.app_context():
                        db.session.remove()

        thread = threading.Thread(target=worker, name="plugin-market-sync", daemon=True)
        app.extensions["plugin_market_sync_thread"] = (thread, stop_event)
        thread.start()
