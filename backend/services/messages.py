from backend.core.security import role
from backend.core.responses import require, ok
from backend.infrastructure.database import one, page, run
from backend.repositories.listings import listing_row
from backend.repositories.messages import message


def contact(listing_id, body, user, db):
    uid = role(user, "tenant")
    listing = listing_row(db, listing_id)
    require(listing["status"] == "listed", 404, "房源未公开")
    mid = message(db, listing_id, uid, listing["owner_user_id"], uid, "text", body.content)
    return ok({"message_id": mid})


def chat(conversation_id, body, user, db):
    uid = role(user, "tenant", "landlord")
    previous = one(db, """SELECT listing_id,sender_id,receiver_id FROM chat_message WHERE conversation_id=:id
        AND (sender_id=:uid OR receiver_id=:uid) AND sender_type='user' ORDER BY message_id LIMIT 1""",
        id=conversation_id, uid=uid)
    require(previous, 404, "会话不存在")
    listing = listing_row(db, previous["listing_id"])
    owner = listing["owner_user_id"]
    renter = previous["receiver_id"] if previous["sender_id"] == owner else previous["sender_id"]
    mid = message(db, listing["listing_id"], renter, owner, uid, "text", body.content)
    return ok({"message_id": mid})


def messages(user, db, conversation_id, page_no, page_size):
    return ok(page(db, """SELECT * FROM chat_message WHERE (sender_id=:uid OR receiver_id=:uid)
            AND (:conv IS NULL OR conversation_id=:conv) ORDER BY message_id DESC""",
            uid=user["user_id"], conv=conversation_id, page=page_no, page_size=page_size))


def mark_read(message_id, user, db):
    uid = user["user_id"]
    require(one(db, "SELECT 1 FROM chat_message WHERE message_id=:id AND receiver_id=:uid",
                id=message_id, uid=uid), 404, "消息不存在")
    run(db, "UPDATE chat_message SET read_at=COALESCE(read_at,UTC_TIMESTAMP()) WHERE message_id=:id", id=message_id)
    return ok()
