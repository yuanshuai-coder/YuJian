from fastapi import APIRouter
from backend.api.dependencies import DB, User
from backend.schemas.rentals import Checkout, CheckoutDecision, Handover, Inspection, Relist
from backend.services import occupancy as service


router = APIRouter(tags=["合同、账单与交割"])


@router.get("/contracts/{contract_id}/handover")
def get_handover(contract_id: int, user: User, db: DB):
    return service.get_handover(contract_id, user, db)


@router.put("/contracts/{contract_id}/handover")
def save_handover(contract_id: int, body: Handover, user: User, db: DB):
    return service.save_handover(contract_id, body, user, db)


@router.post("/contracts/{contract_id}/handover/confirmation")
def confirm_handover(contract_id: int, user: User, db: DB):
    return service.confirm_handover(contract_id, user, db)


@router.post("/contracts/{contract_id}/checkout")
def apply_checkout(contract_id: int, body: Checkout, user: User, db: DB):
    return service.apply_checkout(contract_id, body, user, db)


@router.post("/bills/{bill_id}/checkout-inspection")
def inspect_checkout(bill_id: int, body: Inspection, user: User, db: DB):
    return service.inspect_checkout(bill_id, body, user, db)


@router.post("/bills/{bill_id}/checkout-decision")
def acknowledge(bill_id: int, body: CheckoutDecision, user: User, db: DB):
    return service.acknowledge(bill_id, body, user, db)


@router.post("/bills/{bill_id}/mock-refund")
def refund(bill_id: int, user: User, db: DB):
    return service.refund(bill_id, user, db)


@router.post("/bills/{bill_id}/listing-action")
def checkout_listing_action(bill_id: int, body: Relist, user: User, db: DB):
    return service.checkout_listing_action(bill_id, body, user, db)
