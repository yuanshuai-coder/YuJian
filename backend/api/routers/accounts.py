from fastapi import APIRouter, Request, Response
from backend.api.dependencies import DB, SESSION_COOKIE, SessionToken, User
from backend.core.config import getenv
from backend.core.responses import ok, require
from backend.schemas.accounts import PhoneInput, Login, Register, Profile
from backend.services import accounts as service


router = APIRouter(tags=["账号"])


@router.post("/auth/verification-code")
def verification_code(body: PhoneInput, request: Request):
    return service.verification_code(body, request.client.host)


@router.post("/auth/register")
def register(body: Register, request: Request, db: DB):
    return service.register(body, request.client.host, db)


@router.post("/auth/login")
def login(body: Login, request: Request):
    return service.login(body, request.client.host)


@router.post("/auth/browser-login")
def browser_login(body: Login, request: Request, response: Response):
    require(request.headers.get("sec-fetch-site") not in {"cross-site", "same-site"},
            403, "请从寓见页面登录")
    data = service.login(body, request.client.host)["data"]
    response.set_cookie(SESSION_COOKIE, data["access_token"], httponly=True, samesite="strict",
                        secure=getenv("HOUSE_SESSION_COOKIE_SECURE") == "1", path="/api")
    return ok({"role": data["role"]})


@router.get("/auth/session")
def current_session(user: User):
    return ok({"role": user["role_code"]})


@router.post("/auth/logout")
def logout(user: User, token: SessionToken, response: Response):
    result = service.logout(user, token)
    response.delete_cookie(SESSION_COOKIE, path="/api", httponly=True, samesite="strict",
                           secure=getenv("HOUSE_SESSION_COOKIE_SECURE") == "1")
    return result


@router.get("/me/tenant-profile")
def get_profile(user: User, db: DB):
    return service.get_profile(user, db)


@router.put("/me/tenant-profile")
def save_profile(body: Profile, user: User, db: DB):
    return service.save_profile(body, user, db)
