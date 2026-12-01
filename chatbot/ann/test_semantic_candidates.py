import pytest

from .semantic_candidates import select_semantic_candidates


def record(step_id, similarity, protocol_id=12, title=None):
    return {
        "protocol_id": protocol_id,
        "protocol": "Test protocol",
        "step_id": step_id,
        "step": title or f"Test step {step_id}",
        "instruction": "Synthetic approved test instruction.",
        "similarity": similarity,
    }


def test_semantic_ranking():
    records = [
        record(1, 0.71),
        record(2, 0.89),
        record(3, 0.82),
    ]

    result = select_semantic_candidates(
        "A natural-language question",
        records,
        protocol_id=12,
        limit=2,
    )

    assert [row["step_id"] for row in result] == [2, 3]


def test_exact_lookup_priority():
    records = [
        record(1, 0.91),
        record(2, 0.70, title="Test Notice"),
    ]

    result = select_semantic_candidates(
        "Repeat Test Notice",
        records,
        protocol_id=12,
        limit=1,
    )

    assert result[0]["step_id"] == 2


def test_cross_protocol_rejected():
    records = [
        record(1, 0.99, protocol_id=14),
        record(2, 0.70),
    ]

    result = select_semantic_candidates(
        "Test question",
        records,
        protocol_id=12,
    )

    assert [row["step_id"] for row in result] == [2]


@pytest.mark.parametrize("score", [
    float("nan"),
    float("inf"),
    1.5,
    True,
    None,
])
def test_invalid_similarity_rejected(score):
    assert select_semantic_candidates(
        "Test question",
        [record(1, score)],
        protocol_id=12,
    ) == []


def test_duplicate_evidence():
    source = record(1, 0.85)

    result = select_semantic_candidates(
        "Test question",
        [source, dict(source)],
        protocol_id=12,
    )

    assert len(result) == 1


def test_conflicting_duplicate_rejected():
    source = record(1, 0.85)

    conflicting = {
        **source,
        "instruction": "Different synthetic instruction.",
    }

    assert select_semantic_candidates(
        "Test question",
        [source, conflicting],
        protocol_id=12,
    ) == []


def test_empty_corpus():
    assert select_semantic_candidates(
        "Test question",
        [],
        protocol_id=12,
    ) == []


@pytest.mark.parametrize("protocol_id", [
    True, None, 0, -1, "12",
])
def test_invalid_protocol(protocol_id):
    with pytest.raises(ValueError):
        select_semantic_candidates(
            "Test question",
            [],
            protocol_id=protocol_id,
        )
