import numpy as np
import pytest

from .semantic_intent import INTENT_EXAMPLES, rank_intents


def fake_encoder(texts, **kwargs):
    vectors = []

    for text in texts:
        if "clothing" in text.lower():
            vectors.append([1.0, 0.0, 0.0])
        else:
            vectors.append([0.0, 1.0, 0.0])

    return np.asarray(vectors)


def test_intent_ranking():
    result = rank_intents(
        ["What clothing is appropriate?"],
        encoder=fake_encoder,
    )[0]

    assert result["intent"] == "instruction_lookup"
    assert result["similarity"] == pytest.approx(1.0)
    assert result["margin"] > 0
    assert len(result["ranked_intents"]) == len(INTENT_EXAMPLES)


def test_batch_classification():
    results = rank_intents(
        ["Clothing requirements", "Other question"],
        encoder=fake_encoder,
    )

    assert len(results) == 2


def test_ambiguous_score_has_zero_margin():
    def tied_encoder(texts, **kwargs):
        return np.ones((len(texts), 3))

    result = rank_intents(
        ["Ambiguous message"],
        encoder=tied_encoder,
    )[0]

    assert result["margin"] == pytest.approx(0)


@pytest.mark.parametrize("questions", [
    [],
    None,
    [" "],
    [None],
    "Not a collection",
])
def test_invalid_questions(questions):
    with pytest.raises(ValueError):
        rank_intents(
            questions,
            encoder=fake_encoder,
        )


def test_invalid_embeddings():
    def invalid_encoder(texts, **kwargs):
        return np.full((len(texts), 3), float("nan"))

    with pytest.raises(ValueError):
        rank_intents(
            ["Test question"],
            encoder=invalid_encoder,
        )


def test_zero_embeddings():
    def zero_encoder(texts, **kwargs):
        return np.zeros((len(texts), 3))

    with pytest.raises(ValueError):
        rank_intents(
            ["Test question"],
            encoder=zero_encoder,
        )
