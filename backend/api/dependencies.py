from typing import Annotated

from fastapi import Depends, Query
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.engine import Connection

from backend.core.responses import require
from backend.core.security import session_key, session_seconds
from backend.infrastructure.cache import redis_client
from backend.infrastructure.database import engine, one, transaction


DB = Annotated[Connection, Depends(transaction, scope="function")]

Page = Annotated[int, Query(alias="page", ge=1, le=100000)]


Size = Annotated[int, Query(ge=1, le=100)]

bearer = HTTPBearer(auto_error=False)

Credentials = Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]

def optional_user(credentials: Credentials):
    if not credentials:
        return None
    token = credentials.credentials
    require(32 <= len(token) <= 128 and token.isascii(), 401, "登录已失效")
    cache = redis_client()
    session = cache.getex(session_key(token), ex=session_seconds)
    require(session and ":" in session, 401, "登录已失效")
    user_id, epoch = session.split(":", 1)
    with engine().connect() as db:
        user = one(db, "SELECT user_id,role_code,status,session_epoch FROM sys_user WHERE user_id=:uid", uid=user_id)
    if not user or user["status"] != 1 or str(user["session_epoch"]) != epoch:
        cache.delete(session_key(token))
        require(False, 401, "登录已失效")
    return user


def authenticated(user: Annotated[dict | None, Depends(optional_user)]):
    require(user, 401, "请先登录")
    return user


User = Annotated[dict, Depends(authenticated)]
Visitor = Annotated[dict | None, Depends(optional_user)]
