"""Store console appearance on each account."""

import sqlalchemy as sa
from alembic import op

revision = "ce3741a83d29"
down_revision = "a825ce72d418"


def upgrade():
    op.add_column(
        "accounts", sa.Column("console_color", sa.String(7), nullable=False, server_default="#1191d3")
    )
    op.add_column(
        "accounts", sa.Column("console_mode", sa.String(6), nullable=False, server_default="system")
    )


def downgrade():
    op.drop_column("accounts", "console_mode")
    op.drop_column("accounts", "console_color")
