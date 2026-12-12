import io
import re
from datetime import timedelta
from uuid import uuid4

from fastapi.responses import RedirectResponse, Response, StreamingResponse
from minio.error import S3Error

from backend.core.security import role
from backend.core.config import getenv
from backend.core.responses import ok, require
from backend.infrastructure.database import one
from backend.infrastructure.storage import bucket, ensure_bucket, storage
from backend.repositories.listings import landlord
from backend.repositories.operations import config_int


def upload(purpose, file, user, db):
    uid = role(user, *(("landlord",) if purpose == "listing" else ("tenant", "landlord")))
    megabytes = config_int(db, "upload_limit_mb", 5)
    limit = (min(2, megabytes) if purpose == "avatar" else megabytes) * 1024 * 1024
    data = file.file.read(limit + 1)
    require(len(data) <= limit, 413, "图片超过上传限制")
    formats = {
        "image/jpeg": ("jpg", data.startswith(b"\xff\xd8\xff")),
        "image/png": ("png", data.startswith(b"\x89PNG\r\n\x1a\n")),
        "image/webp": ("webp", data.startswith(b"RIFF") and data[8:12] == b"WEBP"),
    }
    extension, valid = formats.get(file.content_type, ("", False))
    require(valid, 422, "仅支持 JPEG、PNG 和 WebP 图片")
    client = ensure_bucket()
    key = f"{purpose}/{uid}/{uuid4().hex}.{extension}"
    client.put_object(bucket, key, io.BytesIO(data), len(data), content_type=file.content_type)
    return ok({"key": key})


def upload_listing_media(file, user, db):
    landlord(db, user)
    return upload("listing", file, user, db)


def download(key, user, db, if_none_match="", *, conversation_listing_id=None, conversation_avatar_uid=None):
    match = re.fullmatch(r"(listing|certification|handover|avatar)/([0-9]+)/[a-f0-9]{32}\.(jpg|png|webp)", key)
    require(match, 404, "附件不存在")
    purpose, owner, _ = match.groups()
    require(conversation_listing_id is None or purpose == "listing", 404, "附件不存在")
    require(conversation_avatar_uid is None or (purpose == "avatar" and int(owner) == conversation_avatar_uid),
            404, "附件不存在")
    uid = user["user_id"] if user else 0
    allowed = uid == int(owner) or conversation_avatar_uid is not None
    public_listing = False
    conversation_media = False
    if purpose == "listing":
        public_listing = bool(one(db, """SELECT 1 FROM listing_media m JOIN house_listing h USING(listing_id)
           WHERE m.object_url=:key AND h.status='listed'""", key=key))
        allowed = allowed or public_listing
        if conversation_listing_id is not None:
            conversation_media = bool(one(db, """SELECT 1 FROM listing_media m JOIN house_listing h USING(listing_id)
                WHERE m.object_url=:key AND m.listing_id=:id AND m.media_type='image'
                  AND h.approved_revision IS NOT NULL""", key=key, id=conversation_listing_id))
            # This endpoint must only return media of the authorized conversation's listing.
            allowed = conversation_media
        elif user and user["role_code"] == "operator":
            allowed = allowed or one(db, """SELECT 1 FROM house_listing
                WHERE JSON_CONTAINS(pending_revision,JSON_QUOTE(:key),'$.images')""", key=key)
        if conversation_listing_id is None and not allowed and user:
            allowed = one(db, """SELECT 1 FROM listing_media m JOIN house_listing h USING(listing_id)
                JOIN landlord_profile l USING(landlord_id)
                WHERE m.object_url=:key AND h.status='offline' AND h.approved_revision IS NOT NULL
                AND (l.user_id=:uid OR :can_view)""", key=key, uid=uid,
                can_view=user["role_code"] in {"tenant", "operator", "admin"})
    if purpose == "certification" and user and user["role_code"] == "operator":
        allowed = one(db, """SELECT 1 FROM (
            SELECT cert_material_refs FROM landlord_profile
            UNION ALL SELECT cert_material_refs FROM tenant_certification
          ) v WHERE JSON_VALID(v.cert_material_refs)
            AND JSON_CONTAINS(v.cert_material_refs,JSON_QUOTE(:key)) LIMIT 1""", key=key)
    if purpose == "handover" and user and not allowed:
        allowed = one(db, """SELECT 1 FROM move_in_handover m JOIN lease_contract c USING(contract_id)
          JOIN rental_intent i USING(intent_id) JOIN tenant_profile t USING(tenant_id)
          JOIN house_listing h USING(listing_id) JOIN landlord_profile l USING(landlord_id)
          WHERE (t.user_id=:uid OR l.user_id=:uid) AND JSON_VALID(m.photo_refs)
          AND JSON_CONTAINS(m.photo_refs,JSON_QUOTE(:key))""", key=key, uid=uid)
    require(allowed, 404, "附件不存在")
    proxy = getenv("HOUSE_PROXY_FILES") == "1"
    headers = {}
    if (public_listing or conversation_media or conversation_avatar_uid is not None) and proxy:
        # Uploads have unique object keys. Revalidate visibility on every conditional request.
        etag = f'"{key.rsplit("/", 1)[1]}"'
        headers = {"ETag": etag, "Cache-Control": "private, no-cache"}
        if any(tag.strip().removeprefix("W/") in {etag, "*"} for tag in if_none_match.split(",")):
            return Response(status_code=304, headers=headers)
    try:
        if proxy:
            response = storage().get_object(bucket, key)
        else:
            storage().stat_object(bucket, key)
    except S3Error as exc:
        if exc.code in {"NoSuchKey", "NoSuchBucket", "NoSuchObject"}:
            require(False, 404, "附件不存在")
        raise
    if proxy:
        media_type = {"jpg": "image/jpeg", "png": "image/png", "webp": "image/webp"}[match.group(3)]

        def content():
            try:
                yield from response.stream(64 * 1024)
            finally:
                response.close()
                response.release_conn()

        return StreamingResponse(content(), media_type=media_type, headers=headers)
    url = storage().presigned_get_object(bucket, key, expires=timedelta(seconds=60))
    return RedirectResponse(url, status_code=307)
