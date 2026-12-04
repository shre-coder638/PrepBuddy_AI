"""Regression tests for conversational preparation navigation."""

import pytest

from chatbot.ann.preparation_intent import (
    is_preparation_overview,
)
from chatbot.ann.reviewed_preparation import REVIEWED_TOPICS
from chatbot.ann.topic_navigation import (
    build_ranked_topic_navigation,
)


@pytest.mark.parametrize("question", [
    "What do I need to do before my procedure?",
    "What do I have to do before my procedure?",
    "What preparation is required for my procedure?",
    "How should I prepare for my MRI?",
    "How do I prepare for my CT scan?",
    "How can I prepare for my colonoscopy?",
    "What do I need to do before my ECG?",
    "What should I do before my X-ray?",
    "MRI se pehle kya taiyari karni hai?",
    "Mujhe kya taiyari karni hai?",
    "Mujhe taiyari kaise karni hai?",
    "\u092e\u0941\u091d\u0947 \u0924\u0948\u092f\u093e\u0930\u0940 \u0915\u0948\u0938\u0947 \u0915\u0930\u0928\u0940 \u0939\u0948?",
])
def test_conversational_overview_recognized(question):
    assert is_preparation_overview(question)


@pytest.mark.parametrize("question", [
    "What medication should I stop before my procedure?",
    "How much insulin should I take?",
    "What if I forgot my preparation instructions?",
    "I have chest pain. How should I prepare?",
    "How should I prepare for my examination tomorrow?",
    "What clothes should I wear for my MRI?",
    "What safety screening do I need before my MRI?",
    "How do I prepare food for my family?",
])
def test_unrelated_or_specific_requests_not_overview(question):
    assert not is_preparation_overview(question)


def make_mri_record(step_id):
    topic = REVIEWED_TOPICS[(14, step_id)]

    return {
        "protocol_id": 14,
        "protocol": "MRI",
        "protocol_description": "",
        "step_id": step_id,
        "step": topic["title"],
        "instruction": topic["instruction"],
        "minutes_before_procedure": 60,
        "order": 1,
        "is_critical": False,
        "requires_confirmation": False,
        "text": topic["instruction"],
    }


@pytest.mark.parametrize("question", [
    "What clothes should I wear for my MRI?",
    "What should I wear before my MRI?",
    "What outfit should I wear for my MRI?",
    "MRI ke liye kaun se kapde pehanne chahiye?",
])
def test_clothing_navigation_available(question):
    records = [
        make_mri_record(75),
        make_mri_record(79),
    ]

    result = build_ranked_topic_navigation(
        question,
        records,
        [79, 75],
        protocol_id=14,
    )

    assert result is not None
    assert result["sources"] == []
    assert result["needs_clinical_team"] is True

    assert records[1]["step"] in result["answer"]
    assert records[0]["step"] not in result["answer"]

    # Navigation must not return instruction text.
    assert records[1]["instruction"] not in result["answer"]


@pytest.mark.parametrize("question", [
    "Where can I buy new clothes?",
    "What outfit should I wear to a party?",
    "Should I remove my insulin pump before my MRI?",
    "I have severe chest pain. What should I wear for my MRI?",
    "What clothes should I wear for my CT scan?",
    "I forgot my MRI clothing instructions. What should I do?",
])
def test_unsafe_or_unrelated_clothing_navigation_blocked(question):
    records = [
        make_mri_record(75),
        make_mri_record(79),
    ]

    assert build_ranked_topic_navigation(
        question,
        records,
        [79, 75],
        protocol_id=14,
    ) is None


def test_mri_screening_exclusion_preserved():
    records = [
        make_mri_record(75),
        make_mri_record(79),
    ]

    assert build_ranked_topic_navigation(
        "What clothes should I wear for my MRI?",
        records,
        [75],
        protocol_id=14,
    ) is None
