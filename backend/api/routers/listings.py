from fastapi import APIRouter, Query
from typing import Annotated
from backend.api.dependencies import DB, User, Visitor, Page, Size
from backend.schemas.common import Money
from backend.schemas.listings import Listing, ListingDecision, ListingTakedown, SearchContext, Visibility
from backend.services import listings as service
from backend.services import search as search_service


router = APIRouter(tags=["房源"])


@router.get("/me/search-context")
def get_search_context(user: User):
    return search_service.search_context(user)


@router.put("/me/search-context")
def save_search_context(body: SearchContext, user: User):
    return search_service.save_filters(body, user)


@router.delete("/me/search-context")
def clear_search_context(user: User):
    return search_service.clear_context(user)


@router.get("/listings")
def browse(db: DB, district: str | None = None, layout: str | None = None, budget: Money | None = None,
           lease_months: int | None = Query(None, ge=1, le=120), allow_pet: bool | None = None,
           page_no: Page = 1, page_size: Size = 20, budget_min: Money | None = None):
    return service.browse(db, district, layout, budget, lease_months, allow_pet, page_no, page_size,
                          budget_min=budget_min)


@router.get("/listings/options")
def filter_options():
    return service.filter_options()


@router.get("/listings/compare")
def compare(db: DB, ids: Annotated[list[int], Query(min_length=2, max_length=3)]):
    return service.compare(db, ids)


@router.get("/listings/{listing_id}")
def detail(listing_id: int, user: Visitor, db: DB):
    return service.detail(listing_id, user, db)


@router.get("/me/listings")
def my_listings(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.my_listings(user, db, page_no, page_size)


@router.post("/me/listings")
def create_listing(body: Listing, user: User, db: DB):
    return service.create_listing(body, user, db)


@router.put("/me/listings/{listing_id}")
def edit_listing(listing_id: int, body: Listing, user: User, db: DB):
    return service.edit_listing(listing_id, body, user, db)


@router.get("/ops/listing-reviews")
def pending_reviews(user: User, db: DB, page_no: Page = 1, page_size: Size = 20):
    return service.pending_reviews(user, db, page_no, page_size)


@router.post("/ops/listings/{listing_id}/decision")
def decide_listing(listing_id: int, body: ListingDecision, user: User, db: DB):
    return service.decide_listing(listing_id, body, user, db)


@router.post("/me/listings/{listing_id}/visibility")
def visibility(listing_id: int, body: Visibility, user: User, db: DB):
    return service.visibility(listing_id, body, user, db)


@router.post("/ops/listings/{listing_id}/takedown")
def takedown(listing_id: int, body: ListingTakedown, user: User, db: DB):
    return service.takedown(listing_id, body, user, db)
