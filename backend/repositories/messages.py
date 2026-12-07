from backend.infrastructure.database import run


def notice(db, user_id, kind, object_id, message):
    run(db, """INSERT INTO chat_message(conversation_id,sender_type,receiver_id,type,content,related_type,related_id)
               VALUES (:conversation,'system',:uid,'notice',:message,:kind,:oid)""",
        conversation=f"system:{user_id}", uid=user_id, message=message, kind=kind, oid=object_id)


def conversation_key(listing_id, tenant_uid, landlord_uid):
    return f"{listing_id}:{tenant_uid}:{landlord_uid}"


def message(db, listing_id, tenant_uid, owner_uid, sender, kind, content, *,
            start=None, end=None, related_message=None, related_type=None, related_id=None):
    return run(db, """INSERT INTO chat_message(conversation_id,listing_id,sender_id,sender_type,
               receiver_id,type,content,start_time,end_time,related_message_id,related_type,related_id)
               VALUES (:conv,:id,:sender,'user',:receiver,:kind,:content,:start,:end,:ref,:type,:rid)""",
               conv=conversation_key(listing_id, tenant_uid, owner_uid), id=listing_id, sender=sender,
               receiver=owner_uid if sender == tenant_uid else tenant_uid, kind=kind, content=content,
               start=start, end=end, ref=related_message, type=related_type, rid=related_id).lastrowid
