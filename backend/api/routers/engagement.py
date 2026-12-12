from fastapi import APIRouter
from backend.api.dependencies import DB, User, Visitor, Page, Size
from backend.schemas.community import Report, ReportResult, Review, Text
from backend.services import engagement as service


router = APIRouter(tags=["互动与运营"])


@router.get("/me/favorites")
def favorites(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.favorites(user, db, page_no, page_size)


@router.put("/me/favorites/{listing_id}")
def add_favorite(listing_id: int, user: User, db: DB):
    return service.add_favorite(listing_id, user, db)


@router.delete("/me/favorites/{listing_id}")
def remove_favorite(listing_id: int, user: User, db: DB):
    return service.remove_favorite(listing_id, user, db)


@router.get("/listings/{listing_id}/reviews")
def reviews(listing_id: int, user: Visitor, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.reviews(listing_id, db, page_no, page_size, user=user)


@router.post("/contracts/{contract_id}/review")
def submit_review(contract_id: int, body: Review, user: User, db: DB):
    return service.submit_review(contract_id, body, user, db)


@router.post("/reviews/{review_id}/reply")
def reply(review_id: int, body: Text, user: User, db: DB):
    return service.reply(review_id, body, user, db)


@router.post("/listings/{listing_id}/reports")
def report_listing(listing_id: int, body: Report, user: User, db: DB):
    return service.report_listing(listing_id, body, user, db)


@router.get("/ops/reports")
def reports(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.reports(user, db, page_no, page_size)


@router.post("/ops/reports/{report_id}/decision")
def handle_report(report_id: int, body: ReportResult, user: User, db: DB):
    return service.handle_report(report_id, body, user, db)
