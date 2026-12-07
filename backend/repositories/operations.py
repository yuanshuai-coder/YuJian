from backend.infrastructure.database import one


def config_int(db, key, default):
    setting = one(db, "SELECT config_value FROM system_config WHERE config_key=:key", key=key)
    return int(setting["config_value"]) if setting else default
