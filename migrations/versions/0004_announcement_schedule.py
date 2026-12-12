"""Store the announcement start separately from its publication time."""

from alembic import op

revision = "0004_announcement_schedule"
down_revision = "0003_account_profiles"


def upgrade():
    op.execute("ALTER TABLE announcement ADD COLUMN starts_at DATETIME NULL AFTER published_at")


def downgrade():
    op.execute("ALTER TABLE announcement DROP COLUMN starts_at")
