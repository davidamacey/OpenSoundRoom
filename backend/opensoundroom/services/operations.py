"""What each operation takes, and which model runs a request. No I/O: the fake API uses it too."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from typing import get_args

from ..errors import SoundError, bad_params
from ..schemas.jobs import (
    LibraryImportParams,
    MusicParams,
    MusicRequest,
    SoundEffectParams,
    SoundEffectRequest,
)
from ..schemas.models import ModelInfo
from ..schemas.operations import (
    Operation,
    OperationId,
    OperationModel,
    Operations,
    OptionalParam,
    SoundOperation,
)

PARAMS: dict[OperationId, type[SoundEffectParams] | type[LibraryImportParams]] = {
    "music": MusicParams,
    "sound_effect": SoundEffectParams,
    "library_import": LibraryImportParams,
}
_SUMMARIES: dict[OperationId, str] = {
    "music": "Make music from a description.",
    "sound_effect": "Make a sound effect from a description.",
    "library_import": "Fetch a library item with its credit.",
}


def describe(
    models: Sequence[ModelInfo],
    preferred: Mapping[SoundOperation, str | None],
    why_not: Callable[[ModelInfo], str | None],
    import_why_not: str | None,
) -> Operations:
    """Every operation with its models. ``why_not`` says why a model cannot run now."""
    operations = []
    for name, summary in _SUMMARIES.items():
        reasons = {model.id: why_not(model) for model in models if name in model.operations}
        default = None if name == "library_import" else default_model(models, name, preferred)
        listed = [
            OperationModel(
                id=model.id,
                name=model.name,
                default=default is not None and model.id == default.id,
                ready=reasons[model.id] is None,
                reason=reasons[model.id],
                limits=model.limits,
            )
            for model in models
            if model.id in reasons
        ]
        if name == "library_import":
            reason = import_why_not
        elif any(model.ready for model in listed):
            reason = None
        else:
            reason = next((model.reason for model in listed), "there is no model for it")
        operations.append(
            Operation(
                id=name,
                summary=summary,
                params=PARAMS[name].model_json_schema(),
                ready=reason is None,
                reason=reason,
                models=listed,
            )
        )
    return Operations(operations=operations)


def default_model(
    models: Sequence[ModelInfo],
    operation: SoundOperation,
    preferred: Mapping[SoundOperation, str | None],
) -> ModelInfo | None:
    """The owner's choice for the operation, else the registry's."""
    fitting = [model for model in models if operation in model.operations]
    chosen = preferred.get(operation)
    return next(
        (model for model in fitting if model.id == chosen),
        next((model for model in fitting if operation in model.default_for), None),
    )


def model_for(
    request: MusicRequest | SoundEffectRequest,
    models: Sequence[ModelInfo],
    preferred: Mapping[SoundOperation, str | None],
) -> ModelInfo:
    """The model that will run a request. A value it cannot use is refused by name."""
    asked = request.params.model
    if asked is None:
        model = default_model(models, request.operation, preferred)
    else:
        fitting = (model for model in models if request.operation in model.operations)
        model = next((model for model in fitting if model.id == asked), None)
    if model is None:
        raise bad_params("No such model for this operation.", "params.model")
    _check(request.params, model)
    if not model.installed:
        raise SoundError(503, "not_ready", f"{model.name} is not downloaded.", field="params.model")
    return model


def _check(params: SoundEffectParams, model: ModelInfo) -> None:
    limits = model.limits
    if not limits.min_seconds <= params.seconds <= limits.max_seconds:
        between = f"{limits.min_seconds:g} to {limits.max_seconds:g}"
        raise bad_params(f"{model.name} makes {between} seconds.", "params.seconds")
    if params.count > limits.max_count:
        raise bad_params(f"{model.name} makes at most {limits.max_count} variants.", "params.count")
    for name in get_args(OptionalParam):
        if getattr(params, name, None) is not None and name not in limits.accepts:
            raise bad_params(f"{model.name} takes no {name}.", f"params.{name}")
    if not isinstance(params, MusicParams):
        return
    if not params.instrumental and "vocals" not in model.capabilities:
        raise bad_params(f"{model.name} does not sing.", "params.instrumental")
    tempo = limits.bpm
    if params.bpm is not None and tempo and not tempo.min <= params.bpm <= tempo.max:
        raise bad_params(f"{model.name} takes a tempo of {tempo.min} to {tempo.max}.", "params.bpm")
