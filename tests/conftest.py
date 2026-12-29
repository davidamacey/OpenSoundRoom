"""Shared fixtures of the offline tests."""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from fake_api import TOKEN, create_fake_app

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def clean_environment(monkeypatch: pytest.MonkeyPatch) -> None:
    """No setting of the developer's shell reaches a test."""
    for name in [name for name in os.environ if name.startswith("OPENSOUNDROOM_")]:
        monkeypatch.delenv(name)


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    """The real application on fake services, with the token."""
    app = create_fake_app(tmp_path, step_s=0.02)
    with TestClient(app, headers={"Authorization": f"Bearer {TOKEN}"}) as made:
        yield made
