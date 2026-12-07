from fastapi import APIRouter
from backend.api.dependencies import DB, User, Page, Size
from backend.schemas.community import Announcement
from backend.services import announcements as service


router = APIRouter(tags=["互动与运营"])


@router.get("/announcements")
def announcements(db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.announcements(db, page_no, page_size)


@router.get("/ops/announcements")
def ops_announcements(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.ops_announcements(user, db, page_no, page_size)


@router.post("/ops/announcements")
@router.put("/ops/announcements/{announcement_id}")
def save_announcement(body: Announcement, user: User, db: DB, announcement_id: int | None = None):
    return service.save_announcement(body, user, db, announcement_id)


@router.post("/ops/announcements/{announcement_id}/withdraw")
def withdraw_announcement(announcement_id: int, user: User, db: DB):
    return service.withdraw_announcement(announcement_id, user, db)
