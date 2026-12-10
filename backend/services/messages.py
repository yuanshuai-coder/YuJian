import json

from fastapi.encoders import jsonable_encoder

from backend.core.security import limited, role
from backend.core.responses import require, ok
from backend.infrastructure.database import all_rows, one, page, run
from backend.repositories.listings import listing_row
from backend.repositories.messages import conversation_key, message


TEXT_THREAD = """conversation_id=:id AND (sender_id=:uid OR receiver_id=:uid)
                 AND sender_type='user' AND type='text'"""
LISTING_CARD_FIELDS = ("listing_id", "district", "layout", "area_sqm", "rent_monthly", "min_lease_months", "allow_pet")


def thread_info(db, conversation_id, uid):
    record = one(db, f"""SELECT m.conversation_id,m.listing_id,m.sender_id,m.receiver_id,
                  h.district,h.layout,h.status AS listing_status
                FROM chat_message m LEFT JOIN house_listing h USING(listing_id)
                WHERE {TEXT_THREAD} ORDER BY message_id DESC LIMIT 1""", id=conversation_id, uid=uid)
    require(record, 404, "会话不存在")
    return {**record, "other_id": record["receiver_id"] if record["sender_id"] == uid else record["sender_id"]}


def public_thread(record):
    return {key: record[key] for key in (
        "conversation_id", "listing_id", "district", "layout", "listing_status", "other_id",
    )}


def contact_preview(listing_id, user, db):
    uid = role(user, "tenant")
    listing = listing_row(db, listing_id)
    require(listing["status"] == "listed" and listing["approved_revision"] is not None, 404, "房源未公开")
    key = conversation_key(listing_id, uid, listing["owner_user_id"])
    exists = one(db, f"SELECT 1 FROM chat_message WHERE {TEXT_THREAD} LIMIT 1", id=key, uid=uid)
    return ok({"conversation_id": key, "listing_id": listing_id, "district": listing["district"],
               "layout": listing["layout"], "listing_status": listing["status"],
               "other_id": listing["owner_user_id"], "started": bool(exists)})


def send_message(db, listing, renter, owner, uid, body):
    limited(f"house:chat-send:{uid}", 30, 60)
    listing_id = listing["listing_id"]
    if body is None:
        require(listing["status"] == "listed" and listing["approved_revision"] is not None, 404, "房源未公开")
        snapshot = jsonable_encoder({field: listing[field] for field in LISTING_CARD_FIELDS})
        snapshot["rent_monthly"] = f"{listing['rent_monthly']:.2f}"
        mid = message(db, listing_id, renter, owner, uid, "text", json.dumps(snapshot, ensure_ascii=False),
                      related_type="listing_card", related_id=listing_id)
    else:
        mid = message(db, listing_id, renter, owner, uid, "text", body.content)
    return ok({"message_id": mid, "conversation_id": conversation_key(listing_id, renter, owner)})


def contact(listing_id, body, user, db):
    uid = role(user, "tenant")
    listing = listing_row(db, listing_id)
    require(listing["status"] == "listed" and listing["approved_revision"] is not None, 404, "房源未公开")
    return send_message(db, listing, uid, listing["owner_user_id"], uid, body)


def chat(conversation_id, body, user, db):
    uid = role(user, "tenant", "landlord")
    previous = one(db, """SELECT listing_id,sender_id,receiver_id FROM chat_message WHERE conversation_id=:id
        AND (sender_id=:uid OR receiver_id=:uid) AND sender_type='user' ORDER BY message_id LIMIT 1""",
        id=conversation_id, uid=uid)
    require(previous, 404, "会话不存在")
    require(previous["listing_id"] is not None, 409, "房源已删除，此会话只可查看")
    listing = listing_row(db, previous["listing_id"])
    owner = listing["owner_user_id"]
    renter = previous["receiver_id"] if previous["sender_id"] == owner else previous["sender_id"]
    require(uid in {renter, owner} and conversation_key(listing["listing_id"], renter, owner) == conversation_id,
            404, "会话不存在")
    return send_message(db, listing, renter, owner, uid, body)


