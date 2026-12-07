from datetime import UTC, datetime, timedelta

from backend.core.security import role, tenant_id
from backend.infrastructure.database import one, page, run
from backend.core.responses import ok, require
from backend.core.clock import utc_naive
from backend.repositories.listings import listing_row
from backend.repositories.messages import message, notice
from backend.repositories.operations import config_int
from backend.repositories.viewings import viewing


def request_viewing(listing_id, body, user, db):
    tenant_id(db, user)
    row = listing_row(db, listing_id, lock=True)
    require(row["status"] == "listed", 409, "房源不可预约")
    uid = user["user_id"]
    request_id = message(db, listing_id, uid, row["owner_user_id"], uid, "viewing_request", body.note,
                         start=utc_naive(body.start_time), end=utc_naive(body.end_time))
    return ok({"message_id": request_id})


def reschedule(appt_id, body, user, db):
    uid = role(user, "tenant")
    appt = viewing(db, appt_id)
    row = listing_row(db, appt["listing_id"], lock=True)
    appt = viewing(db, appt_id)
    require(appt["tenant_user_id"] == uid, 403, "只能改期本人预约")
    require(appt["status"] == "booked" and appt["start_time"] > datetime.now(UTC).replace(tzinfo=None),
            409, "当前预约不可改期")
    request_id = message(db, row["listing_id"], uid, row["owner_user_id"], uid, "reschedule", body.note,
                         start=utc_naive(body.start_time), end=utc_naive(body.end_time),
                         related_type="appointment", related_id=appt_id)
    return ok({"message_id": request_id})


def decide_request(request_id, body, user, db):
    uid = role(user, "landlord")
    request = one(db, """SELECT * FROM chat_message WHERE message_id=:id
        AND type IN ('viewing_request','reschedule')""", id=request_id)
    require(request, 404, "预约请求不存在")
    row = listing_row(db, request["listing_id"], lock=True)
    require(row["owner_user_id"] == uid and request["receiver_id"] == uid, 403, "只能处理本人房源预约")
    previous = one(db, """SELECT type,related_id FROM chat_message WHERE related_message_id=:id
                          AND type IN ('agree','reject')""", id=request_id)
    decision = "agree" if body.decision == "approve" else "reject"
    if previous:
        require(previous["type"] == decision, 409, "该请求已处理")
        return ok({"appt_id": previous["related_id"], "decision": decision})
    appt_id = None
    if decision == "agree":
        require(row["status"] == "listed", 409, "房源不可预约")
        start, end = request["start_time"], request["end_time"]
        now = datetime.now(UTC).replace(tzinfo=None)
        require(start > now, 409, "请求时段已过期")
        tid = one(db, "SELECT tenant_id FROM tenant_profile WHERE user_id=:uid", uid=request["sender_id"])
        require(tid, 409, "求租档案不存在")
        if request["type"] == "reschedule":
            appt_id = request["related_id"]
            appt = viewing(db, appt_id)
            require(appt["status"] == "booked" and appt["start_time"] > now
                    and appt["listing_id"] == row["listing_id"] and appt["tenant_id"] == tid["tenant_id"],
                    409, "原预约不可改期")
        conflict = one(db, """SELECT appt_id FROM viewing_appointment
           WHERE listing_id=:id AND status IN ('booked','completed')
           AND start_time<:end AND end_time>:start AND appt_id<>:exclude""",
           id=row["listing_id"], end=end, start=start, exclude=appt_id or 0)
        require(not conflict, 409, "预约时间与现有预约冲突")
        if appt_id:
            run(db, "UPDATE viewing_appointment SET start_time=:start,end_time=:end WHERE appt_id=:id",
                start=start, end=end, id=appt_id)
        else:
            appt_id = run(db, """INSERT INTO viewing_appointment(request_message_id,listing_id,tenant_id,start_time,end_time)
                                 VALUES (:ref,:listing,:tenant,:start,:end)""", ref=request_id,
                          listing=row["listing_id"], tenant=tid["tenant_id"], start=start, end=end).lastrowid
    message(db, row["listing_id"], request["sender_id"], uid, uid, decision, body.reason or "同意看房时间",
            related_message=request_id, related_type="appointment" if appt_id else None, related_id=appt_id)
    if appt_id:
        notice(db, uid, "appointment", appt_id, "看房时段已确认")
    return ok({"appt_id": appt_id, "decision": decision})


def my_appointments(user, db, page_no, page_size):
    uid = role(user, "tenant", "landlord")
    return ok(page(db, """SELECT a.* FROM viewing_appointment a JOIN tenant_profile t USING(tenant_id)
        JOIN house_listing h USING(listing_id) JOIN landlord_profile l USING(landlord_id)
        WHERE t.user_id=:uid OR l.user_id=:uid ORDER BY a.start_time DESC,a.appt_id DESC""",
        uid=uid, page=page_no, page_size=page_size))


def cancel(appt_id, body, user, db):
    uid = role(user, "tenant")
    row = listing_row(db, viewing(db, appt_id)["listing_id"], lock=True)
    appt = viewing(db, appt_id)
    require(appt["tenant_user_id"] == uid, 403, "只能取消本人预约")
    if appt["status"] in {"cancelled", "late_cancel"}:
        return ok({"status": appt["status"]})
    remaining = appt["start_time"] - datetime.now(UTC).replace(tzinfo=None)
    require(appt["status"] == "booked" and remaining > timedelta(), 409, "预约不可取消")
    hours = config_int(db, "appointment_cancel_hours", 4)
    status = "late_cancel" if remaining < timedelta(hours=hours) else "cancelled"
    run(db, "UPDATE viewing_appointment SET status=:status,cancel_reason=:reason WHERE appt_id=:id",
        status=status, reason=body.reason, id=appt_id)
    message(db, row["listing_id"], uid, row["owner_user_id"], uid, "cancel", body.reason,
            related_type="appointment", related_id=appt_id)
    return ok({"status": status})


def feedback(appt_id, body, user, db):
    uid = role(user, "tenant")
    listing_row(db, viewing(db, appt_id)["listing_id"], lock=True)
    appt = viewing(db, appt_id)
    require(appt["tenant_user_id"] == uid, 403, "只能反馈本人预约")
    require(appt["status"] == "booked" and appt["start_time"] <= datetime.now(UTC).replace(tzinfo=None),
            409, "当前预约不接受反馈")
    run(db, "UPDATE viewing_appointment SET status='completed',tenant_feedback=:value WHERE appt_id=:id",
        value=f"{body.result}:{body.note}", id=appt_id)
    return ok({"status": "completed"})
