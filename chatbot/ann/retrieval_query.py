"""Language-aware retrieval queries for recognized preparation topics."""

import re
from .appointment_context import strip_appointment_context

from .reviewed_topics import (
    TOPIC_REQUESTS,
    CT_CLOTHING_REQUESTS,
    normalize_question,
)
from .reviewed_preparation import REVIEWED_TOPICS


TOPIC_QUERIES = {
    "What should I wear?": (
        "Suitable clothing, what to wear, changing clothes, "
        "metal items and personal belongings"
    ),
    "What should I bring?": (
        "Bring documents, appointment letter, referral, "
        "identification and check-in requirements"
    ),
    "When should I arrive?": (
        "Arrival time, when to arrive, appointment timing "
        "and check-in instructions"
    ),
    "What happens during my procedure?": (
        "What happens during the procedure, examination "
        "and scanning process"
    ),
}


def reviewed_retrieval_query(question, *, protocol_id):
    """Return a retrieval query only for a recognized bounded request."""

    if not isinstance(question, str) or not question.strip():
        return None

    if type(protocol_id) is not int or protocol_id < 1:
        return None

    normalized = normalize_question(question)

    normalized = strip_appointment_context(
        normalized,
        protocol_id=protocol_id,
    )
    matches = set()

    for canonical, patterns in TOPIC_REQUESTS.items():
        if any(
            re.fullmatch(pattern, normalized)
            for pattern in patterns
        ):
            matches.add(TOPIC_QUERIES[canonical])

    if protocol_id == 12 and any(
        re.fullmatch(pattern, normalized)
        for pattern in CT_CLOTHING_REQUESTS
    ):
        matches.add(TOPIC_QUERIES["What should I wear?"])

    for (scope, step_id), topic in REVIEWED_TOPICS.items():

        if scope != protocol_id:
            continue

        if any(
            re.fullmatch(
                pattern,
                normalized,
                flags=re.IGNORECASE,
            )
            for pattern in topic["patterns"]
        ):
            matches.add(topic["title"])

    if len(matches) != 1:
        return None

    return next(iter(matches))


# Romanized Hindi vocabulary used only for retrieval.
# These expressions do not authorize preparation advice.

HINGLISH_TIMING = re.compile(
    r"\b(?:kab|kitne baje|kis waqt|kitni der|kab tak)\b"
)

HINGLISH_FOOD = re.compile(
    r"\b(?:khana|khaana|khane|khaane|"
    r"kha|khaa|bhojan)\b"
)

HINGLISH_DRINK = re.compile(
    r"\b(?:pani|paani|peena|pina|"
    r"pee|pi|peene|pine)\b"
)

HINGLISH_CUTOFF = re.compile(
    r"\b(?:band|rok|tak|pehle)\b"
)


def normalize_hinglish_retrieval(question, *, protocol_id):
    """Translate bounded preparation concepts for retrieval only."""

    if not isinstance(question, str) or not question.strip():
        return None

    if type(protocol_id) is not int:
        return None

    if protocol_id not in (11, 12):
        return None

    normalized = normalize_question(question)

    if not HINGLISH_TIMING.search(normalized):
        return None

    if not HINGLISH_CUTOFF.search(normalized):
        return None

    food = bool(HINGLISH_FOOD.search(normalized))
    drink = bool(HINGLISH_DRINK.search(normalized))

    if not food and not drink:
        return None

    # Do not normalize a question mentioning another procedure.
    from .entity_extractor import extract_entities

    candidates = extract_entities(question)["procedure_candidates"]

    if any(pid != protocol_id for pid in candidates):
        return None

    # These are search concepts, not patient-facing instructions.
    if protocol_id == 12:
        return (
            "CT scan preparation: specific food and drink "
            "instructions, fasting requirements, when to stop "
            "eating or drinking, whether water is permitted."
        )

    return (
        "Colonoscopy preparation: procedure-day eating "
        "and drinking cutoff, when to stop solid food "
        "and drinks, water and clear liquids."
    )


def build_retrieval_query(question, *, protocol_id):
    """Normalize retrieval without changing evidence authorization."""

    return (
        reviewed_retrieval_query(
            question,
            protocol_id=protocol_id,
        )
        or normalize_hinglish_retrieval(
            question,
            protocol_id=protocol_id,
        )
        or question
    )
