from datetime import UTC, datetime

from fastapi import HTTPException
from fastapi.encoders import jsonable_encoder


def require(condition, status, message):
    if not condition:
        raise HTTPException(status, message)


def ok(data=None):
    return {"code": 200, "message": "成功", "data": jsonable_encoder(
        data, custom_encoder={datetime: lambda value: value.replace(tzinfo=UTC).isoformat() if value.tzinfo is None
                              else value.isoformat()})}
