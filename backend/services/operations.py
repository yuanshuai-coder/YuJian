import csv
import io
from datetime import UTC, datetime, time, timedelta

from fastapi.responses import Response

from backend.core.clock import local_zone, today
from backend.core.money import fee_fields
from backend.core.security import role
from backend.core.responses import require, ok
from backend.infrastructure.database import all_rows, one, page, run
from backend.repositories.audit import audit


def report_window(start, end):
    start = start or today()
    end = end or today()
    require(start <= end and (end - start).days <= 366, 422, "统计日期范围不合法")
    first = datetime.combine(start, time.min, local_zone).astimezone(UTC).replace(tzinfo=None)
    stop = datetime.combine(end + timedelta(days=1), time.min, local_zone).astimezone(UTC).replace(tzinfo=None)
    return start, end, first, stop


def count_summary(db, start, end):
    _, _, first, stop = report_window(start, end)
    return one(db, """SELECT
      (SELECT COUNT(*) FROM house_listing WHERE status='listed') AS listed_now,
      (SELECT COUNT(*) FROM viewing_appointment WHERE created_at>=:start AND created_at<:stop) AS appointments,
      (SELECT COUNT(DISTINCT intent_id) FROM lease_contract WHERE status NOT IN ('draft','pending','void')
        AND landlord_confirmed_at IS NOT NULL AND tenant_confirmed_at IS NOT NULL
        AND GREATEST(tenant_confirmed_at,landlord_confirmed_at)>=:start
        AND GREATEST(tenant_confirmed_at,landlord_confirmed_at)<:stop) AS contracts,
      (SELECT COUNT(DISTINCT conversation_id) FROM chat_message WHERE sender_type='user'
        AND sent_at>=:start AND sent_at<:stop) AS conversations,
      (SELECT COALESCE(SUM(amount),0) FROM payment_txn WHERE txn_type='receipt'
        AND occurred_at>=:start AND occurred_at<:stop) AS receipts,
      (SELECT COALESCE(SUM(amount),0) FROM payment_txn WHERE txn_type='refund'
        AND occurred_at>=:start AND occurred_at<:stop) AS refunds""",
      start=first, stop=stop)


def get_configs(user, db):
    role(user, "admin")
    return ok(all_rows(db, "SELECT * FROM system_config ORDER BY config_key"))


def change_config(key, body, user, db):
    uid = role(user, "admin")
    row = one(db, "SELECT * FROM system_config WHERE config_key=:key FOR UPDATE", key=key)
    require(row and row["min_value"] <= body.value <= row["max_value"], 422, "超出参数允许范围")
    if key == "announcement_max_pinned":
        count = one(db, """SELECT COUNT(*) AS count FROM announcement WHERE publish_status='published'
                    AND pin_order>0 AND (expires_at IS NULL OR expires_at>UTC_TIMESTAMP())""")["count"]
        require(count <= body.value, 409, "请先减少生效中的置顶公告")
    run(db, "UPDATE system_config SET config_value=:value,updated_by=:uid WHERE config_key=:key",
        value=str(body.value), uid=uid, key=key)
    audit(db, uid, "modify_config", "system_config", row["config_id"],
          {"value": row["config_value"]}, {"value": body.value, "reason": body.reason})
    return ok({"key": key, "value": body.value})


def change_account_status(user_id, body, user, db):
    uid = role(user, "admin")
    row = one(db, "SELECT status,role_code FROM sys_user WHERE user_id=:id FOR UPDATE", id=user_id)
    require(row, 404, "账号不存在")
    require(row["role_code"] != "admin", 403, "管理员账号由部署人员维护")
    status = 1 if body.enabled else 0
    run(db, """UPDATE sys_user SET status=:status,failed_login_count=0,locked_until=NULL,session_epoch=session_epoch+1
               WHERE user_id=:id""", status=status, id=user_id)
    audit(db, uid, "account_status", "user", user_id, {"status": row["status"]},
          {"status": status, "reason": body.reason})
    return ok({"status": status})


def summary(user, db, start, end):
    role(user, "operator")
    return ok(fee_fields(count_summary(db, start, end), "receipts", "refunds"))


def business_trend(user, db, start, end):
    role(user, "operator")
    start, end, first, stop = report_window(start, end)
    daily = all_rows(db, """SELECT DATE(occurred_at + INTERVAL 8 HOUR) AS day,
      SUM(IF(txn_type='receipt',amount,0)) AS receipts, SUM(IF(txn_type='refund',amount,0)) AS refunds
      FROM payment_txn WHERE occurred_at>=:first AND occurred_at<:stop GROUP BY day""", first=first, stop=stop)
    by_day = {row["day"]: fee_fields(row, "receipts", "refunds") for row in daily}
    days = (start + timedelta(days=offset) for offset in range((end - start).days + 1))
    return ok([by_day.get(day, {"day": day, "receipts": "0.00", "refunds": "0.00"}) for day in days])


