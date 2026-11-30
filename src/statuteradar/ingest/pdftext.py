"""PDF words -> lines, with the two Gazette traps handled explicitly.

Trap 1 - margin columns. In both MeitY PDFs the marginal note ("Definitions.",
"Illustration.") is typeset in the left margin at x0 ~= 58pt while body text
starts at x0 >= 118pt. Reading the page top-to-bottom therefore interleaves the
note with the sentence it labels:

    2. In this Act, unless the context otherwise requires,--
    Definitions.                      <- x0 = 58, belongs to nothing after it
    (a) "Appellate Tribunal" means ...

Dropping every word left of ``MARGIN_X`` removes the noise but throws away the
heading, so the margin words are collected separately and re-attached to the
section that starts on the same line.

Trap 2 - running headers. Each page repeats "THE GAZETTE OF INDIA :
EXTRAORDINARY [PART II--SEC. 3(i)]" plus a page number in the top band, above
``HEADER_Y``. They must never become body text or every chunk near a page break
inherits a header.
"""

from __future__ import annotations

from dataclasses import dataclass, field

MARGIN_X = 114.0
LINE_TOLERANCE = 4.0
#: vertical gap below which two margin rows belong to the same wrapped note
NOTE_LINE_GAP = 14.0

#: Running headers are recognised by content, not by height. A fixed y-cut
#: ("drop everything above 85pt") looked right on most pages and then silently
#: ate the first body line of pages that carry no header - which is how DPDP rule
#: 6 lost its own heading and the numbering chain restarted inside a Schedule.
HEADER_HINTS = (
    "GAZETTE OF INDIA",
    "EXTRAORDINARY",
    "PART II",
    "SEC. 3(I)",
    "SEC. 1]",
)


@dataclass(frozen=True)
class Word:
    """The subset of pdfplumber's word dict that this project relies on."""

    text: str
    x0: float
    top: float
    size: float | None = None

    @classmethod
    def from_pdfplumber(cls, raw: dict) -> "Word":
        size = raw.get("size")
        return cls(
            text=str(raw["text"]),
            x0=float(raw["x0"]),
            top=float(raw["top"]),
            size=float(size) if size is not None else None,
        )


@dataclass
class PageText:
    #: (y of the line, joined text) - the y is kept so a marginal note can be
    #: matched to the body line it labels
    body: list[tuple[float, str]] = field(default_factory=list)
    #: marginal notes as (y, text)
    margin: list[tuple[float, str]] = field(default_factory=list)
    dropped_margin_words: int = 0
    dropped_header_words: int = 0

    @property
    def body_lines(self) -> list[str]:
        return [text for _, text in self.body]


def _is_running_header(text: str) -> bool:
    """ "27 THE GAZETTE OF INDIA : EXTRAORDINARY [PART II--SEC. 3(i)]" and friends."""
    upper = text.upper()
    if any(hint in upper for hint in HEADER_HINTS):
        return True
    return text.strip().isdigit() and len(text.strip()) <= 4


def _group_rows(
    words: list[Word], tolerance: float = LINE_TOLERANCE
) -> list[list[Word]]:
    """Group words into visual lines. Keyed on y with a tolerance, because a PDF
    shrugs at sub-point differences in baseline."""
    rows: list[list[Word]] = []
    for word in sorted(words, key=lambda w: (w.top, w.x0)):
        if rows and abs(rows[-1][0].top - word.top) <= tolerance:
            rows[-1].append(word)
        else:
            rows.append([word])
    for row in rows:
        row.sort(key=lambda w: w.x0)
    return rows


def split_page(
    words: list[Word],
    margin_x: float = MARGIN_X,
    right_margin_x: float | None = None,
) -> PageText:
    """Separate one page into body lines and marginal notes.

    Both margins are per document, because the two Gazette PDFs differ:

    * DPDP Act, left: notes at x0 ~= 58, body at x0 >= 118 -> 114 is safe;
    * DPDP Act, right: the same notes also appear at x0 >= 487 at 8pt while the
      body is 10pt and never starts past 478, so 480 separates them cleanly.
      Without this, the note for s. 8 lands inside the sentence: "... failure of
      General a Data Principal to carry out ...";
    * DPDP Rules: no marginal notes, but the *rule numbers* sit at x0 ~= 96, so a
      114 cut silently deletes "1.", "2.", ... and every rule vanishes. Pass 0
      to disable left-margin handling for that document.
    """
    page = PageText()
    body_words: list[Word] = []
    margin_words: list[Word] = []

    for word in words:
        in_left = margin_x > 0 and word.x0 < margin_x
        in_right = right_margin_x is not None and word.x0 >= right_margin_x
        if in_left or in_right:
            margin_words.append(word)
            page.dropped_margin_words += 1
        else:
            body_words.append(word)

    for row in _group_rows(body_words):
        text = " ".join(w.text for w in row)
        if _is_running_header(text):
            page.dropped_header_words += len(row)
            continue
        page.body.append((row[0].top, text))

    # A marginal note wraps over several lines, one short line per row. Merge
    # rows that are less than a line apart, or the heading stops at its first
    # line ("General" instead of "General obligations of Data Fiduciary.").
    merged: list[tuple[float, str]] = []
    previous_top: float | None = None
    for row in _group_rows(margin_words):
        text = " ".join(w.text for w in row).strip()
        if not text:
            continue
        top = row[0].top
        # Compare with the previous row, not with the start of the block: a note
        # that wraps three lines drifts further than the gap on each step, and
        # measuring from the block start truncated it after two.
        if merged and previous_top is not None and top - previous_top <= NOTE_LINE_GAP:
            merged[-1] = (merged[-1][0], f"{merged[-1][1]} {text}")
        else:
            merged.append((top, text))
        previous_top = top
    page.margin = merged

    return page


def margin_note_for(page: PageText, top: float, tolerance: float = 8.0) -> str | None:
    """The marginal note printed on the same visual line as a section start."""
    best: tuple[float, str] | None = None
    for note_top, text in page.margin:
        distance = abs(note_top - top)
        if distance <= tolerance and (best is None or distance < abs(best[0] - top)):
            best = (note_top, text)
    return best[1] if best else None


def row_tops(words: list[Word]) -> dict[str, float]:
    """Convenience for tests: line text -> y of its first word."""
    return {
        " ".join(w.text for w in row): row[0].top
        for row in _group_rows(words)
        if not _is_running_header(" ".join(w.text for w in row))
    }
