"""Bounded multilingual authorization of preparation topics."""

import re
from .appointment_context import strip_appointment_context
import unicodedata

from .evidence import is_valid_stored_evidence
from .explicit_lookup import is_exact_instruction_lookup
from .preview_questions import normalize_preview_question


TOPIC_REQUESTS = {
    "What should I wear?": (
        r"what (?:should|can) i wear",
        r"what (?:clothes|clothing) should i wear",
        r"how should i dress",
        r"what are (?:my|the) clothing instructions",
        r"(?:मुझे )?कौन से कपड़े पहनने चाहिए",
        r"(?:मुझे )?क्या पहनना चाहिए",
        r"किस तरह के कपड़े पहनने चाहिए",
        r"(?:mujhe )?(?:kya|kaise|kaun se) kapde pehanne chahiye",
        r"(?:mujhe )?kya pehenna chahiye",
    ),
    "What should I bring?": (
        r"what should i (?:bring|carry)",
        r"what (?:documents|papers) should i bring",
        r"which documents do i need",
        r"what documents do i need",
        r"(?:मुझे )?कौन से दस्तावेज़ लाने चाहिए",
        r"(?:मुझे )?क्या लेकर आना चाहिए",
        r"(?:mujhe )?kaun se (?:documents|papers) lane chahiye",
        r"(?:mujhe )?kya lekar aana chahiye",
    ),
    "When should I arrive?": (
        r"when should i arrive",
        r"what time should i arrive",
        r"when should i check in",
        r"(?:मुझे )?कब पहुँचना चाहिए",
        r"(?:मुझे )?कितने बजे आना चाहिए",
        r"(?:mujhe )?kab (?:aana|pahunchna) chahiye",
        r"(?:mujhe )?kitne baje aana chahiye",
    ),
    "What happens during my procedure?": (
        r"what happens during (?:my|the) (?:procedure|scan|test)",
        r"what should i expect during (?:my|the) (?:procedure|scan|test)",
        r"(?:जाँच|स्कैन|टेस्ट) के दौरान क्या होता है",
        r"(?:test|scan|procedure) ke dauran kya hota hai",
        r"(?:test|scan|procedure) mein kya hoga",
    ),
}


CT_CLOTHING_TITLE = (
    "Choose Suitable Clothing and Remove Metal Items"
)

CT_CLOTHING_INSTRUCTION = (
    "Wear comfortable clothing that is easy to change if needed. "
    "Where possible, leave jewellery and valuables at home. "
    "You may be asked to remove jewellery, belts, hairpins, "
    "glasses, or clothing with metal near the area being scanned. "
    "Follow staff instructions and ask for help if you cannot "
    "remove an item safely."
)


CT_CLOTHING_REQUESTS = (
    r"(?:should i|is it better to) (?:choose|wear) "
    r"(?:clothes|clothing) without metal "
    r"(?:buttons|zips|fasteners|components)",

    r"are (?:clothes|clothing) with metal "
    r"(?:buttons|zips|fasteners|components) suitable",

    r"क्या धातु वाली (?:ज़िप|जिप|बटन) के बिना "
    r"कपड़े पहनना बेहतर होगा",

    r"kya metal (?:zip|buttons|fasteners) wale "
    r"(?:kapde|clothes) avoid karne chahiye",
)


def normalize_question(question):
    normalized = unicodedata.normalize(
        "NFKC", question
    ).casefold()

    normalized = " ".join(normalized.split())

    return normalized.rstrip("?.!।").strip()


def authorize_reviewed_topic(
    question,
    record,
    *,
    protocol_id,
):
    """Authorize only bounded requests for approved stored topics."""

    if not isinstance(question, str) or not question.strip():
        return False

    if not is_valid_stored_evidence(record, protocol_id):
        return False

    normalized = normalize_question(question)

    normalized = strip_appointment_context(
        normalized,
        protocol_id=protocol_id,
    )

    for canonical, patterns in TOPIC_REQUESTS.items():

        if not any(
            re.fullmatch(pattern, normalized)
            for pattern in patterns
        ):
            continue

        lookup = normalize_preview_question(
            canonical,
            [record],
        )

        return (
            lookup != canonical
            and is_exact_instruction_lookup(lookup, record)
        )

    # More specific questions require verified source wording.
    if (
        protocol_id == 12
        and record["step_id"] == 57
        and record["step"] == CT_CLOTHING_TITLE
        and record["instruction"].strip() == CT_CLOTHING_INSTRUCTION
    ):
        return any(
            re.fullmatch(pattern, normalized)
            for pattern in CT_CLOTHING_REQUESTS
        )

    return False
