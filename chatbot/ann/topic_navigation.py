"""Safe navigation through assigned preparation instructions."""

import re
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


def build_topic_navigation(
    records, *, protocol_id, ranked_step_ids=None
):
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

    ordered = valid

    if ranked_step_ids is not None:

        if not isinstance(ranked_step_ids, (list, tuple)):
            return None

        if not 1 <= len(ranked_step_ids) <= 3:
            return None

        if any(type(sid) is not int for sid in ranked_step_ids):
            return None

        if len(set(ranked_step_ids)) != len(ranked_step_ids):
            return None

        by_id = {
            record["step_id"]: record
            for record in valid
        }

        if any(sid not in by_id for sid in ranked_step_ids):
            return None

        from .reviewed_preparation import REVIEWED_TOPICS

        ordered = []

        for sid in ranked_step_ids:

            # Device safety screening remains available through
            # explicit lookup, not uncertain semantic suggestions.
            if (protocol_id, sid) == (14, 75):
                continue

            record = by_id[sid]
            reviewed = REVIEWED_TOPICS.get(
                (protocol_id, sid)
            )

            if reviewed is None:
                continue

            if (
                record["step"] != reviewed["title"]
                or record["instruction"].strip()
                != reviewed["instruction"]
            ):
                continue

            ordered.append(record)

    titles = []

    for record in ordered:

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

    if ranked_step_ids is not None:

        lines = [
            "I couldn't confidently answer your question directly.",
            "",
            "These preparation topics might help:",
            "",
        ]

        lines.extend(
            f"{index}. Repeat {title}"
            for index, title in enumerate(titles, start=1)
        )

        lines.extend([
            "",
            "If one matches your question, send its Repeat command.",
            "Otherwise, please check your official instructions "
            "or contact your clinical team.",
        ])

        return {
            "answer": "\n".join(lines),
            "sources": [],
            "needs_clinical_team": True,
        }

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


PREPARATION_CUE = re.compile(
    r"\b(?:fasting|fast|food|eat|eating|drink|drinking|"
    r"water|liquids?|skin|lotion|oil|powder|products?|"
    r"jewellery|jewelry|necklace|bracelet|earrings?|"
    r"phone|mobile|keys|belongings|accessories|"
    r"clothing|clothes|wear|dress|outfit|garments?|"
    r"kapde|pehenna|pehenne|pehanne|"
    r"remove|take off|khana|peena|pani|"
    r"paani|utarna)\b"
    r"|खाना|पीना|पानी|त्वचा|लोशन|गहने|गहनों|मोबाइल|चाबी",
    re.IGNORECASE,
)

# Require preparation context in addition to subject vocabulary.
# These checks govern navigation, never clinical authorization.

PREPARATION_CONTEXT = re.compile(
    r"\b(?:ct|ecg|x[- ]ray|mri|colonoscopy|"
    r"scan|radiographer|radiology|endoscopy|"
    r"preparation instructions|procedure)\b"
    r"|\u0938\u0940\u091f\u0940"
    r"|\u0908\u0938\u0940\u091c\u0940"
    r"|\u090f\u0915\u094d\u0938[- ]?\u0930\u0947"
    r"|\u090f\u092e\u0906\u0930\u0906\u0908"
    r"|\u0915\u094b\u0932\u094b\u0928\u094b\u0938\u094d\u0915\u094b\u092a\u0940",
    re.IGNORECASE,
)

TIMING_CONTEXT = re.compile(
    r"\b(?:when|until when|how late|at what point|"
    r"kab|kitne baje|kis waqt)\b",
    re.IGNORECASE,
)

CUTOFF_CONTEXT = re.compile(
    r"\b(?:stop|fasting|cutoff|begin|begins|"
    r"band|rok|rokna|tak)\b",
    re.IGNORECASE,
)


SENSITIVE_CUE = re.compile(
    r"\b(?:medications?|medicines?|dose|dosage|"
    r"insulin|prescribed|pacemakers?|implants?|"
    r"medical devices?|symptoms?|overdose)\b",
    re.IGNORECASE,
)


def build_ranked_topic_navigation(
    question,
    records,
    ranked_step_ids,
    *,
    protocol_id,
    requires_human=False,
):
    """Offer navigation only, never authorize a clinical answer."""

    from .authorization import UNSUPPORTED_REQUEST

    # Ranked navigation requires explicit candidate IDs.
    # Missing rankings must never activate the ordinary menu.
    if not isinstance(ranked_step_ids, (list, tuple)):
        return None

    if not 1 <= len(ranked_step_ids) <= 3:
        return None

    if any(
        type(sid) is not int or sid < 1
        for sid in ranked_step_ids
    ):
        return None

    if len(set(ranked_step_ids)) != len(ranked_step_ids):
        return None

    if type(protocol_id) is not int or protocol_id < 1:
        return None

    if not isinstance(question, str) or not question.strip():
        return None

    if type(requires_human) is not bool or requires_human:
        return None

    if (
        safety_response(question) is not None
        or multilingual_safety_response(question) is not None
        or UNSUPPORTED_REQUEST.search(question)
        or SENSITIVE_CUE.search(question)
    ):
        return None

    if not PREPARATION_CUE.search(question):
        return None

    if not (
        PREPARATION_CONTEXT.search(question)
        or (
            protocol_id in (11, 12)
            and TIMING_CONTEXT.search(question)
            and CUTOFF_CONTEXT.search(question)
        )
    ):
        return None

    if normalize_question(question).startswith("repeat "):
        return None

    clarification = assess_clarification(
        question,
        active_protocol_id=protocol_id,
    )

    if clarification["required"]:
        return None

    return build_topic_navigation(
        records,
        protocol_id=protocol_id,
        ranked_step_ids=ranked_step_ids,
    )
