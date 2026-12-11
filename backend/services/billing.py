import json

from backend.core.money import fee_fields
from backend.core.security import role
from backend.core.responses import require, ok
from backend.infrastructure.database import one, page, run
from backend.repositories.audit import audit
from backend.repositories.messages import notice, rental_event
from backend.repositories.rentals import bill_sql
from backend.services.contracts import contract


def bill(db, bill_id, user):
    row = one(db, "SELECT contract_id FROM rental_bill WHERE bill_id=:id", id=bill_id)
    require(row, 404, "账单不存在")
    lease = contract(db, row["contract_id"], user, lock=True)
    return one(db, "SELECT * FROM rental_bill WHERE bill_id=:id FOR UPDATE", id=bill_id), lease


def bill_output(row):
    row["fee_detail"] = json.loads(row["fee_detail"])
    return fee_fields(row, "amount_due", "deposit_original", "deduction_amount", "refund_amount")


def settle(db, row, uid, direction, amount):
    biz_no = f"{direction}:{row['bill_id']}"
    if amount > 0:
        return run(db, """INSERT INTO payment_txn(contract_id,bill_id,txn_type,amount,biz_no,created_by)
                          VALUES (:cid,:bid,:direction,:amount,:number,:uid)""",
                   cid=row["contract_id"], bid=row["bill_id"], direction=direction,
                   amount=amount, number=biz_no, uid=uid).lastrowid
    return None


def txn_id(db, bill_id, direction):
    found = one(db, "SELECT txn_id FROM payment_txn WHERE biz_no=:number", number=f"{direction}:{bill_id}")
    return found["txn_id"] if found else None


def my_bills(user, db, page_no, page_size):
    uid = role(user, "tenant", "landlord")
    result = page(db, bill_sql + " WHERE t.user_id=:uid OR l.user_id=:uid ORDER BY b.bill_id DESC",
                  uid=uid, page=page_no, page_size=page_size)
    result["items"] = [bill_output(row) for row in result["items"]]
    return ok(result)


def mock_payment(bill_id, user, db):
    uid = role(user, "tenant")
    row, lease = bill(db, bill_id, user)
    require(row["bill_type"] == "rent", 409, "该账单无需付款")
    if row["payment_status"] == "paid":
        return ok({"status": "paid", "txn_id": txn_id(db, bill_id, "receipt"), "simulated": True})
    require(lease["status"] == "unpaid", 409, "合同不在待支付状态")
    transaction = settle(db, row, uid, "receipt", row["amount_due"])
    run(db, "UPDATE rental_bill SET payment_status='paid',completed_at=UTC_TIMESTAMP() WHERE bill_id=:id", id=bill_id)
    run(db, "UPDATE lease_contract SET status='movein' WHERE contract_id=:id", id=row["contract_id"])
    audit(db, uid, "mock_payment", "bill", bill_id, {"status": "unpaid"}, {"status": "paid", "txn_id": transaction})
    notice(db, lease["owner_user_id"], "bill", bill_id, "模拟付款已完成")
    rental_event(db, lease, uid, "handover", row["contract_id"], "租赁账单已支付，可以开始入住交割")
    return ok({"status": "paid", "txn_id": transaction, "simulated": True})
