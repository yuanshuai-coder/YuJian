from functools import lru_cache

from redis import Redis

from backend.core.config import getenv


@lru_cache
def redis_client():
    return Redis(host=getenv("REDIS_HOST", "127.0.0.1"), port=int(getenv("REDIS_PORT", "6379")),
                 password=getenv("REDIS_PASSWORD"), db=int(getenv("REDIS_DB", "0")),
                 decode_responses=True, socket_timeout=3, socket_connect_timeout=3)
