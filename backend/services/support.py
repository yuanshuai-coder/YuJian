from backend.core.security import role
from backend.core.responses import require, ok
from backend.infrastructure.database import one, page, run
from backend.repositories.messages import notice


def support_phone():
    return ok({"phone": "000-0000-0000"})


def open_ticket(body, user, db):
    uid = role(user, "tenant", "landlord")
    nid = run(db, "INSERT INTO support_ticket(user_id,subject,content) VALUES (:uid,:subject,:content)",
              uid=uid, **body.model_dump()).lastrowid
    return ok({"ticket_id": nid})


def get_tickets(user, db, ops, page_no, page_size):
    uid = role(user, "operator") if ops else role(user, "tenant", "landlord")
    where = "" if ops else " WHERE user_id=:uid"
    return ok(page(db, f"SELECT * FROM support_ticket{where} ORDER BY ticket_id DESC",
                   uid=uid, page=page_no, page_size=page_size))


def reply_ticket(ticket_id, body, user, db):
    uid = role(user, "operator")
    row = one(db, "SELECT * FROM support_ticket WHERE ticket_id=:id FOR UPDATE", id=ticket_id)
    require(row, 404, "工单不存在")
    require(not row["handled_at"], 409, "工单已处理")
    run(db, """UPDATE support_ticket SET reply=:reply,handled_by=:uid,handled_at=UTC_TIMESTAMP()
               WHERE ticket_id=:id""", id=ticket_id, uid=uid, reply=body.content)
    notice(db, row["user_id"], "support_ticket", ticket_id, "人工客服已回复")
    return ok()
