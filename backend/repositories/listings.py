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


listing_columns = ("district", "address_detail", "layout", "area_sqm", "orientation", "floor_info",
                   "rent_monthly", "deposit_months", "service_fee", "other_fee", "min_lease_months",
                   "allow_pet", "available_time_note", "description")
