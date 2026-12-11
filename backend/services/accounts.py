import secrets

from argon2.exceptions import VerificationError
from redis.exceptions import WatchError
from sqlalchemy.exc import IntegrityError

from backend.core.config import getenv
from backend.infrastructure.database import engine, one, run
from backend.infrastructure.cache import redis_client
from backend.infrastructure.storage import asset_refs
from backend.core.responses import ok, require
from backend.core.security import dummy_hash, hasher, limited, role, session_key, session_seconds
from backend.repositories.audit import audit


def session_info(user):
    avatar = user.get("avatar_key")
    return {"role": user["role_code"], "display_name": user.get("display_name"),
            "avatar_url": f"/api/files/{avatar}" if avatar else None}


def personal_info(user, db):
    uid = role(user, "tenant", "landlord")
    row = one(db, "SELECT phone,role_code,display_name,avatar_key FROM sys_user WHERE user_id=:uid", uid=uid)
    return ok(session_info(row) | {"phone_mask": row["phone"][:3] + "****" + row["phone"][-4:]})


def save_personal_info(body, user, db):
    uid = role(user, "tenant", "landlord")
    changes = body.model_dump(exclude_unset=True)
    if "avatar_key" in changes:
        key = changes["avatar_key"]
        if key:
            asset_refs([key], "avatar", uid)
        run(db, "UPDATE sys_user SET display_name=:display_name,avatar_key=:avatar_key WHERE user_id=:uid",
            uid=uid, **changes)
    else:
        run(db, "UPDATE sys_user SET display_name=:display_name WHERE user_id=:uid", uid=uid, **changes)
    return personal_info(user, db)


def change_password(body, user, db):
    uid = role(user, "tenant", "landlord")
    limited(f"house:password-change:{uid}", 6, 300)
    row = one(db, "SELECT password_hash,status,session_epoch FROM sys_user WHERE user_id=:uid FOR UPDATE", uid=uid)
    require(row and row["status"] == 1 and row["session_epoch"] == user["session_epoch"], 401, "请重新登录")
    current, new = body.current_password.get_secret_value(), body.new_password.get_secret_value()
    try:
        valid = hasher.verify(row["password_hash"], current)
    except VerificationError:
        valid = False
    require(valid, 422, "当前密码不正确")
    require(not secrets.compare_digest(current.encode(), new.encode()), 422, "新密码需要与当前密码不同")
    run(db, """UPDATE sys_user SET password_hash=:digest,session_epoch=session_epoch+1,
               failed_login_count=0,locked_until=NULL WHERE user_id=:uid""", digest=hasher.hash(new), uid=uid)
    audit(db, uid, "change_password", "user", uid)
    return ok()


def verification_code(body, client_host):
    require(getenv("HOUSE_DEMO_VERIFICATION") == "1", 403, "模拟验证码入口未启用")
    limited(f"house:otp-ip:{client_host}", 15, 300)
    limited(f"house:otp-issue:{body.phone}", 3, 300)
    value = f"{secrets.randbelow(1000000):06d}"
    redis_client().set(f"house:otp:{body.phone}", value, ex=300)
    return ok({"demo_code": value, "expires_in": 300})


def register(body, client_host, db):
    limited(f"house:register:{client_host}", 30, 300)
    key = f"house:otp:{body.phone}"
    cache = redis_client()
    with cache.pipeline() as pipe:
        try:
            pipe.watch(key)
            expected = pipe.get(key)
            require(expected and secrets.compare_digest(body.code, expected), 422, "验证码无效")
            pipe.multi()
            pipe.delete(key)
            pipe.execute()
        except WatchError:
            require(False, 409, "验证码已使用，请重新获取")
    try:
        row_id = run(db, """INSERT INTO sys_user(phone,password_hash,role_code)
                          VALUES (:phone,:digest,:role)""",
                     phone=body.phone, digest=hasher.hash(body.password.get_secret_value()),
                     role=body.role).lastrowid
    except IntegrityError:
        require(False, 409, "手机号已注册")
    return ok({"user_id": row_id, "role": body.role})


def login(body, client_host):
    limited(f"house:login:{client_host}", 50, 300)
    with engine().begin() as db:
        user = one(db, """SELECT *, locked_until > UTC_TIMESTAMP() AS still_locked
                          FROM sys_user WHERE phone=:phone FOR UPDATE""", phone=body.phone)
        require(not user or (user["status"] != 0 and not user["still_locked"]), 401, "账号或密码无效")
        try:
            hasher.verify(user["password_hash"] if user else dummy_hash, body.password.get_secret_value())
            valid = bool(user)
        except VerificationError:
            valid = False
        if user:
            uid = user["user_id"]
            if valid:
                run(db, """UPDATE sys_user SET status=1, failed_login_count=0, locked_until=NULL,
                           last_login_at=UTC_TIMESTAMP() WHERE user_id=:uid""", uid=uid)
                audit(db, uid, "login", "user", uid)
            else:
                count = (0 if user["locked_until"] else user["failed_login_count"]) + 1
                run(db, """UPDATE sys_user SET failed_login_count=:count, status=IF(:count>=5,2,1),
                           locked_until=IF(:count>=5,UTC_TIMESTAMP()+INTERVAL 15 MINUTE,NULL),
                           session_epoch=session_epoch+IF(:count>=5,1,0)
                           WHERE user_id=:uid""", count=count, uid=uid)
    require(valid, 401, "账号或密码无效")
    token = secrets.token_urlsafe(32)
    redis_client().set(session_key(token), f"{uid}:{user['session_epoch']}", ex=session_seconds)
    return ok({"access_token": token, "token_type": "bearer"} | session_info(user))


def logout(user, token):
    redis_client().delete(session_key(token))
    return ok()


def get_profile(user, db):
    return ok(one(db, "SELECT * FROM tenant_profile WHERE user_id=:uid", uid=role(user, "tenant")))


def save_profile(body, user, db):
    uid = role(user, "tenant")
    run(db, """INSERT INTO tenant_profile(user_id,budget_max,district,lease_months,allow_pet,commute_location)
               VALUES (:uid,:budget_max,:district,:lease_months,:allow_pet,:commute_location) AS incoming
               ON DUPLICATE KEY UPDATE budget_max=incoming.budget_max,district=incoming.district,
               lease_months=incoming.lease_months,allow_pet=incoming.allow_pet,
               commute_location=incoming.commute_location""", uid=uid, **body.model_dump())
    return get_profile(user, db)
