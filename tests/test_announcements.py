import pytest
from pydantic import ValidationError
from sqlalchemy import create_engine

from backend.schemas.community import Announcement
from backend.services.announcements import announcements


def test_public_announcements_only_include_the_active_window():
    engine = create_engine("sqlite://")
    with engine.begin() as db:
        db.connection.driver_connection.create_function("UTC_TIMESTAMP", 0, lambda: "2026-12-11 08:00:00")
        db.exec_driver_sql("""CREATE TABLE announcement (
            announcement_id INTEGER, title TEXT, content TEXT, published_at TEXT,
            starts_at TEXT, expires_at TEXT, pin_order INTEGER, publish_status TEXT)""")
        db.exec_driver_sql("INSERT INTO announcement VALUES (?, '', '', ?, ?, ?, 0, ?)", [
            (1, "2026-12-11 07:00:00", "2026-12-11 08:00:00", "2026-12-11 09:00:00", "published"),
            (2, "2026-12-11 07:00:00", "2026-12-11 08:00:01", "2026-12-11 09:00:00", "published"),
            (3, "2026-12-11 07:00:00", "2026-12-11 07:00:00", "2026-12-11 08:00:00", "published"),
            (4, "2026-12-11 07:00:00", None, None, "published"),
            (5, "2026-12-11 07:00:00", "2026-12-11 07:00:00", "2026-12-11 09:00:00", "withdrawn"),
        ])
        result = announcements(db, 1, 20)["data"]
    assert {item["announcement_id"] for item in result["items"]} == {1, 4}


def test_published_announcement_requires_ordered_times():
    start = "2026-12-11T16:00:00+08:00"
    with pytest.raises(ValidationError, match="须填写开始和结束时间"):
        Announcement(title="公告", content="内容", starts_at=start)
    with pytest.raises(ValidationError, match="必须晚于开始时间"):
        Announcement(title="公告", content="内容", starts_at=start, expires_at="2026-12-11T08:00:00Z")
    assert Announcement(title="公告", content="内容", starts_at=start, expires_at="2026-12-11T09:00:00Z")
