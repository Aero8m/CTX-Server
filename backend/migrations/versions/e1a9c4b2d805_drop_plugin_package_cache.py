"""Drop cached plugin package bytes in favor of reverse-proxy downloads."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import LONGBLOB

revision = "e1a9c4b2d805"
down_revision = "d44e2c027a5c"
branch_labels = None
depends_on = None


def upgrade():
    with op.batch_alter_table("plugin_market_versions") as batch:
        batch.drop_column("package")


def downgrade():
    with op.batch_alter_table("plugin_market_versions") as batch:
        batch.add_column(sa.Column("package", sa.LargeBinary().with_variant(LONGBLOB(), "mysql"), nullable=True))
