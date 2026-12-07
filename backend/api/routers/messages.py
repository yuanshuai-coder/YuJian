from fastapi import APIRouter
from backend.api.dependencies import DB, User, Page, Size
from backend.schemas.community import Text
from backend.services import messages as service


router = APIRouter(tags=["互动与运营"])


@router.post("/listings/{listing_id}/messages")
def contact(listing_id: int, body: Text, user: User, db: DB):
    return service.contact(listing_id, body, user, db)


@router.post("/conversations/{conversation_id}/messages")
def chat(conversation_id: str, body: Text, user: User, db: DB):
    return service.chat(conversation_id, body, user, db)


@router.get("/me/messages")
def messages(user: User, db: DB, conversation_id: str | None = None, page_no: Page = 1, page_size: Size = 20):
    return service.messages(user, db, conversation_id, page_no, page_size)


@router.post("/messages/{message_id}/read")
def mark_read(message_id: int, user: User, db: DB):
    return service.mark_read(message_id, user, db)