def daily_overview(user, db, days):
    role(user, "operator")
    end = today()
    start, end, first, stop = report_window(end - timedelta(days=days - 1), end)
    daily = all_rows(db, """WITH listing_events AS (
        SELECT biz_id AS listing_id, created_at FROM operation_log
        WHERE action_type IN ('approve','visibility','initial_publication') AND biz_type='listing'
          AND created_at>=:first AND created_at<:stop
          AND JSON_UNQUOTE(JSON_EXTRACT(IF(JSON_VALID(after_json),after_json,'{}'),'$.status'))='listed'
          AND COALESCE(JSON_UNQUOTE(JSON_EXTRACT(IF(JSON_VALID(before_json),before_json,'{}'),'$.status')),'')<>'listed'
        UNION ALL
        SELECT i.listing_id, o.created_at FROM operation_log o
        JOIN rental_bill b ON b.bill_id=o.biz_id JOIN lease_contract c ON c.contract_id=b.contract_id
        JOIN rental_intent i ON i.intent_id=c.intent_id
        WHERE o.action_type='checkout_listing_action' AND o.biz_type='bill'
          AND o.created_at>=:first AND o.created_at<:stop
          AND JSON_UNQUOTE(JSON_EXTRACT(IF(JSON_VALID(o.after_json),o.after_json,'{}'),'$.action'))='relist'
      ), daily AS (
        SELECT DATE(created_at + INTERVAL 8 HOUR) AS day,
          COUNT(DISTINCT listing_id) AS listings, 0 AS appointments, 0 AS contracts, 0 AS amount
        FROM listing_events GROUP BY day
        UNION ALL
        SELECT DATE(created_at + INTERVAL 8 HOUR), 0, COUNT(*), 0, 0 FROM viewing_appointment
        WHERE created_at>=:first AND created_at<:stop GROUP BY 1
        UNION ALL
        SELECT DATE(GREATEST(tenant_confirmed_at,landlord_confirmed_at) + INTERVAL 8 HOUR), 0, 0,
          COUNT(DISTINCT intent_id), 0 FROM lease_contract
        WHERE status NOT IN ('draft','pending','void')
          AND GREATEST(tenant_confirmed_at,landlord_confirmed_at)>=:first
          AND GREATEST(tenant_confirmed_at,landlord_confirmed_at)<:stop GROUP BY 1
        UNION ALL
        SELECT DATE(occurred_at + INTERVAL 8 HOUR), 0, 0, 0, SUM(amount) FROM payment_txn
        WHERE txn_type='receipt' AND occurred_at>=:first AND occurred_at<:stop GROUP BY 1
      )
      SELECT day, SUM(listings) AS listings, SUM(appointments) AS appointments,
             SUM(contracts) AS contracts, SUM(amount) AS amount FROM daily GROUP BY day""", first=first, stop=stop)
    by_day = {row["day"]: row for row in daily}
    rows = []
    for offset in range(days):
        day = start + timedelta(days=offset)
        row = by_day.get(day, {})
        rows.append({"day": day, "listings": int(row.get("listings", 0)), "appointments": int(row.get("appointments", 0)),
                     "contracts": int(row.get("contracts", 0)), "amount": f"{row.get('amount', 0):.2f}"})
    return rows


def system_overview(user, db, start, end):
    role(user, "admin")
    result = count_summary(db, start, end)
    return ok({key: result[key] for key in ("listed_now", "appointments", "contracts", "conversations")})


def export(user, db, start, end, days=None):
    uid = role(user, "operator")
    rows = daily_overview(user, db, days) if days else [count_summary(db, start, end)]
    output = io.StringIO()
    writer = csv.DictWriter(output, fieldnames=list(rows[0]))
    writer.writeheader()
    writer.writerows(rows)
    audit(db, uid, "export", "business_summary", None, after={"start": start, "end": end, "days": days})
    return Response(output.getvalue().encode("utf-8-sig"), media_type="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="business-summary.csv"'})


def payment_transactions(user, db, page_no, page_size):
    role(user, "operator")
    result = page(db, "SELECT * FROM payment_txn ORDER BY txn_id DESC", page=page_no, page_size=page_size)
    result["items"] = [fee_fields(row, "amount") for row in result["items"]]
    return ok(result)
