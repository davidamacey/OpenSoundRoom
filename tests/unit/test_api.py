"""What holds for every route: the token, the refusals and what they never say."""

from __future__ import annotations

from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.exc import IntegrityError, OperationalError

from fake_api import create_fake_app
from opensoundroom.main import create_app
from opensoundroom.resources import Resources
from opensoundroom.settings import Settings

OPEN_PATHS = {"/health", "/ready"}
METHODS = {"get", "post", "put", "patch", "delete"}
ONE_ID = "0192f0c1-2222-7333-8444-555566667777"
PROMPT = "a door that nobody should read about"


def routes() -> list[tuple[str, str]]:
    """Every method and path of the contract, with an id filled in."""
    paths = create_app().openapi()["paths"]
    return [
        (method, path.format(job_id=ONE_ID, output_id=ONE_ID, draft_id=ONE_ID, model_id="one"))
        for path, item in paths.items()
        for method in item
        if method in METHODS and path not in OPEN_PATHS
    ]


@pytest.mark.parametrize("sent", [{}, {"Authorization": "Bearer wrong"}, {"Authorization": "x"}])
def test_every_route_but_health_needs_the_token(tmp_path: Path, sent: dict[str, str]) -> None:
    with TestClient(create_fake_app(tmp_path)) as client:
        answers = {
            (method, path): client.request(method, path, headers=sent).status_code
            for method, path in routes()
        }
        assert client.get("/health").status_code == 200

    assert len(answers) > 10
    assert set(answers.values()) == {401}, answers


def test_the_api_does_not_start_without_a_token(tmp_path: Path) -> None:
    app = create_app(Settings(output_dir=tmp_path))

    with pytest.raises(RuntimeError, match="no access token"), TestClient(app):
        pass


@pytest.mark.parametrize(
    ("body", "field"),
    [
        ({"operation": "music", "params": {"prompt": PROMPT, "seconds": 0}}, "params.seconds"),
        (
            {"operation": "sound_effect", "params": {"prompt": PROMPT, "seconds": 5, "bpm": 90}},
            "params.bpm",
        ),
        (
            {"operation": "music", "params": {"prompt": PROMPT, "seconds": 30, "lyrics": "la"}},
            "params",
        ),
        (
            {"operation": "music", "params": {"prompt": PROMPT, "seconds": 30}, "wait_s": 121},
            "wait_s",
        ),
        (
            {"operation": "music", "params": {"prompt": f"{PROMPT}\0", "seconds": 30}},
            "params.prompt",
        ),
        (
            {
                "operation": "music",
                "params": {
                    "prompt": "x",
                    "seconds": 30,
                    "instrumental": False,
                    "lyrics": f"{PROMPT}\0",
                },
            },
            "params.lyrics",
        ),
        ({"operation": PROMPT, "params": {}}, "operation"),
        ({"params": {"prompt": PROMPT}}, "operation"),
    ],
)
def test_a_bad_value_is_refused_by_name_and_never_quoted(
    client: TestClient, body: dict[str, object], field: str
) -> None:
    answer = client.post("/v1/jobs", json=body)

    assert answer.status_code == 422
    assert answer.json()["code"] == "bad_params"
    assert answer.json()["field"] == field
    assert PROMPT not in answer.text


def test_a_part_that_is_not_ready_says_when_to_try_again(tmp_path: Path) -> None:
    def down() -> None:
        raise OSError("no database")

    broken = cast("Any", down)
    resources = Resources(
        Settings(api_token="made-up", output_dir=tmp_path), broken, broken, broken
    )
    with TestClient(create_app(resources=resources)) as client:
        answer = client.get("/ready")

    assert (answer.status_code, answer.json()["code"]) == (503, "not_ready")
    assert answer.headers["Retry-After"] == "60"


@pytest.mark.parametrize("field", ["key", "client_id"])
def test_a_library_key_the_database_cannot_hold_is_refused(client: TestClient, field: str) -> None:
    sent = {"sources": [{"source": "freesound", field: "a-secret\0"}]}
    answer = client.patch("/api/settings", json=sent)

    assert (answer.status_code, answer.json()["field"]) == (422, f"sources.0.{field}")
    assert "a-secret" not in answer.text


@pytest.mark.parametrize(
    ("raised", "status", "body"),
    [
        (OperationalError("SELECT", None, Exception(PROMPT)), 503, '"code":"busy"'),
        (IntegrityError("INSERT", None, Exception(PROMPT)), 500, "Internal Server Error"),
    ],
    ids=["away", "refused"],
)
def test_a_database_error_is_answered_and_its_text_is_not_logged(
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
    raised: Exception,
    status: int,
    body: str,
) -> None:
    def failing() -> None:
        raise raised

    unused = cast("Any", None)
    settings = Settings(api_token="made-up", output_dir=tmp_path)
    resources = Resources(settings, cast("Any", failing), unused, unused)
    headers = {"Authorization": "Bearer made-up"}
    app = create_app(resources=resources)
    with TestClient(app, headers=headers, raise_server_exceptions=False) as client:
        answer = client.get("/api/jobs")

    assert answer.status_code == status
    assert body in answer.text
    assert type(raised).__name__ in caplog.text
    assert PROMPT not in caplog.text + answer.text
