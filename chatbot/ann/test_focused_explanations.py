from unittest.mock import patch

import pytest

from .remote_backend import (
    RemoteANNError,
    validate_grounded_response,
)
from .reviewed_explanations import (
    CT_ARRIVAL_TITLE,
    CT_ARRIVAL_INSTRUCTION,
)
from chatbot.response_generator import apply_communication_style


REASON = (
    "Arrive at the time specified by your radiology "
    "department, which may be earlier than the scan "
    "time if extra preparation is needed."
)


def approved_record():
    return {
        "protocol_id": 12,
        "protocol": "CT Preparation",
        "step_id": 58,
        "step": CT_ARRIVAL_TITLE,
        "instruction": CT_ARRIVAL_INSTRUCTION,
        "minutes_before_procedure": 60,
        "is_critical": False,
    }


def remote_result(record, style="neutral"):
    return {
        "answer": apply_communication_style(
            f"Stored instruction - {record['step']}: "
            f"{record['instruction']}",
            style,
        ),
        "sources": [{
            key: record[key]
            for key in (
                "protocol_id",
                "protocol",
                "step_id",
                "step",
                "minutes_before_procedure",
                "is_critical",
            )
        }],
        "needs_clinical_team": False,
    }


def validate(record, result, original=None, style="neutral"):
    with patch(
        "chatbot.ann.remote_backend.load_protocol_records",
        return_value=[record],
    ):
        return validate_grounded_response(
            result,
            f"Repeat {record['step']}",
            12,
            style,
            expected_records=[record],
            explanation_question=original,
        )


@pytest.mark.parametrize("style", ["neutral", "anxious"])
def test_focused_explanation(style):
    record = approved_record()
    result = remote_result(record, style)

    validated = validate(
        record,
        result,
        "Why should I arrive early?",
        style,
    )

    assert validated["answer"] == apply_communication_style(
        f"Stored instruction - {CT_ARRIVAL_TITLE}: {REASON}",
        style,
    )
    assert validated["sources"] == result["sources"]
    assert validated["needs_clinical_team"] is False
    assert CT_ARRIVAL_INSTRUCTION not in validated["answer"]


def test_normal_lookup_preserves_complete_instruction():
    record = approved_record()
    result = remote_result(record)

    assert validate(record, result) == result


def test_unsupported_explanation_not_focused():
    record = approved_record()
    result = remote_result(record)

    assert validate(
        record,
        result,
        "Why should I remove metal objects?",
    ) == result


def test_changed_instruction_not_focused():
    record = approved_record()
    record["instruction"] += " Check with staff."

    result = remote_result(record)

    assert validate(
        record,
        result,
        "Why should I arrive early?",
    ) == result


def test_forged_remote_answer_rejected():
    record = approved_record()
    result = remote_result(record)
    result["answer"] = "Fabricated medical advice."

    with pytest.raises(RemoteANNError):
        validate(
            record,
            result,
            "Why should I arrive early?",
        )
