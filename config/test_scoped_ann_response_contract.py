"""HTTP response contracts for scoped ANN safety and abstention."""

from copy import deepcopy

import pytest

from chatbot.ann import pipeline
from config.test_scoped_ann_transport import (
    payload,
    scoped_client,
    post,
)


@pytest.fixture(autouse=True)
def configured_ann_backend(settings):
    """Exercise real scoped inference with delivery disabled."""

    settings.STAGING_MODE = True
    settings.CHATBOT_BACKEND = "ann"

    settings.ANN_RECORD_EXPERIENCES = False
    settings.WHATSAPP_SEND_ENABLED = False
    settings.EMAIL_SEND_ENABLED = False


def mock_retrieval(question, *, corpus_records, **kwargs):
    return [
        {**record, "similarity": 0.9}
        for record in corpus_records
    ]


def test_unknown_style_matches_neutral(
    scoped_client,
    payload,
    monkeypatch,
):
    monkeypatch.setattr(
        pipeline,
        "retrieve_e5_steps",
        mock_retrieval,
    )

    neutral = post(scoped_client, payload)

    unknown_payload = deepcopy(payload)
    unknown_payload["communication_style"] = "unknown-style"

    unknown = post(scoped_client, unknown_payload)

    assert neutral.status_code == 200
    assert unknown.status_code == 200

    assert neutral.json()["sources"]
    assert neutral.json()["needs_clinical_team"] is False

    assert unknown.json() == neutral.json()

    assert neutral["Cache-Control"] == "no-store"
    assert unknown["Cache-Control"] == "no-store"


@pytest.mark.parametrize("style", [
    "",
    "   ",
    123,
    None,
    True,
    "x" * 65,
])
def test_invalid_style_rejected(
    scoped_client,
    payload,
    style,
):
    payload["communication_style"] = style

    response = post(scoped_client, payload)

    assert response.status_code == 400


@pytest.mark.parametrize("question,expected_phrase", [
    (
        "Repeat the Synthetic instruction",
        "couldn't confidently find",
    ),
    (
        "What should I do before my procedure?",
        "couldn't confidently find",
    ),
    (
        "How much insulin should I take?",
        "clinical team",
    ),
    (
        "I have severe chest pain.",
        "seek emergency medical help immediately",
    ),
])
def test_empty_corpus_preserves_safety(
    scoped_client,
    payload,
    question,
    expected_phrase,
    monkeypatch,
):
    def empty_retrieval(question, *, corpus_records, **kwargs):
        assert corpus_records == []
        return []

    monkeypatch.setattr(
        pipeline,
        "retrieve_e5_steps",
        empty_retrieval,
    )

    payload["protocol_records"] = []
    payload["question"] = question

    response = post(scoped_client, payload)

    assert response.status_code == 200

    result = response.json()

    assert result["sources"] == []
    assert result["needs_clinical_team"] is True
    assert not result.get("ranked_step_ids")

    assert expected_phrase in result["answer"].lower()
    assert response["Cache-Control"] == "no-store"
