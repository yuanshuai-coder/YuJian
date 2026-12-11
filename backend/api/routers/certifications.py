from fastapi import APIRouter
from backend.api.dependencies import DB, User, Page, Size
from backend.schemas.common import Decision
from backend.schemas.listings import Certification
from backend.services import certifications as service


router = APIRouter(tags=["房源"])


@router.get("/me/identity-verification")
def identity(user: User, db: DB):
    return service.my_identity(user, db)


@router.post("/me/identity-verification")
def submit_identity(body: Certification, user: User, db: DB):
    return service.submit_identity(body, user, db)


@router.get("/ops/tenant-certifications")
def tenant_certifications(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.tenant_review_queue(user, db, page_no, page_size)


@router.post("/ops/tenant-certifications/{tenant_uid}/decision")
def decide_tenant_certification(tenant_uid: int, body: Decision, user: User, db: DB):
    return service.decide_tenant_certification(tenant_uid, body, user, db)


@router.get("/me/landlord-certification")
def get_certification(user: User, db: DB):
    return service.get_certification(user, db)


@router.post("/me/landlord-certification")
def submit_certification(body: Certification, user: User, db: DB):
    return service.submit_certification(body, user, db)


@router.get("/ops/landlord-certifications")
def certifications(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.certifications(user, db, page_no, page_size)


@router.post("/ops/landlord-certifications/{landlord_id}/decision")
def decide_certification(landlord_id: int, body: Decision, user: User, db: DB):
    return service.decide_certification(landlord_id, body, user, db)
