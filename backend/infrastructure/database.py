from functools import lru_cache

from sqlalchemy import create_engine, text
from sqlalchemy.engine import URL

from backend.core.config import getenv


@lru_cache
def engine():
    url = URL.create(
        "mysql+pymysql", username=getenv("MYSQL_USER", "house_app"),
        password=getenv("MYSQL_PASSWORD"), host=getenv("MYSQL_HOST", "127.0.0.1"),
        port=int(getenv("MYSQL_PORT", "13306")),
        database=getenv("MYSQL_DATABASE", "house_rental_system"),
        query={"charset": "utf8mb4"},
    )
    return create_engine(url, pool_pre_ping=True, isolation_level="READ COMMITTED",
                         connect_args={"connect_timeout": 5})


def transaction():
    with engine().begin() as connection:
        yield connection


def run(db, sql, **values):
    return db.execute(text(sql), values)


def one(db, sql, **values):
    row = run(db, sql, **values).mappings().first()
    return dict(row) if row is not None else None


def all_rows(db, sql, **values):
    return [dict(row) for row in run(db, sql, **values).mappings()]


def page(db, select, *, page, page_size, **values):
    total = run(db, f"SELECT COUNT(*) FROM ({select}) AS source", **values).scalar_one()
    items = all_rows(db, f"{select} LIMIT :size OFFSET :offset",
                     size=page_size, offset=(page - 1) * page_size, **values)
    return dict(items=items, total=total, page=page, page_size=page_size)
