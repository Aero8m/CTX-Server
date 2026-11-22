"""Retire the separate service and route new power tasks to the paired client."""

import sqlalchemy as sa
from alembic import op

revision = "b04f21a67c18"
down_revision = "5c86a9e8c3fa"
branch_labels = None
depends_on = None


def upgrade():
    op.drop_index("ix_device_operations_queue", table_name="device_operations")
    op.drop_column("device_operations", "executor")
    op.create_index("ix_device_operations_queue", "device_operations", ["device_id", "status", "updated_at"])
    op.drop_table("device_power_services")


def downgrade():
    op.drop_index("ix_device_operations_queue", table_name="device_operations")
    op.add_column(
        "device_operations", sa.Column("executor", sa.String(12), nullable=False, server_default="qt")
    )
    op.create_index(
        "ix_device_operations_queue", "device_operations", ["device_id", "executor", "status", "updated_at"]
    )
    # Old credentials are retired permanently. A rollback must re-enroll service instances.
    op.create_table(
        "device_power_services",
        sa.Column("device_id", sa.String(32), sa.ForeignKey("devices.id"), primary_key=True),
        sa.Column("credential_hash", sa.String(64), nullable=False, unique=True),
        sa.Column("last_seen_at", sa.DateTime()),
        sa.Column("boot_id", sa.String(32)),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_bin",
    )
