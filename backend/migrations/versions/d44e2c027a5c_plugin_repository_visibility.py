"""Record verified source visibility for public market submissions."""

import sqlalchemy as sa
from alembic import op

revision = "d44e2c027a5c"
down_revision = "91c2274bfcc2"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("plugin_market_submissions", sa.Column("source_public", sa.Boolean(), nullable=True))


def downgrade():
    with op.batch_alter_table("plugin_market_submissions") as batch:
        batch.drop_column("source_public")
