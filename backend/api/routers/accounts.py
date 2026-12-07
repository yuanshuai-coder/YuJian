from fastapi import APIRouter, Request
from backend.api.dependencies import DB, Credentials, User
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


@router.post("/auth/logout")
def logout(user: User, credentials: Credentials):
    return service.logout(user, credentials)


@router.get("/me/tenant-profile")
def get_profile(user: User, db: DB):
    return service.get_profile(user, db)


@router.put("/me/tenant-profile")
def save_profile(body: Profile, user: User, db: DB):
    return service.save_profile(body, user, db)
