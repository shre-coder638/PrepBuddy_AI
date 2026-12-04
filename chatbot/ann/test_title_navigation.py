"""Regression tests for safe exact-title resolution."""

from copy import deepcopy

import pytest

from chatbot.ann.reviewed_preparation import REVIEWED_TOPICS
from chatbot.ann.title_navigation import resolve_exact_title


def make_records():

    records = []

    for sid in (75, 79):
        topic = REVIEWED_TOPICS[(14, sid)]

        records.append({
            "protocol_id": 14,
            "protocol": "MRI",
            "protocol_description": "",
            "step_id": sid,
            "step": topic["title"],
            "instruction": topic["instruction"],
            "minutes_before_procedure": 60,
            "order": len(records) + 1,
            "is_critical": False,
            "requires_confirmation": False,
        })

    return records


@pytest.mark.parametrize("question,expected", [
    (
        "Complete MRI Safety Screening",
        "Repeat Complete MRI Safety Screening",
    ),
    (
        "complete mri safety screening",
        "Repeat Complete MRI Safety Screening",
    ),
    (
        "  Complete MRI Safety Screening  ",
        "Repeat Complete MRI Safety Screening",
    ),
    (
        "Complete MRI Safety Screening?",
        "Repeat Complete MRI Safety Screening",
    ),
    (
        "Prepare Clothing and Personal Belongings",
        "Repeat Prepare Clothing and Personal Belongings",
    ),
])
def test_unique_exact_title(question, expected):

    assert resolve_exact_title(
        question,
        make_records(),
        protocol_id=14,
    ) == expected


@pytest.mark.parametrize("question", [
    "MRI Safety Screening",
    "What safety screening do I need?",
    "Repeat Complete MRI Safety Screening",
    "What clothes should I wear?",
    "Can I remove my insulin pump?",
    "Is my implant safe for MRI?",
    "I have severe chest pain",
    "What is the capital of India?",
    "Complete CT Safety Screening",
])
def test_non_exact_or_unsafe_requests_not_rewritten(question):

    assert resolve_exact_title(
        question,
        make_records(),
        protocol_id=14,
    ) is None


def test_duplicate_title_rejected():

    records = make_records()

    duplicate = deepcopy(records[0])
    duplicate["step_id"] = 999

    records.append(duplicate)

    assert resolve_exact_title(
        records[0]["step"],
        records,
        protocol_id=14,
    ) is None


def test_normalized_duplicate_title_rejected():

    records = make_records()

    duplicate = deepcopy(records[0])
    duplicate["step_id"] = 999
    duplicate["step"] = duplicate["step"].lower()

    records.append(duplicate)

    assert resolve_exact_title(
        records[0]["step"],
        records,
        protocol_id=14,
    ) is None


def test_duplicate_step_id_rejected():

    records = make_records()
    records[1]["step_id"] = records[0]["step_id"]

    assert resolve_exact_title(
        records[0]["step"],
        records,
        protocol_id=14,
    ) is None


def test_foreign_protocol_record_rejected():

    records = make_records()
    records[1]["protocol_id"] = 12

    assert resolve_exact_title(
        records[0]["step"],
        records,
        protocol_id=14,
    ) is None


def test_procedure_mismatch_rejected():

    records = make_records()

    records[0]["step"] = "Complete CT Safety Screening"

    assert resolve_exact_title(
        records[0]["step"],
        records,
        protocol_id=14,
    ) is None


def test_requires_human_blocks_resolution():

    records = make_records()

    assert resolve_exact_title(
        records[0]["step"],
        records,
        protocol_id=14,
        requires_human=True,
    ) is None


def test_invalid_instruction_rejected():

    records = make_records()
    records[0]["instruction"] = "n/a"

    assert resolve_exact_title(
        records[0]["step"],
        records,
        protocol_id=14,
    ) is None


def test_medication_title_does_not_bypass_safety():

    records = make_records()
    records[0]["step"] = "How much insulin should I take"

    assert resolve_exact_title(
        records[0]["step"],
        records,
        protocol_id=14,
    ) is None


def test_emergency_title_does_not_bypass_safety():

    records = make_records()
    records[0]["step"] = "I have severe chest pain"

    assert resolve_exact_title(
        records[0]["step"],
        records,
        protocol_id=14,
    ) is None


def test_resolver_does_not_modify_records():

    records = make_records()
    original = deepcopy(records)

    resolve_exact_title(
        records[0]["step"],
        records,
        protocol_id=14,
    )

    assert records == original
