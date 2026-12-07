from backend.core.responses import require
from backend.infrastructure.database import one


intent_sql = """SELECT i.*,t.user_id AS tenant_user_id,l.user_id AS owner_user_id
    FROM rental_intent i JOIN tenant_profile t USING(tenant_id)
    JOIN house_listing h USING(listing_id) JOIN landlord_profile l USING(landlord_id)"""


contract_sql = """SELECT c.*,i.listing_id,i.tenant_id,t.user_id AS tenant_user_id,l.user_id AS owner_user_id
    FROM lease_contract c JOIN rental_intent i USING(intent_id) JOIN tenant_profile t USING(tenant_id)
    JOIN house_listing h USING(listing_id) JOIN landlord_profile l USING(landlord_id)"""


bill_sql = """SELECT b.* FROM rental_bill b JOIN lease_contract c USING(contract_id)
    JOIN rental_intent i USING(intent_id) JOIN tenant_profile t USING(tenant_id)
    JOIN house_listing h USING(listing_id) JOIN landlord_profile l USING(landlord_id)"""


def intent_row(db, intent_id):
    row = one(db, intent_sql + " WHERE i.intent_id=:id", id=intent_id)
    require(row, 404, "租赁意向不存在")
    return row