def conversations(user, db, page_no, page_size):
    uid = role(user, "tenant", "landlord")
    return ok(page(db, """WITH ranked AS (
            SELECT m.conversation_id,m.listing_id,m.message_id,m.sent_at,
                   CASE WHEN m.related_type='listing_card' THEN '分享了房源' ELSE m.content END AS content,
                   CASE WHEN m.sender_id=:uid THEN m.receiver_id ELSE m.sender_id END AS other_id,
                   ROW_NUMBER() OVER (PARTITION BY m.conversation_id ORDER BY m.message_id DESC) AS rn,
                   SUM(CASE WHEN m.receiver_id=:uid AND m.read_at IS NULL THEN 1 ELSE 0 END)
                     OVER (PARTITION BY m.conversation_id) AS unread
            FROM chat_message m WHERE (m.sender_id=:uid OR m.receiver_id=:uid)
                AND m.sender_type='user' AND m.type='text'
        )
        SELECT r.conversation_id,r.listing_id,r.other_id,r.content,r.sent_at,r.unread,
               h.district,h.layout,h.status AS listing_status
        FROM ranked r LEFT JOIN house_listing h USING(listing_id)
        WHERE r.rn=1 ORDER BY r.message_id DESC""", uid=uid, page=page_no, page_size=page_size))


def conversation_messages(conversation_id, user, db, *, before, after, size):
    uid = role(user, "tenant", "landlord")
    require(not (before and after), 422, "请只指定一个消息位置")
    info = public_thread(thread_info(db, conversation_id, uid))
    order = "ASC" if after else "DESC"
    rows = all_rows(db, f"""SELECT message_id,content,sent_at,read_at,related_type,sender_id=:uid AS mine FROM chat_message
        WHERE {TEXT_THREAD} AND (:before IS NULL OR message_id < :before)
          AND (:after IS NULL OR message_id > :after)
        ORDER BY message_id {order} LIMIT :limit""",
                    id=conversation_id, uid=uid, before=before, after=after, limit=size + 1)
    items = rows[:size] if after else list(reversed(rows[:size]))
    cover = None
    if info["listing_id"] and any(item.get("related_type") == "listing_card" for item in items):
        photo = one(db, """SELECT m.object_url FROM listing_media m
            JOIN house_listing h USING(listing_id) JOIN landlord_profile p USING(landlord_id)
            WHERE m.listing_id=:id AND m.media_type='image'
              AND ((h.status='listed' AND h.approved_revision IS NOT NULL) OR p.user_id=:uid)
            ORDER BY m.sort_order,m.media_id LIMIT 1""", id=info["listing_id"], uid=uid)
        if photo:
            cover = "/api/files/" + photo["object_url"]
    for item in items:
        if item.pop("related_type", None) == "listing_card":
            item["listing_card"] = json.loads(item["content"])
            item["listing_card"]["cover"] = cover
            item["content"] = "分享了房源"
    return ok({"conversation": info, "items": items, "has_older": not after and len(rows) > size})


def read_conversation(conversation_id, user, db, through):
    uid = role(user, "tenant", "landlord")
    thread_info(db, conversation_id, uid)
    run(db, """UPDATE chat_message SET read_at=UTC_TIMESTAMP()
        WHERE conversation_id=:id AND receiver_id=:uid AND sender_type='user' AND type='text'
            AND read_at IS NULL AND message_id<=:through""", id=conversation_id, uid=uid, through=through)
    return ok()


def messages(user, db, conversation_id, page_no, page_size, *, include_chat=True):
    return ok(page(db, """SELECT * FROM chat_message WHERE (sender_id=:uid OR receiver_id=:uid)
            AND (:conv IS NULL OR conversation_id=:conv)
            AND (:include_chat OR sender_type<>'user' OR type<>'text') ORDER BY message_id DESC""",
            uid=user["user_id"], conv=conversation_id, include_chat=include_chat, page=page_no, page_size=page_size))


def mark_read(message_id, user, db):
    uid = user["user_id"]
    require(one(db, "SELECT 1 FROM chat_message WHERE message_id=:id AND receiver_id=:uid",
                id=message_id, uid=uid), 404, "消息不存在")
    run(db, "UPDATE chat_message SET read_at=COALESCE(read_at,UTC_TIMESTAMP()) WHERE message_id=:id", id=message_id)
    return ok()
