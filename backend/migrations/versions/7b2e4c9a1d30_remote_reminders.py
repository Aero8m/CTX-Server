"""Add per-device remote reminder settings, schedules, deliveries, and send preferences."""

import sqlalchemy as sa
from alembic import op

revision = "7b2e4c9a1d30"
down_revision = "ce3741a83d29"
branch_labels = None
depends_on = None

TABLE_OPTIONS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_0900_bin"}


def upgrade():
    op.add_column("accounts", sa.Column("reminder_preferences", sa.JSON(), nullable=True))

    op.create_table(
        "device_reminder_settings",
        sa.Column("device_id", sa.String(32), sa.ForeignKey("devices.id"), primary_key=True),
        sa.Column("display_mode", sa.String(16), nullable=False),
        sa.Column("duration_seconds", sa.Integer(), nullable=False),
        sa.Column("audio", sa.JSON(), nullable=False),
        sa.Column("updated_by", sa.String(32), sa.ForeignKey("accounts.id"), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        **TABLE_OPTIONS,
    )

    op.create_table(
        "remote_reminder_schedules",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("actor_id", sa.String(32), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("request_id", sa.String(32), nullable=False),
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("message", sa.String(1000), nullable=False),
        sa.Column("tts_text", sa.String(1000), nullable=False),
        sa.Column("ttl_minutes", sa.Integer(), nullable=False),
        sa.Column("target_device_ids", sa.JSON(), nullable=False),
        sa.Column("timezone", sa.String(128), nullable=False),
        sa.Column("time_of_day", sa.String(8), nullable=False),
        sa.Column("weekdays", sa.JSON(), nullable=False),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("next_run_at", sa.DateTime(), nullable=True),
        sa.Column("last_run_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("actor_id", "request_id", name="uq_remote_reminder_schedule_req"),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_remote_reminder_schedules_actor_id", "remote_reminder_schedules", ["actor_id"])
    op.create_index("ix_remote_reminder_schedules_enabled", "remote_reminder_schedules", ["enabled"])
    op.create_index("ix_remote_reminder_schedules_next_run_at", "remote_reminder_schedules", ["next_run_at"])

    op.create_table(
        "remote_reminders",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("actor_id", sa.String(32), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("request_id", sa.String(32), nullable=False),
        sa.Column(
            "schedule_id",
            sa.String(32),
            sa.ForeignKey("remote_reminder_schedules.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("scheduled_for", sa.DateTime(), nullable=True),
        sa.Column("send_mode", sa.String(16), nullable=False),
        sa.Column("title", sa.String(100), nullable=False),
        sa.Column("message", sa.String(1000), nullable=False),
        sa.Column("tts_text", sa.String(1000), nullable=False),
        sa.Column("available_at", sa.DateTime(), nullable=False),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("actor_id", "request_id", name="uq_remote_reminder_req"),
        sa.UniqueConstraint("schedule_id", "scheduled_for", name="uq_remote_reminder_occurrence"),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_remote_reminders_actor_id", "remote_reminders", ["actor_id"])
    op.create_index("ix_remote_reminders_schedule_id", "remote_reminders", ["schedule_id"])
    op.create_index("ix_remote_reminders_available_at", "remote_reminders", ["available_at"])
    op.create_index("ix_remote_reminders_expires_at", "remote_reminders", ["expires_at"])

    op.create_table(
        "remote_reminder_deliveries",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column(
            "reminder_id",
            sa.String(32),
            sa.ForeignKey("remote_reminders.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("device_id", sa.String(32), sa.ForeignKey("devices.id"), nullable=False),
        sa.Column("mode", sa.String(10), nullable=False),
        sa.Column("settings_snapshot", sa.JSON(), nullable=False),
        sa.Column(
            "operation_id",
            sa.String(32),
            sa.ForeignKey("device_operations.id"),
            nullable=True,
            unique=True,
        ),
        sa.Column("status", sa.String(20), nullable=False),
        sa.Column("reason", sa.String(1000), nullable=False),
        sa.Column("dispatched_at", sa.DateTime(), nullable=True),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("reminder_id", "device_id", name="uq_remote_reminder_delivery_target"),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_remote_reminder_deliveries_reminder_id", "remote_reminder_deliveries", ["reminder_id"])
    op.create_index("ix_remote_reminder_deliveries_device_id", "remote_reminder_deliveries", ["device_id"])
    op.create_index(
        "ix_remote_reminder_deliveries_queue",
        "remote_reminder_deliveries",
        ["device_id", "status", "dispatched_at", "updated_at"],
    )


def downgrade():
    op.drop_index("ix_remote_reminder_deliveries_queue", table_name="remote_reminder_deliveries")
    op.drop_index("ix_remote_reminder_deliveries_device_id", table_name="remote_reminder_deliveries")
    op.drop_index("ix_remote_reminder_deliveries_reminder_id", table_name="remote_reminder_deliveries")
    op.drop_table("remote_reminder_deliveries")

    op.drop_index("ix_remote_reminders_expires_at", table_name="remote_reminders")
    op.drop_index("ix_remote_reminders_available_at", table_name="remote_reminders")
    op.drop_index("ix_remote_reminders_schedule_id", table_name="remote_reminders")
    op.drop_index("ix_remote_reminders_actor_id", table_name="remote_reminders")
    op.drop_table("remote_reminders")

    op.drop_index("ix_remote_reminder_schedules_next_run_at", table_name="remote_reminder_schedules")
    op.drop_index("ix_remote_reminder_schedules_enabled", table_name="remote_reminder_schedules")
    op.drop_index("ix_remote_reminder_schedules_actor_id", table_name="remote_reminder_schedules")
    op.drop_table("remote_reminder_schedules")

    op.drop_table("device_reminder_settings")
    op.drop_column("accounts", "reminder_preferences")
