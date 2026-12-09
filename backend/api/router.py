from fastapi import APIRouter

from .dependencies import DB
from .routers import (
    accounts,
    certifications,
    files,
    listings,
    search,
    viewings,
    contracts,
    billing,
    occupancy,
    engagement,
    messages,
    support,
    announcements,
    operations,
)
from backend.core.responses import ok
from backend.infrastructure.cache import redis_client
from backend.infrastructure.database import run

router = APIRouter(prefix="/api")

for routes in (
    accounts,
    certifications,
    files,
    listings,
    search,
    viewings,
    contracts,
    billing,
    occupancy,
    engagement,
    messages,
    support,
    announcements,
    operations,
):
    router.include_router(routes.router)


@router.get("/health")
def health(db: DB):
    run(db, "SELECT 1")
    redis_client().ping()
    return ok({"mysql": "up", "redis": "up"})
