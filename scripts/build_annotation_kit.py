"""Phase 4 add-on - write the blind annotation kit for the golden cases.

    PYTHONPATH=src .venv/Scripts/python scripts/build_annotation_kit.py

Writes three files into ``data/annotation/``:

* ``sheet.jsonl`` - the worksheet as data, verdicts stripped;
* ``sheet.html`` - the same worksheet as a single self-contained page: click a
  verdict per cell, add a note, download a label file. No server, no build step,
  no network access;
* ``annotator_a.jsonl`` - annotator A's committed labels in the file format the
  kappa script expects.

Then:

    PYTHONPATH=src .venv/Scripts/python scripts/cohen_kappa.py \\
        --a data/annotation/annotator_a.jsonl \\
        --b data/annotation/labels_<name>.jsonl

Send only ``sheet.html`` to the second annotator. ``annotator_a.jsonl`` holds
the answers the worksheet exists to hide.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from statuteradar.annotation import (  # noqa: E402
    reference_items,
    references_from_corpus,
    sheet_cases,
    write_jsonl,
)
from statuteradar.schemas import GoldenCase  # noqa: E402

CASES = ROOT / "data" / "golden" / "cases.jsonl"
CHUNKS = ROOT / "data" / "processed" / "chunks.jsonl"
OUT = ROOT / "data" / "annotation"

TEMPLATE = """<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="color-scheme" content="dark">
<title>StatuteRadar — blind annotation</title>
<style>
  :root {
    --bg: #070b11; --panel: #121a26; --panel-2: #17212f; --line: #23303f;
    --line-2: #2e3d4f; --text: #e8eef6; --muted: #8fa0b3; --muted-2: #6b7d90;
    --accent: #5eead4; --violet: #a78bfa; --conflict: #fb7185;
    --compatible: #5eead4; --independent: #a78bfa; --warn: #fbbf24;
    --radius: 14px; --radius-sm: 9px;
    --mono: ui-monospace, SFMono-Regular, "Cascadia Mono", Consolas, monospace;
  }
  * { box-sizing: border-box; }
  body {
    margin: 0; background:
      radial-gradient(1100px 520px at 12% -8%, rgba(94, 234, 212, 0.10), transparent 60%),
      radial-gradient(900px 420px at 92% 0%, rgba(167, 139, 250, 0.10), transparent 55%),
      var(--bg);
    color: var(--text);
    font: 15px/1.55 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    -webkit-font-smoothing: antialiased;
  }
  header {
    position: sticky; top: 0; z-index: 20; display: flex; flex-wrap: wrap;
    gap: 12px 18px; align-items: center; padding: 13px 26px;
    background: rgba(7, 11, 17, 0.86); backdrop-filter: blur(14px);
    border-bottom: 1px solid var(--line);
  }
  header h1 { margin: 0; font-size: 17px; font-weight: 650; letter-spacing: -0.02em; }
  header h1 em { font-style: normal; color: var(--accent); }
  header .sub { margin: 1px 0 0; font-size: 12px; color: var(--muted-2); }
  .grow { flex: 1 1 auto; }
  input[type="text"], textarea {
    font: inherit; color: var(--text); background: var(--panel-2);
    border: 1px solid var(--line-2); border-radius: var(--radius-sm);
    padding: 7px 10px; outline: none;
  }
  input[type="text"]:focus, textarea:focus { border-color: var(--accent); }
  button {
    font: inherit; color: var(--text); background: var(--panel-2);
    border: 1px solid var(--line-2); border-radius: var(--radius-sm);
    padding: 7px 12px; cursor: pointer;
  }
  button:hover { border-color: var(--line-2); background: #1c2836; }
  button.primary { background: #0f3d3a; border-color: #1f4b52; color: #d7fff8; }
  main { max-width: 1080px; margin: 0 auto; padding: 22px 26px 80px; }
  .card {
    background: var(--panel); border: 1px solid var(--line);
    border-radius: var(--radius); padding: 18px 20px; margin-bottom: 18px;
  }
  .card h2 { margin: 0 0 8px; font-size: 16px; letter-spacing: -0.01em; }
  .card p { margin: 0 0 10px; color: var(--muted); }
  .card p:last-child { margin-bottom: 0; }
  .legend { display: grid; gap: 8px; grid-template-columns: repeat(auto-fit, minmax(230px, 1fr)); }
  .legend div { border: 1px solid var(--line); border-radius: var(--radius-sm); padding: 10px 12px; }
  .legend b { display: block; font-size: 13px; letter-spacing: 0.04em; }
  .legend small { color: var(--muted-2); }
  .legend .c b { color: var(--conflict); }
  .legend .ok b { color: var(--compatible); }
  .legend .i b { color: var(--independent); }
  .legend .u b { color: var(--warn); }
  .progress { height: 6px; border-radius: 999px; background: var(--panel-2); overflow: hidden; }
  .progress > i { display: block; height: 100%; width: 0; background: var(--accent); transition: width 0.2s; }
  .case { scroll-margin-top: 84px; }
  .case-head { display: flex; flex-wrap: wrap; gap: 8px 12px; align-items: baseline; }
  .case-head h2 { margin: 0; font-size: 16px; }
  .case-head .org { color: var(--muted); font-size: 13px; }
  .chips { display: flex; flex-wrap: wrap; gap: 6px; margin: 10px 0 0; }
  .chip {
    font-size: 12px; padding: 4px 9px; border-radius: 999px;
    border: 1px solid var(--line); background: var(--panel-2); color: var(--muted);
    font-variant-numeric: tabular-nums;
  }
  .chip.key { color: #d7fff8; border-color: #1f4b52; background: #0f3d3a; }
  table { width: 100%; border-collapse: collapse; margin: 10px 0 0; font-size: 13px; }
  th, td { text-align: left; padding: 6px 8px; border-bottom: 1px solid var(--line); }
  th { color: var(--muted-2); font-weight: 500; font-size: 12px; letter-spacing: 0.03em; }
  td { color: var(--muted); font-variant-numeric: tabular-nums; }
  details {
    border: 1px solid var(--line); border-radius: var(--radius-sm);
    padding: 8px 12px; margin-top: 8px; background: var(--panel-2);
  }
  details summary { cursor: pointer; font-size: 13px; color: var(--accent); }
  details p { margin: 8px 0 0; color: #c8d4e2; font-size: 13px; }
  .item {
    border: 1px solid var(--line); border-left: 3px solid var(--line-2);
    border-radius: var(--radius-sm); padding: 12px 14px; margin-top: 12px;
  }
  .item.done-conflict { border-left-color: var(--conflict); }
  .item.done-compatible { border-left-color: var(--compatible); }
  .item.done-independent { border-left-color: var(--independent); }
  .item.done-unsure { border-left-color: var(--warn); }
  .item .axis { font-size: 13px; color: var(--text); }
  .item .axis .vs { color: var(--muted-2); padding: 0 6px; }
  .item .q { font-size: 13px; color: var(--muted); margin: 6px 0 9px; }
  .item .q b { color: var(--text); font-weight: 600; }
  .verdicts { display: flex; flex-wrap: wrap; gap: 6px; }
  .verdicts button { font-size: 12px; letter-spacing: 0.04em; padding: 6px 11px; }
  .verdicts button[aria-pressed="true"].c { background: #2c1220; border-color: var(--conflict); color: #ffd9df; }
  .verdicts button[aria-pressed="true"].ok { background: #0d2b28; border-color: var(--compatible); color: #d7fff8; }
  .verdicts button[aria-pressed="true"].i { background: #1d1738; border-color: var(--independent); color: #e4dbff; }
  .verdicts button[aria-pressed="true"].u { background: #241c0b; border-color: var(--warn); color: #f8d38b; }
  .case-note { width: 100%; min-height: 46px; margin-top: 10px; resize: vertical; font-size: 13px; }
  .note-label { display: block; font-size: 12px; color: var(--muted-2); margin-top: 10px; }
  .warnbox {
    border: 1px solid #4a3a16; background: #241c0b; color: #f8d38b;
    border-radius: var(--radius-sm); padding: 10px 12px; font-size: 13px;
  }
  footer { color: var(--muted-2); font-size: 12px; text-align: center; padding: 0 26px 40px; }
  @media print {
    header, .verdicts, .case-note, .note-label, footer button { display: none !important; }
    body { background: #fff; color: #000; }
    .card, .item, details { background: #fff; border-color: #bbb; }
  }
</style>
</head>
<body>
<header>
  <div>
    <h1>StatuteRadar — <em>blind annotation</em></h1>
    <p class="sub">Label the verdict for each cell. Nothing on this page shows the engine's answer.</p>
  </div>
  <div class="grow"></div>
  <label class="chip">Your name <input id="who" type="text" placeholder="annotator_b" style="margin-left:6px;padding:3px 8px"></label>
  <span class="chip" id="count">0 / 0 cells</span>
  <button class="primary" id="download">Download label file</button>
  <button id="reset" title="Clear this browser's saved answers">Reset</button>
</header>

<main>
  <section class="card">
    <h2>What you are judging</h2>
    <p>Each case is a synthetic organisation's data practice. For every cell you are shown two provisions
      from two different instruments, and one question. Give the verdict the text supports, using only the
      profile facts and the quoted provisions.</p>
    <div class="legend">
      <div class="c"><b>CONFLICT</b><small>No retention period, age or practice satisfies both instruments.</small></div>
      <div class="ok"><b>COMPATIBLE</b><small>Some period or practice satisfies both; the stricter rule wins.</small></div>
      <div class="i"><b>INDEPENDENT</b><small>The two provisions do not interact at all.</small></div>
      <div class="u"><b>UNSURE</b><small>You cannot decide from the text shown. Excluded from agreement, counted separately.</small></div>
    </div>
  </section>

  <section class="card">
    <h2>How to decide</h2>
    <p><b>1. Applicability.</b> GDPR binds an EU/EEA establishment or EU/EEA users; the DPDP Act and Rules bind
      an <span style="font-family:var(--mono)">IN</span> establishment or users; the CCPA binds a
      <span style="font-family:var(--mono)">US</span> establishment or users. If fewer than two laws bind the
      profile, there is nothing to compare.</p>
    <p><b>2. Shared axis.</b> Erasure and retention are both about days; consent ages are both about years.
      Provisions measuring different things do not interact.</p>
    <p><b>3. Horizon.</b> The necessity horizon is the retention the profile declares for that data category,
      shown on each cell. Undeclared means no horizon - not zero days.</p>
    <p><b>4. Intersect.</b> Horizon below a floor leaves no period that satisfies both. Horizon at or above the
      floor satisfies both, with the margin as the difference. An erasure exception that yields to "any law for
      the time being in force" absorbs the floor; one limited to "Union or Member State law" does not reach
      Indian law, and one that names no class of law does not absorb it either.</p>
    <p><b>5. Note the numbers.</b> If you use the note box, put the days in it - "180 against 365" is checkable,
      "incompatible" is not.</p>
  </section>

  <section class="card">
    <div style="display:flex;align-items:baseline;gap:12px;flex-wrap:wrap">
      <h2 style="margin:0">Progress</h2>
      <span class="chip" id="count2">0 / 0 cells</span>
    </div>
    <div class="progress" style="margin-top:10px"><i id="bar"></i></div>
    <p style="margin-top:10px;font-size:13px">Answers save in this browser as you click. When every cell has a
      verdict, download the label file and send it back. A partly labelled file is still downloadable, and the
      coordinator will see which cells are missing.</p>
  </section>

  <div id="cases"></div>
</main>

<footer>StatuteRadar · decision support only, not legal advice · worksheet generated from
  <span style="font-family:var(--mono)">data/annotation/sheet.jsonl</span></footer>

<script type="application/json" id="sheet">/*__SHEET__*/null</script>
<script>
(function () {
  var SHEET = JSON.parse(document.getElementById("sheet").textContent);
  var KEY = "statuteradar.annotation.v1";
  var VERDICTS = [
    ["CONFLICT", "c"], ["COMPATIBLE", "ok"], ["INDEPENDENT", "i"], ["UNSURE", "u"]
  ];
  var state = load();
  var total = 0;
  SHEET.forEach(function (c) { total += c.items.length; });

  function load() {
    try {
      var raw = localStorage.getItem(KEY);
      if (raw) { return JSON.parse(raw); }
    } catch (e) {}
    return { annotator: "", labels: {}, notes: {} };
  }
  function save() {
    try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {}
  }
  function esc(text) {
    return String(text).replace(/&/g, "&amp;").replace(/</g, "&lt;")
      .replace(/>/g, "&gt;").replace(/"/g, "&quot;");
  }
  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) { node.className = cls; }
    if (text !== undefined) { node.textContent = text; }
    return node;
  }
  function chip(text, key) { return el("span", key ? "chip key" : "chip", text); }

  function renderProfile(card, profile) {
    var org = profile.organisation;
    var chips = el("div", "chips");
    chips.appendChild(chip(org.sector));
    chips.appendChild(chip(org.employee_band + " employees"));
    chips.appendChild(chip("established in " + org.establishment_countries.join(", ")));
    chips.appendChild(chip("users in " + profile.user_countries.join(", ")));
    if (profile.children.processes_children_data) {
      chips.appendChild(chip("processes children's data", true));
    }
    card.appendChild(chips);

    if (profile.retention.length) {
      var rows = el("table");
      rows.innerHTML = "<thead><tr><th>Declared retention</th><th>Days</th><th>Reason</th></tr></thead>";
      var body = el("tbody");
      profile.retention.forEach(function (r) {
        var tr = el("tr");
        tr.appendChild(el("td", null, r.category.replace(/_/g, " ")));
        tr.appendChild(el("td", null, r.days));
        tr.appendChild(el("td", null, r.reason || "—"));
        body.appendChild(tr);
      });
      rows.appendChild(body);
      card.appendChild(rows);
    }
    if (profile.children.processes_children_data) {
      var kids = profile.children;
      card.appendChild(el("p", null,
        "Children: youngest subject " + (kids.youngest_subject_age === null ? "not stated" : kids.youngest_subject_age) +
        ", age assurance " + kids.age_assurance + ", parental consent " + kids.parental_consent + "."));
    }
  }

  function renderCase(index, sheetCase) {
    var card = el("section", "card case");
    card.id = "alias-" + sheetCase.alias.replace(/\\s+/g, "-");
    var head = el("div", "case-head");
    head.appendChild(el("h2", null, sheetCase.alias));
    head.appendChild(el("span", "org", sheetCase.profile.organisation.name));
    card.appendChild(head);
    renderProfile(card, sheetCase.profile);

    var seen = {};
    sheetCase.items.forEach(function (item) {
      [item.provision_a, item.provision_b].forEach(function (citation) {
        if (seen[citation] || !sheetCase.provisions[citation]) { return; }
        seen[citation] = true;
        var prov = sheetCase.provisions[citation];
        var details = el("details");
        details.appendChild(el("summary", null, citation));
        details.appendChild(el("p", null, prov.text));
        card.appendChild(details);
      });
    });

    sheetCase.items.forEach(function (item) {
      var row = el("div", "item");
      row.dataset.item = item.item_id;
      var axis = el("div", "axis");
      axis.appendChild(el("span", null, item.provision_a));
      axis.appendChild(el("span", "vs", "vs"));
      axis.appendChild(el("span", null, item.provision_b));
      row.appendChild(axis);
      var q = el("div", "q");
      q.appendChild(el("span", null, item.question + " "));
      if (item.data_category && item.horizon_days !== null && item.horizon_days !== undefined) {
        q.appendChild(el("b", null,
          "Cell: " + item.data_category.replace(/_/g, " ") + " data, " + item.horizon_days + " days."));
      }
      row.appendChild(q);

      var group = el("div", "verdicts");
      VERDICTS.forEach(function (pair) {
        var button = el("button", pair[1], pair[0]);
        button.type = "button";
        button.setAttribute("aria-pressed", String(state.labels[item.item_id] === pair[0]));
        button.addEventListener("click", function () {
          if (state.labels[item.item_id] === pair[0]) { delete state.labels[item.item_id]; }
          else { state.labels[item.item_id] = pair[0]; }
          save();
          paint(row, item.item_id);
          progress();
        });
        group.appendChild(button);
      });
      row.appendChild(group);
      card.appendChild(row);
    });

    var note = el("textarea", "case-note");
    note.placeholder = "Optional: why, with the numbers in it. Adjudication reads this.";
    note.value = state.notes[sheetCase.alias] || "";
    note.addEventListener("input", function () {
      state.notes[sheetCase.alias] = note.value;
      save();
    });
    card.appendChild(el("label", "note-label", "Note for " + sheetCase.alias));
    card.appendChild(note);
    return card;
  }

  function paint(row, itemId) {
    row.className = "item";
    var label = state.labels[itemId];
    if (label) { row.classList.add("done-" + label.toLowerCase()); }
    Array.prototype.forEach.call(row.querySelectorAll("button"), function (button) {
      button.setAttribute("aria-pressed", String(button.textContent === label));
    });
  }

  function progress() {
    var done = Object.keys(state.labels).length;
    var text = done + " / " + total + " cells";
    document.getElementById("count").textContent = text;
    document.getElementById("count2").textContent = text;
    document.getElementById("bar").style.width = (total ? (100 * done / total) : 0) + "%";
  }

  function download() {
    var name = (document.getElementById("who").value || state.annotator || "").trim();
    if (!name) {
      alert("Put your name in the box first - the label file has to say who labelled it.");
      document.getElementById("who").focus();
      return;
    }
    state.annotator = name;
    save();
    var missing = total - Object.keys(state.labels).length;
    if (missing && !confirm(missing + " cell(s) still have no verdict. Download anyway?")) { return; }
    var lines = [];
    SHEET.forEach(function (sheetCase) {
      sheetCase.items.forEach(function (item) {
        var label = state.labels[item.item_id];
        if (!label) { return; }
        lines.push(JSON.stringify({
          annotator: name,
          item_id: item.item_id,
          alias: sheetCase.alias,
          label: label,
          notes: state.notes[sheetCase.alias] || ""
        }));
      });
    });
    var blob = new Blob([lines.join("\\n") + "\\n"], { type: "application/x-ndjson" });
    var link = document.createElement("a");
    link.href = URL.createObjectURL(blob);
    link.download = "labels_" + name.replace(/[^A-Za-z0-9_-]+/g, "_") + ".jsonl";
    document.body.appendChild(link);
    link.click();
    link.remove();
    setTimeout(function () { URL.revokeObjectURL(link.href); }, 2000);
  }

  var host = document.getElementById("cases");
  SHEET.forEach(function (sheetCase, index) { host.appendChild(renderCase(index, sheetCase)); });
  var who = document.getElementById("who");
  who.value = state.annotator || "";
  who.addEventListener("input", function () { state.annotator = who.value; save(); });
  document.getElementById("download").addEventListener("click", download);
  document.getElementById("reset").addEventListener("click", function () {
    if (!confirm("Clear every answer saved in this browser? The downloaded file is not affected.")) { return; }
    state = { annotator: "", labels: {}, notes: {} };
    save();
    document.querySelectorAll(".item").forEach(function (row) { paint(row, row.dataset.item); });
    document.querySelectorAll(".case-note").forEach(function (node) { node.value = ""; });
    progress();
  });
  progress();
})();
</script>
</body>
</html>
"""


def load_cases(path: Path) -> list[GoldenCase]:
    return [
        GoldenCase.model_validate(json.loads(line))
        for line in path.read_text(encoding="utf-8").splitlines()
        if line.strip()
    ]


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--cases", default=str(CASES))
    parser.add_argument("--chunks", default=str(CHUNKS))
    parser.add_argument("--out", default=str(OUT))
    args = parser.parse_args(argv)

    cases = load_cases(Path(args.cases))
    corpus = references_from_corpus(Path(args.chunks))
    sheet = sheet_cases(cases, corpus)
    references = [item.reference_row() for item in reference_items(cases)]

    out = Path(args.out)
    write_jsonl(out / "sheet.jsonl", sheet)
    write_jsonl(out / "annotator_a.jsonl", references)

    payload = json.dumps(sheet, ensure_ascii=False).replace("</", "<\\/")
    html = TEMPLATE.replace("/*__SHEET__*/null", payload)
    (out / "sheet.html").write_text(html, encoding="utf-8")

    cells = sum(len(case["items"]) for case in sheet)
    comparable = sum(1 for row in references if row["comparable"])
    print(
        f"{len(sheet)} labelable cases ({len(cases) - len(sheet)} expect silence, no cells), "
        f"{len(references)} labelled findings -> {cells} worksheet cells, "
        f"{comparable} comparable with annotator A"
    )
    for name in ("sheet.jsonl", "sheet.html", "annotator_a.jsonl"):
        print(f"wrote {(out / name).relative_to(ROOT).as_posix()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
