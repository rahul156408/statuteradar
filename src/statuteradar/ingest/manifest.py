"""The provenance record: data/raw/manifest.json plus a generated SOURCES.md table.

Why both: the JSON is what code reads (hash verification before parsing), the
Markdown is what a human and a marker read. Writing the table by hand is how a
project ends up with a hash that does not match the file, so the table is
generated and the prose around it is left alone.

The table lives between two HTML comments in SOURCES.md. Everything outside them
is hand-written documentation and is never touched.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import date
from pathlib import Path

BEGIN = "<!-- BEGIN SOURCES-TABLE -->"
END = "<!-- END SOURCES-TABLE -->"
HEADER = (
    "| ID | Document | Version | Official URL | Retrieved | SHA-256 | Bytes |\n"
    "| --- | --- | --- | --- | --- | --- | --- |"
)


@dataclass(frozen=True)
class Entry:
    key: str
    doc_title: str
    instrument_version: str
    display_url: str
    fetch_url: str
    filename: str
    sha256: str
    size: int
    retrieved_on: str
    note: str | None = None


def load(path: Path) -> dict[str, Entry]:
    if not path.exists():
        return {}
    payload = json.loads(path.read_text(encoding="utf-8"))
    return {row["key"]: Entry(**row) for row in payload.get("sources", [])}


def save(path: Path, entries: dict[str, Entry]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "generated_by": "scripts/download_sources.py",
        "note": "SHA-256 is of the exact bytes parsed. Never edit by hand.",
        "sources": [asdict(entries[key]) for key in sorted(entries)],
    }
    path.write_text(
        json.dumps(payload, indent=2, sort_keys=False) + "\n", encoding="utf-8"
    )


def render_table(entries: dict[str, Entry], source_order: list[str]) -> str:
    rows = [HEADER]
    for key in source_order:
        entry = entries.get(key)
        if entry is None:
            rows.append(f"| `{key}` | - | - | - | TODO | TODO | TODO |")
            continue
        note = f" *({entry.note})*" if entry.note else ""
        rows.append(
            "| `{key}` | {title} | {version} | {url} | {when} | `{sha}` | {size:,} |".format(
                key=entry.key,
                title=entry.doc_title + note,
                version=entry.instrument_version,
                url=entry.display_url,
                when=entry.retrieved_on,
                sha=entry.sha256,
                size=entry.size,
            )
        )
    return "\n".join(rows)


def update_sources_md(path: Path, entries: dict[str, Entry], order: list[str]) -> bool:
    """Replace the generated block in SOURCES.md. Returns True if the file changed."""
    if not path.exists():  # pragma: no cover - repository guard
        return False
    text = path.read_text(encoding="utf-8")
    if BEGIN not in text or END not in text:
        raise SystemExit(
            f"{path}: missing the {BEGIN} / {END} markers; add them around the table"
        )
    head, rest = text.split(BEGIN, 1)
    _, tail = rest.split(END, 1)
    new_text = f"{head}{BEGIN}\n{render_table(entries, order)}\n{END}{tail}"
    if new_text == text:
        return False
    path.write_text(new_text, encoding="utf-8")
    return True


def today() -> str:
    return date.today().isoformat()
