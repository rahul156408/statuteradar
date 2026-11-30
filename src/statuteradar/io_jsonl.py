"""Small IO helpers shared by every phase.

Analogy: JSONL is a spreadsheet with one record per line. If the process dies
mid-write you lose at most the last line, which is why every produced artefact
in this project is line-oriented rather than one giant JSON array.
"""

from __future__ import annotations

import hashlib
import json
import os
import tempfile
from pathlib import Path
from typing import Iterable, Sequence, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


def sha256_text(text: str) -> str:
    """Stable content hash used for provenance and cache keys."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def read_jsonl(path: Path) -> list[dict]:
    rows: list[dict] = []
    if not path.exists():
        return rows
    with path.open("r", encoding="utf-8") as handle:
        for line_no, line in enumerate(handle, start=1):
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except json.JSONDecodeError as exc:  # pragma: no cover - defensive
                raise ValueError(f"{path}:{line_no} is not valid JSON: {exc}") from exc
    return rows


def write_jsonl(path: Path, rows: Iterable[dict]) -> int:
    """Write atomically: temp file in the same directory, then replace."""
    path.parent.mkdir(parents=True, exist_ok=True)
    count = 0
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            for row in rows:
                handle.write(json.dumps(row, ensure_ascii=False, sort_keys=True) + "\n")
                count += 1
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
    return count


def read_models(path: Path, model: type[T]) -> list[T]:
    return [model.model_validate(row) for row in read_jsonl(path)]


def _stored_fields(model: BaseModel) -> dict:
    """Dump only real fields.

    ``model_dump()`` includes ``computed_field`` values (``Chunk.header``,
    ``Report.summary``), and every model forbids extra fields, so writing them
    produced JSONL that could not be read back. Computed values are derived on
    read; they must never be stored.
    """
    payload = model.model_dump(mode="json")
    fields = type(model).model_fields
    return {key: value for key, value in payload.items() if key in fields}


def write_models(path: Path, models: Sequence[BaseModel]) -> int:
    return write_jsonl(path, [_stored_fields(m) for m in models])


def read_json(path: Path) -> dict:
    with path.open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_json(path: Path, payload: dict) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(dir=path.parent, prefix=path.name, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2, sort_keys=True)
            handle.write("\n")
        os.replace(tmp_name, path)
    except BaseException:
        Path(tmp_name).unlink(missing_ok=True)
        raise
