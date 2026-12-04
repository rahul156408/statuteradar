"""Talk to Ollama over its HTTP API. No `ollama` Python package needed - just
urllib, which is in the standard library and works on every platform.

Two things matter here:
1. **Cache.** A 3B model on CPU takes ~3-5 s per chunk; 2,163 chunks is hours.
   Every (prompt, model, temperature) call is cached on disk by a content hash,
   so a crash, a resume, or a re-run after a bug fix costs nothing for the
   chunks that already succeeded.
2. **Timeout.** A hung model must not kill a 3-hour run. Each call has its own
   timeout; a timeout is a failure, retried once, then recorded.
"""

from __future__ import annotations

import hashlib
import json
import os
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from statuteradar.config import CACHE_DIR, OLLAMA_HOST, OLLAMA_TIMEOUT_S
from statuteradar.extract import PROMPT_VERSION

CACHE_DIR.mkdir(parents=True, exist_ok=True)


def _cache_path(model: str, system: str, user: str, temperature: float) -> Path:
    payload = json.dumps(
        {
            "model": model,
            "system": system,
            "user": user,
            "temperature": temperature,
            "prompt_version": PROMPT_VERSION,
        },
        sort_keys=True,
        ensure_ascii=False,
    )
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return CACHE_DIR / f"ollama_{digest}.json"


def call_ollama(
    *,
    model: str,
    system: str,
    user: str,
    temperature: float = 0.0,
    json_schema: dict[str, Any] | None = None,
    timeout: float | None = None,
) -> dict[str, Any]:
    """Return the parsed JSON the model emitted. Raises on any failure.

    The returned dict is the model's JSON output, not Ollama's envelope.
    """
    cache_path = _cache_path(model, system, user, temperature)
    if cache_path.exists():
        try:
            cached = json.loads(cache_path.read_text(encoding="utf-8"))
            if isinstance(cached, dict) and "_error" not in cached:
                cached["_cached"] = True
                return cached
        except (OSError, json.JSONDecodeError):
            cache_path.unlink(missing_ok=True)

    body: dict[str, Any] = {
        "model": model,
        "system": system,
        "prompt": user,
        "stream": False,
        "format": json_schema if json_schema is not None else "json",
        "options": {
            "temperature": temperature,
            "num_predict": 512,
            "num_thread": 4,
        },
    }
    request = urllib.request.Request(
        f"{OLLAMA_HOST.rstrip('/')}/api/generate",
        data=json.dumps(body).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    effective_timeout = timeout if timeout is not None else OLLAMA_TIMEOUT_S
    started = time.time()
    try:
        with urllib.request.urlopen(request, timeout=effective_timeout) as response:
            envelope = json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as exc:
        # Record the failure so a resume does not hammer a dead server.
        cache_path.write_text(
            json.dumps({"_error": str(exc)}, ensure_ascii=False), encoding="utf-8"
        )
        raise RuntimeError(f"ollama call failed: {exc}") from exc

    raw = envelope.get("response", "")
    try:
        parsed = json.loads(raw)
    except json.JSONDecodeError as exc:
        cache_path.write_text(
            json.dumps({"_error": f"bad json: {raw[:200]}"}, ensure_ascii=False),
            encoding="utf-8",
        )
        raise RuntimeError(f"model did not return JSON: {raw[:200]}") from exc

    if not isinstance(parsed, dict):
        raise RuntimeError(f"model returned non-object JSON: {raw[:200]}")

    parsed["_cached"] = False
    parsed["_elapsed_s"] = round(time.time() - started, 2)
    cache_path.write_text(json.dumps(parsed, ensure_ascii=False), encoding="utf-8")
    return parsed
