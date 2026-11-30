"""Download the four official documents and record provenance.

    .venv/Scripts/python scripts/download_sources.py
    .venv/Scripts/python scripts/download_sources.py --only gdpr,dpdp_rules
    .venv/Scripts/python scripts/download_sources.py --record      # hash hand-saved files
    .venv/Scripts/python scripts/download_sources.py --allow-mirror

What it guarantees:
  * a file is only recorded after it passes validation (size, magic bytes, statute
    markers), so a Cloudflare "Just a moment..." page is never hashed;
  * the SHA-256 is computed from the bytes on disk, not from anything a server said;
  * SOURCES.md's table and data/raw/manifest.json are regenerated together.

If a site blocks scripted downloads (leginfo does, from most networks), the
script prints the exact manual step instead of pretending it worked.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from statuteradar.config import RAW_DIR, REPO_ROOT  # noqa: E402
from statuteradar.ingest import fetch as fetch_mod  # noqa: E402
from statuteradar.ingest import manifest, sources  # noqa: E402
from statuteradar.ingest.fetch import BlockedError, FetchResult  # noqa: E402

SOURCES_MD = REPO_ROOT / "SOURCES.md"
MANIFEST = RAW_DIR / "manifest.json"


def _parse_only(value: str | None) -> list[str]:
    if not value:
        return [source.key for source in sources.SOURCES]
    keys = [part.strip() for part in value.split(",") if part.strip()]
    for key in keys:
        if key not in sources.BY_KEY:
            raise SystemExit(
                f"unknown source {key!r}; choose from {list(sources.BY_KEY)}"
            )
    return keys


def _entry(source: sources.Source, result: FetchResult) -> manifest.Entry:
    note = result.note
    if note is None and source.browsers_only:
        # Say *why* this one is not a script download; "hand-saved" alone invites
        # the reader to assume the others were too.
        note = "saved from a browser; the site blocks scripted downloads"
    return manifest.Entry(
        key=source.key,
        doc_title=source.doc_title,
        instrument_version=source.instrument_version,
        display_url=source.display_url,
        fetch_url=result.url,
        filename=result.filename,
        sha256=result.sha256,
        size=result.size,
        retrieved_on=result.retrieved_on.isoformat(),
        note=note,
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--only", default=None, help="comma-separated source keys")
    parser.add_argument(
        "--force", action="store_true", help="re-download even if cached"
    )
    parser.add_argument(
        "--record",
        action="store_true",
        help="do not touch the network; hash files already in data/raw/",
    )
    parser.add_argument(
        "--allow-mirror",
        action="store_true",
        help="fall back to the disclosed unofficial mirror if the official site blocks",
    )
    parser.add_argument("--timeout", type=float, default=120.0)
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")

    RAW_DIR.mkdir(parents=True, exist_ok=True)
    keys = _parse_only(args.only)
    entries = manifest.load(MANIFEST)
    blocked: list[tuple[str, str, str]] = []
    ok: list[FetchResult] = []

    for key in keys:
        source = sources.BY_KEY[key]
        try:
            if args.record:
                result = fetch_mod.record_local(source, RAW_DIR)
            else:
                result = fetch_mod.fetch(
                    source,
                    RAW_DIR,
                    force=args.force,
                    allow_mirror=args.allow_mirror,
                    timeout=args.timeout,
                )
        except BlockedError as exc:
            blocked.append((key, exc.reason, source.manual_hint))
            continue

        # Re-recording must not rewrite provenance. `--record` on an unchanged
        # file would otherwise relabel every script-downloaded statute as
        # "saved by hand", which is the one line a reviewer trusts to know where
        # the bytes came from.
        previous = entries.get(key)
        if args.record and previous is not None and previous.sha256 == result.sha256:
            result = FetchResult(
                key=result.key,
                url=previous.fetch_url,
                filename=result.filename,
                sha256=result.sha256,
                size=result.size,
                retrieved_on=result.retrieved_on,
                reused=True,
                note=previous.note,
            )
        entries[key] = _entry(source, result)
        ok.append(result)
        verb = "cached" if result.reused else "downloaded"
        print(
            f"{key:11s} {verb:10s} {result.size:>10,} B  {result.sha256[:16]}...  "
            f"{result.retrieved_on}"
        )

    if ok:
        manifest.save(MANIFEST, entries)
        changed = manifest.update_sources_md(
            SOURCES_MD, entries, [source.key for source in sources.SOURCES]
        )
        print(f"manifest: {MANIFEST.relative_to(REPO_ROOT)}")
        print(f"SOURCES.md: {'updated' if changed else 'already current'}")

    for key, reason, hint in blocked:
        print(f"\nBLOCKED {key}: {reason}")
        print(f"  manual: {hint}")
        print("  then:   .venv/Scripts/python scripts/download_sources.py --record")

    if blocked:
        print(
            f"\n{len(blocked)} of {len(keys)} source(s) not recorded. Re-run --record "
            "after saving the file by hand."
        )
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
