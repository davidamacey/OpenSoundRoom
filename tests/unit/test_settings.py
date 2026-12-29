"""Settings: defaults, the environment and the secret files."""

from __future__ import annotations

from pathlib import Path

import pytest
from pydantic import ValidationError

from opensoundroom.settings import Settings


def test_the_environment_wins_over_the_default(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    monkeypatch.setenv("OPENSOUNDROOM_OUTPUT_DIR", str(tmp_path))

    settings = Settings()

    assert settings.output_dir == tmp_path
    assert settings.db_password is None


def test_secrets_are_read_from_files_with_bare_names(tmp_path: Path) -> None:
    (tmp_path / "api_token").write_text("s3cret-value\n", encoding="utf-8")

    settings = Settings(_secrets_dir=tmp_path)

    assert settings.api_token is not None
    assert settings.api_token.get_secret_value() == "s3cret-value"
    assert "s3cret-value" not in repr(settings)


def test_an_unknown_log_level_is_refused(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("OPENSOUNDROOM_LOG_LEVEL", "LOUD")

    with pytest.raises(ValidationError):
        Settings()
