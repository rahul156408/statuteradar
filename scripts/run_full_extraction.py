"""Run the full-corpus v1.1 extraction safely, then validate what it wrote.

The 43-hour run in the Phase 3 log was done by hand, and it produced two recorded
accidents: two extractors ran at once against one Ollama instance, and the run
kept no heartbeat, so an interrupted process looked identical to a running one.
This driver wraps the same `extract_one` call with the three things a long job
needs and the checks a reviewer needs:

1. **A lock.** `var/extraction.lock` carries a pid and a heartbeat refreshed every
   30 s. A second launch inside five minutes refuses to start instead of doubling
   the run (the Phase 3 double-count).
2. **Resume.** Rows already in the output file are skipped, each successful row is
   flushed immediately, and Ctrl-C leaves a file that the next run continues.
3. **A validation pass.** Every row is re-parsed against the frozen `Predicate`
   schema, re-grounded against its chunk text, and counted by law, prompt version
   and field coverage - so "how many rows have a numeric constraint" is answered
   from the file, not from hope.

    # preflight only: is Ollama up, is the model pulled, how many chunks remain?
    .venv/Scripts/python scripts/run_full_extraction.py --check

    # the long run (writes var/predicates_v11_full.jsonl, never the corpus file)
    .venv/Scripts/python scripts/run_full_extraction.py

    # merge into data/processed/predicates.jsonl (backup first), then re-score
    .venv/Scripts/python scripts/run_full_extraction.py --merge --eval

The run writes to its own file on purpose: `data/processed/predicates.jsonl` is a
committed measurement input, so it only changes through `merge_predicates.py`.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
import urllib.error
import urllib.request
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statuteradar.config import (  # noqa: E402
    OLLAMA_HOST,
    OLLAMA_MODEL,
    VAR_DIR,
    ensure_dirs,
)
from statuteradar.extract import PROMPT_VERSION  # noqa: E402
from statuteradar.extract.extractor import extract_one  # noqa: E402
from statuteradar.extract.grounding import ground  # noqa: E402
from statuteradar.io_jsonl import _stored_fields, read_models, write_json  # noqa: E402
from statuteradar.schemas import Predicate  # noqa: E402

# `retrieval.search` is imported inside main() on purpose: it pulls in numpy and
# chromadb, and this module's planning/validation helpers are tested in CI, which
# installs parsers and pytest only.

DEFAULT_OUTPUT = VAR_DIR / "predicates_v11_full.jsonl"
DEFAULT_FAILURES = VAR_DIR / "extraction_failures_v11_full.jsonl"
DEFAULT_REPORT = VAR_DIR / "extraction_v11_full_report.json"
LOCK = VAR_DIR / "extraction.lock"
STALE_AFTER_S = 300.0


# --------------------------------------------------------------------------- #
# lock
# --------------------------------------------------------------------------- #
@dataclass
class Lock:
    """A pid + heartbeat file. Not a kernel lock: it is a human-scale guard."""

    path: Path
    stale_after: float = STALE_AFTER_S
    pid: int = field(default_factory=os.getpid)
    heartbeat: float = field(default_factory=time.time)

    @classmethod
    def acquire(cls, path: Path = LOCK, *, stale_after: float = STALE_AFTER_S):
        if path.exists():
            try:
                state = json.loads(path.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                state = {}
            beat = float(state.get("heartbeat") or 0.0)
            age = time.time() - beat
            if age < stale_after:
                raise SystemExit(
                    f"another extraction looks live: pid {state.get('pid', '?')}, "
                    f"heartbeat {age:.0f}s ago ({path}).\n"
                    "Wait for it, or delete the lock file if you are sure that "
                    "process is gone."
                )
            print(f"stale lock from pid {state.get('pid', '?')} removed")
        lock = cls(path=path, stale_after=stale_after)
        lock._write()
        return lock

    def _write(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "pid": self.pid,
            "beat": round(self.heartbeat, 1),
            "model": OLLAMA_MODEL,
            "prompt_version": PROMPT_VERSION,
        }
        tmp = self.path.with_suffix(".lock.tmp")
        tmp.write_text(json.dumps(payload), encoding="utf-8")
        os.replace(tmp, self.path)

    def beat(self) -> None:
        self.heartbeat = time.time()
        self._write()

    def release(self) -> None:
        self.path.unlink(missing_ok=True)

    def _beat_forever(self, stop: threading.Event) -> None:
        while not stop.wait(30.0):
            try:
                self.beat()
            except OSError:
                return


# --------------------------------------------------------------------------- #
# preflight
# --------------------------------------------------------------------------- #
def ollama_models(host: str = OLLAMA_HOST, timeout: float = 5.0) -> list[str]:
    url = host.rstrip("/") + "/api/tags"
    with urllib.request.urlopen(url, timeout=timeout) as response:  # noqa: S310
        payload = json.loads(response.read().decode("utf-8"))
    return [str(model.get("name", "")) for model in payload.get("models", [])]


def preflight(model: str, chunks: list) -> tuple[list[str], dict]:
    """Return (problems, info). Problems stop the run; info is printed anyway."""
    problems: list[str] = []
    info: dict = {"chunks": len(chunks), "model": model, "host": OLLAMA_HOST}
    if not chunks:
        problems.append(
            "no chunks loaded: run `python scripts/ingest_corpus.py` first "
            "(data/processed/chunks.jsonl is committed, so this is unexpected)"
        )
    try:
        names = ollama_models()
        info["ollama_models"] = names
    except (urllib.error.URLError, OSError, ValueError) as exc:
        problems.append(
            f"Ollama is not answering at {OLLAMA_HOST} ({exc}). Start it with "
            "`ollama serve` in another terminal."
        )
        return problems, info

    wanted = {model, model if ":" in model else f"{model}:latest"}
    if not wanted & set(names):
        problems.append(
            f"model {model!r} is not pulled. Run `ollama pull {model}` "
            f"(pulled: {', '.join(sorted(names)) or 'none'})"
        )
    return problems, info


# --------------------------------------------------------------------------- #
# planning and validation (pure functions: tested without Ollama)
# --------------------------------------------------------------------------- #
def select_todo(chunks: list, existing_ids: set[str], limit: int = 0) -> list:
    todo = [chunk for chunk in chunks if chunk.chunk_id not in existing_ids]
    return todo[:limit] if limit else todo


def validate_rows(rows: list[dict], chunks_by_id: dict) -> dict:
    """Check schema, corpus membership, citation and grounding for every row."""
    bad_schema: list[str] = []
    not_in_corpus: list[str] = []
    citation_mismatch: list[str] = []
    ungrounded: list[str] = []
    for row in rows:
        chunk_id = str(row.get("chunk_id", "?"))
        try:
            predicate = Predicate.model_validate(row)
        except Exception:  # noqa: BLE001 - the point is to survive bad rows
            bad_schema.append(chunk_id)
            continue
        chunk = chunks_by_id.get(predicate.chunk_id)
        if chunk is None:
            not_in_corpus.append(predicate.chunk_id)
            continue
        if predicate.citation != chunk.citation:
            citation_mismatch.append(predicate.chunk_id)
        if not ground(predicate.evidence.quote, chunk.text).ok:
            ungrounded.append(predicate.chunk_id)
    return {
        "rows": len(rows),
        "bad_schema": bad_schema,
        "not_in_corpus": not_in_corpus,
        "citation_mismatch": citation_mismatch,
        "ungrounded": ungrounded,
    }


def summarise(rows: list[dict]) -> dict:
    by_law: Counter = Counter()
    by_version: Counter = Counter()
    coverage = {"numeric": 0, "exceptions": 0, "condition_text": 0, "trigger": 0}
    for row in rows:
        by_law[str(row.get("law"))] += 1
        meta = row.get("extraction") or {}
        by_version[str(meta.get("prompt_version"))] += 1
        if row.get("numeric"):
            coverage["numeric"] += 1
        if row.get("exceptions"):
            coverage["exceptions"] += 1
        if row.get("condition_text"):
            coverage["condition_text"] += 1
        trigger = row.get("trigger") or {}
        if any(value for value in trigger.values()):
            coverage["trigger"] += 1
    return {
        "by_law": dict(sorted(by_law.items())),
        "by_prompt_version": dict(sorted(by_version.items())),
        "field_coverage": coverage,
    }


# --------------------------------------------------------------------------- #
# run
# --------------------------------------------------------------------------- #
def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument(
        "--check", action="store_true", help="preflight only; extract nothing"
    )
    parser.add_argument("--limit", type=int, default=0, help="process only N chunks")
    parser.add_argument("--model", default=OLLAMA_MODEL, help="Ollama model name")
    parser.add_argument("--output", default=str(DEFAULT_OUTPUT))
    parser.add_argument("--failures", default=str(DEFAULT_FAILURES))
    parser.add_argument(
        "--no-resume", action="store_true", help="re-extract chunks already present"
    )
    parser.add_argument(
        "--assume-seconds",
        type=float,
        default=35.0,
        help="seconds per chunk for the ETA only (the Phase 3 run averaged ~31-40)",
    )
    parser.add_argument(
        "--merge", action="store_true", help="merge into predicates.jsonl when done"
    )
    parser.add_argument(
        "--eval", dest="run_eval", action="store_true", help="re-run run_eval.py"
    )
    args = parser.parse_args(argv)

    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    ensure_dirs()

    from statuteradar.retrieval.search import load_chunks

    chunks = load_chunks()
    chunks_by_id = {chunk.chunk_id: chunk for chunk in chunks}
    problems, info = preflight(args.model, chunks)
    print(f"corpus        : {info['chunks']} chunks")
    print(f"model         : {info['model']} (prompt {PROMPT_VERSION})")
    if "ollama_models" in info:
        print(f"ollama models : {', '.join(sorted(info['ollama_models'])) or 'none'}")

    output = Path(args.output)
    failures_path = Path(args.failures)

    existing: dict[str, Predicate] = {}
    if output.exists() and not args.no_resume:
        existing = {row.chunk_id: row for row in read_models(output, Predicate)}
        print(f"resume        : {len(existing)} predicates already in {output.name}")

    if problems:
        print("\npreflight failed:")
        for problem in problems:
            print(f"  - {problem}")
        return 2
    if args.check:
        todo = select_todo(chunks, set(existing), args.limit)
        hours = len(todo) * args.assume_seconds / 3600
        print(
            f"to process    : {len(todo)} chunks (~{hours:.1f} h at the assumed rate)"
        )
        print("preflight ok")
        return 0

    todo = select_todo(chunks, set(existing), args.limit)
    print(f"to process    : {len(todo)} chunks")
    if not todo:
        print("nothing to extract; validating what is on disk")
        return _finish(args, output, failures_path, chunks_by_id)

    lock = Lock.acquire()
    stop = threading.Event()
    threading.Thread(target=lock._beat_forever, args=(stop,), daemon=True).start()

    ok = retry_ok = failed = 0
    started = time.time()
    try:
        mode = "w" if args.no_resume else "a"
        with (
            output.open(mode, encoding="utf-8", newline="\n") as out,
            failures_path.open(mode, encoding="utf-8", newline="\n") as fail_out,
        ):
            for index, chunk in enumerate(todo, start=1):
                predicate, status = extract_one(chunk, model=args.model)
                if predicate is None:
                    failed += 1
                    fail_out.write(
                        json.dumps(
                            {"chunk_id": chunk.chunk_id, "reason": status},
                            ensure_ascii=False,
                        )
                        + "\n"
                    )
                    fail_out.flush()
                else:
                    out.write(
                        json.dumps(
                            _stored_fields(predicate),
                            ensure_ascii=False,
                            sort_keys=True,
                        )
                        + "\n"
                    )
                    out.flush()
                    if status == "retry_ok":
                        retry_ok += 1
                    else:
                        ok += 1
                if index % 10 == 0 or predicate is None:
                    elapsed = time.time() - started
                    rate = index / elapsed if elapsed else 0.0
                    eta = (len(todo) - index) / rate if rate else 0.0
                    print(
                        f"  [{index}/{len(todo)}] {chunk.chunk_id:34s} {status:9s} "
                        f"elapsed {elapsed:7.0f}s eta {eta:7.0f}s",
                        flush=True,
                    )
    except KeyboardInterrupt:
        print(
            f"\ninterrupted after {ok + retry_ok} ok / {failed} failed. "
            f"Run the same command again to resume from {output}."
        )
        return 130
    finally:
        stop.set()
        lock.release()

    seconds = time.time() - started
    print(
        f"\nrun finished: {ok + retry_ok} predicates ({retry_ok} on retry), "
        f"{failed} failures, {seconds:.0f}s ({seconds / 3600:.1f} h)"
    )
    write_json(
        VAR_DIR / "extraction_v11_full_stats.json",
        {
            "model": args.model,
            "prompt_version": PROMPT_VERSION,
            "processed_this_run": len(todo),
            "ok": ok,
            "retry_ok": retry_ok,
            "failed": failed,
            "seconds": round(seconds, 1),
            "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
    )
    return _finish(args, output, failures_path, chunks_by_id)


def _finish(args, output: Path, failures_path: Path, chunks_by_id: dict) -> int:
    """Validate the output file, write a report, and optionally merge/rescore."""
    if not output.exists():
        print(f"no output file yet ({output}); nothing to validate")
        return 0
    rows = []
    for line in output.read_text(encoding="utf-8").splitlines():
        if line.strip():
            rows.append(json.loads(line))
    checks = validate_rows(rows, chunks_by_id)
    summary = summarise(rows)

    unique_failures = 0
    if failures_path.exists():
        ids = {
            json.loads(line)["chunk_id"]
            for line in failures_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        }
        unique_failures = len(ids)

    print("\nvalidation")
    print(f"  rows                 : {checks['rows']}")
    print(f"  schema failures      : {len(checks['bad_schema'])}")
    print(f"  not in corpus        : {len(checks['not_in_corpus'])}")
    print(f"  citation mismatch    : {len(checks['citation_mismatch'])}")
    print(f"  ungrounded quotes    : {len(checks['ungrounded'])}")
    print(f"  chunks with no row   : {unique_failures} (unique, all runs)")
    print(f"  by law               : {summary['by_law']}")
    print(f"  by prompt version    : {summary['by_prompt_version']}")
    print(f"  field coverage       : {summary['field_coverage']}")

    report = {
        "generated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "output": str(output),
        "checks": checks,
        "summary": summary,
        "unique_failure_chunks": unique_failures,
    }
    write_json(DEFAULT_REPORT, report)
    print(f"  report               : {DEFAULT_REPORT}")

    blocking = (
        checks["bad_schema"] or checks["not_in_corpus"] or checks["citation_mismatch"]
    )
    if blocking:
        print("\nrefusing to merge: the file does not validate. Inspect the report.")
        return 1

    if args.merge:
        merged = subprocess.run(  # noqa: S603
            [
                sys.executable,
                str(ROOT / "scripts" / "merge_predicates.py"),
                "--patch",
                str(output),
            ],
            cwd=ROOT,
        )
        if merged.returncode != 0:
            return merged.returncode

    if args.run_eval:
        scored = subprocess.run(  # noqa: S603
            [sys.executable, str(ROOT / "scripts" / "run_eval.py")], cwd=ROOT
        )
        if scored.returncode != 0:
            return scored.returncode

    if not args.merge:
        print(f"\nnext: merge with --merge, or run\n  {output}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
