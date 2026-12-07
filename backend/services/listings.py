import json
import re

from backend.core.security import role
from backend.core.responses import ok, require
from backend.infrastructure.database import all_rows, one, page, run
from backend.infrastructure.cache import redis_client
from backend.infrastructure.storage import asset_refs
from backend.repositories.audit import audit
from backend.repositories.listings import landlord, listing_columns, listing_row
from backend.repositories.messages import notice
from backend.schemas.listings import Listing


def public_listing(row):
    item = {key: row[key] for key in (*listing_columns, "listing_id", "status") if key != "address_detail"}
    item["deposit_amount"] = row["rent_monthly"] * row["deposit_months"]
    for key in ("rent_monthly", "deposit_amount", "service_fee", "other_fee"):
        item[key] = f"{item[key]:.2f}"
    return item


def submit_revision(db, listing_id, uid, revision, payload):
    snapshot = json.dumps(payload, ensure_ascii=False)
    run(db, """UPDATE house_listing SET
               pending_revision=:snapshot,revision_no=:version,audit_reason=NULL,
               status=CASE WHEN status='listed' THEN 'listed'
                           WHEN status='offline' AND approved_revision IS NOT NULL THEN 'offline'
                           ELSE 'pending' END WHERE listing_id=:id""",
        id=listing_id, snapshot=snapshot, version=revision)
    run(db, """INSERT INTO listing_audit(listing_id,auditor_id,audit_action,snapshot_json)
               VALUES (:id,:uid,'submit',:snapshot)""", id=listing_id, uid=uid, snapshot=snapshot)
    return ok({"listing_id": listing_id, "revision_no": revision, "review_status": "pending"})


def get_search_context(user):
    uid = role(user, "tenant")
    saved = redis_client().get(f"house:search-context:{uid}")
    return ok(json.loads(saved) if saved else None)


def save_search_context(body, user):
    uid = role(user, "tenant")
    redis_client().set(f"house:search-context:{uid}", body.model_dump_json(), ex=86400)
    return ok(body.model_dump(mode="json"))


def browse(db, district, layout, budget, lease_months, allow_pet, page_no, page_size):
    result = page(db, """SELECT * FROM house_listing WHERE status='listed'
        AND (:district IS NULL OR district=:district) AND (:layout IS NULL OR layout=:layout)
        AND (:budget IS NULL OR rent_monthly<=:budget)
        AND (:months IS NULL OR min_lease_months<=:months)
        AND (:pet IS NULL OR allow_pet=:pet) ORDER BY listing_id DESC""",
        page=page_no, page_size=page_size, district=district, layout=layout, budget=budget,
        months=lease_months, pet=allow_pet)
    result["items"] = [public_listing(row) for row in result["items"]]
    return ok(result)


def compare(db, ids):
    require(len(set(ids)) == len(ids), 422, "对比房源不得重复")
    return ok([detail(id, None, db)["data"] for id in ids])


def detail(listing_id, user, db):
    row = listing_row(db, listing_id)
    owner = user and row["owner_user_id"] == user["user_id"]
    require(row["status"] == "listed" or owner, 404, "房源未公开")
    out = public_listing(row)
    if user:
        out["address_detail"] = row["address_detail"]
    if owner:
        out["revision_no"] = row["revision_no"]
        out["pending_revision"] = json.loads(row["pending_revision"]) if row["pending_revision"] else None
        out["audit_reason"] = row["audit_reason"]
    out["images"] = ["/api/files/" + img["object_url"] for img in all_rows(
        db, """SELECT object_url FROM listing_media WHERE listing_id=:id AND media_type='image'
               ORDER BY sort_order,media_id""", id=listing_id)]
    out["rating"] = one(db, """SELECT COUNT(*) AS count, AVG(rating) AS average FROM listing_review
                     WHERE listing_id=:id AND visibility='published'""", id=listing_id)
    return ok(out)


def my_listings(user, db, page_no, page_size):
    result = page(db, """SELECT h.* FROM house_listing h JOIN landlord_profile l USING(landlord_id)
        WHERE l.user_id=:uid ORDER BY h.listing_id DESC""",
        uid=role(user, "landlord"), page=page_no, page_size=page_size)
    for row in result["items"]:
        row["pending_revision"] = json.loads(row["pending_revision"]) if row["pending_revision"] else None
    return ok(result)


