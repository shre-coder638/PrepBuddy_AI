"""Semantic candidate ranking for protocol-scoped evidence.

Candidate selection is not clinical authorization.
"""

from .evidence import is_valid_evidence
from .explicit_lookup import is_exact_instruction_lookup


def select_semantic_candidates(
    question,
    records,
    *,
    protocol_id,
    limit=3,
):
    """Rank valid evidence without English-only lexical filtering."""

    if not isinstance(question, str) or not question.strip():
        raise ValueError("Question must be non-empty text.")

    if type(protocol_id) is not int or protocol_id < 1:
        raise ValueError("Invalid protocol identifier.")

    if type(limit) is not int or limit < 1:
        raise ValueError("Invalid candidate limit.")

    unique = {}

    for record in records:

        if not is_valid_evidence(record, protocol_id):
            continue

        step_id = record["step_id"]

        if step_id in unique:

            previous = unique[step_id]

            if previous != record:
                # Conflicting duplicate evidence must fail closed.
                return []

            continue

        unique[step_id] = dict(record)

    preferred_step_id = None

    from .retrieval_query import reviewed_retrieval_query

    if reviewed_retrieval_query(
        question,
        protocol_id=protocol_id,
    ) is not None:

        from .authorization import authorize_stored_evidence

        authorized = [
            record
            for record in unique.values()
            if authorize_stored_evidence(
                question,
                record,
                protocol_id=protocol_id,
            )
        ]

        if len(authorized) > 1:
            return []

        if authorized:
            preferred_step_id = authorized[0]["step_id"]

    ranked = sorted(
        unique.values(),
        key=lambda record: (
            record["step_id"] != preferred_step_id,
            not is_exact_instruction_lookup(question, record),
            -float(record["similarity"]),
            record["step_id"],
        ),
    )

    return ranked[:limit]
