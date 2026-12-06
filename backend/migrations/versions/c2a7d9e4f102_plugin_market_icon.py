"""Store extracted custom plugin market icon images."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import LONGBLOB

revision = "c2a7d9e4f102"
down_revision = "e1a9c4b2d805"
branch_labels = None
depends_on = None

TABLE_OPTIONS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_0900_bin"}


def upgrade():
    op.create_table(
        "plugin_market_icons",
        sa.Column(
            "submission_id",
            sa.String(32),
            sa.ForeignKey("plugin_market_submissions.id", ondelete="CASCADE"),
            primary_key=True,
        ),
        sa.Column("data", sa.LargeBinary().with_variant(LONGBLOB(), "mysql"), nullable=False),
        **TABLE_OPTIONS,
    )


def downgrade():
    op.drop_table("plugin_market_icons")
