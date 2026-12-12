import json

from redis.exceptions import RedisError

from backend.infrastructure.cache import redis_client
from backend.infrastructure.database import all_rows, engine, one, page
from backend.repositories.listings import PUBLIC_LISTINGS, listing_conditions, public_listing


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
        rows = all_rows(db, f"SELECT DISTINCT district,layout FROM house_listing WHERE {PUBLIC_LISTINGS}")
    result = {field: sorted({row[field] for row in rows}) for field in ("district", "layout")}
    if cached:
        try:
            redis_client().set(cache_key, json.dumps(result, ensure_ascii=False), ex=30)
        except RedisError:
            pass
    return result


def matching_options(field, filters):
    column = {"district": "district", "layout": "layout"}[field]
    params = filters.model_dump() | {field: None}
    with engine().connect() as db:
        rows = all_rows(db, f"""SELECT DISTINCT {column} AS value FROM house_listing
            WHERE {listing_conditions} ORDER BY value""", **params)
    return [row["value"] for row in rows]


def count_matches(filters):
    with engine().connect() as db:
        return one(db, f"""SELECT COUNT(*) AS total,
                   CASE WHEN COUNT(*)=1 THEN MIN(listing_id) END AS listing_id
                   FROM house_listing WHERE {listing_conditions}""", **filters.model_dump())


def summary(row):
    listing = public_listing(row)
    return {field: listing[field] for field in (
        "listing_id", "district", "layout", "area_sqm", "rent_monthly", "deposit_amount",
        "service_fee", "other_fee", "min_lease_months", "allow_pet",
    )} | {"cover": "/api/files/" + row["cover"] if row["cover"] else None}


def find(filters, page_no, page_size, *, shortlist=3):
    query = f"""SELECT h.*,
        (SELECT object_url FROM listing_media m WHERE m.listing_id=h.listing_id AND media_type='image'
         ORDER BY sort_order,media_id LIMIT 1) AS cover
        FROM house_listing h WHERE {listing_conditions}
        ORDER BY ABS(rent_monthly-:budget_target), rent_monthly ASC,listing_id DESC"""
    params = filters.model_dump()
    with engine().connect() as db:
        candidates = page(db, query, page=page_no, page_size=page_size, **params)
        if page_no == 1 and page_size >= shortlist:
            top = candidates["items"][:shortlist]
        else:
            top = all_rows(db, f"{query} LIMIT :shortlist", shortlist=shortlist, **params)
    candidates["items"] = [summary(row) for row in candidates["items"]]
    return candidates, [(row["approved_revision"], summary(row)) for row in top]


def public_matches(ids, filters=None):
    if not ids:
        return []
    params = {f"id{index}": listing_id for index, listing_id in enumerate(ids)}
    placeholders = ",".join(f":{key}" for key in params)
    conditions = PUBLIC_LISTINGS
    if filters is not None:
        conditions = listing_conditions
        params.update(filters.model_dump())
    with engine().connect() as db:
        rows = all_rows(db, f"""SELECT h.*,
            (SELECT object_url FROM listing_media m WHERE m.listing_id=h.listing_id AND media_type='image'
             ORDER BY sort_order,media_id LIMIT 1) AS cover
            FROM house_listing h WHERE {conditions}
            AND h.listing_id IN ({placeholders})""", **params)
    by_id = {row["listing_id"]: row for row in rows}
    return [(by_id[id]["approved_revision"], summary(by_id[id])) if id in by_id else None for id in ids]
