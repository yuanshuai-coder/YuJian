from typing import Annotated

from fastapi import Depends, Query, Request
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
SESSION_COOKIE = "yujian_session"


def request_token(request: Request, credentials: Credentials):
    if credentials:
        return credentials.credentials
    token = request.cookies.get(SESSION_COOKIE)
    if token and request.method not in {"GET", "HEAD", "OPTIONS"}:
        require(request.headers.get("sec-fetch-site") not in {"cross-site", "same-site"},
                403, "请从寓见页面执行此操作")
    return token


SessionToken = Annotated[str | None, Depends(request_token)]


def optional_user(token: SessionToken, credentials: Credentials):
    if not token:
        return None
    if not 32 <= len(token) <= 128 or not token.isascii():
        require(not credentials, 401, "登录已失效")
        return None
    cache = redis_client()
    session = cache.getex(session_key(token), ex=session_seconds)
    if not session or ":" not in session:
        require(not credentials, 401, "登录已失效")
        return None
    user_id, epoch = session.split(":", 1)
    with engine().connect() as db:
        user = one(db, """SELECT user_id,role_code,status,session_epoch,display_name,avatar_key
                         FROM sys_user WHERE user_id=:uid""", uid=user_id)
    if not user or user["status"] != 1 or str(user["session_epoch"]) != epoch:
        cache.delete(session_key(token))
        require(not credentials, 401, "登录已失效")
        return None
    return user


def authenticated(user: Annotated[dict | None, Depends(optional_user)]):
    require(user, 401, "请先登录")
    return user


User = Annotated[dict, Depends(authenticated)]
Visitor = Annotated[dict | None, Depends(optional_user)]
