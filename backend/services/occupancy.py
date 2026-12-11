import json

from backend.core.clock import today
from backend.core.money import fee_text
from backend.core.security import role
from backend.core.responses import require, ok
from backend.infrastructure.database import one, run
from backend.infrastructure.storage import asset_refs
from backend.repositories.audit import audit
from backend.repositories.listings import listing_row
from backend.repositories.messages import notice, rental_event
from backend.services.billing import bill, settle, txn_id
from backend.services.contracts import contract


def get_handover(contract_id, user, db):
    contract(db, contract_id, user)
    row = one(db, "SELECT * FROM move_in_handover WHERE contract_id=:id", id=contract_id)
    if row:
        row["photo_refs"] = json.loads(row["photo_refs"] or "[]")
    return ok(row)


def save_handover(contract_id, body, user, db):
    asset_refs(body.photos, "handover", user["user_id"])
    row = contract(db, contract_id, user, lock=True)
    require(row["status"] == "movein", 409, "合同不在待入住状态")
    run(db, """INSERT INTO move_in_handover(contract_id,checklist,photo_refs)
      VALUES (:id,:checklist,:photos) AS incoming ON DUPLICATE KEY UPDATE
      checklist=incoming.checklist,photo_refs=incoming.photo_refs,tenant_confirmed_at=NULL,landlord_confirmed_at=NULL""",
        id=contract_id, checklist=body.checklist, photos=json.dumps(body.photos))
    rental_event(db, row, user["user_id"], "handover", contract_id, "已提交交割清单，请核对物料和交割照片")
    return get_handover(contract_id, user, db)


def confirm_handover(contract_id, user, db):
    lease = contract(db, contract_id, user, lock=True)
    row = one(db, "SELECT * FROM move_in_handover WHERE contract_id=:id", id=contract_id)
    require(row and lease["status"] in {"movein", "active"}, 409, "交割尚未登记或不可确认")
    own, other = (("tenant_confirmed_at", "landlord_confirmed_at") if user["user_id"] == lease["tenant_user_id"]
                  else ("landlord_confirmed_at", "tenant_confirmed_at"))
    if not row[own]:
        run(db, f"UPDATE move_in_handover SET {own}=UTC_TIMESTAMP() WHERE contract_id=:id", id=contract_id)
    if row[other]:
        run(db, "UPDATE lease_contract SET status='active' WHERE contract_id=:id", id=contract_id)
    if not row[own]:
        rental_event(db, lease, user["user_id"], "handover", contract_id,
                     "双方已确认交割" if row[other] else "已确认交割，等待对方确认")
    return ok({"status": "active" if row[other] else "movein"})


def apply_checkout(contract_id, body, user, db):
    role(user, "tenant")
    lease = contract(db, contract_id, user, lock=True)
    require(lease["status"] == "active", 409, "仅在租合同可以退租")
    require(body.requested_date >= today(), 422, "退租日期不能早于今天")
    existing = one(db, "SELECT bill_id FROM rental_bill WHERE contract_id=:id AND bill_type='checkout'", id=contract_id)
    require(not existing, 409, "已有退租结算申请")
    bid = run(db, """INSERT INTO rental_bill(contract_id,bill_no,bill_type,fee_detail,amount_due,due_date,
                       requested_date,request_reason,deposit_original)
                     VALUES (:id,:number,'checkout','{}',0,:day,:day,:reason,:deposit)""",
              id=contract_id, number=f"CB-{contract_id}", day=body.requested_date,
              reason=body.reason, deposit=lease["deposit_amount"]).lastrowid
    notice(db, lease["owner_user_id"], "bill", bid, "收到退租申请，请验收")
    return ok({"bill_id": bid})


