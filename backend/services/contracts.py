import json
from decimal import Decimal
from uuid import uuid4

from backend.core.clock import add_months, today
from backend.core.money import fee_fields
from backend.core.security import role, tenant_id
from backend.core.responses import require, ok
from backend.infrastructure.database import one, page, run
from backend.repositories.audit import audit
from backend.repositories.listings import listing_row
from backend.repositories.messages import message, notice, rental_event
from backend.repositories.rentals import contract_sql, intent_row, intent_sql


def contract(db, contract_id, user, *, lock=False):
    row = one(db, contract_sql + " WHERE c.contract_id=:id", id=contract_id)
    require(row, 404, "合同不存在")
    uid = role(user, "tenant", "landlord")
    require(uid in {row["tenant_user_id"], row["owner_user_id"]}, 403, "只能访问本人合同")
    if lock:
        listing_row(db, row["listing_id"], lock=True)
        row = one(db, contract_sql + " WHERE c.contract_id=:id FOR UPDATE OF c", id=contract_id)
    return row


def new_intent(listing_id, body, user, db):
    tid = tenant_id(db, user)
    row = listing_row(db, listing_id, lock=True)
    require(row["status"] == "listed", 409, "房源不接受租赁意向")
    require(body.move_in_date >= today() and body.lease_months >= row["min_lease_months"],
            422, "入住日期或租期不符合要求")
    if body.appt_id:
        appointment = one(db, """SELECT appt_id FROM viewing_appointment WHERE appt_id=:id
                        AND tenant_id=:tenant AND listing_id=:listing AND status='completed'""",
                        id=body.appt_id, tenant=tid, listing=listing_id)
        require(appointment, 422, "预约未完成或不属于该租客与房源")
    duplicate = one(db, """SELECT intent_id FROM rental_intent WHERE listing_id=:listing
        AND tenant_id=:tenant AND status IN ('pending','accepted')""", listing=listing_id, tenant=tid)
    require(not duplicate, 409, "该房源已有待处理意向")
    intent_id = run(db, """INSERT INTO rental_intent(listing_id,tenant_id,appt_id,lease_months,move_in_date)
                       VALUES (:listing,:tenant,:appt,:months,:move_in)""",
                    listing=listing_id, tenant=tid, appt=body.appt_id,
                    months=body.lease_months, move_in=body.move_in_date).lastrowid
    notice(db, row["owner_user_id"], "rental_intent", intent_id, "收到租赁意向")
    return ok({"intent_id": intent_id, "status": "pending", "viewing_warning": not body.appt_id})


def my_intents(user, db, page_no, page_size):
    uid = role(user, "tenant", "landlord")
    return ok(page(db, intent_sql + " WHERE t.user_id=:uid OR l.user_id=:uid ORDER BY i.intent_id DESC",
                   uid=uid, page=page_no, page_size=page_size))


def withdraw(intent_id, user, db):
    uid = role(user, "tenant")
    listing_row(db, intent_row(db, intent_id)["listing_id"], lock=True)
    row = intent_row(db, intent_id)
    require(row["tenant_user_id"] == uid, 403, "只能撤回本人意向")
    require(row["status"] == "pending", 409, "意向状态已改变")
    run(db, "UPDATE rental_intent SET status='withdrawn' WHERE intent_id=:id", id=intent_id)
    notice(db, row["owner_user_id"], "rental_intent", intent_id, "租客撤回租赁意向")
    return ok({"status": "withdrawn"})


def decide_intent(intent_id, body, user, db):
    uid = role(user, "landlord")
    listing = listing_row(db, intent_row(db, intent_id)["listing_id"], lock=True)
    row = intent_row(db, intent_id)
    require(row["owner_user_id"] == uid, 403, "只能处理本人房源意向")
    require(row["status"] == "pending", 409, "意向状态已改变")
    status = "accepted" if body.decision == "approve" else "rejected"
    run(db, """UPDATE rental_intent SET status=:status,reject_reason=:reason,
               confirmed_at=UTC_TIMESTAMP() WHERE intent_id=:id""",
        id=intent_id, status=status, reason=body.reason if status == "rejected" else None)
    if status == "rejected":
        message(db, row["listing_id"], row["tenant_user_id"], uid, uid, "reject", body.reason,
                related_type="rental_intent", related_id=intent_id)
        return ok({"status": status})
    require(listing["status"] == "listed", 409, "房源已不可出租")
    competing = one(db, """SELECT c.contract_id FROM lease_contract c JOIN rental_intent i USING(intent_id)
        WHERE i.listing_id=:id AND c.status NOT IN ('ended','void')""", id=row["listing_id"])
    require(not competing, 409, "该房源已有进行中的合同")
    require(row["lease_months"] >= listing["min_lease_months"] and row["move_in_date"] >= today(),
            409, "当前租期条件已变化")
    rent = listing["rent_monthly"]
    deposit = rent * listing["deposit_months"]
    months = row["lease_months"]
    text = (f"固定租期 {months} 个月。月租 {rent:.2f} 元，押金 {deposit:.2f} 元，"
            f"服务费 {listing['service_fee']:.2f} 元，其他费用 {listing['other_fee']:.2f} 元。"
            "双方确认后一次性模拟付清。押金按退租验收结果结算。")
    require(rent * months + deposit + listing["service_fee"] + listing["other_fee"]
            <= Decimal("99999999.99"), 422, "租赁总金额超过支持上限")
    cid = run(db, """INSERT INTO lease_contract(intent_id,contract_no,rent_monthly,deposit_amount,
                   service_fee,other_fee,start_date,end_date,clause_text,lease_months)
                   VALUES (:id,:number,:rent,:deposit,:fee,:other,:start,:end,:text,:months)""",
              id=intent_id, number=f"LC-{uuid4().hex}", rent=rent, deposit=deposit, fee=listing["service_fee"],
              other=listing["other_fee"], start=row["move_in_date"], end=add_months(row["move_in_date"], months),
              text=text, months=months).lastrowid
    notice(db, row["tenant_user_id"], "contract", cid, "租赁意向已接受，请查看合同草案")
    return ok({"status": status, "contract_id": cid})


