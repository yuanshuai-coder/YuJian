import json

from backend.core.security import role
from backend.infrastructure.database import one, page, run
from backend.core.responses import ok, require
from backend.infrastructure.storage import asset_refs
from backend.repositories.audit import audit
from backend.repositories.messages import notice


def get_certification(user, db):
    return ok(one(db, "SELECT * FROM landlord_profile WHERE user_id=:uid", uid=role(user, "landlord")))


def submit_certification(body, user, db):
    uid = role(user, "landlord")
    asset_refs(body.materials, "certification", uid)
    run(db, "SELECT user_id FROM sys_user WHERE user_id=:uid FOR UPDATE", uid=uid)
    current = one(db, "SELECT * FROM landlord_profile WHERE user_id=:uid FOR UPDATE", uid=uid)
    require(not current or current["cert_status"] == 2, 409, "仅允许首次提交或驳回后重提")
    run(db, """INSERT INTO landlord_profile(user_id,real_name,id_no_mask,cert_material_refs)
           VALUES (:uid,:name,:mask,:materials) AS incoming ON DUPLICATE KEY UPDATE
           real_name=incoming.real_name,id_no_mask=incoming.id_no_mask,
           cert_material_refs=incoming.cert_material_refs,cert_status=0,reject_reason=NULL,
           certified_by=NULL,certified_at=NULL""",
        uid=uid, name=body.real_name, mask=body.id_no_mask, materials=json.dumps(body.materials))
    return get_certification(user, db)


def certifications(user, db, page_no, page_size):
    role(user, "operator")
    return ok(page(db, "SELECT * FROM landlord_profile WHERE cert_status=0 ORDER BY landlord_id",
                   page=page_no, page_size=page_size))


def decide_certification(landlord_id, body, user, db):
    uid = role(user, "operator")
    row = one(db, "SELECT * FROM landlord_profile WHERE landlord_id=:id FOR UPDATE", id=landlord_id)
    require(row, 404, "认证记录不存在")
    require(row["cert_status"] == 0, 409, "认证已处理")
    status = 1 if body.decision == "approve" else 2
    run(db, """UPDATE landlord_profile SET cert_status=:status,reject_reason=:reason,
               certified_by=:uid,certified_at=UTC_TIMESTAMP() WHERE landlord_id=:id""",
        id=landlord_id, uid=uid, status=status, reason=body.reason if status == 2 else None)
    audit(db, uid, "review", "landlord", landlord_id, {"status": 0}, {"status": status, "reason": body.reason})
    notice(db, row["user_id"], "landlord", landlord_id, "房东认证已处理")
    return ok({"cert_status": status})
