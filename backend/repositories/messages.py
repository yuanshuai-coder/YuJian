from backend.infrastructure.database import run


# Keep older system notices in the same thread as the related rental activity.
# The recipient and the current viewer must both belong to that rental.
THREAD_EVENTS = """(
    SELECT m.message_id,m.conversation_id,m.listing_id,m.sender_id,m.receiver_id,m.type,m.content,
           m.start_time,m.end_time,m.related_type,m.related_id,m.sent_at,m.read_at,m.sender_type
    FROM chat_message m
    WHERE m.sender_type='user' AND (m.sender_id=:uid OR m.receiver_id=:uid)
    UNION ALL
    SELECT m.message_id,CONCAT(h.listing_id,':',t.user_id,':',p.user_id),h.listing_id,
           CASE WHEN m.receiver_id=t.user_id THEN p.user_id ELSE t.user_id END,m.receiver_id,m.type,m.content,
           m.start_time,m.end_time,m.related_type,m.related_id,m.sent_at,m.read_at,m.sender_type
    FROM chat_message m
    LEFT JOIN rental_bill b ON m.related_type='bill' AND b.bill_id=m.related_id
    LEFT JOIN lease_contract c ON c.contract_id=CASE WHEN m.related_type='contract' THEN m.related_id ELSE b.contract_id END
    LEFT JOIN rental_intent i ON i.intent_id=CASE WHEN m.related_type='rental_intent' THEN m.related_id ELSE c.intent_id END
    LEFT JOIN viewing_appointment a ON m.related_type='appointment' AND a.appt_id=m.related_id
    JOIN tenant_profile t ON t.tenant_id=COALESCE(i.tenant_id,a.tenant_id)
    JOIN house_listing h ON h.listing_id=COALESCE(i.listing_id,a.listing_id)
    JOIN landlord_profile p ON p.landlord_id=h.landlord_id
    WHERE m.sender_type='system' AND m.related_type IN ('bill','contract','rental_intent','appointment')
      AND m.receiver_id IN (t.user_id,p.user_id) AND :uid IN (t.user_id,p.user_id)
)"""


def rental_event(db, rental, sender, kind, object_id, content):
    return message(db, rental["listing_id"], rental["tenant_user_id"], rental["owner_user_id"], sender,
                   "notice", content, related_type=kind, related_id=object_id)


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
