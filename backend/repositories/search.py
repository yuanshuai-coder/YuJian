import json

from redis.exceptions import RedisError

from backend.infrastructure.cache import redis_client
from backend.infrastructure.database import all_rows, engine, page
from backend.repositories.listings import listing_conditions, public_listing


def options(*, cached=False):
    cache_key = "house:public-listing-options:v1"
    if cached:
        try:
            raw = redis_client().get(cache_key)
            if raw:
                return json.loads(raw)
        except (RedisError, ValueError):
            pass
    with engine().connect() as db:
        rows = all_rows(db, """SELECT DISTINCT district,layout FROM house_listing
                            WHERE status='listed' AND approved_revision IS NOT NULL""")
    result = {field: sorted({row[field] for row in rows}) for field in ("district", "layout")}
    if cached:
        try:
            redis_client().set(cache_key, json.dumps(result, ensure_ascii=False), ex=30)
        except RedisError:
            pass
    return result


def summary(row):
    listing = public_listing(row)
    return {field: listing[field] for field in (
        "listing_id", "district", "layout", "area_sqm", "rent_monthly", "deposit_amount",
        "service_fee", "other_fee", "min_lease_months", "allow_pet",
    )} | {"cover": "/api/files/" + row["cover"] if row["cover"] else None}


def find(filters, page_no, page_size):
    query = f"""SELECT h.*,
        (SELECT object_url FROM listing_media m WHERE m.listing_id=h.listing_id AND media_type='image'
         ORDER BY sort_order,media_id LIMIT 1) AS cover
        FROM house_listing h WHERE approved_revision IS NOT NULL AND {listing_conditions}
        AND (:budget_min IS NULL OR rent_monthly >= :budget_min)
        ORDER BY ABS(rent_monthly-:budget_target), rent_monthly ASC,listing_id DESC"""
    params = filters.model_dump()
    with engine().connect() as db:
        candidates = page(db, query, page=page_no, page_size=page_size, **params)
        if page_no == 1 and page_size >= 3:
            top = candidates["items"][:3]
        else:
            top = all_rows(db, f"{query} LIMIT 3", **params)
    candidates["items"] = [summary(row) for row in candidates["items"]]
    return candidates, [(row["approved_revision"], summary(row)) for row in top]
