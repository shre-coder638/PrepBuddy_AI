from unittest.mock import patch

import pytest
from django.test import override_settings

from chatbot.rag import safety_response
from chatbot.ann.multilingual_safety import (
    HINDI_URGENT_TERMS,
    URGENT_RESPONSE,
    multilingual_safety_response,
    prefer_urgent_escalation,
)
from chatbot.ann.pipeline import answer_with_ann
from chatbot.ann.remote_backend import answer_remote_ann


URGENT_QUESTIONS = (
    *HINDI_URGENT_TERMS,
    "seene mein dard",
    "saans nahi aa rahi",
    "saans lene mein dikkat",
)


@pytest.mark.parametrize("question", URGENT_QUESTIONS)
@pytest.mark.parametrize("requires_human", [False, True])
def test_local_urgent_priority(question, requires_human):
    trace = {}

    with patch(
        "chatbot.ann.pipeline.retrieve_e5_steps"
    ) as retrieve:

        result = answer_with_ann(
            question,
            protocol_id=14,
            requires_human=requires_human,
            trace=trace,
        )

    assert result["answer"] == URGENT_RESPONSE
    assert result["needs_clinical_team"] is True
    assert result["sources"] == []
    assert trace["outcome"] == "escalation"

    retrieve.assert_not_called()


@pytest.mark.parametrize("question", URGENT_QUESTIONS)
@pytest.mark.parametrize("requires_human", [False, True])
@override_settings(
    STAGING_MODE=True,
    CHATBOT_BACKEND="remote_ann",
    REMOTE_ANN_URL="https://example.invalid/internal/ann/v2/answer/",
    ANN_SERVICE_TOKEN="synthetic-test-token-not-a-real-secret",
    ANN_RECORD_EXPERIENCES=False,
    WHATSAPP_SEND_ENABLED=False,
    EMAIL_SEND_ENABLED=False,
)
def test_remote_urgent_priority(question, requires_human):

    with (
        patch(
            "chatbot.ann.remote_backend.request_scoped_ann"
        ) as scoped,
        patch(
            "chatbot.ann.remote_backend.request_remote_ann"
        ) as legacy,
    ):
        result = answer_remote_ann(
            question,
            protocol_id=14,
            requires_human=requires_human,
        )

    assert result["answer"] == URGENT_RESPONSE
    assert result["needs_clinical_team"] is True
    assert result["sources"] == []

    scoped.assert_not_called()
    legacy.assert_not_called()


def test_general_escalation_preserved():
    question = "Should I stop taking insulin?"

    general = safety_response(
        question,
        requires_human=True,
    )

    assert general is not None

    result = prefer_urgent_escalation(
        general,
        multilingual_safety_response(question),
    )

    assert result == general


def test_multilingual_clinical_escalation_preserved():
    question = "\u0926\u0935\u093e"

    multilingual = multilingual_safety_response(question)

    assert multilingual is not None
    assert multilingual["needs_clinical_team"] is True

    assert prefer_urgent_escalation(
        None, multilingual
    ) == multilingual


def test_normal_request_not_escalated():
    assert prefer_urgent_escalation(None, None) is None
