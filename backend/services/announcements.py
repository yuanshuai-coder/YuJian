from backend.core.clock import utc_naive
from backend.core.security import role
from backend.core.responses import require, ok
from backend.infrastructure.database import one, page, run
from backend.repositories.audit import audit
from backend.repositories.operations import config_int


def announcements(db, page_no, page_size):
    return ok(page(db, """SELECT announcement_id,title,content,published_at,starts_at,expires_at,pin_order
                    FROM announcement WHERE publish_status='published' AND
                    COALESCE(starts_at,published_at)<=UTC_TIMESTAMP() AND
                    (expires_at IS NULL OR expires_at>UTC_TIMESTAMP())
                    ORDER BY (pin_order=0),pin_order,published_at DESC,announcement_id DESC""",
                   page=page_no, page_size=page_size))


def ops_announcements(user, db, page_no, page_size):
    role(user, "operator")
    return ok(page(db, "SELECT * FROM announcement ORDER BY announcement_id DESC", page=page_no, page_size=page_size))


def save_announcement(body, user, db, announcement_id):
    uid = role(user, "operator")
    run(db, "SELECT config_id FROM system_config WHERE config_key='announcement_max_pinned' FOR UPDATE")
    max_pinned = config_int(db, "announcement_max_pinned", 3)
    if body.publish and body.pin_order:
        active = one(db, """SELECT COUNT(*) AS count FROM announcement WHERE publish_status='published'
              AND pin_order>0 AND (expires_at IS NULL OR expires_at>UTC_TIMESTAMP()) AND announcement_id<>:id""",
              id=announcement_id or 0)
        require(active["count"] < max_pinned, 409, "已达到公告置顶上限")
    before = one(db, "SELECT * FROM announcement WHERE announcement_id=:id", id=announcement_id) if announcement_id else None
    values = dict(title=body.title, content=body.content, starts=utc_naive(body.starts_at) if body.starts_at else None,
                  expires=utc_naive(body.expires_at) if body.expires_at else None,
                  pin=body.pin_order, state="published" if body.publish else "draft", uid=uid)
    if announcement_id:
        require(before, 404, "公告不存在")
        require(before["publish_status"] != "withdrawn", 409, "已撤下的公告不可编辑")
        run(db, """UPDATE announcement SET title=:title,content=:content,starts_at=:starts,expires_at=:expires,pin_order=:pin,
                   publish_status=:state,published_at=IF(:state='published',COALESCE(published_at,UTC_TIMESTAMP()),NULL),
                   updated_by=:uid WHERE announcement_id=:id""", id=announcement_id, **values)
    else:
        announcement_id = run(db, """INSERT INTO announcement(title,content,starts_at,expires_at,pin_order,publish_status,
                         publisher_id,published_at) VALUES (:title,:content,:starts,:expires,:pin,:state,:uid,
                         IF(:state='published',UTC_TIMESTAMP(),NULL))""", **values).lastrowid
    audit(db, uid, "save_announcement", "announcement", announcement_id, before, values)
    return ok({"announcement_id": announcement_id})


def withdraw_announcement(announcement_id, user, db):
    uid = role(user, "operator")
    run(db, "SELECT config_id FROM system_config WHERE config_key='announcement_max_pinned' FOR UPDATE")
    old = one(db, "SELECT publish_status FROM announcement WHERE announcement_id=:id", id=announcement_id)
    require(old, 404, "公告不存在")
    if old["publish_status"] != "withdrawn":
        run(db, """UPDATE announcement SET publish_status='withdrawn',withdrawn_at=UTC_TIMESTAMP(),
                  updated_by=:uid WHERE announcement_id=:id""", id=announcement_id, uid=uid)
        audit(db, uid, "withdraw", "announcement", announcement_id, old, {"publish_status": "withdrawn"})
    return ok()
