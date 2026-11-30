"""Registry of the four official documents.

One place that answers: *where does this law come from, what file is it, and how
do I know a download is not an error page?* Every other module reads from here,
so a changed URL is a one-line diff.

The ``url`` field is what a script can actually fetch. For the GDPR that is the
EU Publications Office (Cellar) content-negotiation endpoint, not the EUR-Lex
human page: eur-lex.europa.eu answers automated requests with a JavaScript
challenge (HTTP 202) and no statute text. Cellar returns the same Official
Journal XHTML with ``Accept: application/xhtml+xml``, and it is the EU's own
distribution service, so provenance is unchanged. Both URLs are recorded.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

from statuteradar.schemas import LawCode

Kind = Literal["html", "pdf"]


@dataclass(frozen=True)
class Source:
    key: str
    law: LawCode
    doc_title: str
    instrument_version: str
    filename: str
    kind: Kind
    #: machine-fetchable URL (what the script requests)
    url: str
    #: human-facing official page, quoted in SOURCES.md and in citations
    display_url: str
    #: extra request headers the endpoint needs
    accept: str | None = None
    accept_language: str | None = None
    #: a smaller body than this is a challenge page, not a statute
    min_bytes: int = 20_000
    #: substrings that must survive extraction, i.e. "this really is the law"
    required_markers: tuple[str, ...] = ()
    #: unofficial mirror, only used with --allow-mirror, and always disclosed
    fallback_url: str | None = None
    fallback_note: str = ""
    manual_hint: str = ""
    #: true when no scripted download is possible, so the CLI skips the attempt
    browsers_only: bool = False


GDPR = Source(
    key="gdpr",
    law=LawCode.GDPR,
    doc_title="Regulation (EU) 2016/679 (General Data Protection Regulation)",
    instrument_version="Regulation (EU) 2016/679, consolidated text",
    filename="gdpr.xhtml",
    kind="html",
    url="https://publications.europa.eu/resource/celex/32016R0679",
    display_url=(
        "https://eur-lex.europa.eu/legal-content/EN/TXT/HTML/?uri=CELEX:32016R0679"
    ),
    accept="application/xhtml+xml",
    accept_language="eng",
    min_bytes=400_000,
    required_markers=("Regulation (EU) 2016/679", "Article 17"),
    manual_hint=(
        "Open the EUR-Lex URL in a browser, then File > Save Page As and choose "
        "'Webpage, HTML Only' -> data/raw/gdpr.xhtml"
    ),
)

DPDP_ACT = Source(
    key="dpdp_act",
    law=LawCode.DPDP_ACT,
    doc_title="The Digital Personal Data Protection Act, 2023",
    instrument_version="Act No. 22 of 2023, Gazette of India, 11 August 2023",
    filename="dpdp_act.pdf",
    kind="pdf",
    url="https://www.meity.gov.in/static/uploads/2024/06/2bf1f0e9f04e6fb4f8fef35e82c42aa5.pdf",
    display_url="https://www.meity.gov.in/content/digital-personal-data-protection-act-2023",
    min_bytes=100_000,
    required_markers=("DIGITAL PERSONAL DATA PROTECTION ACT",),
    manual_hint="Download the PDF in a browser -> data/raw/dpdp_act.pdf",
)

DPDP_RULES = Source(
    key="dpdp_rules",
    law=LawCode.DPDP_RULES,
    doc_title="The Digital Personal Data Protection Rules, 2025",
    instrument_version="G.S.R. 846(E), Gazette of India, 14 November 2025",
    filename="dpdp_rules.pdf",
    kind="pdf",
    url="https://www.meity.gov.in/static/uploads/2025/11/53450e6e5dc0bfa85ebd78686cadad39.pdf",
    display_url="https://www.meity.gov.in/",
    min_bytes=1_000_000,
    required_markers=("DIGITAL PERSONAL DATA PROTECTION RULES",),
    manual_hint="Download the PDF in a browser -> data/raw/dpdp_rules.pdf",
)

CCPA = Source(
    key="ccpa",
    law=LawCode.CCPA,
    doc_title="California Civil Code Title 1.81.5 (CCPA/CPRA)",
    instrument_version="Cal. Civ. Code ss. 1798.100-1798.199.100, as published",
    filename="ccpa.html",
    kind="html",
    url=(
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml"
        "?division=3.&lawCode=CIV&part=4.&title=1.81.5"
    ),
    display_url=(
        "https://leginfo.legislature.ca.gov/faces/codes_displayText.xhtml"
        "?division=3.&lawCode=CIV&part=4.&title=1.81.5"
    ),
    min_bytes=150_000,
    required_markers=("1798.100", "1798.199"),
    # No fallback_url on purpose. leginfo sits behind a Cloudflare challenge that
    # answers scripted GETs with HTTP 403, and the obvious mirror
    # (california.public.law) only serves one section per page - it cannot stand in
    # for the whole Title, so offering it as a fallback would be a lie about
    # provenance. The honest path is a browser save plus --record.
    manual_hint=(
        "Open the leginfo URL in a browser, allow the challenge to finish, then "
        "File > Save Page As -> data/raw/ccpa.html"
    ),
    browsers_only=True,
)

SOURCES: tuple[Source, ...] = (GDPR, DPDP_ACT, DPDP_RULES, CCPA)
BY_KEY: dict[str, Source] = {source.key: source for source in SOURCES}


def get(key: str) -> Source:
    try:
        return BY_KEY[key]
    except KeyError:  # pragma: no cover - CLI guard
        raise SystemExit(
            f"unknown source {key!r}; choose from {', '.join(BY_KEY)}"
        ) from None
