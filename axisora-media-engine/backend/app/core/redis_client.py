import logging
from contextlib import contextmanager
from typing import Iterator, Optional

import redis
from rq import Queue

from app.core.config import settings

logger = logging.getLogger(__name__)

_redis_client: Optional[redis.Redis] = None


def get_redis() -> redis.Redis:
    global _redis_client
    if _redis_client is None:
        _redis_client = redis.from_url(settings.REDIS_URL, decode_responses=False)
    return _redis_client


def get_redis_text() -> redis.Redis:
    return redis.from_url(settings.REDIS_URL, decode_responses=True)


def get_queue(name: str = "default") -> Queue:
    return Queue(name=name, connection=get_redis(), default_timeout=900)


def check_redis_health() -> bool:
    try:
        return bool(get_redis().ping())
    except Exception as exc:
        logger.warning("Redis health check failed: %s", exc)
        return False


@contextmanager
def distributed_lock(key: str, ttl_seconds: int = 300) -> Iterator[bool]:
    """Acquire a best-effort Redis lock to prevent duplicate concurrent job execution."""
    client = get_redis()
    lock_key = f"axisora:lock:{key}"
    acquired = False
    try:
        acquired = bool(client.set(lock_key, "1", nx=True, ex=ttl_seconds))
        yield acquired
    finally:
        if acquired:
            try:
                client.delete(lock_key)
            except Exception:
                pass