def inspect_checkout(bill_id, body, user, db):
    uid = role(user, "landlord")
    row, lease = bill(db, bill_id, user)
    require(row["bill_type"] == "checkout" and row["payment_status"] == "unpaid"
            and not row["checkout_ack_at"] and lease["status"] == "active", 409, "当前账单不可验收")
    require(body.deduction_amount <= row["deposit_original"], 422, "扣款不得超过原押金")
    amount = row["deposit_original"] - body.deduction_amount
    details = {"deposit_original": fee_text(row["deposit_original"]), "deduction_amount": fee_text(body.deduction_amount),
               "deduction_reason": body.deduction_reason, "refund_amount": fee_text(amount)}
    run(db, """UPDATE rental_bill SET inspection_note=:note,inspected_at=UTC_TIMESTAMP(),
               deduction_amount=:deduction,deduction_reason=:reason,refund_amount=:refund,
               checkout_dispute=NULL,fee_detail=:detail WHERE bill_id=:id""", id=bill_id, note=body.inspection_note,
        deduction=body.deduction_amount, reason=body.deduction_reason, refund=amount,
        detail=json.dumps(details, ensure_ascii=False))
    audit(db, uid, "inspect_checkout", "bill", bill_id,
          {"deduction_amount": row["deduction_amount"], "refund_amount": row["refund_amount"]}, details)
    notice(db, lease["tenant_user_id"], "bill", bill_id, "退租验收完成，请核对押金结算")
    return ok(details)


def acknowledge(bill_id, body, user, db):
    role(user, "tenant")
    row, lease = bill(db, bill_id, user)
    require(row["bill_type"] == "checkout" and row["inspected_at"] and row["payment_status"] == "unpaid"
            and not row["checkout_dispute"] and lease["status"] == "active", 409, "当前账单不可核对")
    if row["checkout_ack_at"]:
        require(body.decision == "confirm", 409, "结算已确认")
        return ok({"status": "confirm"})
    if body.decision == "confirm":
        run(db, "UPDATE rental_bill SET checkout_ack_at=UTC_TIMESTAMP() WHERE bill_id=:id", id=bill_id)
    else:
        require(body.reason, 422, "请填写异议原因")
        run(db, "UPDATE rental_bill SET checkout_dispute=:reason WHERE bill_id=:id", reason=body.reason, id=bill_id)
    audit(db, user["user_id"], "checkout_decision", "bill", bill_id, after=body.model_dump())
    notice(db, lease["owner_user_id"], "bill", bill_id,
           "租客已确认退租账单" if body.decision == "confirm" else "租客对退租账单提出异议")
    return ok({"status": body.decision})


def refund(bill_id, user, db):
    uid = role(user, "landlord")
    row, lease = bill(db, bill_id, user)
    require(row["bill_type"] == "checkout", 409, "不是退租账单")
    if row["payment_status"] == "paid":
        return ok({"status": "paid", "txn_id": txn_id(db, bill_id, "refund"), "simulated": True})
    require(row["inspected_at"] and row["checkout_ack_at"] and row["refund_amount"] is not None
            and lease["status"] == "active", 409, "退租尚未验收或尚未确认")
    tid = settle(db, row, uid, "refund", row["refund_amount"])
    run(db, "UPDATE rental_bill SET payment_status='paid',completed_at=UTC_TIMESTAMP() WHERE bill_id=:id", id=bill_id)
    run(db, "UPDATE lease_contract SET status='ended' WHERE contract_id=:id", id=row["contract_id"])
    run(db, "UPDATE rental_intent SET status='closed' WHERE intent_id=:id", id=lease["intent_id"])
    run(db, "UPDATE house_listing SET status='offline' WHERE listing_id=:id", id=lease["listing_id"])
    audit(db, uid, "mock_refund", "bill", bill_id, {"status": "unpaid"}, {"status": "paid", "txn_id": tid})
    notice(db, lease["tenant_user_id"], "bill", bill_id, "退租结算完成")
    notice(db, uid, "bill", bill_id, "退租结算完成，可选择重新上架")
    return ok({"status": "paid", "txn_id": tid, "simulated": True})


def checkout_listing_action(bill_id, body, user, db):
    role(user, "landlord")
    row, lease = bill(db, bill_id, user)
    require(row["bill_type"] == "checkout" and row["payment_status"] == "paid", 409, "退租尚未结清")
    require(not row["listing_action"] or row["listing_action"] == body.action, 409, "上架选择已经保存")
    if not row["listing_action"]:
        listing = listing_row(db, lease["listing_id"])
        require(listing["status"] == "offline", 409, "房源状态已变化")
        if body.action == "relist":
            require(listing["approved_revision"] is not None and not listing["pending_revision"], 409, "房源须先通过审核")
            run(db, "UPDATE house_listing SET status='listed' WHERE listing_id=:id", id=lease["listing_id"])
        run(db, "UPDATE rental_bill SET listing_action=:action WHERE bill_id=:id", id=bill_id, action=body.action)
        audit(db, user["user_id"], "checkout_listing_action", "bill", bill_id, after=body.model_dump())
    return ok({"action": body.action})
