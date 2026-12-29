"""`scripts/download-models.sh` against the fake API."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from opensoundroom.registry import cli


def test_accept_shows_the_text_accepts_it_and_downloads(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.run(client, ["--accept", "fake-home"]) == 0

    assert "The made-up licence of fake-home." in capsys.readouterr().out
    listed = client.get("/api/models").json()["models"]
    assert next(model for model in listed if model["id"] == "fake-home")["installed"]


def test_a_download_before_acceptance_is_refused(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.run(client, ["fake-home"]) == 1

    assert "Accept the licence first." in capsys.readouterr().err


def test_without_a_name_the_models_are_listed(
    client: TestClient, capsys: pytest.CaptureFixture[str]
) -> None:
    assert cli.run(client, []) == 0

    assert "fake-home  LicenseRef-home" in capsys.readouterr().out
