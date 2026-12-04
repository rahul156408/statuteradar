"""One chunk in, one Predicate (or None) out.

The flow for a single chunk:
  1. build the prompt
  2. call Ollama (cached)
  3. parse + normalise the JSON
  4. validate against the Predicate schema
  5. ground the evidence quote in the chunk text
  6. if any of 3-5 fails, retry ONCE with the error appended
  7. if it still fails, record the failure and return None

Nothing here is clever. The cleverness, such as it is, is counting the failures
honestly in the stats file rather than hiding them.
"""

from __future__ import annotations

import json
from datetime import datetime, timezone
from typing import Any

from statuteradar.config import OLLAMA_MODEL
from statuteradar.extract import PROMPT_VERSION
from statuteradar.extract.grounding import ground
from statuteradar.extract.llm import call_ollama
from statuteradar.extract.prompt import SYSTEM_PROMPT, JSON_SCHEMA, build_user_prompt
from statuteradar.schemas import (
    Action,
    Actor,
    DataCategory,
    EvidenceSpan,
    ExceptionClause,
    ExtractionMeta,
    LawCode,
    Modality,
    NumericConstraint,
    Predicate,
    Trigger,
)


# Fallbacks for values the model produced that are not in the closed vocab.
_ACTOR_FALLBACK = Actor.OTHER
_ACTION_FALLBACK = Action.UNCLASSIFIED
_DATA_CATEGORY_FALLBACK = DataCategory.ANY
_MODALITY_FALLBACK = Modality.MAY


def _coerce_enum(enum_cls, value: Any, fallback):
    if value is None:
        return fallback
    try:
        return enum_cls(str(value).strip().lower())
    except ValueError:
        pass
    # Try the raw (some enums are uppercase).
    try:
        return enum_cls(str(value).strip())
    except ValueError:
        return fallback


def _normalise(raw: dict[str, Any], chunk) -> dict[str, Any]:
    """Coerce the model's loose JSON into something the schema accepts.

    This is normalisation, not invention: every value is either the model's own
    (when valid) or a documented fallback. The grounding check and the confidence
    score are untouched, so a normalised predicate is still auditable.
    """
    out = dict(raw)
    out["modality"] = _coerce_enum(Modality, out.get("modality"), _MODALITY_FALLBACK)
    out["actor"] = _coerce_enum(Actor, out.get("actor"), _ACTOR_FALLBACK)
    out["action"] = _coerce_enum(Action, out.get("action"), _ACTION_FALLBACK)
    out["data_category"] = _coerce_enum(
        DataCategory, out.get("data_category"), _DATA_CATEGORY_FALLBACK
    )

    # Trigger
    trigger = Trigger(
        establishment_in=_clean_countries(out.get("trigger_establishment_in")),
        users_in=_clean_countries(out.get("trigger_users_in")),
        data_categories=_coerce_data_categories(out.get("trigger_data_categories")),
        requires_cross_border_transfer=_as_optional_bool(
            out.get("trigger_cross_border")
        ),
        requires_children_data=_as_optional_bool(out.get("trigger_children")),
    )
    out["_trigger"] = trigger

    # Exceptions
    exceptions = []
    for item in out.get("exceptions") or []:
        if not isinstance(item, dict):
            continue
        exceptions.append(
            ExceptionClause(
                exception_id=str(item.get("exception_id") or "exc").strip()[:40],
                text=str(item.get("text") or "").strip(),
                negates=True,
            )
        )
    out["_exceptions"] = exceptions

    # Numeric
    numeric_raw = out.get("numeric")
    numeric = None
    if isinstance(numeric_raw, dict) and numeric_raw.get("quantity"):
        try:
            numeric = NumericConstraint(
                quantity=numeric_raw["quantity"],
                op=numeric_raw.get("op", ">="),
                value=float(numeric_raw["value"]),
                unit=str(numeric_raw.get("unit", "days")),
            )
        except (ValueError, TypeError, KeyError):
            numeric = None
    out["_numeric"] = numeric

    # Confidence
    try:
        conf = float(out.get("confidence", 0.5))
    except (TypeError, ValueError):
        conf = 0.5
    out["_confidence"] = max(0.0, min(1.0, conf))

    return out


