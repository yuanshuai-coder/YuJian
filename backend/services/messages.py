import json

from fastapi.encoders import jsonable_encoder

from backend.core.security import limited, role
from backend.core.responses import require, ok
from backend.infrastructure.database import all_rows, one, page, run
from backend.repositories.listings import listing_row
from backend.repositories.messages import THREAD_EVENTS, conversation_key, message
from backend.services import chat_cards, files


LISTING_CARD_FIELDS = ("listing_id", "district", "layout", "area_sqm", "rent_monthly", "min_lease_months", "allow_pet")
PLATFORM_NOTICE = """sender_type='system'
    AND COALESCE(related_type,'') NOT IN ('bill','contract','rental_intent','appointment','handover')"""


def unread_notifications(user, db):
    uid = role(user, "tenant", "landlord")
    row = one(db, f"""SELECT COUNT(*) AS unread FROM chat_message
        WHERE receiver_id=:uid AND read_at IS NULL AND {PLATFORM_NOTICE}""", uid=uid)
    return ok(row)


def read_notifications(ids, user, db):
    uid = role(user, "tenant", "landlord")
    params = {f"id{index}": id for index, id in enumerate(ids)}
    placeholders = ",".join(f":{key}" for key in params)
    run(db, f"""UPDATE chat_message SET read_at=UTC_TIMESTAMP()
        WHERE receiver_id=:uid AND read_at IS NULL AND {PLATFORM_NOTICE}
          AND message_id IN ({placeholders})""", uid=uid, **params)
    return ok()


def thread_info(db, conversation_id, uid):
    record = one(db, f"""SELECT m.conversation_id,m.listing_id,m.sender_id,m.receiver_id,
                  h.district,h.layout,h.status AS listing_status,h.rent_monthly,
                  h.area_sqm,h.min_lease_months,h.allow_pet,peer.display_name AS other_name,
                  peer.avatar_key IS NOT NULL AS has_avatar,
                  h.approved_revision IS NOT NULL AND EXISTS (
                    SELECT 1 FROM listing_media media WHERE media.listing_id=h.listing_id AND media.media_type='image'
                  ) AS has_cover
                FROM {THREAD_EVENTS} m LEFT JOIN house_listing h USING(listing_id)
                LEFT JOIN sys_user peer ON peer.user_id=CASE WHEN m.sender_id=:uid THEN m.receiver_id ELSE m.sender_id END
                WHERE m.conversation_id=:id ORDER BY message_id DESC LIMIT 1""", id=conversation_id, uid=uid)
    require(record, 404, "会话不存在")
    return {**record, "other_id": record["receiver_id"] if record["sender_id"] == uid else record["sender_id"]}


def public_thread(record):
    info = {key: record[key] for key in (
        "conversation_id", "listing_id", "district", "layout", "listing_status", "other_id",
    )}
    info.update(peer_info(record))
    if record["listing_status"]:
        info["listing"] = {field: record.get(field) for field in LISTING_CARD_FIELDS}
        info["listing"]["cover"] = (f"/api/conversations/{record['conversation_id']}/cover"
                                    if record.get("has_cover") else None)
    return info


def peer_info(record):
    return {"other_name": record.get("other_name"),
            "other_avatar": (f"/api/conversations/{record['conversation_id']}/avatar"
                             if record.get("has_avatar") else None)}


def peer_avatar(db, user, peer_id, if_none_match):
    peer = one(db, "SELECT avatar_key FROM sys_user WHERE user_id=:id", id=peer_id)
    require(peer and peer["avatar_key"], 404, "暂无头像")
    return files.download(peer["avatar_key"], user, db, if_none_match, conversation_avatar_uid=peer_id)


def conversation_avatar(conversation_id, user, db, if_none_match):
    record = thread_info(db, conversation_id, role(user, "tenant", "landlord"))
    return peer_avatar(db, user, record["other_id"], if_none_match)


def listing_contact(listing_id, user, db):
    role(user, "tenant")
    listing = listing_row(db, listing_id)
    require(listing["status"] == "listed" and listing["approved_revision"] is not None, 404, "房源未公开")
    return listing


def contact_avatar(listing_id, user, db, if_none_match):
    listing = listing_contact(listing_id, user, db)
    return peer_avatar(db, user, listing["owner_user_id"], if_none_match)


def conversation_cover(conversation_id, user, db, if_none_match):
    uid = role(user, "tenant", "landlord")
    record = thread_info(db, conversation_id, uid)
    require(record["has_cover"], 404, "暂无房源照片")
    photo = one(db, """SELECT object_url FROM listing_media
        WHERE listing_id=:id AND media_type='image' ORDER BY sort_order,media_id LIMIT 1""", id=record["listing_id"])
    require(photo, 404, "暂无房源照片")
    return files.download(photo["object_url"], user, db, if_none_match, conversation_listing_id=record["listing_id"])


