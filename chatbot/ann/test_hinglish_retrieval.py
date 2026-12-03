"""Retrieval-only Hinglish normalization regression tests."""

import pytest

from chatbot.ann.retrieval_query import (
    build_retrieval_query,
    reviewed_retrieval_query,
    normalize_hinglish_retrieval,
)

from chatbot.ann.authorization import authorize_stored_evidence
from chatbot.ann.reviewed_preparation import REVIEWED_TOPICS


@pytest.mark.parametrize("pid,question", [
    (12, "CT scan ke liye khana peena kab band karna hai?"),
    (12, "CT se pehle khaana kab band karun?"),
    (12, "Paani peena kitne baje band karna hai?"),
    (12, "CT scan se pehle kab tak kha sakta hoon?"),
    (11, "Colonoscopy se pehle pani kab tak pee sakta hoon?"),
    (11, "Colonoscopy ke liye khana kab band karna hai?"),
    (11, "Paani kab tak pi sakti hoon?"),
    (11, "Khaana peena kis waqt band karna hai?"),
])
def test_hinglish_intake_timing_normalized(pid, question):

    rewritten = normalize_hinglish_retrieval(
        question,
        protocol_id=pid,
    )

    assert rewritten is not None
    assert rewritten != question

    assert build_retrieval_query(
        question,
        protocol_id=pid,
    ) == rewritten


@pytest.mark.parametrize("pid,question", [
    (9, "ECG se pehle pani kab tak pee sakta hoon?"),
    (14, "MRI se pehle khana kab band karun?"),
    (12, "Colonoscopy se pehle pani kab tak pee sakta hoon?"),
    (11, "CT se pehle khaana kab band karun?"),
    (12, "What is the capital of India?"),
    (12, "Mujhe khana pasand hai"),
    (12, "Preparation topics"),
    (12, "When should I stop eating?"),
])
def test_unrelated_or_unsupported_normalization(pid, question):

    assert normalize_hinglish_retrieval(
        question,
        protocol_id=pid,
    ) is None


@pytest.mark.parametrize("pid,sid,question", [
    (12, 55, "CT scan ke liye khana peena kab band karna hai?"),
    (11, 45, "Colonoscopy se pehle pani kab tak pee sakta hoon?"),
])
def test_normalization_does_not_authorize_evidence(
    pid, sid, question,
):
    topic = REVIEWED_TOPICS[(pid, sid)]

    record = {
        "protocol_id": pid,
        "protocol": "Reviewed preparation protocol",
        "protocol_description": "",
        "step_id": sid,
        "step": topic["title"],
        "instruction": topic["instruction"],
        "minutes_before_procedure": 60,
        "order": 1,
        "is_critical": False,
        "requires_confirmation": True,
        "text": topic["instruction"],
    }

    assert normalize_hinglish_retrieval(
        question,
        protocol_id=pid,
    ) is not None

    assert reviewed_retrieval_query(
        question,
        protocol_id=pid,
    ) is None

    assert authorize_stored_evidence(
        question,
        record,
        protocol_id=pid,
    ) is False


def test_existing_reviewed_query_retains_priority():

    question = "Does every CT scan require fasting?"

    assert build_retrieval_query(
        question,
        protocol_id=12,
    ) == reviewed_retrieval_query(
        question,
        protocol_id=12,
    )
