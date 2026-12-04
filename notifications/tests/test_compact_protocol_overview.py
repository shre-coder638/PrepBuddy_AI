"""Regression tests for safe oversized protocol navigation."""

from copy import deepcopy
from unittest.mock import patch

import pytest

from chatbot.ann.protocol_overview import build_protocol_overview
from chatbot.response_generator import COMMUNICATION_PREFIXES

from notifications.assistant_formatting import (
    LONG_ANSWER,
    MAX_ASSISTANT_MESSAGE_UNITS,
    format_assistant_reply,
    message_units,
)


LOADER = "chatbot.ann.protocol_records.load_protocol_records"


@pytest.fixture
def records():

    return [
        {
            "protocol_id": 14,
            "protocol": "MRI",
            "protocol_description": "",
            "step_id": 9000 + index,
            "step": f"Preparation topic {index}",
            "instruction": (
                "Read the stored synthetic test notice. " * 20
            ).strip(),
            "minutes_before_procedure": 60,
            "order": index,
            "is_critical": index == 1,
            "requires_confirmation": index == 1,
        }
        for index in range(1, 12)
    ]


def overview(records, style="neutral"):

    result = build_protocol_overview(
        14,
        communication_style=style,
        corpus_records=records,
    )

    assert result is not None

    return result


@pytest.mark.parametrize(
    "style",
    ["neutral", *COMMUNICATION_PREFIXES],
)
def test_long_overview_becomes_navigation(records, style):

    result = overview(records, style)

    assert (
        message_units(result["answer"])
        > MAX_ASSISTANT_MESSAGE_UNITS
    )

    original = deepcopy(result)

    with patch(LOADER, return_value=records) as loader:

        formatted = format_assistant_reply(
            result,
            protocol_id=14,
        )

    loader.assert_called_once_with(14)

    assert formatted != LONG_ANSWER

    assert (
        message_units(formatted)
        <= MAX_ASSISTANT_MESSAGE_UNITS
    )

    assert "one topic at a time" in formatted
    assert "exact title" in formatted
    assert "clinical team" in formatted
    assert "complete official preparation instructions" in formatted

    for index, record in enumerate(records, start=1):

        assert f'{index}. {record["step"]}' in formatted

        assert record["instruction"] not in formatted

    assert result == original


def test_short_overview_preserved_without_database_lookup(records):

    short_records = [
        {
            **record,
            "instruction": "Read the synthetic test notice.",
        }
        for record in records
    ]

    result = overview(short_records)

    assert (
        message_units(result["answer"])
        <= MAX_ASSISTANT_MESSAGE_UNITS
    )

    with patch(LOADER) as loader:

        assert format_assistant_reply(
            result,
            protocol_id=14,
        ) == result["answer"]

    loader.assert_not_called()


@pytest.mark.parametrize(
    "protocol_id",
    [None, True, 0, -1, "14"],
)
def test_missing_or_invalid_scope(records, protocol_id):

    result = overview(records)

    with patch(LOADER) as loader:

        assert format_assistant_reply(
            result,
            protocol_id=protocol_id,
        ) == LONG_ANSWER

    loader.assert_not_called()


def test_cross_protocol_scope_rejected(records):

    result = overview(records)

    with patch(LOADER, return_value=records):

        assert format_assistant_reply(
            result,
            protocol_id=12,
        ) == LONG_ANSWER


@pytest.mark.parametrize(
    "change",
    [
        "missing_sources",
        "duplicate_source",
        "foreign_source",
        "modified_title",
        "boolean_step_id",
        "missing_source",
        "changed_answer",
        "clinical_referral",
    ],
)
def test_modified_overview_rejected(records, change):

    result = deepcopy(overview(records))

    if change == "missing_sources":
        result["sources"] = []

    elif change == "duplicate_source":
        result["sources"][1] = result["sources"][0]

    elif change == "foreign_source":
        result["sources"][0]["protocol_id"] = 12

    elif change == "modified_title":
        result["sources"][0]["step"] = "Different title"

    elif change == "boolean_step_id":
        result["sources"][0]["step_id"] = True

    elif change == "missing_source":
        result["sources"].pop()

    elif change == "changed_answer":
        result["answer"] += " Additional unverified content."

    elif change == "clinical_referral":
        result["needs_clinical_team"] = True

    with patch(LOADER, return_value=records):

        assert format_assistant_reply(
            result,
            protocol_id=14,
        ) == LONG_ANSWER


def test_changed_stored_instruction_rejected(records):

    result = overview(records)

    changed = deepcopy(records)

    changed[0]["instruction"] += " Changed stored content."

    with patch(LOADER, return_value=changed):

        assert format_assistant_reply(
            result,
            protocol_id=14,
        ) == LONG_ANSWER


