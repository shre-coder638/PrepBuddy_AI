"""Scoped semantic guidance transport regression tests."""

from copy import deepcopy

import pytest

from chatbot.ann import remote_backend
from chatbot.ann.backend import answer_configured_ann, fallback
from chatbot.ann.remote_protocol import invoke_scoped_ann
from chatbot.ann.protocol_records import build_retrieval_corpus
from chatbot.ann.reviewed_preparation import REVIEWED_TOPICS
from chatbot.ann.multilingual_safety import URGENT_RESPONSE


QUESTION = "At what point should I stop eating before my CT scan?"
HEADING = "These preparation topics might help:"


def make_record():
    topic = REVIEWED_TOPICS[(12, 55)]

    return {
        "protocol_id": 12,
        "protocol": "CT Scan",
        "protocol_description": "",
        "step_id": 55,
        "step": topic["title"],
        "instruction": topic["instruction"],
        "minutes_before_procedure": 60,
        "order": 1,
        "is_critical": False,
        "requires_confirmation": True,
    }


@pytest.fixture
def local_ann(settings, monkeypatch):
    settings.CHATBOT_BACKEND = "ann"
    settings.ANN_RECORD_EXPERIENCES = False

    def retrieve(question, *, corpus_records, **kwargs):
        return [
            {**record, "similarity": 0.9}
            for record in corpus_records
        ]

    monkeypatch.setattr(
        "chatbot.ann.pipeline.retrieve_e5_steps",
        retrieve,
    )


def test_scoped_abstention_returns_ranked_ids(local_ann):
    result = invoke_scoped_ann(
        question=QUESTION,
        protocol_id=12,
        protocol_records=[make_record()],
    )

    assert result == {
        **fallback(),
        "ranked_step_ids": [55],
    }


def test_existing_backend_contract_unchanged(local_ann):
    result = answer_configured_ann(
        QUESTION,
        protocol_id=12,
        corpus_records=build_retrieval_corpus(
            [make_record()]
        ),
    )

    assert result == fallback()


def test_grounded_answer_has_no_ranking_metadata(local_ann):
    result = invoke_scoped_ann(
        question="Does every CT scan require fasting?",
        protocol_id=12,
        protocol_records=[make_record()],
    )

    assert result["needs_clinical_team"] is False
    assert result["sources"][0]["step_id"] == 55
    assert "ranked_step_ids" not in result


def test_emergency_has_no_ranking_metadata(
    local_ann, monkeypatch
):
    def forbidden(*args, **kwargs):
        pytest.fail("Emergency reached retrieval")

    monkeypatch.setattr(
        "chatbot.ann.pipeline.retrieve_e5_steps",
        forbidden,
    )

    result = invoke_scoped_ann(
        question="I have severe chest pain. Should I keep fasting?",
        protocol_id=12,
        protocol_records=[make_record()],
    )

    assert result["answer"] == URGENT_RESPONSE
    assert result["sources"] == []
    assert "ranked_step_ids" not in result


@pytest.fixture
def remote_ann(settings, monkeypatch):
    settings.STAGING_MODE = True
    settings.CHATBOT_BACKEND = "remote_ann"
    settings.REMOTE_ANN_URL = (
        "https://example.com/internal/ann/v2/answer/"
    )
    settings.ANN_SERVICE_TOKEN = "A" * 48

    monkeypatch.setattr(
        remote_backend,
        "load_protocol_records",
        lambda protocol_id: [make_record()],
    )

    def configure_response(result):
        monkeypatch.setattr(
            remote_backend,
            "request_scoped_ann",
            lambda **kwargs: deepcopy(result),
        )

    return configure_response


def test_django_reconstructs_ranked_guidance(remote_ann):
    remote_ann({
        **fallback(),
        "ranked_step_ids": [55],
    })

    result = remote_backend.answer_remote_ann(
        QUESTION,
        protocol_id=12,
    )

    assert HEADING in result["answer"]
    assert "Repeat " + make_record()["step"] in result["answer"]
    assert make_record()["instruction"] not in result["answer"]
    assert result["sources"] == []
    assert result["needs_clinical_team"] is True
    assert "ranked_step_ids" not in result


def test_old_remote_response_remains_supported(remote_ann):
    remote_ann(fallback())

    result = remote_backend.answer_remote_ann(
        QUESTION,
        protocol_id=12,
    )

    assert HEADING not in result["answer"]
    assert result["sources"] == []


@pytest.mark.parametrize("ranked", [
    None,
    [],
    [55, 55],
    [True],
    ["55"],
    [99999],
    [55, 56, 57, 58],
])
def test_invalid_remote_rankings_rejected(
    remote_ann, ranked
):
    remote_ann({
        **fallback(),
        "ranked_step_ids": ranked,
    })

    result = remote_backend.answer_remote_ann(
        QUESTION,
        protocol_id=12,
    )

    assert HEADING not in result["answer"]
    assert result["sources"] == []


def test_untrusted_remote_text_not_displayed(remote_ann):
    remote_ann({
        **fallback(),
        "answer": "UNTRUSTED REMOTE TEXT",
        "ranked_step_ids": [55],
    })

    result = remote_backend.answer_remote_ann(
        QUESTION,
        protocol_id=12,
    )

    assert "UNTRUSTED REMOTE TEXT" not in result["answer"]
    assert HEADING not in result["answer"]


def test_changed_protocol_rejects_ranked_guidance(
    remote_ann, monkeypatch
):
    remote_ann({
        **fallback(),
        "ranked_step_ids": [55],
    })

    original = make_record()
    changed = make_record()
    changed["instruction"] += " Modified."

    snapshots = iter([[original], [changed]])

    monkeypatch.setattr(
        remote_backend,
        "load_protocol_records",
        lambda protocol_id: next(snapshots),
    )

    result = remote_backend.answer_remote_ann(
        QUESTION,
        protocol_id=12,
    )

    assert result == fallback()


def test_remote_emergency_never_requests_inference(
    remote_ann, monkeypatch
):
    def forbidden(**kwargs):
        pytest.fail("Emergency reached remote inference")

    monkeypatch.setattr(
        remote_backend,
        "request_scoped_ann",
        forbidden,
    )

    result = remote_backend.answer_remote_ann(
        "I have severe chest pain. Should I keep fasting?",
        protocol_id=12,
    )

    assert result["answer"] == URGENT_RESPONSE
    assert result["sources"] == []
