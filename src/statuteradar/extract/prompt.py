"""The extraction prompt. Versioned: bump PROMPT_VERSION and re-run everything.

Design notes:
- The schema is restated in the system prompt AND sent as Ollama's `format`
  field. The double statement is deliberate: small models follow the explicit
  JSON example better than a schema alone.
- Closed vocabularies (modality, actor, action, data_category) are listed
  verbatim. Anything not in the list must be mapped to the closest member or
  to the `OTHER`/`UNCLASSIFIED`/`ANY` fallbacks - never invented.
- `evidence_quote` must be copied verbatim from the chunk. This is the field
  the grounding check bites on.
"""

from __future__ import annotations

from statuteradar.extract import PROMPT_VERSION

SYSTEM_PROMPT = """You are a legal-text extractor. You read one provision of a privacy statute and output ONE JSON object describing the single primary obligation in it. You never paraphrase the law into new rules; you record what it says.

Output ONLY a JSON object, no prose, no markdown fences. Use exactly these keys:

{
  "modality": "MUST" | "MUST_NOT" | "MAY",
  "actor": one of: controller, processor, data_fiduciary, data_processor, business, service_provider, data_principal, consumer, child, parent_guardian, supervisory_authority, third_party, other,
  "action": one of: collect_personal_data, process_personal_data, store_personal_data, retain_personal_data, erase_personal_data, transfer_personal_data_cross_border, obtain_consent, obtain_parental_consent, verify_age, provide_notice, respond_to_data_principal_request, establish_legal_basis, restrict_processing, appoint_dpo, conduct_impact_assessment, notify_authority, unclassified,
  "data_category": one of: any_personal_data, identity, contact, financial, health, biometric, children_data, location, traffic_data, credentials,
  "object_text": "short noun phrase for what is acted on",
  "condition_text": "the condition under which the obligation applies, or null",
  "trigger_establishment_in": ["ISO country codes where the controller must be established, or []"],
  "trigger_users_in": ["ISO country codes of the affected users, or []"],
  "trigger_data_categories": ["data categories from the list above, or []"],
  "trigger_cross_border": true | false | null,
  "trigger_children": true | false | null,
  "exceptions": [{"exception_id": "short id", "text": "the exception as written"}],
  "numeric": {"quantity": "retention_days" | "response_days" | "breach_notify_hours" | "min_age_years" | "inactivity_days", "op": "<" | "<=" | "==" | ">=" | ">", "value": number, "unit": "days" | "hours" | "years"} or null,
  "evidence_quote": "a verbatim substring of the provision, 8-40 words",
  "confidence": number between 0 and 1,
  "notes": "one short sentence, or null"
}

Rules:
- If the provision states no obligation, set action to "unclassified", modality to "MAY", confidence <= 0.3.
- evidence_quote MUST be copied word-for-word from the provision. Do not fix typos, do not summarise.
- Never invent country codes, numbers, or exceptions that are not in the provision.
- One predicate per provision. If several obligations appear, pick the one named in the citation's heading or first sentence.
- Emit EVERY key listed above, even when it does not apply: null for scalars, [] for arrays. Never omit a key.
- Use only the exact strings listed for action, actor and data_category. Do not invent values such as "notify" or "classified".
"""


def build_user_prompt(
    chunk_text: str,
    citation: str,
    law: str,
    parent_text: str | None = None,
    parent_citation: str | None = None,
) -> str:
    parts = [f"Law: {law}\n", f"Citation: {citation}\n"]
    if parent_text:
        parts.append(
            "Parent provision (context only - the obligation must still be read "
            "from the provision below, and the evidence_quote must come from it, "
            "not from this parent):\n"
            + (f"{parent_citation}\n" if parent_citation else "")
            + f"{parent_text}\n\n"
        )
    parts.append(f"Provision text:\n{chunk_text}\n\n")
    parts.append("Return the JSON object now.")
    return "".join(parts)


JSON_SCHEMA = {
    "type": "object",
    "properties": {
        "modality": {"type": "string", "enum": ["MUST", "MUST_NOT", "MAY"]},
        "actor": {"type": "string"},
        "action": {"type": "string"},
        "data_category": {"type": "string"},
        "object_text": {"type": "string"},
        "condition_text": {"type": ["string", "null"]},
        "trigger_establishment_in": {"type": "array", "items": {"type": "string"}},
        "trigger_users_in": {"type": "array", "items": {"type": "string"}},
        "trigger_data_categories": {"type": "array", "items": {"type": "string"}},
        "trigger_cross_border": {"type": ["boolean", "null"]},
        "trigger_children": {"type": ["boolean", "null"]},
        "exceptions": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "exception_id": {"type": "string"},
                    "text": {"type": "string"},
                },
                "required": ["exception_id", "text"],
            },
        },
        "numeric": {
            "type": ["object", "null"],
            "properties": {
                "quantity": {"type": "string"},
                "op": {"type": "string"},
                "value": {"type": "number"},
                "unit": {"type": "string"},
            },
        },
        "evidence_quote": {"type": "string"},
        "confidence": {"type": "number"},
        "notes": {"type": ["string", "null"]},
    },
    "required": [
        "modality",
        "actor",
        "action",
        "data_category",
        "object_text",
        "condition_text",
        "trigger_establishment_in",
        "trigger_users_in",
        "trigger_data_categories",
        "trigger_cross_border",
        "trigger_children",
        "exceptions",
        "numeric",
        "evidence_quote",
        "confidence",
        "notes",
    ],
}
