"""Does a given law bind the profile? Every answer carries its reasons.

This is M7 in SCOPE.md: *every law in a report carries a reason*. A finding is
never produced from a provision whose law does not apply, so this module is the
gate the engine sits behind.

Scope honesty, encoded rather than promised:

* the DPDP Rules are **staged**. rr. 7, 8 and 10 commence on 2027-05-13, so before
  that date the Rules are reported ``uncertain``, never ``applies``. A conflict
  that depends on r. 8(3) is therefore forward-looking, and the proof trace says so.
* California's CCPA is a *state* statute. A profile records countries, so ``US``
  means "the United States", not "California". We apply CCPA when the US is in
  scope and record that state-level determination is out of scope.
"""

from __future__ import annotations

from datetime import date

from statuteradar.schemas import ApplicabilityStatus, LawCode, LawApplicability, Profile

# EU member states + EEA, which is what "GDPR territorial scope" means here.
EU_EEA = frozenset(
    {
        "AT",
        "BE",
        "BG",
        "HR",
        "CY",
        "CZ",
        "DK",
        "EE",
        "FI",
        "FR",
        "DE",
        "GR",
        "HU",
        "IE",
        "IT",
        "LV",
        "LT",
        "LU",
        "MT",
        "NL",
        "PL",
        "PT",
        "RO",
        "SK",
        "SI",
        "ES",
        "SE",
        "IS",
        "LI",
        "NO",
    }
)

# DPDP Rules 2025, rr. 7, 8 and 10 - the staged commencement date from the Rules.
DPDP_RULES_COMMENCEMENT = date(2027, 5, 13)
DPDP_STAGED_RULES = ("r. 7", "r. 8", "r. 10")


def _fmt(countries: list[str]) -> str:
    return ", ".join(countries) if countries else "none"


def applicability_for(
    profile: Profile, law: LawCode, today: date | None = None
) -> LawApplicability:
    """Decide whether ``law`` binds ``profile`` and record why."""
    today = today or date.today()
    establishment = list(profile.organisation.establishment_countries)
    users = list(profile.user_countries)
    eu_est = [c for c in establishment if c in EU_EEA]
    eu_users = [c for c in users if c in EU_EEA]

    if law is LawCode.GDPR:
        if eu_est or eu_users:
            reasons = []
            if eu_est:
                reasons.append(f"establishment in the EU/EEA ({_fmt(eu_est)})")
            if eu_users:
                reasons.append(f"data subjects in the EU/EEA ({_fmt(eu_users)})")
            return LawApplicability(
                law=law, status=ApplicabilityStatus.APPLIES, reasons=reasons
            )
        return LawApplicability(
            law=law,
            status=ApplicabilityStatus.DOES_NOT_APPLY,
            reasons=["no establishment and no users recorded in the EU/EEA"],
        )

    if law in (LawCode.DPDP_ACT, LawCode.DPDP_RULES):
        in_est = "IN" in establishment
        in_users = "IN" in users
        if not (in_est or in_users):
            return LawApplicability(
                law=law,
                status=ApplicabilityStatus.DOES_NOT_APPLY,
                reasons=["no establishment and no data principals recorded in India"],
            )
        reasons = []
        if in_est:
            reasons.append("established in IN")
        if in_users:
            reasons.append(
                f"data principals located in IN ({'IN' if in_users else ''})"
            )
        if law is LawCode.DPDP_RULES:
            if today < DPDP_RULES_COMMENCEMENT:
                reasons.append(
                    f"{', '.join(DPDP_STAGED_RULES)} commence on "
                    f"{DPDP_RULES_COMMENCEMENT.isoformat()}, after this report date "
                    f"({today.isoformat()}); findings that rely on them are "
                    "forward-looking"
                )
                return LawApplicability(
                    law=law, status=ApplicabilityStatus.UNCERTAIN, reasons=reasons
                )
            reasons.append(
                f"the staged rules commenced on {DPDP_RULES_COMMENCEMENT.isoformat()}"
            )
        return LawApplicability(
            law=law, status=ApplicabilityStatus.APPLIES, reasons=reasons
        )

    if law is LawCode.CCPA:
        if "US" in establishment or "US" in users:
            return LawApplicability(
                law=law,
                status=ApplicabilityStatus.APPLIES,
                reasons=[
                    (
                        "consumers resident in the United States in user_countries"
                        if "US" in users
                        else "establishment in the United States"
                    ),
                    "the profile records countries, not states: whether those "
                    "consumers are California residents is out of scope",
                ],
            )
        return LawApplicability(
            law=law,
            status=ApplicabilityStatus.DOES_NOT_APPLY,
            reasons=["no establishment and no users recorded in the United States"],
        )

    raise ValueError(f"unhandled law: {law}")
