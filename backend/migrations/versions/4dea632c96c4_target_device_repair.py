"""Allow one-time pairing codes for an existing device."""

import sqlalchemy as sa
from alembic import op

revision = "4dea632c96c4"
down_revision = "f183af67d92e"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("pairing_codes") as batch:
        batch.add_column(sa.Column("target_device_id", sa.String(32)))
        batch.create_index("ix_pairing_codes_target_device_id", ["target_device_id"])
        batch.create_foreign_key(
            "fk_pairing_codes_target_device_id_devices", "devices", ["target_device_id"], ["id"]
        )


def downgrade():
    codes = sa.table(
        "pairing_codes", sa.column("target_device_id"), sa.column("device_id"), sa.column("revoked_at")
    )
    op.execute(
        codes.update()
        .where(codes.c.target_device_id.is_not(None), codes.c.device_id.is_(None), codes.c.revoked_at.is_(None))
        .values(revoked_at=sa.func.now())
    )
    with op.batch_alter_table("pairing_codes") as batch:
        batch.drop_constraint("fk_pairing_codes_target_device_id_devices", type_="foreignkey")
        batch.drop_index("ix_pairing_codes_target_device_id")
        batch.drop_column("target_device_id")
