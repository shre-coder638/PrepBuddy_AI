"""Bounded English topic requests, mapped only to current stored titles.

This is navigation into existing authorized evidence, not medical inference.
An unmatched or ambiguous topic must never select an arbitrary instruction.
"""
import re

from chatbot.rag import safety_response
from .authorization import UNSUPPORTED_REQUEST
from .clarification import assess_clarification
from .multilingual_safety import multilingual_safety_response
from .reviewed_topics import normalize_question
from .title_navigation import resolve_exact_title

# Generic appointment wording is supported independently of protocol ID.
# Named procedures still pass the existing procedure-mismatch guard.
PROCEDURE = r"(?:ecg|ekg|mri(?: scan)?|ct(?: scan)?|x[- ]ray|colonoscopy|endoscopy|procedure|test|scan|appointment|examination)"
SUBJECT = rf"(?:(?:my|the|an?|this) )?{PROCEDURE}"
CONTEXT = rf"(?: (?:for|before|to) {SUBJECT})?"

REQUESTS = {
    "clothing": (
        rf"what (?:should|can) i wear{CONTEXT}",
        rf"what (?:clothes|clothing) (?:should|can) i wear{CONTEXT}",
        rf"how should i dress{CONTEXT}",
        rf"what are (?:my|the) clothing instructions{CONTEXT}",
    ),
    "food": (
        rf"(?:can|may|should) i (?:eat|drink|eat and drink|have food|drink water) before {SUBJECT}",
        rf"what are (?:my|the) (?:food and drink|dietary|fasting) instructions{CONTEXT}",
    ),
    "discomfort": (
        rf"will {SUBJECT} hurt",
        rf"is {SUBJECT} painful",
        rf"does {SUBJECT} hurt",
    ),
}


def topic_for_question(question):
    if not isinstance(question, str) or not question.strip():
        return None
    normalized = normalize_question(question)
    matches = [
        topic for topic, patterns in REQUESTS.items()
        if any(re.fullmatch(pattern, normalized) for pattern in patterns)
    ]
    return matches[0] if len(matches) == 1 else None


def matching_topic_records(topic, records):
    """Select by topic in a stored title, not a fixed protocol/step ID."""
    matches = []
    for record in records:
        if not isinstance(record, dict):
            return []
        title = record.get("step")
        instruction = record.get("instruction")
        if not isinstance(title, str) or not isinstance(instruction, str):
            return []
        title = title.casefold()
        instruction = instruction.casefold()
        if topic == "clothing":
            matched = bool(re.search(r"\b(?:clothing|clothes|dress|garments?)\b", title))
        elif topic == "food":
            # The generic instruction heading is allowed only when the
            # instruction explicitly addresses eating/drinking/fasting.
            title_match = re.search(
                r"\b(?:food|drink(?:ing)?|eat(?:ing)?|fasting|diet(?:ary)?)\b",
                title,
            ) or re.fullmatch(r"follow (?:the|your) instructions for (?:your|the) (?:test|procedure|scan|examination)", title)
            matched = bool(title_match and re.search(
                r"\b(?:food|eat(?:ing)?|drink(?:ing)?|fast(?:ing)?|liquids?|water|meals?)\b",
                instruction,
            ))
        elif topic == "discomfort":
            matched = bool(
                re.search(r"\b(?:what happens|what to expect|what you can expect)\b", title)
                and re.search(r"\b(?:pain(?:ful|less)?|hurt(?:s)?|discomfort)\b", instruction)
            )
        else:
            matched = False
        if matched:
            matches.append(record)
    return matches


def resolve_natural_topic(question, records, *, protocol_id, requires_human=False):
    """Return an existing authorized Repeat lookup, or abstain."""
    topic = topic_for_question(question)
    if topic is None or requires_human is not False:
        return None
    if type(protocol_id) is not int or protocol_id < 1:
        return None
    if not isinstance(records, (list, tuple)) or not records:
        return None
    # The original request must pass the original safety gates, not only
    # the synthesized title. Never resolve sensitive personal decisions.
    if (safety_response(question) is not None
        or multilingual_safety_response(question) is not None
        or UNSUPPORTED_REQUEST.search(question)
        or assess_clarification(question, active_protocol_id=protocol_id)["required"]):
        return None
    if any(not isinstance(r, dict) or type(r.get("protocol_id")) is not int
           or r["protocol_id"] != protocol_id for r in records):
        return None
    matches = matching_topic_records(topic, records)
    if len(matches) != 1:
        return None
    # resolve_exact_title independently validates the whole corpus, checks
    # the command for ambiguity/safety and authorizes stored evidence.
    return resolve_exact_title(matches[0]["step"], records,
                               protocol_id=protocol_id,
                               requires_human=requires_human)