def my_contracts(user, db, page_no, page_size):
    uid = role(user, "tenant", "landlord")
    result = page(db, contract_sql + " WHERE t.user_id=:uid OR l.user_id=:uid ORDER BY c.contract_id DESC",
                  uid=uid, page=page_no, page_size=page_size)
    for row in result["items"]:
        fee_fields(row, "rent_monthly", "deposit_amount", "service_fee", "other_fee")
    return ok(result)


def get_contract(contract_id, user, db):
    row = contract(db, contract_id, user)
    current = one(db, """SELECT contract_id FROM lease_contract WHERE intent_id=:id
                         ORDER BY version_no DESC LIMIT 1""", id=row["intent_id"])
    row["current_contract_id"] = current["contract_id"]
    return ok(fee_fields(row, "rent_monthly", "deposit_amount", "service_fee", "other_fee"))


def revise(contract_id, body, user, db):
    uid = role(user, "landlord")
    row = contract(db, contract_id, user, lock=True)
    require(row["status"] in {"draft", "pending"}, 409, "只有草案可修订")
    cid = run(db, """INSERT INTO lease_contract(intent_id,contract_no,version_no,rent_monthly,deposit_amount,
                    service_fee,other_fee,start_date,end_date,clause_text,lease_months)
                    SELECT intent_id,:number,version_no+1,rent_monthly,deposit_amount,service_fee,other_fee,
                    start_date,end_date,:text,lease_months FROM lease_contract WHERE contract_id=:id""",
              number=f"LC-{uuid4().hex}", text=body.clause_text, id=contract_id).lastrowid
    run(db, "UPDATE lease_contract SET status='void',invalid_reason='已生成新草案' WHERE contract_id=:id",
        id=contract_id)
    audit(db, uid, "revise", "contract", contract_id, after={"replacement_id": cid})
    notice(db, row["tenant_user_id"], "contract", cid, "合同草案已修订，请重新确认")
    return ok({"contract_id": cid, "version_no": row["version_no"] + 1})


def reject_contract(contract_id, body, user, db):
    row = contract(db, contract_id, user, lock=True)
    require(row["status"] in {"draft", "pending"}, 409, "该合同已退出草拟阶段")
    run(db, "UPDATE lease_contract SET status='void',invalid_reason=:why WHERE contract_id=:id",
        id=contract_id, why=body.reason)
    run(db, "UPDATE rental_intent SET status='closed' WHERE intent_id=:id", id=row["intent_id"])
    message(db, row["listing_id"], row["tenant_user_id"], row["owner_user_id"], user["user_id"],
            "reject", body.reason, related_type="contract", related_id=contract_id)
    return ok({"status": "void"})


def confirm_contract(contract_id, user, db):
    row = contract(db, contract_id, user, lock=True)
    uid = user["user_id"]
    mine, other = (("tenant_confirmed_at", "landlord_confirmed_at") if uid == row["tenant_user_id"]
                   else ("landlord_confirmed_at", "tenant_confirmed_at"))
    require(row["status"] != "void", 409, "该草案已作废")
    if row[mine]:
        existing = one(db, "SELECT bill_id FROM rental_bill WHERE contract_id=:id AND bill_type='rent'", id=contract_id)
        return ok({"status": row["status"], "bill_id": existing["bill_id"] if existing else None})
    require(row["status"] in {"draft", "pending"}, 409, "当前合同不能确认")
    bid = None
    status = "pending"
    if row[other]:
        require(listing_row(db, row["listing_id"])["status"] == "listed", 409, "房源已停止出租")
        status = "unpaid"
        fees = {"rent_total": row["rent_monthly"] * row["lease_months"], "deposit": row["deposit_amount"],
                "service_fee": row["service_fee"], "other_fee": row["other_fee"]}
        bid = run(db, """INSERT INTO rental_bill(contract_id,bill_no,bill_type,fee_detail,amount_due,due_date)
                   VALUES (:id,:number,'rent',:detail,:amount,:date)""",
                  id=contract_id, number=f"RB-{contract_id}", detail=json.dumps(fee_fields(fees.copy(), *fees)),
                  amount=sum(fees.values()), date=max(row["start_date"], today())).lastrowid
        run(db, "UPDATE house_listing SET status='rented' WHERE listing_id=:id", id=row["listing_id"])
        notice(db, row["tenant_user_id"], "bill", bid, "合同已确认，请完成模拟支付")
    run(db, f"UPDATE lease_contract SET status=:status,{mine}=UTC_TIMESTAMP() WHERE contract_id=:id",
        status=status, id=contract_id)
    audit(db, uid, "confirm", "contract", contract_id, {"status": row["status"]}, {"status": status})
    rental_event(db, row, uid, "contract", contract_id,
                 "双方已确认合同" if bid else "已确认合同，等待对方确认")
    return ok({"status": status, "bill_id": bid})
