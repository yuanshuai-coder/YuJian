from fastapi import APIRouter
from backend.api.dependencies import DB, User, Page, Size
from backend.schemas.common import Decision, Reason
from backend.schemas.viewings import Feedback, Times
from backend.services import viewings as service


router = APIRouter(tags=["看房预约"])


@router.post("/listings/{listing_id}/viewing-requests")
def request_viewing(listing_id: int, body: Times, user: User, db: DB):
    return service.request_viewing(listing_id, body, user, db)


@router.post("/appointments/{appt_id}/reschedule-requests")
def reschedule(appt_id: int, body: Times, user: User, db: DB):
    return service.reschedule(appt_id, body, user, db)


@router.post("/viewing-requests/{request_id}/decision")
def decide_request(request_id: int, body: Decision, user: User, db: DB):
    return service.decide_request(request_id, body, user, db)


@router.get("/me/appointments")
def my_appointments(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.my_appointments(user, db, page_no, page_size)


@router.post("/appointments/{appt_id}/cancel")
def cancel(appt_id: int, body: Reason, user: User, db: DB):
    return service.cancel(appt_id, body, user, db)


@router.post("/appointments/{appt_id}/feedback")
def feedback(appt_id: int, body: Feedback, user: User, db: DB):
    return service.feedback(appt_id, body, user, db)
