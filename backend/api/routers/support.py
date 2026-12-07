from fastapi import APIRouter, Request
from backend.api.dependencies import DB, User, Page, Size
from backend.schemas.community import Text, Ticket
from backend.services import support as service


router = APIRouter(tags=["互动与运营"])


@router.get("/support/contact")
def support_phone():
    return service.support_phone()


@router.post("/me/support-tickets")
def open_ticket(body: Ticket, user: User, db: DB):
    return service.open_ticket(body, user, db)


@router.get("/me/support-tickets")
@router.get("/ops/support-tickets")
def get_tickets(user: User, db: DB, request: Request, page_no: Page = 1, page_size: Size = 20):
    return service.get_tickets(user, db, request.url.path.startswith("/api/ops/"), page_no, page_size)


@router.post("/ops/support-tickets/{ticket_id}/reply")
def reply_ticket(ticket_id: int, body: Text, user: User, db: DB):
    return service.reply_ticket(ticket_id, body, user, db)
