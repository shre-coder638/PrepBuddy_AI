"""Evidence-preserving conversational formatting tests."""

import pytest

from chatbot.ann.reviewed_preparation import REVIEWED_TOPICS
from chatbot.response_generator import apply_communication_style

from notifications.assistant_formatting import (
    format_assistant_reply,
    format_reviewed_instruction,
)


@pytest.mark.parametrize("scope", list(REVIEWED_TOPICS))
@pytest.mark.parametrize("style", [
    "neutral",
    "anxious",
    "confused",
])
def test_complete_reviewed_instruction_preserved(scope, style):

    pid, sid = scope
    topic = REVIEWED_TOPICS[scope]

    instruction = topic["instruction"]
    title = topic["title"]

    answer = apply_communication_style(
        f"Stored instruction - {title}: {instruction}",
        style,
    )

    result = format_assistant_reply({
        "answer": answer,
        "sources": [{
            "protocol_id": pid,
            "step_id": sid,
            "step": title,
        }],
        "needs_clinical_team": False,
    })

    body = result.split(f"{title}\n\n", 1)[1]

    # All words, punctuation and ordering must remain intact.
    assert body.split() == instruction.split()

    assert "\n\n" in body

    if style == "confused":
        assert result.startswith(
            "I understand these instructions can be confusing."
        )

    elif style == "anxious":
        assert result.startswith(
            "It's understandable to feel worried."
        )


def test_unreviewed_instruction_not_reformatted():

    text = "First sentence. Second sentence. Third sentence."

    assert format_reviewed_instruction(
        text,
        {
            "protocol_id": 999,
            "step_id": 999,
            "step": "Unreviewed instruction",
        },
    ) == text


def test_modified_instruction_not_reformatted():

    topic = REVIEWED_TOPICS[(12, 55)]

    text = topic["instruction"] + " Additional text."

    assert format_reviewed_instruction(
        text,
        {
            "protocol_id": 12,
            "step_id": 55,
            "step": topic["title"],
        },
    ) == text


def test_emergency_response_unchanged():

    from chatbot.ann.multilingual_safety import URGENT_RESPONSE

    assert format_assistant_reply({
        "answer": URGENT_RESPONSE,
        "sources": [],
        "needs_clinical_team": True,
    }) == URGENT_RESPONSE
