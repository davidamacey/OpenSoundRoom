"""The optional sign-in of the web page: one passphrase, sessions and limited tries in Redis.

A session is a random token. Redis keeps only its hash, keyed with the passphrase hash, so a new
passphrase signs everybody out. Programs with the access token need no session.
https://argon2-cffi.readthedocs.io/en/stable/howto.html
https://limits.readthedocs.io/en/stable/strategies.html#moving-window

Provenance: OpenUpscale's backend/app/services/signin.py (the household sign-in of OpenSuite).
"""

from __future__ import annotations

import functools
import hashlib
import hmac
import logging
import math
import secrets
import time
from typing import NoReturn, Protocol

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from limits import RateLimitItem, RateLimitItemPerHour, RateLimitItemPerMinute
from limits.storage import RedisStorage, Storage
from limits.strategies import MovingWindowRateLimiter
from redis import Redis
from redis.exceptions import RedisError

from ..errors import SoundError, busy

log = logging.getLogger(__name__)

PREFIX = "opensoundroom:session:"
MAX_AGE_S = 30 * 24 * 3600
PER_MINUTE = RateLimitItemPerMinute(5)
# Failures only. One client reaches its own limit long before everybody's.
FAILED_PER_CLIENT = RateLimitItemPerHour(10)
FAILED_OVERALL = RateLimitItemPerHour(30)
MAX_CLIENT_CHARS = 64
MAX_TOKEN_CHARS = 128
TIMEOUT_S = 3

Failures = tuple[tuple[RateLimitItem, str], ...]


class Store(Protocol):
    """The part of the Redis client that sessions use."""

    def set(self, name: str, value: bytes, *, ex: int) -> object: ...

    def exists(self, name: str) -> object: ...

    def delete(self, name: str) -> object: ...


class Household:
    """Sign-in while a passphrase is set."""

    def __init__(self, passphrase_hash: str, store: Store, attempts: Storage) -> None:
        self._hash, self._store = passphrase_hash, store
        self._limiter = MovingWindowRateLimiter(attempts)

    def _key(self, token: str) -> str:
        return PREFIX + hmac.new(self._hash.encode(), token.encode(), hashlib.sha256).hexdigest()

    def sign_in(self, passphrase: str, client: str) -> str:
        """The token of a new session."""
        client = client[:MAX_CLIENT_CHARS]
        failures = ((FAILED_PER_CLIENT, client), (FAILED_OVERALL, "everyone"))
        try:
            self._check_attempts(client, failures)
            PasswordHasher().verify(self._hash, passphrase)
            token = secrets.token_urlsafe(32)
            self._store.set(self._key(token), b"1", ex=MAX_AGE_S)
        except VerifyMismatchError:
            self._count_failure(failures)
            raise SoundError(401, "wrong_passphrase", "That is not the passphrase.") from None
        except (VerificationError, InvalidHashError) as error:
            log.error("the stored passphrase hash is unusable (%s)", type(error).__name__)
            message = "Sign-in is not set up correctly. Set the passphrase again."
            raise SoundError(503, "not_ready", message) from None
        except RedisError as error:
            raise _no_redis(error) from None
        return token

    def signed_in(self, token: str) -> bool:
        if not 0 < len(token) <= MAX_TOKEN_CHARS:
            return False
        try:
            return bool(self._store.exists(self._key(token)))
        except RedisError as error:
            raise _no_redis(error) from None

    def sign_out(self, token: str) -> None:
        try:
            self._store.delete(self._key(token))
        except RedisError as error:
            raise _no_redis(error) from None

    def _check_attempts(self, client: str, failures: Failures) -> None:
        for limit, who in failures:
            if not self._limiter.test(limit, "failed-sign-in", who):
                self._refuse(limit, "failed-sign-in", who)
        # Counted before the passphrase is checked: this bounds how many checks one client runs.
        if not self._limiter.hit(PER_MINUTE, "sign-in", client):
            self._refuse(PER_MINUTE, "sign-in", client)

    def _count_failure(self, failures: Failures) -> None:
        try:
            for limit, who in failures:
                self._limiter.hit(limit, "failed-sign-in", who)
        except RedisError as error:
            raise _no_redis(error) from None

    def _refuse(self, limit: RateLimitItem, *key: str) -> NoReturn:
        reset = self._limiter.get_window_stats(limit, *key).reset_time
        wait = max(1, math.ceil(reset - time.time()))
        message = "Too many tries. Wait and try again."
        raise SoundError(429, "too_many_attempts", message, retry_after=wait)


def _no_redis(error: RedisError) -> SoundError:
    log.error("sessions cannot be read (%s)", type(error).__name__)
    return busy()


@functools.lru_cache(maxsize=1)
def household(passphrase_hash: str, redis_url: str) -> Household:
    """One per process: it holds a connection pool."""
    redis = Redis.from_url(redis_url, socket_timeout=TIMEOUT_S, socket_connect_timeout=TIMEOUT_S)
    attempts = RedisStorage(redis_url, connection_pool=redis.connection_pool)
    return Household(passphrase_hash, redis, attempts)
