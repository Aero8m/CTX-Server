import os
import runpy
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

import pytest
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from alembic.script import ScriptDirectory
from ctx_server import create_app
from ctx_server.extensions import db
from flask_migrate import downgrade, upgrade
from sqlalchemy import inspect, text


def test_container_entrypoint_migrates_only_before_starting_gunicorn(tmp_path, monkeypatch):
    backend = Path(__file__).resolve().parents[1]
    entrypoint = backend / "entrypoint.py"
    database = tmp_path / "test.db"
    monkeypatch.chdir(backend)
    monkeypatch.setenv("CTX_ENV", "development")
    monkeypatch.setenv("DATABASE_URL", "sqlite:///" + database.as_posix())
    admin_id = "24" * 16
    monkeypatch.setenv("PLUGIN_MARKET_ADMIN_ID", admin_id)

    previous = "8c7978ca2b36"
    head = ScriptDirectory(str(backend / "migrations")).get_current_head()
    app = create_app()
    with app.app_context():
        upgrade(revision=previous)
        db.engine.dispose()

    launches = []

    def execvp(program, args):
        with closing(sqlite3.connect(database)) as connection:
            version = connection.execute("SELECT version_num FROM alembic_version").fetchone()[0]
            admin = connection.execute("SELECT id FROM accounts WHERE id = ?", (admin_id,)).fetchone()
        launches.append((program, args[1:], version, admin))

    monkeypatch.setattr(os, "execvp", execvp)
    monkeypatch.setattr(sys, "argv", [str(entrypoint), "flask", "db", "current"])
    runpy.run_path(str(entrypoint))
    monkeypatch.setattr(sys, "argv", [str(entrypoint), "gunicorn", "wsgi:app"])
    runpy.run_path(str(entrypoint))
    assert launches == [("flask", ["db", "current"], previous, None), ("gunicorn", ["wsgi:app"], head, (admin_id,))]

    with closing(sqlite3.connect(database)) as connection:
        connection.execute("UPDATE alembic_version SET version_num = 'unknown_revision'")
        connection.commit()
    with pytest.raises(SystemExit) as error:
        runpy.run_path(str(entrypoint))
    assert error.value.code == 1
    assert len(launches) == 2


@pytest.mark.mysql
@pytest.mark.skipif(
    not os.getenv("TEST_MIGRATION_DATABASE_URL"), reason="dedicated migration database required"
)
def test_empty_database_upgrade_downgrade_and_reupgrade():
    url = os.environ["TEST_MIGRATION_DATABASE_URL"]
    assert "test" in url.rsplit("/", 1)[-1].lower()
    application = create_app({"SQLALCHEMY_DATABASE_URI": url, "SQLALCHEMY_ENGINE_OPTIONS": {}})
    directory = str(Path(__file__).resolve().parents[1] / "migrations")
    with application.app_context():
        db.drop_all()
        db.session.execute(text("DROP TABLE IF EXISTS alembic_version"))
        db.session.commit()
        upgrade(directory=directory)
        assert "published_versions" in inspect(db.engine).get_table_names()
        with db.engine.connect() as connection:
            assert compare_metadata(MigrationContext.configure(connection), db.metadata) == []
        downgrade(directory=directory, revision="base")
        assert set(inspect(db.engine).get_table_names()) == {"alembic_version"}
        upgrade(directory=directory)
        assert "receipts" in inspect(db.engine).get_table_names()
        downgrade(directory=directory, revision="base")
        db.engine.dispose()
