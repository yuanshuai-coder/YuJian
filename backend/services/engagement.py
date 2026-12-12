from backend.core.security import role, tenant_id
from backend.core.responses import require, ok
from backend.infrastructure.database import one, page, run
from backend.repositories.audit import audit
from backend.repositories.listings import can_read_listing, listing_row
from backend.repositories.messages import notice
from backend.services.contracts import contract
from backend.repositories.listings import public_listing


def favorites(user, db, page_no, page_size):
    result = page(db, """SELECT h.* FROM listing_favorite f JOIN house_listing h USING(listing_id)
                         WHERE f.tenant_id=:tid ORDER BY f.favorite_id DESC""",
                  tid=tenant_id(db, user), page=page_no, page_size=page_size)
    result["items"] = [public_listing(row) if row["status"] == "listed"
                       else {"listing_id": row["listing_id"], "status": row["status"]} for row in result["items"]]
    return ok(result)


def add_favorite(listing_id, user, db):
    tid = tenant_id(db, user)
    row = listing_row(db, listing_id)
    require(row["status"] == "listed", 404, "房源未公开")
    run(db, """INSERT INTO listing_favorite(tenant_id,listing_id) VALUES (:tid,:id)
               ON DUPLICATE KEY UPDATE favorite_id=favorite_id""", tid=tid, id=listing_id)
    return ok({"listing_id": listing_id})


def remove_favorite(listing_id, user, db):
    run(db, "DELETE FROM listing_favorite WHERE tenant_id=:tid AND listing_id=:id",
        tid=tenant_id(db, user), id=listing_id)
    return ok()


def reviews(listing_id, db, page_no, page_size, *, user=None):
    require(can_read_listing(listing_row(db, listing_id), user), 404, "房源未公开")
    return ok(page(db, """SELECT review_id,rating,content,published_at,landlord_reply,replied_at
                   FROM listing_review WHERE listing_id=:id AND visibility='published' ORDER BY review_id DESC""",
                   id=listing_id, page=page_no, page_size=page_size))


def submit_review(contract_id, body, user, db):
    role(user, "tenant")
    row = contract(db, contract_id, user, lock=True)
    require(row["status"] == "ended", 409, "合同结束后才可评价")
    require(not one(db, "SELECT review_id FROM listing_review WHERE contract_id=:id", id=contract_id), 409, "合同已评价")
    rid = run(db, """INSERT INTO listing_review(listing_id,contract_id,tenant_id,rating,content)
                     VALUES (:listing,:cid,:tid,:rating,:content)""",
              listing=row["listing_id"], cid=contract_id, tid=row["tenant_id"], **body.model_dump()).lastrowid
    return ok({"review_id": rid})


def reply(review_id, body, user, db):
    uid = role(user, "landlord")
    row = one(db, """SELECT l.user_id FROM listing_review r JOIN house_listing h USING(listing_id)
               JOIN landlord_profile l USING(landlord_id) WHERE r.review_id=:id""", id=review_id)
    require(row, 404, "评价不存在")
    require(row["user_id"] == uid, 403, "只能回复本人房源评价")
    run(db, "UPDATE listing_review SET landlord_reply=:reply,replied_at=UTC_TIMESTAMP() WHERE review_id=:id",
        reply=body.content, id=review_id)
    return ok()


def report_listing(listing_id, body, user, db):
    uid = role(user, "tenant")
    require(listing_row(db, listing_id, lock=True)["status"] == "listed", 404, "房源未公开")
    previous = one(db, """SELECT report_id FROM complaint_report WHERE reporter_id=:uid AND listing_id=:id
                    AND created_at>UTC_TIMESTAMP()-INTERVAL 24 HOUR""", uid=uid, id=listing_id)
    require(not previous, 409, "24 小时内不可重复举报同一房源")
    rid = run(db, """INSERT INTO complaint_report(reporter_id,listing_id,report_type,content)
                    VALUES (:uid,:id,:report_type,:content)""", uid=uid, id=listing_id, **body.model_dump()).lastrowid
    return ok({"report_id": rid})


def reports(user, db, page_no, page_size):
    role(user, "operator")
    return ok(page(db, "SELECT * FROM complaint_report ORDER BY report_id DESC", page=page_no, page_size=page_size))


def handle_report(report_id, body, user, db):
    uid = role(user, "operator")
    row = one(db, "SELECT * FROM complaint_report WHERE report_id=:id FOR UPDATE", id=report_id)
    require(row, 404, "举报不存在")
    require(row["status"] in {"pending", "processing"}, 409, "举报已处理")
    if body.offline:
        require(body.status == "resolved" and row["listing_id"], 422, "该举报不能下架房源")
        listing = listing_row(db, row["listing_id"], lock=True)
        require(listing["status"] != "rented", 409, "在租房源有履约中的合同")
        run(db, """UPDATE house_listing SET status='offline',pending_revision=NULL,audit_reason=:why
                   WHERE listing_id=:id""", id=row["listing_id"], why=body.content[:255])
        audit(db, uid, "report_offline", "listing", row["listing_id"], {"status": listing["status"]},
              {"status": "offline", "report_id": report_id})
        notice(db, listing["owner_user_id"], "listing", row["listing_id"], "房源因举报处理下架")
    run(db, """UPDATE complaint_report SET status=:status,handler_id=:uid,
               handle_result=:result,handled_at=UTC_TIMESTAMP() WHERE report_id=:id""",
        status=body.status, uid=uid, result=body.content, id=report_id)
    audit(db, uid, "resolve_report", "report", report_id, {"status": row["status"]}, {"status": body.status})
    notice(db, row["reporter_id"], "report", report_id, "举报已处理")
    return ok({"status": body.status})
