"""Add device telemetry, capabilities and direct operations."""

import sqlalchemy as sa
from alembic import op

revision = "5c86a9e8c3fa"
down_revision = "8c7978ca2b36"
branch_labels = None
depends_on = None

TABLE_OPTIONS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_0900_bin"}


def upgrade():
    op.add_column("devices", sa.Column("supported_formats", sa.JSON()))
    op.create_table(
        "device_telemetry",
        sa.Column("device_id", sa.String(32), sa.ForeignKey("devices.id"), primary_key=True),
        sa.Column("snapshot", sa.JSON(), nullable=False),
        sa.Column("reported_at", sa.DateTime(), nullable=False),
        **TABLE_OPTIONS,
    )
    op.create_table(
        "device_operations",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("device_id", sa.String(32), sa.ForeignKey("devices.id"), nullable=False),
        sa.Column("request_id", sa.String(32), nullable=False),
        sa.Column("executor", sa.String(12), nullable=False),
        sa.Column("payload", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("expires_at", sa.DateTime()),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.Column("dispatched_at", sa.DateTime()),
        sa.UniqueConstraint("device_id", "request_id"),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_device_operations_expires_at", "device_operations", ["expires_at"])
    op.create_index(
        "ix_device_operations_queue", "device_operations", ["device_id", "executor", "status", "updated_at"]
    )
    op.create_table(
        "device_power_services",
        sa.Column("device_id", sa.String(32), sa.ForeignKey("devices.id"), primary_key=True),
        sa.Column("credential_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("last_seen_at", sa.DateTime()),
        sa.Column("boot_id", sa.String(32)),
        **TABLE_OPTIONS,
    )
    op.create_table(
        "screen_sessions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("device_id", sa.String(32), sa.ForeignKey("devices.id"), nullable=False),
        sa.Column("viewer_id", sa.String(32), nullable=False),
        sa.Column("monitor", sa.String(256), nullable=False),
        sa.Column("last_viewer_at", sa.DateTime(), nullable=False),
        sa.Column("offer", sa.Text(), nullable=False),
        sa.Column("answer", sa.Text(), nullable=False),
        sa.Column("closed_at", sa.DateTime()),
        sa.Column("reason", sa.String(100), nullable=False),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_screen_sessions_device_id", "screen_sessions", ["device_id"])


def downgrade():
    op.drop_table("screen_sessions")
    op.drop_table("device_power_services")
    op.drop_table("device_operations")
    op.drop_table("device_telemetry")
    op.drop_column("devices", "supported_formats")
