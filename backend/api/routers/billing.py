from fastapi import APIRouter
from backend.api.dependencies import DB, User, Page, Size
from backend.services import billing as service


router = APIRouter(tags=["合同、账单与交割"])


@router.get("/me/bills")
def my_bills(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.my_bills(user, db, page_no, page_size)


@router.post("/bills/{bill_id}/mock-payment")
def mock_payment(bill_id: int, user: User, db: DB):
    return service.mock_payment(bill_id, user, db)
