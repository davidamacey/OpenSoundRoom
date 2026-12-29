"""`configs/models.yaml`: the one list of models, read and checked.

The licence text of a model is a file in `models/licences/`; its sha256 is what a person accepts,
so a changed text asks again.
"""

from __future__ import annotations

import hashlib
from functools import cache
from pathlib import Path, PurePosixPath
from typing import Annotated, Literal

import yaml
from pydantic import AfterValidator, BaseModel, ConfigDict, Field, model_validator

from ..schemas.common import Licence, Sha256
from ..schemas.operations import Capability, Limits, SoundOperation

REGISTRY = Path("configs/models.yaml")
LICENCES = Path("models/licences")


def _inside(value: str) -> str:
    """A path that cannot leave the folder it is joined to."""
    path = PurePosixPath(value)
    if path.is_absolute() or ".." in path.parts or value != str(path) or value == ".":
        raise ValueError("must be a plain relative path")
    return value


RelativePath = Annotated[str, AfterValidator(_inside)]
Revision = Annotated[str, Field(pattern=r"^[0-9a-f]{40}$")]


class _Entry(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class ModelFile(_Entry):
    """One file of a repository at its pinned commit."""

    path: RelativePath
    bytes: int = Field(ge=0)
    sha256: Sha256


class Part(_Entry):
    """One repository a model is made of, kept in `<models>/<path>/<revision>/`."""

    repo: str
    path: RelativePath
    revision: Revision
    files: list[ModelFile] = Field(min_length=1)

    @property
    def bytes(self) -> int:
        return sum(file.bytes for file in self.files)


class LicenceEntry(_Entry):
    """The licence as a fact, with the name of its saved text."""

    id: str
    url: str
    home_use_only: bool
    text: RelativePath


class Model(_Entry):
    """One model of the registry."""

    id: str = Field(pattern=r"^[a-z0-9][a-z0-9.-]*$")
    name: str
    best_for: str
    engine: Literal["ace-step", "moss-sfx"]
    operations: list[SoundOperation] = Field(min_length=1)
    default_for: list[SoundOperation]
    capabilities: list[Capability]
    limits: Limits
    vram_mb: int = Field(gt=0)
    gated: bool
    licence: LicenceEntry
    parts: list[Part] = Field(min_length=1)
    licence_text: str
    licence_sha256: Sha256

    @property
    def revision(self) -> str:
        """The revision of the model's first part, stored with what it makes."""
        return self.parts[0].revision

    @property
    def bytes(self) -> int:
        return sum(part.bytes for part in self.parts)

    @property
    def public_licence(self) -> Licence:
        return Licence(**self.licence.model_dump(exclude={"text"}))


class Catalogue(_Entry):
    """Every model."""

    models: list[Model] = Field(min_length=1)

    @model_validator(mode="after")
    def _consistent(self) -> Catalogue:
        ids = [model.id for model in self.models]
        if len(ids) != len(set(ids)):
            raise ValueError("two models have the same id")
        defaults = [name for model in self.models for name in model.default_for]
        if len(defaults) != len(set(defaults)):
            raise ValueError("an operation has two default models")
        if any(set(model.default_for) - set(model.operations) for model in self.models):
            raise ValueError("a model is the default of an operation it does not do")
        return self

    def get(self, model_id: str) -> Model | None:
        return next((model for model in self.models if model.id == model_id), None)


def app_root() -> Path:
    """The folder that holds `configs/`: the checkout, or `/app` in the image."""
    return next(
        (parent for parent in Path(__file__).resolve().parents if (parent / REGISTRY).is_file()),
        Path.cwd(),
    )


def read_catalogue(root: Path) -> Catalogue:
    """Read and check the registry under `root`; a missing licence text stops it."""
    data = yaml.safe_load((root / REGISTRY).read_text(encoding="utf-8"))
    for entry in data["models"]:
        text = (root / LICENCES / _inside(entry["licence"]["text"])).read_bytes()
        entry["licence_text"] = text.decode("utf-8")
        entry["licence_sha256"] = hashlib.sha256(text).hexdigest()
    return Catalogue.model_validate(data)


@cache
def load_catalogue() -> Catalogue:
    """The registry of this install, read once per process."""
    return read_catalogue(app_root())
