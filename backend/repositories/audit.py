import json
from backend.infrastructure.database import run


def audit(db, user_id, action, kind, object_id, before=None, after=None):
    run(db, """INSERT INTO operation_log(operator_id, action_type, biz_type, biz_id, before_json, after_json)
               VALUES (:uid,:action,:kind,:oid,:old,:new)""",
        uid=user_id, action=action, kind=kind, oid=object_id,
        old=json.dumps(before, ensure_ascii=False, default=str) if before is not None else None,
        new=json.dumps(after, ensure_ascii=False, default=str) if after is not None else None)
