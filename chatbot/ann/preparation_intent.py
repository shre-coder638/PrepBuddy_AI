"""Detect explicit requests for a general preparation overview."""

from __future__ import annotations

import re


OVERVIEW_PATTERNS = (
    r"what should i do to prepare for my procedure",
    r"what should i do before my procedure",

    # Conversational preparation overview requests.
    r"what do i need to do before my procedure",
    r"what do i have to do before my procedure",
    r"what do i need to do to prepare for my procedure",
    r"what preparations do i need to make",
    r"how do i need to prepare for my procedure",
    r"what preparation is required for my procedure",
    r"what preparation do i need before my procedure",

    # Bounded procedure-specific overview requests.
    r"how (?:should|do|can) i prepare for (?:my |the |an? )?(?:mri(?: scan)?|ct(?: scan)?|ecg|x[- ]ray|colonoscopy)",
    r"what (?:should i|do i need to) do before (?:my |the |an? )?(?:mri(?: scan)?|ct(?: scan)?|ecg|x[- ]ray|colonoscopy)",

    # General Hinglish preparation requests.
    r"(?:mujhe )?(?:kya|kaise) (?:taiyari|tayari) karni hai",
    r"(?:mujhe )?(?:taiyari|tayari) kaise karni hai",
    r"(?:mri(?: scan)?|ct(?: scan)?|ecg|x[- ]ray|colonoscopy|procedure|test|scan) se pehle kya (?:taiyari|tayari) karni hai",

    # General Hindi requests, using ASCII-safe Unicode escapes.
    r"\u092e\u0941\u091d\u0947 \u0924\u0948\u092f\u093e\u0930\u0940 \u0915\u0948\u0938\u0947 \u0915\u0930\u0928\u0940 \u0939\u0948",

    r"how should i prepare for my procedure",
    r"how do i prepare for my procedure",
    r"how can i prepare for my procedure",
    r"what are my preparation steps",

    # Procedure-specific requests for stored preparation overviews.
    r"what are (?:my|the) (?:mri(?: scan)?|ct(?: scan)?|ecg|x[- ]ray|colonoscopy) preparation (?:steps|instructions)",
    r"show me (?:my|the) (?:mri(?: scan)?|ct(?: scan)?|ecg|x[- ]ray|colonoscopy) preparation (?:steps|instructions)",
    r"what are (?:my|the) preparation (?:steps|instructions) for (?:my |the |an? )?(?:mri(?: scan)?|ct(?: scan)?|ecg|x[- ]ray|colonoscopy)",
    r"show me my preparation instructions",
    r"show me my preparation steps",
    r"give me my preparation instructions",
    r"what are my preparation instructions",
    r"how should i prepare",
    r"how do i prepare",
    r"preparation instructions",
    r"preparation steps",

    # Hinglish
    r"procedure se pehle kya karna chahiye",
    r"test se pehle kya karna chahiye",
    r"scan se pehle kya karna chahiye",
    r"taiyari kaise karun",
    r"tayari kaise karun",
    r"mujhe kya taiyari karni chahiye",

    # Hindi: ASCII-safe Unicode escapes.
    r"\u092e\u0941\u091d\u0947 \u0915\u094d\u092f\u093e \u0924\u0948\u092f\u093e\u0930\u0940 \u0915\u0930\u0928\u0940 \u091a\u093e\u0939\u093f\u090f",
    r"\u0924\u0948\u092f\u093e\u0930\u0940 \u0915\u0948\u0938\u0947 \u0915\u0930\u0942\u0902",
)

COMPILED_PATTERNS = tuple(
    re.compile(pattern, re.IGNORECASE)
    for pattern in OVERVIEW_PATTERNS
)


def is_preparation_overview(question: str) -> bool:
    """Recognize explicit general preparation requests."""
    if not isinstance(question, str):
        raise TypeError("question must be a string")

    normalized = " ".join(question.casefold().split())
    normalized = normalized.rstrip("?.!").strip()

    if not normalized:
        return False

    return any(
        pattern.fullmatch(normalized)
        for pattern in COMPILED_PATTERNS
    )
