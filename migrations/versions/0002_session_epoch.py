"""Invalidate issued sessions when an account is suspended or re-enabled."""

from alembic import op

revision = "0002_session_epoch"
down_revision = "0001_backend"


def upgrade():
    op.execute("ALTER TABLE sys_user ADD session_epoch BIGINT NOT NULL DEFAULT 0")


def downgrade():
    op.execute("ALTER TABLE sys_user DROP COLUMN session_epoch")
