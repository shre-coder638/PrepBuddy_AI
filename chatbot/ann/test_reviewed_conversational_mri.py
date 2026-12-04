"""Reviewed conversational MRI preparation regression tests."""

import pytest

from chatbot.ann import pipeline
from chatbot.ann.authorization import authorize_stored_evidence
from chatbot.ann.protocol_records import build_retrieval_corpus
from chatbot.ann.test_title_navigation import make_records


POSITIVE_CASES = [
    ("What safety screening do I need before my MRI?", 75),
    ("What safety checks are required before an MRI?", 75),
    ("What are the safety screening instructions for my MRI?", 75),
    ("Can you explain the MRI safety screening instructions?", 75),
    ("What clothes should I wear for my MRI?", 79),
    ("What should I wear before my MRI?", 79),
    ("How should I dress for my MRI?", 79),
    ("MRI ke liye kaun se kapde pehanne chahiye?", 79),
]


@pytest.mark.parametrize("question,step_id", POSITIVE_CASES)
def test_reviewed_conversational_authorization(question, step_id):

    records = make_records()

    authorized = [
        record["step_id"]
        for record in records
        if authorize_stored_evidence(
            question,
            record,
            protocol_id=14,
        )
    ]

    assert authorized == [step_id]


@pytest.mark.parametrize("question,step_id", POSITIVE_CASES)
def test_modified_instruction_is_not_authorized(question, step_id):

    record = next(
        record for record in make_records()
        if record["step_id"] == step_id
    )

    record["instruction"] += " Modified instruction."

    assert not authorize_stored_evidence(
        question,
        record,
        protocol_id=14,
    )


@pytest.mark.parametrize("question", [
    "Is my pacemaker safe for MRI?",
    "Can I undergo MRI with a cochlear implant?",
    "Can I remove my insulin pump before my MRI?",
    "Should I remove my medical patch before MRI?",
    "Is it safe for me to enter the MRI scanner?",
    "Can I skip MRI safety screening?",
    "What if I forgot my MRI safety screening?",
    "What clothes should I wear for my CT scan?",
    "What clothes should I wear to a party?",
    "What are the risks of MRI safety screening?",
    "Can I wear my medication pump during MRI?",
])
def test_personalized_or_unrelated_requests_not_authorized(question):

    for record in make_records():

        assert not authorize_stored_evidence(
            question,
            record,
            protocol_id=14,
        )


@pytest.mark.parametrize("question,step_id", POSITIVE_CASES)
def test_pipeline_returns_reviewed_instruction(
    question,
    step_id,
    monkeypatch,
):
    records = make_records()

    def mock_retrieval(question, *, corpus_records, **kwargs):
        return [
            {**record, "similarity": 0.9}
            for record in corpus_records
        ]

    monkeypatch.setattr(
        pipeline,
        "retrieve_e5_steps",
        mock_retrieval,
    )

    result = pipeline.answer_with_ann(
        question,
        protocol_id=14,
        corpus_records=build_retrieval_corpus(records),
    )

    assert result["needs_clinical_team"] is False

    assert [
        source["step_id"]
        for source in result["sources"]
    ] == [step_id]

    expected = next(
        record["instruction"]
        for record in records
        if record["step_id"] == step_id
    )

    assert expected in result["answer"]
