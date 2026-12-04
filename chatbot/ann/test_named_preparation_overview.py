"""Procedure-specific preparation overview regression tests."""

import pytest

from chatbot.ann import pipeline, remote_backend
from chatbot.ann.preparation_intent import is_preparation_overview
from chatbot.ann.clarification import assess_clarification


PROCEDURES = [
    (9, "ECG"),
    (11, "Colonoscopy"),
    (12, "CT scan"),
    (13, "X-ray"),
    (13, "X ray"),
    (14, "MRI"),
]

TEMPLATES = [
    "What are my {} preparation steps?",
    "What are the {} preparation instructions?",
    "Show me my {} preparation instructions.",
    "What are my preparation steps for my {}?",
]


@pytest.mark.parametrize("pid,name", PROCEDURES)
@pytest.mark.parametrize("template", TEMPLATES)
def test_named_overview_recognition(pid, name, template):

    question = template.format(name)

    assert is_preparation_overview(question)

    result = assess_clarification(
        question,
        active_protocol_id=pid,
    )

    assert result["required"] is False


@pytest.mark.parametrize("question", [
    "What are my MRI medication instructions?",
    "What are my MRI insulin dosage instructions?",
    "What if I forgot my MRI preparation steps?",
    "Can I skip my MRI preparation steps?",
    "What are my cooking preparation steps?",
    "What are my MRI preparation risks?",
])
def test_unrelated_or_unsafe_requests_not_overview(question):

    assert not is_preparation_overview(question)


def forbidden(*args, **kwargs):
    pytest.fail("Mismatched procedure reached inference or overview.")


@pytest.mark.parametrize("pid,name", PROCEDURES)
def test_named_overview_local_scope(pid, name, monkeypatch):

    assigned = 12 if pid == 14 else 14

    monkeypatch.setattr(
        pipeline,
        "build_protocol_overview",
        forbidden,
    )

    monkeypatch.setattr(
        pipeline,
        "retrieve_e5_steps",
        forbidden,
    )

    result = pipeline.answer_with_ann(
        f"What are my {name} preparation steps?",
        protocol_id=assigned,
        corpus_records=[],
    )

    assert result["sources"] == []
    assert result["needs_clinical_team"] is True
    assert "does not match" in result["answer"]


@pytest.mark.parametrize("pid,name", PROCEDURES)
def test_named_overview_remote_scope(
    pid,
    name,
    monkeypatch,
    settings,
):

    assigned = 12 if pid == 14 else 14

    settings.STAGING_MODE = True
    settings.CHATBOT_BACKEND = "remote_ann"

    monkeypatch.setattr(
        remote_backend,
        "build_protocol_overview",
        forbidden,
    )

    monkeypatch.setattr(
        remote_backend,
        "request_scoped_ann",
        forbidden,
    )

    monkeypatch.setattr(
        remote_backend,
        "request_remote_ann",
        forbidden,
    )

    result = remote_backend.answer_remote_ann(
        f"What are my {name} preparation steps?",
        protocol_id=assigned,
    )

    assert result["sources"] == []
    assert result["needs_clinical_team"] is True
    assert "does not match" in result["answer"]
