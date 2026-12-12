"""Record first publication for imported listings without review events."""

from alembic import op

revision = "0005_initial_publications"
down_revision = "0004_announcement_schedule"


def upgrade():
    op.execute("""INSERT INTO operation_log(action_type,biz_type,biz_id,after_json,created_at)
        SELECT 'initial_publication','listing',h.listing_id,
               JSON_OBJECT('status','listed','source','legacy_import'), h.created_at
        FROM house_listing h
        WHERE h.approved_revision=0 AND NOT EXISTS (
            SELECT 1 FROM listing_audit a WHERE a.listing_id=h.listing_id AND a.audit_action IN ('submit','approve')
        ) AND NOT EXISTS (
            SELECT 1 FROM operation_log o WHERE o.biz_type='listing' AND o.biz_id=h.listing_id
            AND o.action_type='initial_publication'
        )""")


def downgrade():
    op.execute("""DELETE FROM operation_log WHERE action_type='initial_publication' AND biz_type='listing'
        AND JSON_UNQUOTE(JSON_EXTRACT(IF(JSON_VALID(after_json),after_json,'{}'),'$.source'))='legacy_import'""")
