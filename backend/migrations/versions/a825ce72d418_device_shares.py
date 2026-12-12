"""Share individual devices and live groups between accounts."""

import sqlalchemy as sa
from alembic import op

revision = "a825ce72d418"
down_revision = "c2a7d9e4f102"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "device_shares",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime(), nullable=False),
        sa.Column("owner_id", sa.String(32), sa.ForeignKey("accounts.id"), nullable=False, index=True),
        sa.Column("recipient_id", sa.String(32), sa.ForeignKey("accounts.id"), nullable=False, index=True),
        sa.Column("device_id", sa.String(32), sa.ForeignKey("devices.id")),
        sa.Column("group_id", sa.String(32), sa.ForeignKey("device_groups.id")),
        sa.Column("permissions", sa.JSON(), nullable=False),
        sa.Column("status", sa.String(10), nullable=False),
        sa.Column("accepted_at", sa.DateTime()),
        sa.Column("updated_at", sa.DateTime(), nullable=False),
        sa.UniqueConstraint("device_id", "recipient_id"),
        sa.UniqueConstraint("group_id", "recipient_id"),
        sa.CheckConstraint("(device_id IS NULL) <> (group_id IS NULL)", name="one_target"),
        mysql_engine="InnoDB",
        mysql_charset="utf8mb4",
        mysql_collate="utf8mb4_0900_bin",
    )
    for table in ("device_operations", "screen_sessions"):
        with op.batch_alter_table(table) as batch:
            batch.add_column(sa.Column("actor_id", sa.String(32)))
            batch.create_foreign_key(f"fk_{table}_actor_id_accounts", "accounts", ["actor_id"], ["id"])


def downgrade():
    for table in ("device_operations", "screen_sessions"):
        with op.batch_alter_table(table) as batch:
            batch.drop_constraint(f"fk_{table}_actor_id_accounts", type_="foreignkey")
            batch.drop_column("actor_id")
    op.drop_table("device_shares")
