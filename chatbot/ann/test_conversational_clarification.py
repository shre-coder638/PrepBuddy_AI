"""Conversational clarification regression tests."""

import pytest

from chatbot.ann.clarification import assess_clarification


@pytest.mark.parametrize("question", [
    "Can I use oil on my chest before my ECG?",
    "Is it okay to apply lotion before my ECG?",
    "Can I use talcum powder before my ECG?",
    "May I apply body lotion before my ECG?",
])
def test_explicit_product_needs_no_clarification(question):
    result = assess_clarification(
        question,
        active_protocol_id=9,
    )

    assert result["required"] is False


@pytest.mark.parametrize("question", [
    "Should I remove it before my ECG?",
    "Can I use it before my ECG?",
    "Should I take off this before my ECG?",
    "Use hata doon?",
])
def test_unresolved_reference_still_requires_clarification(
    question,
):
    result = assess_clarification(
        question,
        active_protocol_id=9,
    )

    assert result["required"] is True
    assert result["kind"] == "object"


def test_named_product_does_not_bypass_procedure_mismatch():
    result = assess_clarification(
        "Can I use lotion before my MRI?",
        active_protocol_id=9,
    )

    assert result["required"] is True
    assert result["kind"] == "procedure_mismatch"


def test_named_product_does_not_bypass_multiple_procedures():
    result = assess_clarification(
        "Can I use lotion before my ECG and MRI?",
        active_protocol_id=9,
    )

    assert result["required"] is True
    assert result["kind"] == "procedure"