def test_database_failure_retains_safe_fallback(records):

    result = overview(records)

    with patch(
        LOADER,
        side_effect=RuntimeError("Synthetic loader failure"),
    ):

        assert format_assistant_reply(
            result,
            protocol_id=14,
        ) == LONG_ANSWER


def test_long_single_instruction_not_converted(records):

    source = records[0]

    result = {
        "answer": (
            f'Stored instruction - {source["step"]}: '
            + "A" * 5000
        ),
        "sources": [{
            "protocol_id": 14,
            "step_id": source["step_id"],
            "step": source["step"],
        }],
        "needs_clinical_team": False,
    }

    with patch(LOADER) as loader:

        assert format_assistant_reply(
            result,
            protocol_id=14,
        ) == LONG_ANSWER

    loader.assert_not_called()


def test_emergency_response_unchanged():

    from chatbot.ann.multilingual_safety import URGENT_RESPONSE

    with patch(LOADER) as loader:

        assert format_assistant_reply(
            {
                "answer": URGENT_RESPONSE,
                "sources": [],
                "needs_clinical_team": True,
            },
            protocol_id=14,
        ) == URGENT_RESPONSE

    loader.assert_not_called()


def test_all_ambiguous_titles_rejected(records):

    ambiguous = [
        {
            **record,
            "step": "Identical preparation title",
        }
        for record in records
    ]

    result = overview(ambiguous)

    with patch(LOADER, return_value=ambiguous):

        assert format_assistant_reply(
            result,
            protocol_id=14,
        ) == LONG_ANSWER


def test_ambiguous_titles_not_offered(records):

    changed = deepcopy(records)

    changed[0]["step"] = "Ambiguous preparation title"
    changed[1]["step"] = "Ambiguous preparation title"

    result = overview(changed)

    with patch(LOADER, return_value=changed):

        formatted = format_assistant_reply(
            result,
            protocol_id=14,
        )

    assert formatted != LONG_ANSWER

    assert "Ambiguous preparation title" not in formatted

    for record in changed[2:]:

        assert record["step"] in formatted

    assert "complete official preparation instructions" in formatted


def test_navigation_topic_limit_preserved(records):

    expanded = deepcopy(records)

    for index in range(12, 16):

        expanded.append({
            **records[-1],
            "step_id": 9000 + index,
            "step": f"Preparation topic {index}",
            "order": index,
        })

    result = overview(expanded)

    with patch(LOADER, return_value=expanded):

        formatted = format_assistant_reply(
            result,
            protocol_id=14,
        )

    assert formatted != LONG_ANSWER

    assert "12. Preparation topic 12" in formatted

    assert "13. Preparation topic 13" not in formatted

    assert "complete official preparation instructions" in formatted


def test_oversized_navigation_retains_length_fallback(records):

    from notifications import assistant_formatting

    result = overview(records)

    with patch(LOADER, return_value=records):

        original_menu = format_assistant_reply(
            result,
            protocol_id=14,
        )

        assert original_menu != LONG_ANSWER

        reduced_budget = message_units(original_menu) - 1

        with patch.object(
            assistant_formatting,
            "MAX_ASSISTANT_MESSAGE_UNITS",
            reduced_budget,
        ):

            assert format_assistant_reply(
                result,
                protocol_id=14,
            ) == LONG_ANSWER


def test_compact_navigation_exact_unicode_boundary(records):

    from notifications import assistant_formatting

    changed = deepcopy(records)

    changed[0]["step"] += " " + chr(0x1F600)

    result = overview(changed)

    with patch(LOADER, return_value=changed):

        compact = format_assistant_reply(
            result,
            protocol_id=14,
        )

        assert compact != LONG_ANSWER

        units = message_units(compact)

        assert units > len(compact)

        with patch.object(
            assistant_formatting,
            "MAX_ASSISTANT_MESSAGE_UNITS",
            units,
        ):

            assert format_assistant_reply(
                result,
                protocol_id=14,
            ) == compact

        with patch.object(
            assistant_formatting,
            "MAX_ASSISTANT_MESSAGE_UNITS",
            units - 1,
        ):

            assert format_assistant_reply(
                result,
                protocol_id=14,
            ) == LONG_ANSWER


def test_missing_fresh_protocol_records(records):

    result = overview(records)

    with patch(LOADER, return_value=[]):

        assert format_assistant_reply(
            result,
            protocol_id=14,
        ) == LONG_ANSWER


def test_duplicate_fresh_step_ids_rejected(records):

    result = overview(records)

    changed = deepcopy(records)

    changed[1]["step_id"] = changed[0]["step_id"]

    with patch(LOADER, return_value=changed):

        assert format_assistant_reply(
            result,
            protocol_id=14,
        ) == LONG_ANSWER


def test_malformed_fresh_records_rejected(records):

    result = overview(records)

    changed = deepcopy(records)

    changed[0] = None

    with patch(LOADER, return_value=changed):

        assert format_assistant_reply(
            result,
            protocol_id=14,
        ) == LONG_ANSWER
