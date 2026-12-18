"""Query-result cache. Redis when reachable, bounded in-process LRU otherwise.

Correctness does not depend on the cache: every key embeds the tenant, workspace, user, role,
the workspace index_version (bumped atomically when a document is published) and the model
configuration, so a stale entry can never be addressed after the index changes.
"""
import hashlib
import json
import logging
import time
from collections import OrderedDict
from threading import Lock

from app.core.config import get_settings

_memory = OrderedDict()
_lock = Lock()
_redis = None
_redis_checked_at = 0.0


def make_key(*parts):
    raw = json.dumps(parts, sort_keys=True, default=str)
    return "pd:qa:" + hashlib.sha256(raw.encode()).hexdigest()


def _client():
    global _redis, _redis_checked_at
    if _redis is not None:
        return _redis
    if time.monotonic() - _redis_checked_at < 30:
        return None
    _redis_checked_at = time.monotonic()
    try:
        import redis
        client = redis.Redis.from_url(get_settings().redis_url, socket_connect_timeout=0.5, socket_timeout=0.5)
        client.ping()
        _redis = client
    except Exception:
        _redis = None
    return _redis


def get(key):
    client = _client()
    if client is not None:
        try:
            value = client.get(key)
            return json.loads(value) if value else None
        except Exception:
            logging.warning("Redis cache read failed; falling back to memory")
            _reset()
    with _lock:
        entry = _memory.get(key)
        if entry and time.monotonic() - entry[0] < get_settings().cache_ttl_seconds:
            _memory.move_to_end(key)
            return entry[1]
        _memory.pop(key, None)
    return None


def put(key, value):
    ttl = get_settings().cache_ttl_seconds
    client = _client()
    if client is not None:
        try:
            client.set(key, json.dumps(value), ex=ttl)
            return
        except Exception:
            logging.warning("Redis cache write failed; falling back to memory")
            _reset()
    with _lock:
        _memory[key] = (time.monotonic(), value)
        _memory.move_to_end(key)
        while len(_memory) > 256:
            _memory.popitem(last=False)


def _reset():
    global _redis
    _redis = None


def clear():
    with _lock:
        _memory.clear()
