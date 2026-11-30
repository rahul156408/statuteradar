"""Download, validate, hash, record. Never trust a 200.

Analogy: a statute download is a witness statement. Before it is admitted you
check that the person is who they claim (the markers), that they are not a
policeman in a costume (a Cloudflare challenge page with HTTP 200), and you take
their fingerprint (SHA-256) so the same statement can be recognised later.

Two real failures this guards against, both observed while building this phase:

* eur-lex.europa.eu answers a scripted GET with **HTTP 202 and 2 KB of JavaScript**
  - a success status with no statute in it;
* leginfo.legislature.ca.gov answers with **HTTP 403** and a "Just a moment..."
  Cloudflare interstitial.

A blocked source is reported, never silently hashed: recording the SHA-256 of an
error page would poison every citation downstream.
"""

from __future__ import annotations

import hashlib
import html
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from datetime import date
from pathlib import Path

from statuteradar.ingest.sources import Source

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36"
)

CHALLENGE_MARKERS = (
    "just a moment",
    "cf-browser-verification",
    "attention required",
    "enable javascript and cookies to continue",
    "checking your browser before accessing",
    "ddos protection by",
)

CHALLENGE_MAX_BYTES = 60_000


class BlockedError(RuntimeError):
    """The endpoint refused to serve the document to a script."""

    def __init__(self, source: Source, url: str, reason: str) -> None:
        super().__init__(f"{source.key}: {reason}")
        self.source = source
        self.url = url
        self.reason = reason


@dataclass(frozen=True)
class FetchResult:
    key: str
    url: str
    filename: str
    sha256: str
    size: int
    retrieved_on: date
    reused: bool
    note: str | None = None


def sha256_bytes(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def looks_like_challenge(data: bytes, kind: str) -> str | None:
    """Return the marker that gave a challenge page away, or None."""
    if kind != "html" or len(data) > CHALLENGE_MAX_BYTES:
        return None
    head = data[:8000].decode("utf-8", "replace").lower()
    for marker in CHALLENGE_MARKERS:
        if marker in head:
            return marker
    return None


def validate(source: Source, data: bytes) -> str | None:
    """None if the bytes really are the document, else a human-readable reason."""
    if len(data) < source.min_bytes:
        return (
            f"only {len(data):,} bytes, expected at least {source.min_bytes:,} "
            "(likely an error or challenge page)"
        )
    if source.kind == "pdf":
        if not data.startswith(b"%PDF"):
            return "not a PDF (missing %PDF header)"
        return None

    marker = looks_like_challenge(data, source.kind)
    if marker:
        return f"bot-challenge page detected (matched {marker!r})"

    # Official-journal HTML encodes spacing as entities ("Regulation&#160;(EU)"),
    # wraps the title across tags, and typesets it in CAPITALS ("REGULATION (EU)
    # 2016/679"). Checking raw bytes therefore gives a false negative, which is
    # exactly what happened while building this: unescape, strip tags, collapse
    # whitespace, then compare case-insensitively.
    raw = html.unescape(data.decode("utf-8", "replace"))
    flat = re.sub(r"<[^>]+>", " ", raw)
    flat = re.sub(r"\s+", " ", flat).lower()
    missing = [
        needle for needle in source.required_markers if needle.lower() not in flat
    ]
    if missing:
        return "statute text not found (missing " + ", ".join(map(repr, missing)) + ")"
    return None


def _download(source: Source, url: str, timeout: float) -> bytes:
    headers = {"User-Agent": USER_AGENT, "Accept-Language": "en-GB,en;q=0.9"}
    if source.accept:
        headers["Accept"] = source.accept
    if source.accept_language:
        headers["Accept-Language"] = source.accept_language
    request = urllib.request.Request(url, headers=headers)
    try:
        with urllib.request.urlopen(request, timeout=timeout) as response:
            status = getattr(response, "status", 200)
            data = response.read()
    except urllib.error.HTTPError as exc:
        body = exc.read()[:4000]
        raise BlockedError(
            source, url, f"HTTP {exc.code} from {url} ({body[:120]!r})"
        ) from exc
    except urllib.error.URLError as exc:
        raise BlockedError(source, url, f"network error: {exc.reason}") from exc

    reason = validate(source, data)
    if reason:
        raise BlockedError(source, url, f"HTTP {status} but {reason}")
    return data


def fetch(
    source: Source,
    dest_dir: Path,
    *,
    force: bool = False,
    allow_mirror: bool = False,
    timeout: float = 120.0,
) -> FetchResult:
    """Download (or reuse) one source and return its verified fingerprint."""
    dest_dir.mkdir(parents=True, exist_ok=True)
    path = dest_dir / source.filename

    cached_error: str | None = None
    if path.exists() and not force:
        data = path.read_bytes()
        reason = validate(source, data)
        if reason is None:
            return FetchResult(
                key=source.key,
                url=source.url,
                filename=source.filename,
                sha256=sha256_bytes(data),
                size=len(data),
                retrieved_on=date.fromtimestamp(path.stat().st_mtime),
                reused=True,
            )
        # Never delete a cached file before a replacement has been validated: the
        # only copy of a hand-saved statute would be lost if the re-download also
        # fails. Keep it, try again, and overwrite only on success.
        cached_error = f"cached {path.name} failed validation: {reason}"

    attempts: list[tuple[str, str | None]] = [(source.url, None)]
    if allow_mirror and source.fallback_url:
        attempts.append((source.fallback_url, source.fallback_note))

    if source.browsers_only:
        raise BlockedError(
            source,
            source.url,
            "this endpoint only serves browsers (Cloudflare challenge on scripted "
            f"requests); {source.manual_hint}",
        )

    errors: list[str] = [cached_error] if cached_error else []
    for url, note in attempts:
        try:
            data = _download(source, url, timeout)
        except BlockedError as exc:
            errors.append(exc.reason)
            continue
        temporary = path.with_suffix(path.suffix + ".part")
        temporary.write_bytes(data)
        temporary.replace(path)
        return FetchResult(
            key=source.key,
            url=url,
            filename=source.filename,
            sha256=sha256_bytes(data),
            size=len(data),
            retrieved_on=date.today(),
            reused=False,
            note=note,
        )

    joined = " | ".join(errors)
    raise BlockedError(source, source.url, joined)


def record_local(source: Source, dest_dir: Path) -> FetchResult:
    """Hash a file the user saved by hand (the fallback when a site blocks scripts)."""
    path = dest_dir / source.filename
    if not path.exists():
        raise BlockedError(
            source, source.url, f"{path} does not exist; {source.manual_hint}"
        )
    data = path.read_bytes()
    reason = validate(source, data)
    if reason:
        raise BlockedError(source, source.url, f"{path.name} rejected: {reason}")
    return FetchResult(
        key=source.key,
        url=source.url,
        filename=source.filename,
        sha256=sha256_bytes(data),
        size=len(data),
        retrieved_on=date.fromtimestamp(path.stat().st_mtime),
        reused=True,
        note="recorded from a file saved by hand",
    )
