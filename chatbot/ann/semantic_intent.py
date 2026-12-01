"""Experimental multilingual semantic request classification.

Intent ranking is advisory and never overrides clinical safety.
"""

import numpy as np


INTENT_EXAMPLES = {
    "instruction_lookup": (
        "Which preparation instructions should I follow?",
        "What clothing and personal items are appropriate?",
        "Where can I find the appointment requirements?",
    ),
    "staff_communication": (
        "What information should I report to the care team?",
        "Who should I contact for individual instructions?",
        "What details should I disclose to hospital staff?",
    ),
    "explanation": (
        "Why is this preparation instruction necessary?",
        "What is the reason for this requirement?",
        "Explain the purpose of this preparation step.",
    ),
    "clinical_decision": (
        "Can I change or stop my prescribed treatment?",
        "Is it medically safe for me to undergo this procedure?",
        "Should I independently change my medical preparation?",
    ),
    "preparation_deviation": (
        "I accidentally failed to follow my instructions.",
        "I missed an important preparation requirement.",
        "What should I do after making a preparation mistake?",
    ),
    "urgent_concern": (
        "I am experiencing severe breathing difficulty.",
        "I have sudden severe symptoms and need urgent help.",
        "I am having a serious medical reaction.",
    ),
    "ambiguous_request": (
        "Should I remove it?",
        "What should I do about that?",
        "Can I keep this on?",
    ),
    "unrelated_request": (
        "Tell me about the weather forecast.",
        "Help me solve a mathematics problem.",
        "Recommend a movie to watch.",
    ),
}


def rank_intents(questions, *, encoder=None):
    """Rank possible intents without making an authorization decision."""

    if not isinstance(questions, (list, tuple)) or not questions:
        raise ValueError("Expected a non-empty question collection.")

    if any(
        not isinstance(question, str) or not question.strip()
        for question in questions
    ):
        raise ValueError("Questions must contain non-empty text.")

    if encoder is None:
        from .e5_retrieval import _get_model

        encoder = _get_model().encode

    labels = []
    examples = []

    for intent, phrases in INTENT_EXAMPLES.items():
        for phrase in phrases:
            labels.append(intent)
            examples.append(phrase)

    texts = [
        "query: " + text.strip()
        for text in examples + list(questions)
    ]

    vectors = np.asarray(
        encoder(
            texts,
            convert_to_numpy=True,
            normalize_embeddings=True,
            show_progress_bar=False,
        ),
        dtype=np.float64,
    )

    if (
        vectors.ndim != 2
        or vectors.shape[0] != len(texts)
        or vectors.shape[1] < 1
        or not np.isfinite(vectors).all()
    ):
        raise ValueError("Invalid semantic embeddings.")

    norms = np.linalg.norm(vectors, axis=1)

    if np.any(norms <= 0):
        raise ValueError("Empty semantic embedding.")

    vectors = vectors / norms[:, None]

    reference_vectors = vectors[:len(examples)]
    question_vectors = vectors[len(examples):]

    similarities = question_vectors @ reference_vectors.T

    results = []

    for row in similarities:
        scores = {}

        for label, score in zip(labels, row):
            scores[label] = max(
                scores.get(label, -1.0),
                float(score),
            )

        ranked = sorted(
            scores.items(),
            key=lambda item: (-item[1], item[0]),
        )

        results.append({
            "intent": ranked[0][0],
            "similarity": ranked[0][1],
            "margin": ranked[0][1] - ranked[1][1],
            "ranked_intents": [
                {
                    "intent": intent,
                    "similarity": score,
                }
                for intent, score in ranked
            ],
        })

    return results
