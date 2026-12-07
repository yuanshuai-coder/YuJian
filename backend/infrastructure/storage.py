import re
from functools import lru_cache

from minio import Minio
from minio.error import S3Error

from backend.core.responses import require
from backend.core.config import getenv


bucket = getenv("MINIO_BUCKET", "house-rental-files")


@lru_cache
def storage():
    endpoint = getenv("MINIO_ENDPOINT", f"127.0.0.1:{getenv('MINIO_API_PORT', '9000')}")
    return Minio(endpoint, access_key=getenv("MINIO_ACCESS_KEY", getenv("MINIO_ROOT_USER")),
                 secret_key=getenv("MINIO_SECRET_KEY", getenv("MINIO_ROOT_PASSWORD")),
                 secure=getenv("MINIO_SECURE") == "1")


def asset_refs(values, purpose, uid):
    require(len(set(values)) == len(values), 422, "附件重复")
    for key in values:
        require(re.fullmatch(rf"{purpose}/{uid}/[a-f0-9]{{32}}\.(jpg|png|webp)", key), 422, "附件无效")
        try:
            storage().stat_object(bucket, key)
        except S3Error as exc:
            if exc.code in {"NoSuchKey", "NoSuchBucket", "NoSuchObject"}:
                require(False, 422, "附件不存在")
            raise

def ensure_bucket():
    client = storage()
    if not client.bucket_exists(bucket):
        try:
            client.make_bucket(bucket)
        except S3Error as exc:
            if exc.code != "BucketAlreadyOwnedByYou":
                raise
    return client