def create_listing(body, user, db):
    lid = landlord(db, user)
    uid = user["user_id"]
    asset_refs(body.images, "listing", uid)
    cols = ", ".join(listing_columns)
    binds = ", ".join(f":{col}" for col in listing_columns)
    listing_id = run(db, f"INSERT INTO house_listing(landlord_id,{cols}) VALUES (:lid,{binds})",
                     lid=lid, **body.model_dump(exclude={"images"})).lastrowid
    return submit_revision(db, listing_id, uid, 1, body.model_dump(mode="json"))


def edit_listing(listing_id, body, user, db):
    lid = landlord(db, user)
    uid = user["user_id"]
    asset_refs(body.images, "listing", uid)
    row = listing_row(db, listing_id, lock=True)
    require(row["landlord_id"] == lid, 403, "只能修改本人房源")
    require(row["status"] != "rented", 409, "出租中的房源不可编辑")
    return submit_revision(db, listing_id, uid, row["revision_no"] + 1, body.model_dump(mode="json"))


def pending_reviews(user, db, page_no, page_size):
    role(user, "operator")
    result = page(db, """SELECT listing_id, revision_no, pending_revision FROM house_listing
        WHERE pending_revision IS NOT NULL ORDER BY listing_id""", page=page_no, page_size=page_size)
    for row in result["items"]:
        row["pending_revision"] = json.loads(row["pending_revision"])
        description = row["pending_revision"]["description"]
        row["risk_terms"] = ["疑似站外联系方式"] if re.search(r"微信|\b1[0-9]{10}\b|\bwechat\b", description, re.I) else []
    return ok(result)


def decide_listing(listing_id, body, user, db):
    uid = role(user, "operator")
    row = listing_row(db, listing_id, lock=True)
    require(row["owner_user_id"] != uid, 403, "不能审核自己的房源")
    require(row["pending_revision"] and row["revision_no"] == body.revision_no, 409, "待审版本已变更")
    require(row["status"] != "rented", 409, "出租中的房源不可发布")
    snapshot = row["pending_revision"]
    status = row["status"]
    if body.decision == "approve":
        payload = Listing.model_validate_json(snapshot)
        cols = ", ".join(f"{col}=:{col}" for col in listing_columns)
        status = "listed" if status in {"pending", "listed"} else "offline"
        run(db, f"UPDATE house_listing SET {cols},approved_revision=:revision,status=:status WHERE listing_id=:id",
            id=listing_id, revision=body.revision_no, status=status, **payload.model_dump(exclude={"images"}))
        run(db, "DELETE FROM listing_media WHERE listing_id=:id", id=listing_id)
        for index, key in enumerate(payload.images):
            run(db, """INSERT INTO listing_media(listing_id,object_url,sort_order) VALUES (:id,:key,:position)""",
                id=listing_id, key=key, position=index)
    elif status == "pending":
        status = "offline"
    run(db, "UPDATE house_listing SET status=:status,pending_revision=NULL,audit_reason=:reason WHERE listing_id=:id",
        id=listing_id, status=status, reason=body.reason if body.decision == "reject" else None)
    run(db, """INSERT INTO listing_audit(listing_id,auditor_id,audit_action,reason,snapshot_json)
               VALUES (:id,:uid,:action,:reason,:snapshot)""",
        id=listing_id, uid=uid, action=body.decision, reason=body.reason, snapshot=snapshot)
    audit(db, uid, body.decision, "listing", listing_id, {"status": row["status"]}, {"status": status})
    notice(db, row["owner_user_id"], "listing", listing_id, "房源审核已处理")
    return ok({"status": status})


def visibility(listing_id, body, user, db):
    row = listing_row(db, listing_id, lock=True)
    uid = role(user, "landlord")
    require(row["owner_user_id"] == uid, 403, "只能操作本人房源")
    require(row["status"] != "rented" and (body.status == "offline" or
            (row["approved_revision"] is not None and not row["pending_revision"])), 409, "当前房源不能切换")
    run(db, "UPDATE house_listing SET status=:status WHERE listing_id=:id", status=body.status, id=listing_id)
    audit(db, uid, "visibility", "listing", listing_id, {"status": row["status"]}, {"status": body.status})
    return ok({"status": body.status})
