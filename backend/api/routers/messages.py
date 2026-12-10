from fastapi import APIRouter, Query
from backend.api.dependencies import DB, User, Page, Size
from backend.schemas.community import Text
from backend.services import messages as service


router = APIRouter(tags=["互动与运营"])


@router.get("/listings/{listing_id}/conversation")
def contact_preview(listing_id: int, user: User, db: DB):
    return service.contact_preview(listing_id, user, db)


@router.post("/listings/{listing_id}/messages")
def contact(listing_id: int, body: Text, user: User, db: DB):
    return service.contact(listing_id, body, user, db)


@router.post("/listings/{listing_id}/listing-card")
def share_listing(listing_id: int, user: User, db: DB):
    return service.contact(listing_id, None, user, db)


@router.post("/conversations/{conversation_id}/messages")
def chat(conversation_id: str, body: Text, user: User, db: DB):
    return service.chat(conversation_id, body, user, db)


@router.post("/conversations/{conversation_id}/listing-card")
def share_conversation_listing(conversation_id: str, user: User, db: DB):
    return service.chat(conversation_id, None, user, db)


@router.get("/me/conversations")
def conversations(user: User, db: DB, page_no: Page = 1, page_size: Size = 30):
    return service.conversations(user, db, page_no, page_size)


@router.get("/conversations/{conversation_id}/messages")
def conversation_messages(conversation_id: str, user: User, db: DB, page_size: Size = 40,
                          before: int | None = Query(None, ge=1), after: int | None = Query(None, ge=1)):
    return service.conversation_messages(conversation_id, user, db, before=before, after=after, size=page_size)


@router.post("/conversations/{conversation_id}/read")
def read_conversation(conversation_id: str, user: User, db: DB, through: int = Query(ge=1)):
    return service.read_conversation(conversation_id, user, db, through)


@router.get("/me/messages")
def messages(user: User, db: DB, conversation_id: str | None = None, page_no: Page = 1, page_size: Size = 20,
             include_chat: bool = True):
    return service.messages(user, db, conversation_id, page_no, page_size, include_chat=include_chat)


@router.post("/messages/{message_id}/read")
def mark_read(message_id: int, user: User, db: DB):
    return service.mark_read(message_id, user, db)