def contact_preview(listing_id, user, db):
    listing = listing_contact(listing_id, user, db)
    uid = user["user_id"]
    key = conversation_key(listing_id, uid, listing["owner_user_id"])
    exists = one(db, f"SELECT 1 FROM {THREAD_EVENTS} m WHERE m.conversation_id=:id LIMIT 1", id=key, uid=uid)
    peer = one(db, "SELECT display_name,avatar_key FROM sys_user WHERE user_id=:id", id=listing["owner_user_id"])
    return ok({"conversation_id": key, "listing_id": listing_id, "district": listing["district"],
               "layout": listing["layout"], "listing_status": listing["status"],
               "other_id": listing["owner_user_id"], "started": bool(exists),
               "other_name": peer["display_name"],
               "other_avatar": f"/api/listings/{listing_id}/contact-avatar" if peer["avatar_key"] else None})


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
    previous = thread_info(db, conversation_id, uid)
    require(previous["listing_id"] is not None, 409, "房源已删除，此会话只可查看")
    listing = listing_row(db, previous["listing_id"])
    owner = listing["owner_user_id"]
    renter = previous["receiver_id"] if previous["sender_id"] == owner else previous["sender_id"]
    require(uid in {renter, owner} and conversation_key(listing["listing_id"], renter, owner) == conversation_id,
            404, "会话不存在")
    return send_message(db, listing, renter, owner, uid, body)


def conversations(user, db, page_no, page_size):
    uid = role(user, "tenant", "landlord")
    result = page(db, f"""WITH ranked AS (
            SELECT m.conversation_id,m.listing_id,m.message_id,m.sent_at,
                   CASE WHEN m.related_type='listing_card' THEN '分享了房源' ELSE m.content END AS content,
                   CASE WHEN m.sender_id=:uid THEN m.receiver_id ELSE m.sender_id END AS other_id,
                   ROW_NUMBER() OVER (PARTITION BY m.conversation_id ORDER BY m.message_id DESC) AS rn,
                   SUM(CASE WHEN m.receiver_id=:uid AND m.read_at IS NULL THEN 1 ELSE 0 END)
                     OVER (PARTITION BY m.conversation_id) AS unread
            FROM {THREAD_EVENTS} m
        )
        SELECT r.conversation_id,r.listing_id,r.other_id,r.content,r.sent_at,r.unread,
               h.district,h.layout,h.status AS listing_status,peer.display_name AS other_name,
               peer.avatar_key IS NOT NULL AS has_avatar
        FROM ranked r LEFT JOIN house_listing h USING(listing_id) LEFT JOIN sys_user peer ON peer.user_id=r.other_id
        WHERE r.rn=1 ORDER BY r.message_id DESC""", uid=uid, page=page_no, page_size=page_size)
    for row in result["items"]:
        row.update(peer_info(row))
        row.pop("has_avatar")
    return ok(result)


def conversation_messages(conversation_id, user, db, *, before, after, size):
    uid = role(user, "tenant", "landlord")
    require(not (before and after), 422, "请只指定一个消息位置")
    info = public_thread(thread_info(db, conversation_id, uid))
    order = "ASC" if after else "DESC"
    rows = all_rows(db, f"""SELECT message_id,type,content,sent_at,read_at,related_type,related_id,start_time,end_time,
          sender_type='user' AND sender_id=:uid AS mine,receiver_id=:uid AS incoming FROM {THREAD_EVENTS} m
        WHERE conversation_id=:id AND (:before IS NULL OR message_id < :before)
          AND (:after IS NULL OR message_id > :after)
        ORDER BY message_id {order} LIMIT :limit""",
                    id=conversation_id, uid=uid, before=before, after=after, limit=size + 1)
    items = rows[:size] if after else list(reversed(rows[:size]))
    for item in items:
        if item.get("related_type") == "listing_card":
            item["listing_card"] = json.loads(item["content"])
            item["listing_card"]["cover"] = info.get("listing", {}).get("cover")
            item["content"] = "分享了房源"
    chat_cards.attach(db, items, info, user)
    return ok({"conversation": info, "items": items, "has_older": not after and len(rows) > size})


def read_conversation(conversation_id, user, db, through):
    uid = role(user, "tenant", "landlord")
    thread_info(db, conversation_id, uid)
    run(db, f"""UPDATE chat_message original
        JOIN {THREAD_EVENTS} event ON event.message_id=original.message_id
        SET original.read_at=UTC_TIMESTAMP()
        WHERE event.conversation_id=:id AND original.receiver_id=:uid
            AND original.read_at IS NULL AND original.message_id<=:through""",
        id=conversation_id, uid=uid, through=through)
    return ok()


def messages(user, db, conversation_id, page_no, page_size, *, include_chat=True, include_rental=True):
    return ok(page(db, f"""SELECT * FROM chat_message WHERE (sender_id=:uid OR receiver_id=:uid)
            AND (:conv IS NULL OR conversation_id=:conv)
            AND (:include_rental OR ({PLATFORM_NOTICE}))
            AND (:include_chat OR sender_type<>'user' OR type<>'text') ORDER BY message_id DESC""",
            uid=user["user_id"], conv=conversation_id, include_chat=include_chat, include_rental=include_rental,
            page=page_no, page_size=page_size))


def mark_read(message_id, user, db):
    uid = user["user_id"]
    require(one(db, "SELECT 1 FROM chat_message WHERE message_id=:id AND receiver_id=:uid",
                id=message_id, uid=uid), 404, "消息不存在")
    run(db, "UPDATE chat_message SET read_at=COALESCE(read_at,UTC_TIMESTAMP()) WHERE message_id=:id", id=message_id)
    return ok()
