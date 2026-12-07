import hashlib
import secrets

from argon2 import PasswordHasher

from backend.infrastructure.database import one
from backend.infrastructure.cache import redis_client
from backend.core.responses import require


hasher = PasswordHasher()


dummy_hash = hasher.hash(secrets.token_hex(24))


session_seconds = 1800


def session_key(token):
    return "house:session:" + hashlib.sha256(token.encode()).hexdigest()


def limited(key, maximum, seconds):
    with redis_client().pipeline() as pipe:
        count, _ = pipe.incr(key).expire(key, seconds, nx=True).execute()
    require(count <= maximum, 429, "操作过于频繁，请稍后重试")


def role(user, *allowed):
    require(user["role_code"] in allowed, 403, "当前角色无操作权限")
    return user["user_id"]


def tenant_id(db, user):
    uid = role(user, "tenant")
    profile = one(db, "SELECT tenant_id FROM tenant_profile WHERE user_id=:uid", uid=uid)
    require(profile, 409, "请先保存求租档案")
    return profile["tenant_id"]
