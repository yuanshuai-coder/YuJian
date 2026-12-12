from fastapi import APIRouter
from datetime import date
from typing import Literal
from backend.api.dependencies import DB, User, Page, Size
from backend.core.responses import ok
from backend.schemas.community import AccountStatus, ConfigChange
from backend.services import operations as service
from backend.services import host_metrics, review_history


router = APIRouter(tags=["互动与运营"])


@router.get("/ops/review-history")
def list_review_history(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return review_history.history(user, db, page_no, page_size)


@router.get("/admin/system-config")
def get_configs(user: User, db: DB):
    return service.get_configs(user, db)


@router.put("/admin/system-config/{key}")
def change_config(key: Literal["appointment_cancel_hours", "upload_limit_mb", "announcement_max_pinned"],
                  body: ConfigChange, user: User, db: DB):
    return service.change_config(key, body, user, db)


@router.put("/admin/accounts/{user_id}/status")
def change_account_status(user_id: int, body: AccountStatus, user: User, db: DB):
    return service.change_account_status(user_id, body, user, db)


@router.get("/ops/business-summary")
def summary(user: User, db: DB, start: date | None = None, end: date | None = None):
    return service.summary(user, db, start, end)


@router.get("/ops/business-summary/trend")
def business_trend(user: User, db: DB, start: date | None = None, end: date | None = None):
    return service.business_trend(user, db, start, end)


@router.get("/admin/system-overview")
def system_overview(user: User, db: DB, start: date | None = None, end: date | None = None):
    return service.system_overview(user, db, start, end)


@router.get("/ops/business-summary/daily")
def daily_overview(user: User, db: DB, days: Literal["7", "30"] = "7"):
    return ok(service.daily_overview(user, db, int(days)))


@router.get("/admin/host-metrics")
def hardware_usage(user: User):
    return host_metrics.host_metrics(user)


@router.get("/ops/business-summary/export")
def export(user: User, db: DB, start: date | None = None, end: date | None = None, days: Literal["7", "30"] | None = None):
    return service.export(user, db, start, end, int(days) if days else None)


@router.get("/ops/payment-transactions")
def payment_transactions(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.payment_transactions(user, db, page_no, page_size)
