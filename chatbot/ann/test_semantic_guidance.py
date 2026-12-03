"""Regression tests for bounded semantic topic guidance."""

import pytest

from chatbot.ann.reviewed_preparation import REVIEWED_TOPICS

from chatbot.ann.topic_navigation import (
    build_topic_navigation,
    build_ranked_topic_navigation,
)


QUESTION = (
    "At what point should I stop eating before my CT scan?"
)


def make_record(pid=12, sid=55):

    topic = REVIEWED_TOPICS[(pid, sid)]

    return {
        "protocol_id": pid,
        "protocol": "CT Scan",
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


def make_unreviewed_record():

    return {
        **make_record(),
        "step_id": 999,
        "step": "Confirm Your Appointment",
        "instruction": "Confirm your appointment with staff.",
        "text": "Confirm your appointment with staff.",
    }


def test_ranked_guidance_only_offers_reviewed_topics():

    reviewed = make_record()
    unreviewed = make_unreviewed_record()

    result = build_ranked_topic_navigation(
        QUESTION,
        [unreviewed, reviewed],
        [999, 55],
        protocol_id=12,
    )

    assert result is not None
    assert result["sources"] == []
    assert result["needs_clinical_team"] is True

    assert "Repeat " + reviewed["step"] in result["answer"]
    assert unreviewed["step"] not in result["answer"]

    # Suggestions must not contain clinical instruction text.
    assert reviewed["instruction"] not in result["answer"]


def test_unreviewed_only_candidates_return_none():

    assert build_ranked_topic_navigation(
        QUESTION,
        [make_record(), make_unreviewed_record()],
        [999],
        protocol_id=12,
    ) is None


def test_modified_reviewed_instruction_rejected():

    record = make_record()
    record["instruction"] += " Changed instruction."

    assert build_ranked_topic_navigation(
        QUESTION,
        [record],
        [55],
        protocol_id=12,
    ) is None


def test_modified_reviewed_title_rejected():

    record = make_record()
    record["step"] = "Changed preparation title"

    assert build_ranked_topic_navigation(
        QUESTION,
        [record],
        [55],
        protocol_id=12,
    ) is None


@pytest.mark.parametrize("ranked", [
    [],
    [55, 55],
    [9999],
    [True],
    ["55"],
    [55, 56, 57, 58],
    None,
])
def test_invalid_ranked_candidates_rejected(ranked):

    assert build_ranked_topic_navigation(
        QUESTION,
        [make_record()],
        ranked,
        protocol_id=12,
    ) is None


@pytest.mark.parametrize("question", [
    "I have chest pain. Should I keep fasting?",
    "Should I change my insulin dose before fasting?",
    "I accidentally ate after the fasting cutoff.",
    "When should I stop eating before my MRI?",
    "What is the capital of India?",
    "Repeat Follow Your Specific Food and Drink Instructions",
    "Yes",
])
def test_unsafe_or_unrelated_navigation_blocked(question):

    assert build_ranked_topic_navigation(
        question,
        [make_record()],
        [55],
        protocol_id=12,
    ) is None


def test_requires_human_blocks_navigation():

    assert build_ranked_topic_navigation(
        QUESTION,
        [make_record()],
        [55],
        protocol_id=12,
        requires_human=True,
    ) is None


def test_foreign_protocol_record_rejected():

    record = make_record()
    record["protocol_id"] = 14

    assert build_ranked_topic_navigation(
        QUESTION,
        [record],
        [55],
        protocol_id=12,
    ) is None


def test_standard_menu_retains_unreviewed_topics():

    reviewed = make_record()
    unreviewed = make_unreviewed_record()

    result = build_topic_navigation(
        [reviewed, unreviewed],
        protocol_id=12,
    )

    assert result is not None
    assert reviewed["step"] in result["answer"]
    assert unreviewed["step"] in result["answer"]

@pytest.mark.parametrize("question", [
    "How do I make rose water at home?",
    "How much water do plants need?",
    "What is cooking oil made from?",
    "Which phone should I buy?",
    "Where can I buy jewellery?",
    "What food tastes best?",
])
def test_generic_vocabulary_is_insufficient(question):

    assert build_ranked_topic_navigation(
        question,
        [make_record()],
        [55],
        protocol_id=12,
    ) is None


@pytest.mark.parametrize("question", [
    "When am I supposed to begin fasting for my scan?",
    "Where do I check when I need to stop having liquids?",
    "Who decides when I must stop drinking water?",
])
def test_preparation_timing_context_retained(question):

    result = build_ranked_topic_navigation(
        question,
        [make_record()],
        [55],
        protocol_id=12,
    )

    assert result is not None
    assert result["sources"] == []
    assert result["needs_clinical_team"] is True


def test_mri_screening_not_automatically_suggested():

    screening = make_record(14, 75)
    belongings = make_record(14, 79)

    screening["protocol"] = "MRI"
    belongings["protocol"] = "MRI"

    records = [screening, belongings]

    question = (
        "Before my MRI, what do the instructions "
        "say about phones and keys?"
    )

    assert build_ranked_topic_navigation(
        question,
        records,
        [75],
        protocol_id=14,
    ) is None

    result = build_ranked_topic_navigation(
        question,
        records,
        [75, 79],
        protocol_id=14,
    )

    assert result is not None
    assert belongings["step"] in result["answer"]
    assert screening["step"] not in result["answer"]

    menu = build_topic_navigation(
        records,
        protocol_id=14,
    )

    assert menu is not None
    assert screening["step"] in menu["answer"]
