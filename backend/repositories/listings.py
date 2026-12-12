from backend.core.security import role
from backend.core.responses import require
from backend.infrastructure.database import one


def landlord(db, user):
    owner = one(db, "SELECT landlord_id FROM landlord_profile WHERE user_id=:uid AND cert_status=1",
                uid=role(user, "landlord"))
    require(owner, 403, "须先通过房东认证")
    return owner["landlord_id"]


def listing_row(db, listing_id, *, lock=False):
    row = one(db, """SELECT h.*, l.user_id AS owner_user_id FROM house_listing h
        JOIN landlord_profile l USING(landlord_id) WHERE h.listing_id=:id""" + (" FOR UPDATE OF h" if lock else ""),
        id=listing_id)
    require(row, 404, "房源不存在")
    return row


def can_read_listing(row, user):
    return row["status"] == "listed" or bool(user and (
        row["owner_user_id"] == user["user_id"] or (
            row["status"] == "offline" and row["approved_revision"] is not None
            and user["role_code"] in {"tenant", "operator", "admin"})))


listing_columns = ("district", "address_detail", "layout", "area_sqm", "orientation", "floor_info",
                   "rent_monthly", "deposit_months", "service_fee", "other_fee", "min_lease_months",
                   "allow_pet", "available_time_note", "description")

PUBLIC_LISTINGS = "status='listed' AND approved_revision IS NOT NULL"

listing_conditions = PUBLIC_LISTINGS + """
        AND (:district IS NULL OR district=:district) AND (:layout IS NULL OR layout=:layout)
        AND (:budget_min IS NULL OR rent_monthly>=:budget_min)
        AND (:budget IS NULL OR rent_monthly<=:budget)
        AND (:lease_months IS NULL OR min_lease_months<=:lease_months)
        AND (:allow_pet IS NULL OR allow_pet=:allow_pet)"""


def public_listing(row):
    item = {key: row[key] for key in (*listing_columns, "listing_id", "status") if key != "address_detail"}
    item["deposit_amount"] = row["rent_monthly"] * row["deposit_months"]
    for key in ("rent_monthly", "deposit_amount", "service_fee", "other_fee"):
        item[key] = f"{item[key]:.2f}"
    return item
