"""Move screen previews from TURN signaling to on-demand HTTP frames."""

import sqlalchemy as sa
from alembic import op

revision = "f183af67d92e"
down_revision = "b04f21a67c18"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "screen_sessions", sa.Column("viewing", sa.Boolean(), nullable=False, server_default=sa.false())
    )
    op.drop_column("screen_sessions", "offer")
    op.drop_column("screen_sessions", "answer")


def downgrade():
    with op.batch_alter_table("screen_sessions") as batch:
        batch.add_column(sa.Column("offer", sa.Text(), nullable=True))
        batch.add_column(sa.Column("answer", sa.Text(), nullable=True))
    sessions = sa.table("screen_sessions", sa.column("offer", sa.Text()), sa.column("answer", sa.Text()))
    op.execute(sessions.update().values(offer="", answer=""))
    with op.batch_alter_table("screen_sessions") as batch:
        batch.alter_column("offer", existing_type=sa.Text(), nullable=False)
        batch.alter_column("answer", existing_type=sa.Text(), nullable=False)
        batch.drop_column("viewing")
