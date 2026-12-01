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


def build_retrieval_query(question, *, protocol_id):
    """Preserve the original query when normalization is uncertain."""

    return (
        reviewed_retrieval_query(
            question,
            protocol_id=protocol_id,
        )
        or question
    )
