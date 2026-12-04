"""Cross-procedure safety for conversational overview requests."""

import pytest

from chatbot.ann import pipeline, remote_backend
from chatbot.ann.entity_extractor import extract_entities
from chatbot.ann.preparation_intent import is_preparation_overview


@pytest.mark.parametrize("question", [
    "How should I prepare for my X-ray?",
    "How should I prepare for my X ray?",
    "How should I prepare for my Xray?",
])
def test_xray_entity_variations(question):
    assert extract_entities(
        question
    )["procedure_candidates"] == [13]


MISMATCH_CASES = [
    (14, "How should I prepare for my CT scan?"),
    (14, "How should I prepare for my X-ray?"),
    (14, "How should I prepare for my X ray?"),
    (14, "How should I prepare for my ECG?"),
    (14, "How should I prepare for my colonoscopy?"),
    (12, "How should I prepare for my MRI?"),
    (12, "MRI se pehle kya taiyari karni hai?"),
    (14, "CT scan se pehle kya taiyari karni hai?"),
    (13, "What do I need to do before my MRI?"),
]


def forbidden(*args, **kwargs):
    pytest.fail(
        "Cross-procedure question reached retrieval or overview."
    )


def assert_mismatch(result):
    assert result["sources"] == []
    assert result["needs_clinical_team"] is True
    assert "does not match" in result["answer"]


@pytest.mark.parametrize(
    "protocol_id,question",
    MISMATCH_CASES,
)
def test_local_overview_rejects_procedure_mismatch(
    protocol_id,
    question,
    monkeypatch,
):
    assert is_preparation_overview(question)

    monkeypatch.setattr(
        pipeline,
        "retrieve_e5_steps",
        forbidden,
    )

    monkeypatch.setattr(
        pipeline,
        "build_protocol_overview",
        forbidden,
    )

    trace = {}

    result = pipeline.answer_with_ann(
        question,
        protocol_id=protocol_id,
        corpus_records=[],
        trace=trace,
    )

    assert_mismatch(result)
    assert trace["outcome"] == "clarification"


@pytest.mark.parametrize(
    "protocol_id,question",
    MISMATCH_CASES,
)
def test_remote_overview_rejects_procedure_mismatch(
    protocol_id,
    question,
    monkeypatch,
    settings,
):
    settings.STAGING_MODE = True
    settings.CHATBOT_BACKEND = "remote_ann"

    monkeypatch.setattr(
        remote_backend,
        "build_protocol_overview",
        forbidden,
    )

    monkeypatch.setattr(
        remote_backend,
        "request_scoped_ann",
        forbidden,
    )

    monkeypatch.setattr(
        remote_backend,
        "request_remote_ann",
        forbidden,
    )

    monkeypatch.setattr(
        remote_backend,
        "load_protocol_records",
        forbidden,
    )

    result = remote_backend.answer_remote_ann(
        question,
        protocol_id=protocol_id,
    )

    assert_mismatch(result)