def _clean_countries(value: Any) -> list[str]:
    if not isinstance(value, list):
        return []
    result = []
    for item in value:
        if not isinstance(item, str):
            continue
        code = item.strip().upper()
        if len(code) == 2 and code.isalpha():
            result.append(code)
    return result


def _coerce_data_categories(value: Any) -> list[DataCategory]:
    if not isinstance(value, list):
        return []
    result = []
    for item in value:
        try:
            result.append(_coerce_enum(DataCategory, item, DataCategory.ANY))
        except Exception:  # noqa: BLE001
            result.append(DataCategory.ANY)
    return result


def _as_optional_bool(value: Any) -> bool | None:
    if value is None:
        return None
    if isinstance(value, bool):
        return value
    text = str(value).strip().lower()
    if text in ("true", "yes", "1"):
        return True
    if text in ("false", "no", "0"):
        return False
    return None


def extract_one(
    chunk,
    *,
    model: str = OLLAMA_MODEL,
    parent_text: str | None = None,
    parent_citation: str | None = None,
) -> tuple[Predicate | None, str]:
    """Return (predicate, status). status is 'ok', 'retry_ok', or an error string."""
    from statuteradar.schemas import Chunk as _Chunk  # noqa: F401

    last_error = ""
    for attempt in (1, 2):
        user_prompt = build_user_prompt(
            chunk.text,
            chunk.citation,
            chunk.law.value,
            parent_text=parent_text,
            parent_citation=parent_citation,
        )
        if last_error:
            user_prompt += (
                "\n\nYour previous answer failed validation with this error:\n"
                f"{last_error}\n"
                "Fix it and return a corrected JSON object only."
            )
        try:
            raw = call_ollama(
                model=model,
                system=SYSTEM_PROMPT,
                user=user_prompt,
                temperature=0.0,
                json_schema=JSON_SCHEMA,
            )
        except RuntimeError as exc:
            last_error = str(exc)
            continue

        if "_error" in raw:
            last_error = raw["_error"]
            continue

        try:
            normalised = _normalise(raw, chunk)
            quote = str(raw.get("evidence_quote") or "").strip()
            grounding = ground(quote, chunk.text)
            if not grounding.ok:
                raise ValueError(f"grounding failed: {grounding.reason}")

            evidence = EvidenceSpan(
                quote=quote,
                char_start=grounding.char_start,
                char_end=grounding.char_end,
            )
            # object_text is required by the schema; fall back to citation.
            object_text = str(raw.get("object_text") or chunk.citation).strip()[:200]
            condition_text = raw.get("condition_text")
            if condition_text is not None:
                condition_text = str(condition_text).strip() or None

            predicate = Predicate(
                predicate_id=f"{chunk.chunk_id}__p1",
                chunk_id=chunk.chunk_id,
                citation=chunk.citation,
                law=LawCode(chunk.law.value),
                modality=normalised["modality"],
                actor=normalised["actor"],
                action=normalised["action"],
                data_category=normalised["data_category"],
                object_text=object_text,
                condition_text=condition_text,
                trigger=normalised["_trigger"],
                exceptions=normalised["_exceptions"],
                numeric=normalised["_numeric"],
                evidence=evidence,
                extraction=ExtractionMeta(
                    model=model,
                    prompt_version=PROMPT_VERSION,
                    temperature=0.0,
                    cached=bool(raw.get("_cached", False)),
                ),
                confidence=normalised["_confidence"],
                notes=(str(raw.get("notes")).strip() if raw.get("notes") else None),
            )
        except (ValueError, TypeError, KeyError) as exc:
            last_error = f"{type(exc).__name__}: {exc}"
            continue

        status = "ok" if attempt == 1 else "retry_ok"
        return predicate, status

    return None, f"failed: {last_error}"


__all__ = ["extract_one"]
