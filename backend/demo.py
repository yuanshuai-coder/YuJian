"""Opt-in fixtures for a local teaching database."""

import base64
import io
import os
from datetime import timedelta

from .core.clock import add_months, today
from .core.security import hasher
from .infrastructure.database import engine, one, run
from .infrastructure.storage import bucket, ensure_bucket
from .repositories.audit import audit


TENANT_PHONE = "19000000101"
LANDLORD_PHONE = "19000000102"
PLACEHOLDER = base64.b64decode(
    "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/aU8AAAAASUVORK5CYII="
)


def seed(password):
    if os.getenv("HOUSE_DEMO_VERIFICATION") != "1":
        raise ValueError("请先在本地开启 HOUSE_DEMO_VERIFICATION")
    with engine().begin() as db:
        if one(db, "SELECT user_id FROM sys_user WHERE phone IN (:tenant,:owner)",
               tenant=TENANT_PHONE, owner=LANDLORD_PHONE):
            raise ValueError("演示手机号已存在")
        tenant = run(db, """INSERT INTO sys_user(phone,password_hash,role_code)
                          VALUES (:phone,:digest,'tenant')""",
                     phone=TENANT_PHONE, digest=hasher.hash(password)).lastrowid
        owner = run(db, """INSERT INTO sys_user(phone,password_hash,role_code)
                         VALUES (:phone,:digest,'landlord')""",
                    phone=LANDLORD_PHONE, digest=hasher.hash(password)).lastrowid
        tenant_id = run(db, """INSERT INTO tenant_profile(user_id,budget_max,district,lease_months)
                               VALUES (:uid,2500,'虚构城区',2)""", uid=tenant).lastrowid
        owner_id = run(db, """INSERT INTO landlord_profile(user_id,real_name,id_no_mask,cert_status)
                              VALUES (:uid,'演示房东','99******01',1)""", uid=owner).lastrowid
        lid = run(db, """INSERT INTO house_listing(landlord_id,district,address_detail,layout,area_sqm,
                          rent_monthly,deposit_months,service_fee,other_fee,min_lease_months,
                          available_time_note,description,status,approved_revision)
                         VALUES (:owner,'虚构城区','演示路 100 号','一室一厅',55,1500,1,0,0,2,
                          '周六日 10:00–18:00','教学演示房源，图片为占位示例','listed',0)""", owner=owner_id).lastrowid
        audit(db, owner, "initial_publication", "listing", lid, after={"status": "listed", "source": "demo"})
        client = ensure_bucket()
        for index in range(3):
            key = f"listing/{owner}/{lid:016x}{index:016x}.png"
            client.put_object(bucket, key, io.BytesIO(PLACEHOLDER), len(PLACEHOLDER), content_type="image/png")
            run(db, """INSERT INTO listing_media(listing_id,object_url,sort_order)
                       VALUES (:id,:key,:position)""", id=lid, key=key, position=index)
        start = today() + timedelta(days=7)
        iid = run(db, """INSERT INTO rental_intent(listing_id,tenant_id,lease_months,move_in_date,
                          status,confirmed_at) VALUES (:lid,:tid,2,:day,'accepted',UTC_TIMESTAMP())""",
                  lid=lid, tid=tenant_id, day=start).lastrowid
        cid = run(db, """INSERT INTO lease_contract(intent_id,contract_no,rent_monthly,deposit_amount,service_fee,
                          other_fee,lease_months,start_date,end_date,clause_text)
                         VALUES (:iid,:number,1500,1500,0,0,2,:start,:end,:clause)""",
                  iid=iid, number=f"DEMO-{iid}", start=start, end=add_months(start, 2),
                  clause="教学模拟；固定租期两个月，月租与押金各 1500 元，一次性模拟付款。").lastrowid
        return {"tenant_phone": TENANT_PHONE, "landlord_phone": LANDLORD_PHONE, "listing_id": lid, "draft_id": cid}
