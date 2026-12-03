"""Normalize bounded, non-clinical appointment introductions."""

import re


PROCEDURE_NAMES = {
    9: r"(?:ecg|ईसीजी)",
    11: r"(?:colonoscopy|कोलोनोस्कोपी)",
    12: r"(?:ct scan|ct|सीटी स्कैन|ct स्कैन)",
    13: r"(?:x-ray|x ray|एक्स-रे)",
    14: r"(?:mri scan|mri|एमआरआई)",
}


def strip_appointment_context(question, *, protocol_id):
    """Remove one harmless appointment introduction, if recognized."""

    if not isinstance(question, str):
        return question

    if type(protocol_id) is not int:
        return question

    procedure = PROCEDURE_NAMES.get(protocol_id)

    if procedure is None:
        return question

    parts = re.split(r"[.।]\s*", question, maxsplit=1)

    if len(parts) != 2:
        return question

    introduction, request = (
        part.strip() for part in parts
    )

    if not request:
        return question

    patterns = (
        rf"i have (?:a|an) {procedure} (?:booked|scheduled)",
        rf"my {procedure} is (?:booked|scheduled)",
        rf"my {procedure} is coming up",
        rf"i['\u2019]m getting ready for my {procedure}",
        rf"i['\u2019]m trying to get ready for my {procedure}",
        rf"i['\u2019]m (?:a little )?nervous about my {procedure}",
        rf"i have an appointment for (?:a |an )?{procedure}",
        rf"mera {procedure} (?:booked|scheduled) hai",
        rf"meri {procedure} appointment (?:booked|scheduled) hai",
        rf"(?:मेरा|मेरी) {procedure} तय है",
        rf"(?:मेरा|मेरी) {procedure} बुक है",
    )

    if not any(
        re.fullmatch(pattern, introduction, flags=re.IGNORECASE)
        for pattern in patterns
    ):
        return question

    return request
