"""Safe navigation through assigned preparation instructions."""

from collections import Counter

from chatbot.rag import safety_response

from .authorization import authorize_stored_evidence
from .clarification import assess_clarification
from .evidence import is_valid_stored_evidence
from .explicit_lookup import is_exact_instruction_lookup
from .multilingual_safety import multilingual_safety_response
from .reviewed_topics import normalize_question


TOPIC_COMMANDS = frozenset({
    "preparation topics",
    "show preparation topics",
    "show my preparation topics",
    "show preparation instructions menu",
    "तैयारी के विषय",
    "तैयारी के निर्देश दिखाओ",
    "preparation topics dikhao",
    "preparation ke topics batao",
    "preparation ke topics dikhao",
    "taiyari ke topics batao",
    "taiyari ke topics dikhao",
})

MAX_TOPICS = 12


def is_topic_navigation_request(question):
    return (
        isinstance(question, str)
        and normalize_question(question) in TOPIC_COMMANDS
    )


def build_topic_navigation(records, *, protocol_id):
    """List only instructions that can be safely requested by title."""

    if type(protocol_id) is not int or protocol_id < 1:
        return None

    if protocol_id == 16:
        return None

    if not isinstance(records, (list, tuple)):
        return None

    valid = [
        record for record in records
        if is_valid_stored_evidence(record, protocol_id)
    ]

    if not valid or len(valid) != len(records):
        return None

    if any(
        "non-clinical" in record["protocol"].casefold()
        or "qa - " in record["protocol"].casefold()
        for record in valid
    ):
        return None

    step_ids = Counter(
        record["step_id"] for record in valid
    )

    if any(count != 1 for count in step_ids.values()):
        return None

    titles = []

    for record in valid:

        title = record["step"].strip()

        if (
            not title
            or len(title) > 150
            or not title.isprintable()
        ):
            continue

        command = f"Repeat {title}"

        matches = [
            candidate for candidate in valid
            if is_exact_instruction_lookup(
                command, candidate
            )
        ]

        if len(matches) != 1:
            continue

        if matches[0]["step_id"] != record["step_id"]:
            continue

        if (
            safety_response(command) is not None
            or multilingual_safety_response(command) is not None
        ):
            continue

        clarification = assess_clarification(
            command,
            history=None,
            active_protocol_id=protocol_id,
        )

        if clarification["required"]:
            continue

        if not authorize_stored_evidence(
            command,
            record,
            protocol_id=protocol_id,
        ):
            continue

        titles.append(title)

        if len(titles) >= MAX_TOPICS:
            break

    if not titles:
        return None

    lines = [
        "Here are some preparation topics from your "
        "assigned instructions:",
        "",
    ]

    lines.extend(
        f"{index}. {title}"
        for index, title in enumerate(titles, start=1)
    )

    lines.extend([
        "",
        "To read an instruction, reply with Repeat "
        "followed by its exact title.",
        "",
        "For individual medical decisions, contact "
        "your clinical team.",
    ])

    return {
        "answer": chr(10).join(lines),
        "sources": [],
        "needs_clinical_team": False,
    }
