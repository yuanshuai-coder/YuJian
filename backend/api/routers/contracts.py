from fastapi import APIRouter
from backend.api.dependencies import DB, User, Page, Size
from backend.schemas.common import Decision, Reason
from backend.schemas.rentals import Intent, Terms
from backend.services import contracts as service


router = APIRouter(tags=["合同、账单与交割"])


@router.post("/listings/{listing_id}/rental-intents")
def new_intent(listing_id: int, body: Intent, user: User, db: DB):
    return service.new_intent(listing_id, body, user, db)


@router.get("/me/rental-intents")
def my_intents(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.my_intents(user, db, page_no, page_size)


@router.post("/rental-intents/{intent_id}/withdraw")
def withdraw(intent_id: int, user: User, db: DB):
    return service.withdraw(intent_id, user, db)


@router.post("/rental-intents/{intent_id}/decision")
def decide_intent(intent_id: int, body: Decision, user: User, db: DB):
    return service.decide_intent(intent_id, body, user, db)


@router.get("/me/contracts")
def my_contracts(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.my_contracts(user, db, page_no, page_size)


@router.get("/contracts/{contract_id}")
def get_contract(contract_id: int, user: User, db: DB):
    return service.get_contract(contract_id, user, db)


@router.post("/contracts/{contract_id}/revisions")
def revise(contract_id: int, body: Terms, user: User, db: DB):
    return service.revise(contract_id, body, user, db)


@router.post("/contracts/{contract_id}/rejection")
def reject_contract(contract_id: int, body: Reason, user: User, db: DB):
    return service.reject_contract(contract_id, body, user, db)


@router.post("/contracts/{contract_id}/confirmation")
def confirm_contract(contract_id: int, user: User, db: DB):
    return service.confirm_contract(contract_id, user, db)
