import json
from pathlib import Path

import click
from sqlalchemy import delete, select
from sqlalchemy.exc import IntegrityError
from werkzeug.security import generate_password_hash

from . import plugin_market as market
from .errors import APIError
from .extensions import db
from .models import Account, BrowserSession, Captcha, PairingCode, RateBucket, now
from .schemas import Credentials


def register_cli(app):
    @app.cli.group("plugin-market")
    def plugin_market():
        """Review plugin market submissions and verify listed GitHub Releases."""

    @plugin_market.command("bootstrap-admin")
    def plugin_admin():
        market.bootstrap_admin()

    @plugin_market.command("pending")
    def plugin_pending():
        entries = db.session.scalars(
            select(market.PluginMarketSubmission)
            .where(market.PluginMarketSubmission.status == "pending")
            .order_by(market.PluginMarketSubmission.created_at)
        )
        for entry in entries:
            click.echo(json.dumps({
                **market.submission_view(entry), "sha256": entry.sha256,
                "permissions": entry.manifest["permissions"],
            }, ensure_ascii=False))

    @plugin_market.command("approve")
    @click.argument("submission_id")
    def plugin_approve(submission_id):
        try:
            market.approve(submission_id)
        except APIError as error:
            raise click.ClickException(error.message) from None
        except IntegrityError:
            db.session.rollback()
            raise click.ClickException("插件归属或版本发生并发冲突，请重新查看投稿") from None
        click.echo("插件版本已上架")

    @plugin_market.command("reject")
    @click.argument("submission_id")
    @click.option("--reason", required=True)
    def plugin_reject(submission_id, reason):
        try:
            market.reject(submission_id, review_reason(reason))
        except APIError as error:
            raise click.ClickException(error.message) from None
        click.echo("已拒绝投稿")

    @plugin_market.command("unlist")
    @click.argument("plugin_id")
    @click.argument("version")
    @click.option("--reason", required=True)
    def plugin_unlist(plugin_id, version, reason):
        try:
            market.unlist(plugin_id, version, review_reason(reason))
        except APIError as error:
            raise click.ClickException(error.message) from None
        click.echo("插件版本已下架")

    @plugin_market.command("sync")
    def plugin_sync():
        failed = []
        for (plugin_id, version), error in market.sync_versions():
            if error:
                click.echo(f"{plugin_id} {version}: {error.message}", err=True)
                if error.status >= 500:
                    failed.append((plugin_id, version))
        if failed:
            raise click.ClickException(f"{len(failed)} 个插件版本未能完成验证")

    @app.cli.group("accounts")
    def accounts():
        """Create, disable or recover accounts. Passwords are read without echo."""

    def find(username):
        account = db.session.scalar(
            select(Account).where(Account.username == username.lower()).with_for_update()
        )
        if not account:
            raise click.ClickException("Account not found")
        return account

    @accounts.command("create")
    @click.argument("username")
    @click.password_option()
    def create(username, password):
        payload = Credentials(username=username, password=password)
        if db.session.scalar(select(Account).where(Account.username == username.lower())):
            raise click.ClickException("Username already exists")
        db.session.add(
            Account(
                username=payload.username.lower(),
                password_hash=generate_password_hash(payload.password, method="scrypt"),
            )
        )
        db.session.commit()
        click.echo("Account created")

    @accounts.command("reset-password")
    @click.argument("username")
    @click.password_option()
    def reset_password(username, password):
        payload = Credentials(username=username, password=password)
        account = find(username)
        account.password_hash = generate_password_hash(payload.password, method="scrypt")
        db.session.execute(delete(BrowserSession).where(BrowserSession.account_id == account.id))
        db.session.commit()
        click.echo("Password reset; all browser sessions revoked")

    @accounts.command("disable")
    @click.argument("username")
    def disable(username):
        account = find(username)
        account.active = False
        db.session.execute(delete(BrowserSession).where(BrowserSession.account_id == account.id))
        db.session.commit()
        click.echo("Account disabled; browser and device authentication revoked")

    @accounts.command("enable")
    @click.argument("username")
    def enable(username):
        find(username).active = True
        db.session.commit()
        click.echo("Account enabled")

    @app.cli.command("cleanup")
    def cleanup():
        """Remove expired ephemeral records, never releases or device history."""
        from .screens import cleanup_expired

        for model in (Captcha, BrowserSession, RateBucket, PairingCode):
            db.session.execute(delete(model).where(model.expires_at < now()))
        cleanup_expired()
        db.session.commit()
        click.echo("Expired sessions, captchas, rate buckets and pairing codes removed")

    @app.cli.command("export-contracts")
    @click.option("--output", type=click.Path(path_type=Path), default=Path("../contracts"))
    def export_contracts(output):
        from .contracts import build_openapi, wire_schemas

        output.mkdir(parents=True, exist_ok=True)
        for name, schema in wire_schemas().items():
            (output / f"{name}.schema.json").write_text(
                json.dumps(schema, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
            )
        (output / "openapi.json").write_text(
            json.dumps(build_openapi(), ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
        )
        click.echo(f"Contracts exported to {output.resolve()}")


def review_reason(value):
    reason = value.strip()
    if not 1 <= len(reason) <= 500:
        raise click.BadParameter("原因需为 1～500 字符", param_hint="--reason")
    return reason
