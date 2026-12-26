"""
services/rate_limiter.py
------------------------
Thread-safe, in-memory sliding window rate limiter for API endpoints.
Per-endpoint + per-IP isolation with periodic stale-bucket pruning.
"""

from functools import wraps
import threading
import time

from flask import current_app, jsonify, make_response, request

_LOCK = threading.Lock()
_REQUEST_LOG = {}  # (endpoint, ip) -> list of timestamps
_LAST_PRUNE_AT = 0.0
_PRUNE_INTERVAL_SECONDS = 300.0
_MAX_TRACKED_BUCKETS = 5000


def reset_rate_limits() -> None:
    """Clear stored rate-limit buckets (used by automated test suite)."""
    global _LAST_PRUNE_AT
    with _LOCK:
        _REQUEST_LOG.clear()
        _LAST_PRUNE_AT = 0.0


def _prune_stale_buckets(now: float, default_max_age: float = 300.0) -> None:
    global _LAST_PRUNE_AT
    if now - _LAST_PRUNE_AT < _PRUNE_INTERVAL_SECONDS and len(_REQUEST_LOG) < _MAX_TRACKED_BUCKETS:
        return
    cutoff = now - default_max_age
    empty_keys = []
    for key, timestamps in _REQUEST_LOG.items():
        if not timestamps or timestamps[-1] <= cutoff:
            empty_keys.append(key)
    for key in empty_keys:
        _REQUEST_LOG.pop(key, None)
    _LAST_PRUNE_AT = now


def rate_limit(max_requests: int = 60, window_seconds: int = 60):
    """Decorator to rate limit incoming API calls per client IP and endpoint."""
    def decorator(f):
        @wraps(f)
        def wrapped(*args, **kwargs):
            if not current_app.config.get("RATELIMIT_ENABLED", True):
                return f(*args, **kwargs)

            forwarded = request.headers.get("X-Forwarded-For", "")
            ip = forwarded.split(",")[0].strip() if forwarded else (request.remote_addr or "127.0.0.1")

            bucket_key = (f.__module__ + "." + f.__name__, ip)
            now = time.time()
            cutoff = now - window_seconds

            with _LOCK:
                _prune_stale_buckets(now, default_max_age=max(300.0, float(window_seconds) * 2))

                timestamps = _REQUEST_LOG.get(bucket_key, [])
                timestamps = [t for t in timestamps if t > cutoff]

                if len(timestamps) >= max_requests:
                    _REQUEST_LOG[bucket_key] = timestamps
                    retry_after = max(1, int(window_seconds - (now - timestamps[0])))
                    resp = make_response(jsonify({
                        "success": False,
                        "error": "Rate limit exceeded. Please slow down.",
                        "retry_after_seconds": retry_after,
                    }), 429)
                    resp.headers["Retry-After"] = str(retry_after)
                    return resp

                timestamps.append(now)
                _REQUEST_LOG[bucket_key] = timestamps

            return f(*args, **kwargs)
        return wrapped
    return decorator
