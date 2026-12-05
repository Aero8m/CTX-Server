"""Add GitHub Release plugin market submissions and verified packages."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects.mysql import LONGBLOB

revision = "91c2274bfcc2"
down_revision = "4dea632c96c4"
branch_labels = None
depends_on = None

TABLE_OPTIONS = {"mysql_engine": "InnoDB", "mysql_charset": "utf8mb4", "mysql_collate": "utf8mb4_0900_bin"}


def upgrade():
    op.create_table(
        "plugin_market_submissions",
        sa.Column("id", sa.String(32), primary_key=True),
        sa.Column("created_at", sa.DateTime, nullable=False),
        sa.Column("account_id", sa.String(32), sa.ForeignKey("accounts.id"), nullable=False),
        sa.Column("repository", sa.String(140), nullable=False),
        sa.Column("repository_id", sa.BigInteger, nullable=False),
        sa.Column("release_id", sa.BigInteger, nullable=False),
        sa.Column("asset_id", sa.BigInteger, nullable=False),
        sa.Column("tag", sa.String(255), nullable=False),
        sa.Column("asset", sa.String(255), nullable=False),
        sa.Column("plugin_id", sa.String(128), nullable=False),
        sa.Column("version", sa.String(128), nullable=False),
        sa.Column("manifest", sa.JSON, nullable=False),
        sa.Column("size", sa.Integer, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("status", sa.String(16), nullable=False),
        sa.Column("reason", sa.String(500)),
        sa.UniqueConstraint("account_id", "repository_id", "asset_id", name="uq_plugin_market_submission"),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_plugin_market_submissions_status", "plugin_market_submissions", ["status"])
    op.create_table(
        "plugin_market_plugins",
        sa.Column("id", sa.String(128), primary_key=True),
        sa.Column("repository_id", sa.BigInteger, nullable=False, unique=True),
        **TABLE_OPTIONS,
    )
    op.create_table(
        "plugin_market_versions",
        sa.Column("plugin_id", sa.String(128), sa.ForeignKey("plugin_market_plugins.id"), primary_key=True),
        sa.Column("version", sa.String(128), primary_key=True),
        sa.Column(
            "submission_id",
            sa.String(32),
            sa.ForeignKey("plugin_market_submissions.id"),
            nullable=False,
            unique=True,
        ),
        sa.Column("published_at", sa.DateTime, nullable=False),
        sa.Column("verified_at", sa.DateTime, nullable=False),
        sa.Column("active", sa.Boolean, nullable=False),
        sa.Column("package", sa.LargeBinary().with_variant(LONGBLOB(), "mysql")),
        **TABLE_OPTIONS,
    )
    op.create_index("ix_plugin_market_versions_active", "plugin_market_versions", ["active"])


def downgrade():
    op.drop_table("plugin_market_versions")
    op.drop_table("plugin_market_plugins")
    op.drop_table("plugin_market_submissions")
