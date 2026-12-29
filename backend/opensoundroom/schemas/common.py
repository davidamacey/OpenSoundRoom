"""Wire models that several routes share."""

from __future__ import annotations

from typing import Annotated, Literal

from pydantic import AfterValidator, BaseModel, ConfigDict, Field

from ..errors import ErrorCode


def storable(value: str) -> str:
    """PostgreSQL's jsonb has no U+0000, and its error would quote the text before it."""
    if "\0" in value:
        raise ValueError("a text cannot hold the character U+0000")
    return value


Words = Annotated[str, AfterValidator(storable)]


class Given(BaseModel):
    """What a caller sends. An unknown field is refused, never dropped."""

    model_config = ConfigDict(extra="forbid")


class ErrorBody(BaseModel):
    """Every refusal."""

    code: ErrorCode
    message: str = Field(description="A sentence for a person")
    field: str | None = Field(default=None, description="The parameter that was refused")


class Health(BaseModel):
    """The process answers."""

    status: Literal["ok"] = "ok"


class Licence(BaseModel):
    """The licence a model or a library item is under, as a fact and not a judgement."""

    id: str = Field(description="SPDX id where one exists, for example MIT or CC-BY-4.0")
    url: str
    home_use_only: bool = Field(description="Commercial use is not allowed by this licence")


Fraction = Annotated[float, Field(ge=0, le=1)]
Sha256 = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
Cursor = Annotated[str | None, Field(description="Pass it back as `cursor`; null on the last page")]
