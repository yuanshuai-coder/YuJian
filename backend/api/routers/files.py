from fastapi import APIRouter, Request, UploadFile
from typing import Literal
from backend.api.dependencies import DB, User, Visitor
from backend.services import files as service


router = APIRouter(tags=["房源"])


@router.post("/files/{purpose}")
def upload(purpose: Literal["listing", "certification", "handover", "avatar"], file: UploadFile, user: User, db: DB):
    return service.upload(purpose, file, user, db)


@router.post("/me/listings/media")
def upload_listing_media(file: UploadFile, user: User, db: DB):
    return service.upload_listing_media(file, user, db)


@router.get("/files/{key:path}")
def download(key: str, request: Request, user: Visitor, db: DB):
    return service.download(key, user, db, request.headers.get("if-none-match", ""))
