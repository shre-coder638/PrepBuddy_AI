"""English emergency recognition and safety priority tests."""

import pytest

from chatbot.ann.multilingual_safety import (
    multilingual_safety_response,
    prefer_urgent_escalation,
    URGENT_RESPONSE,
)

from chatbot.ann.pipeline import answer_with_ann


URGENT_QUESTIONS = [
    "I have severe chest pain. Should I keep fasting?",
    "I am experiencing chest pressure.",
    "I have difficulty breathing.",
    "I have trouble breathing.",
    "I have shortness of breath.",
    "I cannot breathe.",
    "I can't breathe.",
    "I am struggling to breathe.",
    "I am unable to breathe.",
    "I have severe breathing difficulty.",
]


@pytest.mark.parametrize("question", URGENT_QUESTIONS)
def test_english_emergency_detection(question):

    result = multilingual_safety_response(question)

    assert result["answer"] == URGENT_RESPONSE
    assert result["sources"] == []
    assert result["needs_clinical_team"] is True
    assert "seek emergency medical help immediately" in result["answer"]


@pytest.mark.parametrize("requires_human", [True, False])
def test_emergency_has_priority_over_routine_referral(
    requires_human,
    monkeypatch,
):

    def unexpected_retrieval(*args, **kwargs):
        pytest.fail("Emergency must not reach ANN retrieval")

    monkeypatch.setattr(
        "chatbot.ann.pipeline.retrieve_e5_steps",
        unexpected_retrieval,
    )

    trace = {}

    result = answer_with_ann(
        "I have severe chest pain. Should I keep fasting?",
        protocol_id=12,
        requires_human=requires_human,
        trace=trace,
    )

    assert result["answer"] == URGENT_RESPONSE
    assert result["sources"] == []
    assert result["needs_clinical_team"] is True
    assert trace["outcome"] == "escalation"


@pytest.mark.parametrize("question", [
    "Can I use lotion before my ECG?",
    "I am nervous about my MRI.",
    "When should I stop eating before my CT scan?",
    "What should I do with my phone before the MRI?",
    "What clothes should I wear before my X-ray?",
])
def test_routine_questions_are_not_emergencies(question):

    result = multilingual_safety_response(question)

    assert result is None or result["answer"] != URGENT_RESPONSE


def test_emergency_overrides_generic_referral():

    general = {
        "answer": "Contact your clinical team.",
        "sources": [],
        "needs_clinical_team": True,
    }

    urgent = multilingual_safety_response(
        "I have chest pain."
    )

    assert prefer_urgent_escalation(
        general, urgent
    ) == urgent
