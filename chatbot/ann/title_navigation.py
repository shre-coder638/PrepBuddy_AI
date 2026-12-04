"""Safe exact-title navigation for assigned preparation instructions."""

from chatbot.rag import safety_response

from .authorization import authorize_stored_evidence
from .clarification import assess_clarification
from .evidence import is_valid_stored_evidence
from .explicit_lookup import (
    normalize_text,
    is_exact_instruction_lookup,
)
from .multilingual_safety import multilingual_safety_response


def resolve_exact_title(
    question,
    records,
    *,
    protocol_id,
    requires_human=False,
):
    """Convert a unique stored title into an authorized Repeat request."""

    if not isinstance(question, str) or not question.strip():
        return None

    if type(protocol_id) is not int or protocol_id < 1:
        return None

    if protocol_id == 16:
        return None

    if type(requires_human) is not bool or requires_human:
        return None

    if not isinstance(records, (list, tuple)) or not records:
        return None

    if not all(
        is_valid_stored_evidence(record, protocol_id)
        for record in records
    ):
        return None

    ids = [record["step_id"] for record in records]

    if len(set(ids)) != len(ids):
        return None

    if any(
        "non-clinical" in record["protocol"].casefold()
        or "qa - " in record["protocol"].casefold()
        for record in records
    ):
        return None

    if (
        safety_response(question) is not None
        or multilingual_safety_response(question) is not None
    ):
        return None

    if assess_clarification(
        question,
        active_protocol_id=protocol_id,
    )["required"]:
        return None

    normalized = normalize_text(question)

    matches = [
        record for record in records
        if normalize_text(record["step"]) == normalized
    ]

    if len(matches) != 1:
        return None

    record = matches[0]
    title = record["step"].strip()

    if (
        not title
        or len(title) > 150
        or not title.isprintable()
    ):
        return None

    command = f"Repeat {title}"

    command_matches = [
        candidate for candidate in records
        if is_exact_instruction_lookup(command, candidate)
    ]

    if (
        len(command_matches) != 1
        or command_matches[0]["step_id"] != record["step_id"]
    ):
        return None

    if (
        safety_response(command) is not None
        or multilingual_safety_response(command) is not None
    ):
        return None

    if assess_clarification(
        command,
        active_protocol_id=protocol_id,
    )["required"]:
        return None

    if not authorize_stored_evidence(
        command,
        record,
        protocol_id=protocol_id,
    ):
        return None

    return command
