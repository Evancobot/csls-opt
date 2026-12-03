"""JSON reader / writer for CSLS instances.

The reader turns a JSON document into a validated :class:`Instance`, reporting
the offending field path on bad input instead of a raw traceback. The writer
emits a canonical, key-sorted document so the same instance always serialises
to the same bytes (used by generator reproducibility and round-trip tests).
"""

from __future__ import annotations

import json
from pathlib import Path

from pydantic import ValidationError

from .instance import Instance


class InstanceLoadError(ValueError):
    """Raised when a JSON document cannot be parsed into a valid Instance."""


def _format_validation_error(error: ValidationError) -> str:
    parts = []
    for item in error.errors():
        location = ".".join(str(part) for part in item["loc"]) or "<root>"
        parts.append(f"{location}: {item['msg']}")
    return "; ".join(parts)


def loads_instance(text: str) -> Instance:
    """Parse a JSON string into an :class:`Instance` with field-level errors."""
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise InstanceLoadError(f"invalid JSON at line {exc.lineno} column {exc.colno}: {exc.msg}") from exc
    if not isinstance(payload, dict):
        raise InstanceLoadError("instance document must be a JSON object")
    try:
        return Instance.model_validate(payload)
    except ValidationError as exc:
        raise InstanceLoadError(_format_validation_error(exc)) from exc


def load_instance(path: str | Path) -> Instance:
    """Read and validate an instance from a UTF-8 JSON file."""
    file_path = Path(path)
    try:
        text = file_path.read_text(encoding="utf-8")
    except OSError as exc:
        raise InstanceLoadError(f"cannot read instance file {file_path}: {exc}") from exc
    return loads_instance(text)


def dumps_instance(instance: Instance) -> str:
    """Serialise an instance to canonical, key-sorted JSON text."""
    payload = instance.model_dump(mode="json")
    return json.dumps(payload, indent=2, sort_keys=True, ensure_ascii=False) + "\n"


def dump_instance(instance: Instance, path: str | Path) -> None:
    """Write an instance to a UTF-8 JSON file with stable byte output."""
    file_path = Path(path)
    file_path.parent.mkdir(parents=True, exist_ok=True)
    # newline="" prevents the Windows text layer from rewriting line endings,
    # keeping the emitted bytes identical across platforms.
    with file_path.open("w", encoding="utf-8", newline="") as handle:
        handle.write(dumps_instance(instance))
