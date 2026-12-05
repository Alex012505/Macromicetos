"""In-process rate limiting and progressive account lockout for authentication.

The counters live in this process, so they reset on restart and are not shared
between workers. Run a single API worker, or enforce the same limits in the
reverse proxy, when scaling horizontally.
"""
from __future__ import annotations

import math
import threading
import time
from collections import deque
from dataclasses import dataclass, field

from fastapi import HTTPException, Request

from settings import AUTH_LOCK_STEPS, AUTH_LOCK_THRESHOLD, AUTH_LOCK_WINDOW


@dataclass
class _Bucket:
    window: int
    hits: deque[float] = field(default_factory=deque)


@dataclass
class _Account:
    window: int
    threshold: int
    failures: deque[float] = field(default_factory=deque)
    level: int = 0
    locked_until: float = 0.0
    last_seen: float = 0.0


_LOCK = threading.Lock()
_BUCKETS: dict[tuple[str, str], _Bucket] = {}
_ACCOUNTS: dict[str, _Account] = {}
_OPERATIONS = 0
_PRUNE_EVERY = 256
_ACCOUNT_RETENTION = 7 * 24 * 60 * 60


def client_ip(request: Request) -> str:
    """Return the caller address.

    Uvicorn replaces ``request.client`` with the forwarded address when it
    runs with ``--proxy-headers`` and the proxy is in ``--forwarded-allow-ips``.
    """
    return request.client.host if request.client else "unknown"


def _prune(now: float) -> None:
    for key, bucket in list(_BUCKETS.items()):
        while bucket.hits and now - bucket.hits[0] >= bucket.window:
            bucket.hits.popleft()
        if not bucket.hits:
            del _BUCKETS[key]
    for key, account in list(_ACCOUNTS.items()):
        while account.failures and now - account.failures[0] >= account.window:
            account.failures.popleft()
        if (account.locked_until <= now and not account.failures
                and now - account.last_seen >= _ACCOUNT_RETENTION):
            del _ACCOUNTS[key]


def _maybe_prune(now: float) -> None:
    global _OPERATIONS
    _OPERATIONS += 1
    if _OPERATIONS % _PRUNE_EVERY == 0:
        _prune(now)


def _too_many(retry_after: float) -> HTTPException:
    return HTTPException(
        status_code=429,
        detail="Demasiados intentos. Espera un momento y vuelve a probar.",
        headers={"Retry-After": str(max(1, math.ceil(retry_after)))},
    )


def check(scope: str, key: str, limit: int, window: int) -> None:
    """Raise 429 when ``key`` already reached ``limit`` hits in ``window``."""
    now = time.monotonic()
    with _LOCK:
        _maybe_prune(now)
        bucket = _BUCKETS.get((scope, key))
        if bucket is None:
            return
        while bucket.hits and now - bucket.hits[0] >= window:
            bucket.hits.popleft()
        if len(bucket.hits) >= limit:
            raise _too_many(window - (now - bucket.hits[0]))
        if not bucket.hits:
            del _BUCKETS[(scope, key)]


def record(scope: str, key: str, window: int) -> None:
    """Count one attempt for ``key``."""
    now = time.monotonic()
    with _LOCK:
        _maybe_prune(now)
        bucket = _BUCKETS.get((scope, key))
        if bucket is None:
            bucket = _BUCKETS[(scope, key)] = _Bucket(window=window)
        bucket.window = window
        bucket.hits.append(now)


def enforce(scope: str, key: str, limit: int, window: int) -> None:
    """Check and count an attempt in one atomic step."""
    now = time.monotonic()
    with _LOCK:
        _maybe_prune(now)
        bucket = _BUCKETS.get((scope, key))
        if bucket is None:
            bucket = _BUCKETS[(scope, key)] = _Bucket(window=window)
        while bucket.hits and now - bucket.hits[0] >= window:
            bucket.hits.popleft()
        if len(bucket.hits) >= limit:
            raise _too_many(window - (now - bucket.hits[0]))
        bucket.window = window
        bucket.hits.append(now)


def clear(scope: str, key: str) -> None:
    with _LOCK:
        _BUCKETS.pop((scope, key), None)


def check_account(email: str) -> None:
    """Raise 429 while the account is in a progressive lockout."""
    now = time.monotonic()
    key = email.strip().lower()
    with _LOCK:
        _maybe_prune(now)
        account = _ACCOUNTS.get(key)
        if account and account.locked_until > now:
            raise _too_many(account.locked_until - now)


def record_account_failure(email: str) -> None:
    """Count a failed login and start the next lockout at the threshold."""
    now = time.monotonic()
    key = email.strip().lower()
    with _LOCK:
        _maybe_prune(now)
        account = _ACCOUNTS.get(key)
        if account is None:
            account = _ACCOUNTS[key] = _Account(window=AUTH_LOCK_WINDOW, threshold=AUTH_LOCK_THRESHOLD)
        account.last_seen = now
        while account.failures and now - account.failures[0] >= account.window:
            account.failures.popleft()
        account.failures.append(now)
        if len(account.failures) >= account.threshold:
            account.level += 1
            index = min(account.level - 1, len(AUTH_LOCK_STEPS) - 1)
            account.locked_until = now + AUTH_LOCK_STEPS[index]
            account.failures.clear()


def clear_account(email: str) -> None:
    with _LOCK:
        _ACCOUNTS.pop(email.strip().lower(), None)


def reset() -> None:
    """Drop every counter. Only the test suite should call this."""
    with _LOCK:
        _BUCKETS.clear()
        _ACCOUNTS.clear()
