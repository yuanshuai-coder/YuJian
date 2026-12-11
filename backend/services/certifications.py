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


def my_identity(user, db):
    uid = role(user, "tenant", "landlord")
    table = "tenant_certification" if user["role_code"] == "tenant" else "landlord_profile"
    return ok(one(db, f"""SELECT cert_status,real_name,id_no_mask,reject_reason
                        FROM {table} WHERE user_id=:uid""", uid=uid))


def submit_identity(body, user, db):
    uid = role(user, "tenant", "landlord")
    if user["role_code"] == "landlord":
        submit_certification(body, user, db)
        return my_identity(user, db)
    asset_refs(body.materials, "certification", uid)
    run(db, "SELECT user_id FROM sys_user WHERE user_id=:uid FOR UPDATE", uid=uid)
    existing = one(db, "SELECT cert_status FROM tenant_certification WHERE user_id=:uid FOR UPDATE", uid=uid)
    require(not existing or existing["cert_status"] == 2, 409, "仅允许首次提交或驳回后重提")
    run(db, """INSERT INTO tenant_certification(user_id,real_name,id_no_mask,cert_material_refs)
        VALUES (:uid,:name,:mask,:materials) AS incoming ON DUPLICATE KEY UPDATE
        real_name=incoming.real_name,id_no_mask=incoming.id_no_mask,cert_material_refs=incoming.cert_material_refs,
        cert_status=0,reject_reason=NULL,certified_by=NULL,certified_at=NULL""",
        uid=uid,name=body.real_name,mask=body.id_no_mask,materials=json.dumps(body.materials))
    return my_identity(user, db)


def tenant_review_queue(user, db, page_no, page_size):
    role(user, "operator")
    return ok(page(db, """SELECT user_id,real_name,id_no_mask,cert_material_refs
        FROM tenant_certification WHERE cert_status=0 ORDER BY user_id""", page=page_no, page_size=page_size))


def decide_tenant_certification(tenant_uid, body, user, db):
    uid = role(user, "operator")
    row = one(db, "SELECT cert_status FROM tenant_certification WHERE user_id=:id FOR UPDATE", id=tenant_uid)
    require(row, 404, "认证记录不存在")
    require(row["cert_status"] == 0, 409, "认证已处理")
    status = 1 if body.decision == "approve" else 2
    run(db, """UPDATE tenant_certification SET cert_status=:status,reject_reason=:reason,
        certified_by=:uid,certified_at=UTC_TIMESTAMP() WHERE user_id=:id""",
        status=status, reason=body.reason if status == 2 else None, uid=uid, id=tenant_uid)
    audit(db, uid, "review", "tenant_certification", tenant_uid, {"status": 0}, {"status": status, "reason": body.reason})
    notice(db, tenant_uid, "tenant_certification", tenant_uid, "实名认证已处理")
    return ok({"cert_status": status})
