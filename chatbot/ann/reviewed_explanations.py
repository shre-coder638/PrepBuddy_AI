"""Source-verified explanatory instruction lookups.

Only explicitly supported explanations may be resolved.
This module must run after mandatory safety and clarification checks.
"""

import re
import unicodedata

from .evidence import is_valid_stored_evidence


CT_ARRIVAL_TITLE = (
    "Bring Your Documents and Arrive for Check-In"
)

CT_ARRIVAL_INSTRUCTION = (
    "Bring your appointment letter, referral or request form "
    "if provided, identification required by the facility, "
    "relevant previous scan reports, and medication or allergy "
    "information. Arrive at the time specified by your radiology "
    "department, which may be earlier than the scan time if extra "
    "preparation is needed. Tell staff if you need mobility, "
    "communication, or other assistance."
)

ARRIVAL_REASON_PATTERNS = (
    r"why (?:should|must|do) i (?:need to )?arrive early",
    r"why (?:should|must|do) i (?:need to )?arrive earlier",
    r"why do patients sometimes need to arrive earlier",
    r"why is early arrival required",
    r"why might i need to arrive before my scan time",
)


def resolve_reviewed_explanation(
    question,
    records,
    *,
    protocol_id,
):
    """Resolve a supported explanation to an approved instruction."""

    if not isinstance(question, str) or not question.strip():
        return None

    if type(protocol_id) is not int or protocol_id != 12:
        return None

    normalized = unicodedata.normalize(
        "NFKC", question
    ).casefold()

    normalized = " ".join(normalized.split())
    normalized = normalized.rstrip("?.!").strip()

    if not any(
        re.fullmatch(pattern, normalized)
        for pattern in ARRIVAL_REASON_PATTERNS
    ):
        return None

    matches = [
        record
        for record in records
        if is_valid_stored_evidence(record, protocol_id)
        and record["step"] == CT_ARRIVAL_TITLE
    ]

    if len(matches) != 1:
        return None

    record = matches[0]

    # Any change to the verified source requires re-verification.
    if record["instruction"].strip() != CT_ARRIVAL_INSTRUCTION:
        return None

    return f"Repeat {record['step']}"
