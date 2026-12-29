"""The part of a Redis client that redis-py's own `Lock` uses, in memory.

The lock's Lua scripts are played by name: `register_script` is given the script's text.
"""

from __future__ import annotations

from typing import Any

from redis.exceptions import ConnectionError as RedisAway
from redis.lock import Lock


class Script:
    """redis-py keeps the scripts on its class and names the client at each call."""

    def __init__(self, text: str) -> None:
        self.text = text

    def __call__(self, *, keys: list[str], args: list[Any], client: LockRedis) -> int:
        return client.play(self.text, keys[0], args)


class LockRedis:
    def __init__(self) -> None:
        self.now = 0.0
        self.down = False
        self.keys: dict[str, tuple[bytes, float]] = {}

    def lock(self, name: str, *, timeout: float, thread_local: bool) -> Lock:
        return Lock(self, name, timeout=timeout, thread_local=thread_local)

    def held(self) -> list[str]:
        """The keys that have not run out."""
        return [name for name, (_, until) in self.keys.items() if until > self.now]

    def set(self, name: str, value: Any, *, nx: bool, px: int) -> bool:
        self._answer()
        assert nx, "a lock is only ever set when it is free"
        if name in self.held():
            return False
        self.keys[name] = (value, self.now + px / 1000)
        return True

    def register_script(self, script: str) -> Script:
        return Script(script)

    def play(self, script: str, name: str, args: list[Any]) -> int:
        self._answer()
        if name not in self.held() or self.keys[name][0] != args[0]:
            return 0
        if script == Lock.LUA_RELEASE_SCRIPT:
            del self.keys[name]
        elif script == Lock.LUA_REACQUIRE_SCRIPT:
            self.keys[name] = (self.keys[name][0], self.now + args[1] / 1000)
        else:
            raise AssertionError("another script than release and reacquire")
        return 1

    def _answer(self) -> None:
        if self.down:
            raise RedisAway("made up")
