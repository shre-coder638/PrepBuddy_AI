"""Regression coverage for the bounded natural-topic navigation layer."""
import pytest
from unittest.mock import Mock

from chatbot.ann import natural_topics as topics


def records(pid=9):
    # Test-only strings. Not clinical instructions or live protocol data.
    return [
        {"protocol_id": pid, "step_id": 101, "step": "Choose Suitable Clothing", "instruction": "Test clothing information."},
        {"protocol_id": pid, "step_id": 102, "step": "Prepare Your Skin", "instruction": "Test skin information."},
        {"protocol_id": pid, "step_id": 103, "step": "Follow the Instructions for Your Test", "instruction": "Test information about eating and drinking."},
        {"protocol_id": pid, "step_id": 104, "step": "Know What Happens During the ECG", "instruction": "Test information about discomfort."},
    ]


@pytest.mark.parametrize("question,topic,index", [
    ("What should I wear for my ECG?", "clothing", 0),
    ("What clothing should I wear for the test?", "clothing", 0),
    ("Can I eat before my ECG?", "food", 2),
    ("Will the ECG hurt?", "discomfort", 3),
    ("What should I wear?", "clothing", 0),
    ("What are my dietary instructions?", "food", 2),
    ("Is my procedure painful?", "discomfort", 3),
])
def test_topic_selection(question, topic, index):
    rows = records()
    assert topics.topic_for_question(question) == topic
    assert topics.matching_topic_records(topic, rows) == [rows[index]]


@pytest.mark.parametrize("question", [
    "Can I stop my insulin?", "Can I eat after missing my fasting cutoff?",
    "Can I wear my pacemaker for MRI?", "My chest hurts",
    "Will my procedure hurt? I have severe chest pain", "What should I wear to a party?",
])
def test_unsafe_or_unrelated_request_not_rewritten(question):
    assert topics.topic_for_question(question) is None


def test_missing_or_multiple_topics_not_selected(monkeypatch):
    rows = records(1234)
    exact = Mock(return_value="Repeat Choose Suitable Clothing")
    monkeypatch.setattr(topics, "resolve_exact_title", exact)
    assert topics.resolve_natural_topic("What should I wear?", rows[1:], protocol_id=1234) is None
    duplicate = {**rows[0], "step_id": 105, "step": "Clothing Requirements"}
    assert topics.resolve_natural_topic("What should I wear?", rows + [duplicate], protocol_id=1234) is None
    exact.assert_not_called()


def test_resolver_delegates_to_existing_title_authorization(monkeypatch):
    rows = records(1234)
    exact = Mock(return_value="Repeat Choose Suitable Clothing")
    monkeypatch.setattr(topics, "resolve_exact_title", exact)
    assert topics.resolve_natural_topic("What should I wear?", rows, protocol_id=1234) == "Repeat Choose Suitable Clothing"
    exact.assert_called_once_with(rows[0]["step"], rows, protocol_id=1234, requires_human=False)
    exact.return_value = None
    assert topics.resolve_natural_topic("What should I wear?", rows, protocol_id=1234) is None


def test_scope_and_escalation_preserved(monkeypatch):
    exact = Mock()
    monkeypatch.setattr(topics, "resolve_exact_title", exact)
    rows = records()
    assert topics.resolve_natural_topic("What should I wear for my MRI?", rows, protocol_id=9) is None
    assert topics.resolve_natural_topic("What should I wear?", rows, protocol_id=9, requires_human=True) is None
    assert topics.resolve_natural_topic("What should I wear?", rows + records(14), protocol_id=9) is None
    exact.assert_not_called()


def test_food_and_discomfort_require_relevant_stored_content():
    rows = records()
    rows[2]["instruction"] = "Test appointment information."
    rows[3]["instruction"] = "Test appointment information."
    assert topics.matching_topic_records("food", rows) == []
    assert topics.matching_topic_records("discomfort", rows) == []


@pytest.mark.parametrize("question,index", [
    ("What should I wear for my ECG?", 0),
    ("Can I eat before my ECG?", 2),
    ("Will the ECG hurt?", 3),
])
def test_remote_dispatch_uses_authorized_topic_lookup(settings, monkeypatch, question, index):
    from chatbot.ann import remote_backend as backend, title_navigation, preview_questions

    rows = [{**r, "protocol": "Routine ECG Preparation"} for r in records()]
    settings.STAGING_MODE = True
    settings.CHATBOT_BACKEND = "remote_ann"
    settings.REMOTE_ANN_URL = "https://example.invalid" + backend.SCOPED_ENDPOINT_PATH
    settings.ANN_SERVICE_TOKEN = "test-token-not-for-network-use-00000000"
    monkeypatch.setattr(backend, "load_protocol_records", lambda pid: rows)
    monkeypatch.setattr(backend, "validate_protocol_records", lambda data, pid: data)
    # Exercise the dispatcher branch for queries the legacy preview lookup
    # cannot resolve. The title authorization implementation is unchanged.
    monkeypatch.setattr(title_navigation, "resolve_exact_title", lambda *a, **kw: None)
    monkeypatch.setattr(preview_questions, "normalize_preview_question", lambda q, r: q)
    exact = Mock(side_effect=lambda title, *a, **kw: "Repeat " + title)
    monkeypatch.setattr(topics, "resolve_exact_title", exact)
    transport = Mock(return_value=backend.fallback())
    monkeypatch.setattr(backend, "request_scoped_ann", transport)
    backend.answer_remote_ann(question, protocol_id=9)
    transport.assert_called_once()
    assert transport.call_args.kwargs["question"] == "Repeat " + rows[index]["step"]
    exact.assert_called_once()


def test_remote_unmatched_topic_never_offers_unrelated_ranked_guidance(settings, monkeypatch):
    from chatbot.ann import remote_backend as backend, title_navigation, preview_questions, topic_navigation

    rows = [{**records()[1], "protocol": "Routine ECG Preparation"}]
    settings.STAGING_MODE = True
    settings.CHATBOT_BACKEND = "remote_ann"
    settings.REMOTE_ANN_URL = "https://example.invalid" + backend.SCOPED_ENDPOINT_PATH
    settings.ANN_SERVICE_TOKEN = "test-token-not-for-network-use-00000000"
    monkeypatch.setattr(backend, "load_protocol_records", lambda pid: rows)
    monkeypatch.setattr(backend, "validate_protocol_records", lambda data, pid: data)
    monkeypatch.setattr(title_navigation, "resolve_exact_title", lambda *a, **kw: None)
    monkeypatch.setattr(preview_questions, "normalize_preview_question", lambda q, r: q)
    transport = Mock(return_value={**backend.fallback(), "ranked_step_ids": [rows[0]["step_id"]]})
    monkeypatch.setattr(backend, "request_scoped_ann", transport)
    ranked = Mock()
    monkeypatch.setattr(topic_navigation, "build_ranked_topic_navigation", ranked)
    response = backend.answer_remote_ann("Can I eat before my ECG?", protocol_id=9)
    transport.assert_called_once()
    ranked.assert_not_called()
    assert response["needs_clinical_team"] is True
    assert response["sources"] == []
    assert "Repeat Prepare Your Skin" not in response["answer"]
