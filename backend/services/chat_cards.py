from datetime import UTC, datetime

from backend.infrastructure.database import one


QUERIES = {
    "rental_intent": """SELECT status,move_in_date,lease_months FROM rental_intent WHERE intent_id=:id""",
    "contract": """SELECT status,start_date,end_date,rent_monthly,clause_text,version_no,
                        tenant_confirmed_at,landlord_confirmed_at FROM lease_contract WHERE contract_id=:id""",
    "handover": """SELECT c.status,h.checklist,h.tenant_confirmed_at,h.landlord_confirmed_at
                    FROM lease_contract c LEFT JOIN move_in_handover h USING(contract_id) WHERE c.contract_id=:id""",
    "bill": """SELECT b.bill_type,b.payment_status,b.amount_due,b.inspected_at,b.checkout_ack_at,
                    b.checkout_dispute,b.refund_amount,b.contract_id,c.status AS contract_status
                    FROM rental_bill b JOIN lease_contract c USING(contract_id) WHERE b.bill_id=:id""",
    "appointment": """SELECT status,start_time,end_time FROM viewing_appointment WHERE appt_id=:id""",
}


def actions(*pairs):
    return [{"action": action, "id": id} for action, id in pairs]


def lifecycle_card(kind, id, row, tenant):
    own_confirmation = "tenant_confirmed_at" if tenant else "landlord_confirmed_at"
    status = row.get("status")
    if kind == "rental_intent":
        controls = actions(("withdraw", id)) if tenant else actions(("accept-intent", id), ("reject-intent", id))
        return {"title": "租赁意向", "status": status, "move_in_date": row["move_in_date"],
                "lease_months": row["lease_months"], "actions": controls if status == "pending" else []}
    if kind == "contract":
        controls = actions(("confirm", id), ("reject-contract", id))
        if status == "movein":
            controls = actions(("handover", id))
        elif status == "active" and tenant:
            controls = actions(("checkout", id))
        elif status not in {"draft", "pending"} or row[own_confirmation]:
            controls = []
        return {"title": "租赁合同", "status": status, "start_date": row["start_date"], "end_date": row["end_date"],
                "amount": str(row["rent_monthly"]), "notes": row["clause_text"], "actions": controls}
    if kind == "handover":
        return {"title": "入住交割", "status": status, "notes": row["checklist"],
                "actions": actions(("handover", id)) if status == "movein" and not row[own_confirmation] else []}
    if kind == "bill":
        rent = row["bill_type"] == "rent"
        controls = []
        if rent and tenant and row["payment_status"] == "unpaid" and row["contract_status"] == "unpaid":
            controls = actions(("pay", id))
        elif rent and row["contract_status"] == "movein":
            controls = actions(("handover", row["contract_id"]))
        if not rent and row["payment_status"] == "unpaid" and row["contract_status"] == "active":
            if tenant and row["inspected_at"] and not row["checkout_ack_at"] and not row["checkout_dispute"]:
                controls = actions(("ack", id))
            elif not tenant:
                controls = actions(("refund" if row["checkout_ack_at"] else "inspect", id))
        return {"title": "租赁账单" if rent else "退租结算", "status": row["payment_status"],
                "amount": str(row["amount_due"]) if rent else None,
                "refund_amount": str(row["refund_amount"]) if row["refund_amount"] is not None else None,
                "actions": controls}
    return {"title": "看房预约", "status": status,
            "start_time": row["start_time"], "end_time": row["end_time"],
            "actions": actions(("cancel", id)) if tenant and status == "booked" else []}


def viewing_card(db, item, listing, tenant):
    id = item["message_id"]
    decision = one(db, """SELECT type FROM chat_message WHERE related_message_id=:id
                        AND type IN ('agree','reject') ORDER BY message_id DESC LIMIT 1""", id=id)
    status = {"agree": "accepted", "reject": "rejected"}.get(decision["type"]) if decision else "pending"
    if status == "pending" and item["start_time"] and item["start_time"].replace(tzinfo=UTC) <= datetime.now(UTC):
        status = "expired"
    controls = actions(("accept-view", id), ("reject-view", id)) if (
        status == "pending" and not tenant and not item["mine"] and listing["listing_status"] == "listed") else []
    return {"key": f"viewing_request:{id}", "title": "改期请求" if item["type"] == "reschedule" else "看房申请", "status": status,
            "start_time": item["start_time"], "end_time": item["end_time"], "actions": controls}


def attach(db, items, listing, user):
    tenant = user["role_code"] == "tenant"
    cached = {}
    verified = None
    for item in items:
        kind, object_id = item.get("related_type"), item.get("related_id")
        message_type = item.get("type")
        if message_type in {"viewing_request", "reschedule"}:
            item["business_card"] = viewing_card(db, item, listing, tenant)
        elif kind in QUERIES and object_id:
            key = (kind, object_id)
            if key not in cached:
                row = one(db, QUERIES[kind], id=object_id)
                card = ({"key": f"{kind}:{object_id}"} | lifecycle_card(kind, object_id, row, tenant)) if row else None
                if card and tenant and kind == "contract" and card["status"] in {"draft", "pending"}:
                    if verified is None:
                        verified = bool(one(db, "SELECT 1 FROM tenant_certification WHERE user_id=:id AND cert_status=1",
                                            id=user["user_id"]))
                    card["needs_identity"] = not verified
                cached[key] = card
            item["business_card"] = cached[key]
        elif message_type in {"agree", "reject", "cancel"}:
            item["business_card"] = {"title": "看房进度", "actions": []}
