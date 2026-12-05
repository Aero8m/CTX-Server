"""Wait for the database and upgrade its schema before starting Gunicorn."""

import os
import sys
import time

from ctx_server import create_app
from ctx_server.extensions import db
from ctx_server.plugin_market import bootstrap_admin
from flask_migrate import upgrade
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError

if len(sys.argv) < 2:
    sys.exit("An explicit server or migration command is required")

app = create_app()
with app.app_context():
    for attempt in range(5):
        try:
            with db.engine.connect() as connection:
                connection.execute(text("SELECT 1"))
            break
        except SQLAlchemyError:
            if attempt == 4:
                sys.exit(
                    "Database unavailable after 5 connection attempts; check DATABASE_URL and networking"
                )
            time.sleep(min(2**attempt, 8))
    if os.path.basename(sys.argv[1]) == "gunicorn":
        print("Applying database migrations", flush=True)
        upgrade()
        print("Database migrations complete", flush=True)
        bootstrap_admin()
    db.engine.dispose()
os.execvp(sys.argv[1], sys.argv[1:])
