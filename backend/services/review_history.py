from backend.core.responses import ok
from backend.core.security import role
from backend.infrastructure.database import page


def history(user, db, page_no, page_size):
    role(user, "operator")
    return ok(page(db, """SELECT event_id, kind, object_id, reviewer_id, decision, reason, district, layout, reviewed_at
        FROM (
            SELECT audit_id AS event_id, 'listing' AS kind, listing_id AS object_id, auditor_id AS reviewer_id,
                   audit_action AS decision, reason,
                   JSON_UNQUOTE(JSON_EXTRACT(IF(JSON_VALID(snapshot_json),snapshot_json,'{}'),'$.district')) AS district,
                   JSON_UNQUOTE(JSON_EXTRACT(IF(JSON_VALID(snapshot_json),snapshot_json,'{}'),'$.layout')) AS layout,
                   audited_at AS reviewed_at
            FROM listing_audit WHERE audit_action IN ('approve','reject')
            UNION ALL
            SELECT log_id, CASE biz_type WHEN 'landlord' THEN 'certification' ELSE 'tenant_certification' END, biz_id, operator_id,
                   CASE JSON_UNQUOTE(JSON_EXTRACT(details,'$.status'))
                        WHEN '1' THEN 'approve' WHEN '2' THEN 'reject' END,
                   NULLIF(JSON_UNQUOTE(JSON_EXTRACT(details,'$.reason')), 'null'),
                   NULL, NULL, created_at
            FROM (
                SELECT log_id, biz_type, biz_id, operator_id, created_at, IF(JSON_VALID(after_json),after_json,'{}') AS details
                FROM operation_log WHERE action_type='review' AND biz_type IN ('landlord','tenant_certification') AND biz_id IS NOT NULL
            ) AS decisions
        ) AS history
        WHERE decision IS NOT NULL
        ORDER BY reviewed_at DESC,event_id DESC,kind DESC""", page=page_no, page_size=page_size))
