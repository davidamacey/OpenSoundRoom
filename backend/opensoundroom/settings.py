"""Settings from the environment (prefix ``OPENSOUNDROOM_``) and secrets from files.

A secret ``name`` is the file ``/run/secrets/<name>`` (where compose mounts it); an environment
variable of the same setting wins.

Provenance: the shape of OpenPapers' backend/openpapers/settings.py (commit 18bf766).
"""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from pydantic import Field, SecretStr
from pydantic_settings import (
    BaseSettings,
    NestedSecretsSettingsSource,
    PydanticBaseSettingsSource,
    SettingsConfigDict,
)

SECRETS_DIR = "/run/secrets"


class Settings(BaseSettings):
    """Every setting of the API and the workers."""

    model_config = SettingsConfigDict(
        env_prefix="OPENSOUNDROOM_",
        secrets_dir=SECRETS_DIR,
        # Secret files carry the bare name (`db_password`), not the variable's prefix.
        secrets_prefix="",
        secrets_dir_missing="ok",
    )

    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    # What a caller sends as `Authorization: Bearer`. The API does not start without it.
    api_token: SecretStr | None = None
    # What the web page's server sends beside the token to approve a draft. Without it nobody can.
    page_token: SecretStr | None = None
    # The argon2 hash of the passphrase that the web page asks for. Empty: no sign-in.
    page_passphrase_argon2: SecretStr | None = None
    # The chat's public address, for the link from a draft back to its chat. Empty: no link.
    chat_url: str = Field(default="", pattern=r"^(https?://[^\s?#]+)?$")
    # The generated and imported files.
    output_dir: Path = Path("/outputs")
    # The model store: `<model>/<variant>/<revision>/` with `<revision>.sha256` beside it.
    models_dir: Path = Path("/models")
    # Seconds a model stays on its card after its last job.
    idle_s: float = Field(default=300.0, ge=1)
    # The loudness every generated sound is brought to, in LUFS (integrated, EBU R 128).
    loudness_lufs: float = Field(default=-14.0, ge=-30, le=-9)
    # The cards the model workers may use, as `nvidia-smi` numbers them: "0,2". Empty: every card.
    gpus: str = Field(default="", pattern=r"^\s*(\d+(\s*,\s*\d+)*)?\s*$")
    # For a gated model's download. Only the downloader is given it.
    hf_token: SecretStr | None = None

    db_host: str = "opensoundroom-postgres"
    db_port: int = Field(default=5432, ge=1, le=65535)
    db_name: str = "opensoundroom"
    db_user: str = "opensoundroom"
    db_password: SecretStr | None = None
    db_pool_size: int = Field(default=10, ge=1, le=100)
    db_pool_timeout_s: float = Field(default=2.0, gt=0)
    db_statement_timeout_ms: int = Field(default=2000, ge=1)
    redis_url: str = "redis://opensoundroom-redis:6379/0"

    @property
    def gpu_list(self) -> list[int]:
        """``gpus`` as numbers."""
        return [int(number) for number in self.gpus.split(",") if number.strip()]

    @classmethod
    def settings_customise_sources(
        cls,
        settings_cls: type[BaseSettings],
        init_settings: PydanticBaseSettingsSource,
        env_settings: PydanticBaseSettingsSource,
        dotenv_settings: PydanticBaseSettingsSource,
        file_secret_settings: PydanticBaseSettingsSource,
    ) -> tuple[PydanticBaseSettingsSource, ...]:
        """Arguments, then the environment, then the secret files. No ``.env`` is read here."""
        return init_settings, env_settings, NestedSecretsSettingsSource(file_secret_settings)
