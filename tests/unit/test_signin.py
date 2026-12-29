"""The optional sign-in of the web page: one passphrase, sessions and limited tries."""

from __future__ import annotations

import contextlib
import io
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import pytest
from argon2 import PasswordHasher
from fastapi.testclient import TestClient
from limits import RateLimitItemPerMinute
from limits.storage import MemoryStorage
from offline import TOKEN, Offline
from pydantic import SecretStr
from redis.exceptions import ConnectionError as RedisConnectionError

from opensoundroom import passphrase
from opensoundroom.api import deps
from opensoundroom.services import signin

WORDS = "a horse that is not a battery"
AUTH = {"Authorization": f"Bearer {TOKEN}"}
SESSION = "X-OpenSoundRoom-Session"
CLIENT = "X-OpenSoundRoom-Client"


class Store:
    """The part of Redis that sessions use."""

    def __init__(self) -> None:
        self.kept: dict[str, bytes] = {}
        self.down = False

    def _check(self) -> None:
        if self.down:
            raise RedisConnectionError("down")

    def set(self, name: str, value: bytes, *, ex: int) -> None:
        self._check()
        assert ex == signin.MAX_AGE_S
        self.kept[name] = value

    def exists(self, name: str) -> int:
        self._check()
        return int(name in self.kept)

    def delete(self, name: str) -> None:
        self._check()
        self.kept.pop(name, None)


class Page:
    """The web page's server, asking the API about its visitors."""

    def __init__(self, folder: Path, words: str | None = WORDS) -> None:
        self.offline = Offline(folder)
        self.store = Store()
        self.attempts = MemoryStorage()
        self.words = words
        self.offline.app.dependency_overrides[deps.get_household] = self.household
        self.api = TestClient(self.offline.app, headers=AUTH)
        self._hash = None if words is None else PasswordHasher().hash(words)

    def household(self) -> signin.Household | None:
        if self._hash is None:
            return None
        return signin.Household(self._hash, self.store, self.attempts)

    def new_passphrase(self, words: str) -> None:
        self._hash = PasswordHasher().hash(words)

    def state(self, token: str = "") -> Any:
        return self.api.get("/api/session", headers={SESSION: token}).json()

    def sign_in(self, words: str = WORDS, client: str = "one") -> Any:
        return self.api.post("/api/session", json={"passphrase": words}, headers={CLIENT: client})


@contextlib.contextmanager
def started(folder: Path, words: str | None = WORDS) -> Iterator[Page]:
    page = Page(folder, words)
    with page.api:
        yield page


@pytest.fixture
def page(tmp_path: Path) -> Iterator[Page]:
    with started(tmp_path) as made:
        yield made


@pytest.fixture
def open_page(tmp_path: Path) -> Iterator[Page]:
    with started(tmp_path, words=None) as made:
        yield made


def test_sign_in_is_off_until_a_passphrase_is_set(open_page: Page) -> None:
    page = open_page

    assert page.state() == {"required": False, "signed_in": True}
    assert (page.sign_in().status_code, page.sign_in().json()["code"]) == (409, "sign_in_off")


def test_an_empty_secret_file_is_off(tmp_path: Path) -> None:
    offline = Offline(tmp_path)
    offline.settings.page_passphrase_argon2 = SecretStr("\n")

    assert deps.get_household(offline.resources) is None


def test_the_right_passphrase_opens_a_session_and_sign_out_ends_it(page: Page) -> None:
    assert page.state() == {"required": True, "signed_in": False}

    answer = page.sign_in()
    token = answer.json()["token"]

    assert (answer.status_code, answer.json()["max_age_s"]) == (200, signin.MAX_AGE_S)
    assert answer.headers["Cache-Control"] == "no-store"
    assert page.state(token) == {"required": True, "signed_in": True}
    assert page.state("made-up")["signed_in"] is False
    assert token not in repr(page.store.kept)

    assert page.api.delete("/api/session", headers={SESSION: token}).status_code == 204
    assert page.state(token)["signed_in"] is False


def test_a_wrong_passphrase_is_refused_without_quoting_it(page: Page) -> None:
    answer = page.sign_in("not the horse at all")

    assert (answer.status_code, answer.json()["code"]) == (401, "wrong_passphrase")
    assert "horse" not in answer.text
    assert page.store.kept == {}


def test_a_new_passphrase_signs_everybody_out(page: Page) -> None:
    token = page.sign_in().json()["token"]

    page.new_passphrase("another long passphrase")

    assert page.state(token)["signed_in"] is False


def test_one_client_has_five_tries_a_minute(page: Page) -> None:
    for _ in range(5):
        page.sign_in("wrong passphrase")

    refused = page.sign_in()

    assert (refused.status_code, refused.json()["code"]) == (429, "too_many_attempts")
    assert 0 < int(refused.headers["Retry-After"]) <= 60
    assert page.sign_in(client="two").status_code == 200


@pytest.mark.parametrize(("clients", "allowed"), [(["one"], 10), (["a", "b", "c", "d"], 30)])
def test_failures_are_limited_for_an_hour(
    page: Page, monkeypatch: pytest.MonkeyPatch, clients: list[str], allowed: int
) -> None:
    monkeypatch.setattr(signin, "PER_MINUTE", RateLimitItemPerMinute(1000))
    codes = [
        page.sign_in("wrong passphrase", clients[number % len(clients)]).status_code
        for number in range(allowed)
    ]

    assert codes == [401] * allowed
    assert page.sign_in(client=clients[0]).status_code == 429


def test_without_redis_nobody_is_signed_in(page: Page) -> None:
    token = page.sign_in().json()["token"]
    page.store.down = True

    for answer in (
        page.api.get("/api/session", headers={SESSION: token}),
        page.sign_in(client="two"),
    ):
        assert (answer.status_code, answer.json()["code"]) == (503, "busy")


def test_a_program_with_the_token_needs_no_session(page: Page) -> None:
    assert page.api.get("/api/drafts").status_code == 200


@pytest.mark.parametrize(("typed", "status"), [(WORDS, 0), ("too short", 1), ("x" * 201, 1)])
def test_the_command_prints_the_hash_of_a_long_enough_passphrase(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    typed: str,
    status: int,
) -> None:
    monkeypatch.setattr("sys.stdin", io.StringIO(typed + "\n"))

    assert passphrase.main() == status

    printed = capsys.readouterr()
    assert typed not in printed.out + printed.err
    if status == 0:
        assert PasswordHasher().verify(printed.out.strip(), typed)
    else:
        assert printed.out == ""
