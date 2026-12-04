"""Integration tests for safe exact-title navigation."""

from copy import deepcopy

import pytest

from chatbot.ann import pipeline, remote_backend
from chatbot.ann.backend import fallback
from chatbot.ann.protocol_records import build_retrieval_corpus
from chatbot.ann.test_title_navigation import make_records


QUESTION = "Complete MRI Safety Screening"
COMMAND = "Repeat Complete MRI Safety Screening"


def mock_retrieval(question, *, corpus_records, **kwargs):
    return [
        {**record, "similarity": 0.9}
        for record in corpus_records
    ]


def test_local_pipeline_resolves_exact_title(monkeypatch):
    records = make_records()

    monkeypatch.setattr(
        pipeline,
        "retrieve_e5_steps",
        mock_retrieval,
    )

    trace = {}

    result = pipeline.answer_with_ann(
        QUESTION,
        protocol_id=14,
        corpus_records=build_retrieval_corpus(records),
        trace=trace,
    )

    assert result["needs_clinical_team"] is False
    assert trace["outcome"] == "grounded"

    assert [
        source["step_id"]
        for source in result["sources"]
    ] == [75]

    assert records[0]["instruction"] in result["answer"]


def test_duplicate_title_does_not_authorize_answer(monkeypatch):
    records = make_records()

    duplicate = deepcopy(records[0])
    duplicate["step_id"] = 999

    records.append(duplicate)

    monkeypatch.setattr(
        pipeline,
        "retrieve_e5_steps",
        mock_retrieval,
    )

    result = pipeline.answer_with_ann(
        QUESTION,
        protocol_id=14,
        corpus_records=build_retrieval_corpus(records),
    )

    assert result == fallback()


@pytest.mark.parametrize("question", [
    "How much insulin should I take?",
    "I have severe chest pain.",
])
def test_safety_precedes_title_resolution(
    question,
    monkeypatch,
):
    def forbidden(*args, **kwargs):
        pytest.fail("Clinical safety request reached retrieval.")

    monkeypatch.setattr(
        pipeline,
        "retrieve_e5_steps",
        forbidden,
    )

    result = pipeline.answer_with_ann(
        question,
        protocol_id=14,
        corpus_records=build_retrieval_corpus(make_records()),
    )

    assert result["needs_clinical_team"] is True
    assert result["sources"] == []


def test_remote_backend_uses_authorized_title_lookup(
    monkeypatch,
    settings,
):
    settings.STAGING_MODE = True
    settings.CHATBOT_BACKEND = "remote_ann"
    settings.REMOTE_ANN_URL = (
        "https://example.com/internal/ann/v2/answer/"
    )
    settings.ANN_SERVICE_TOKEN = "A" * 48

    records = make_records()
    captured = {}

    monkeypatch.setattr(
        remote_backend,
        "load_protocol_records",
        lambda protocol_id: deepcopy(records),
    )

    monkeypatch.setattr(
        pipeline,
        "retrieve_e5_steps",
        mock_retrieval,
    )

    def scoped_request(**kwargs):
        captured["question"] = kwargs["question"]

        assert kwargs["protocol_id"] == 14

        return pipeline.answer_with_ann(
            kwargs["question"],
            protocol_id=14,
            corpus_records=build_retrieval_corpus(
                kwargs["protocol_records"]
            ),
        )

    monkeypatch.setattr(
        remote_backend,
        "request_scoped_ann",
        scoped_request,
    )

    result = remote_backend.answer_remote_ann(
        QUESTION,
        protocol_id=14,
    )

    assert captured["question"] == COMMAND
    assert result["needs_clinical_team"] is False

    assert [
        source["step_id"]
        for source in result["sources"]
    ] == [75]

    assert records[0]["instruction"] in result["answer"]
