"""Safe formatting of preparation assistant WhatsApp responses."""

MAX_ASSISTANT_MESSAGE_UNITS = 3500

EMPTY_ANSWER = (
    "I couldn't find a reliable answer in your stored "
    "preparation instructions. Please check your official "
    "instructions or contact your clinical team."
)

LONG_ANSWER = (
    "Your stored preparation information is too long to "
    "include safely in one WhatsApp message. Please refer "
    "to your complete official preparation instructions. "
    "You can also ask me about a specific preparation step. "
    "If anything is unclear, contact your clinical team."
)


def message_units(text):
    return len(text.encode("utf-16-le")) // 2


def format_reviewed_instruction(instruction, source):
    """Improve readability only for exact reviewed evidence."""

    from chatbot.ann.reviewed_preparation import REVIEWED_TOPICS

    pid = source.get("protocol_id")
    sid = source.get("step_id")

    if type(pid) is not int or type(sid) is not int:
        return instruction

    topic = REVIEWED_TOPICS.get((pid, sid))

    if topic is None:
        return instruction

    if (
        source.get("step") != topic["title"]
        or instruction != topic["instruction"]
    ):
        return instruction

    # Only change whitespace within verified instructions.
    import re

    sentences = re.split(r"(?<=[.!?]) +", instruction)

    if len(sentences) < 4:
        return instruction

    paragraphs = [
        " ".join(sentences[i:i + 2])
        for i in range(0, len(sentences), 2)
    ]

    formatted = "\n\n".join(paragraphs)

    if formatted.split() != instruction.split():
        return instruction

    return formatted


def humanize_grounded_reply(answer, sources, needs_clinical_team):
    """Improve presentation without rewriting approved instructions."""

    if needs_clinical_team is not False:
        return answer

    if not isinstance(sources, list) or len(sources) != 1:
        return answer

    source = sources[0]

    if not isinstance(source, dict):
        return answer

    step = source.get("step")

    if not isinstance(step, str) or not step.strip():
        return answer

    marker = f"Stored instruction - {step}: "

    if answer.startswith(marker):
        instruction = format_reviewed_instruction(
            answer[len(marker):],
            source,
        )

        return (
            "Here's what your preparation instructions say:"
            f"\n\n{step}\n\n{instruction}"
        )

    # Preserve existing empathetic communication framing.
    from chatbot.response_generator import COMMUNICATION_PREFIXES

    for prefix in COMMUNICATION_PREFIXES.values():
        framed_marker = f"{prefix}\n\n{marker}"

        if answer.startswith(framed_marker):
            instruction = format_reviewed_instruction(
                answer[len(framed_marker):],
                source,
            )

            display_prefix = prefix

            if prefix == COMMUNICATION_PREFIXES["confused"]:
                display_prefix = (
                    "I understand these instructions can be confusing. "
                    "Here is what your preparation instructions say."
                )

            elif prefix == COMMUNICATION_PREFIXES["anxious"]:
                display_prefix = (
                    "It's understandable to feel worried. "
                    "I can help you review your preparation instructions."
                )

            return f"{display_prefix}\n\n{step}\n\n{instruction}"

    return answer


def compact_protocol_overview(result, *, protocol_id):
    """Convert only a verified oversized overview into safe navigation."""

    import json
    import logging

    from chatbot.response_generator import COMMUNICATION_PREFIXES
    from chatbot.ann.protocol_records import load_protocol_records
    from chatbot.ann.protocol_overview import build_protocol_overview
    from chatbot.ann.topic_navigation import build_topic_navigation

    if type(protocol_id) is not int or protocol_id < 1:
        return None

    if result.get("needs_clinical_team") is not False:
        return None

    answer = result.get("answer")
    sources = result.get("sources")

    if not isinstance(answer, str):
        return None

    if not isinstance(sources, list) or not sources:
        return None

    if message_units(answer) <= MAX_ASSISTANT_MESSAGE_UNITS:
        return None

    # Recognize only the existing deterministic overview contract.
    body = answer
    style = "neutral"

    for candidate, prefix in COMMUNICATION_PREFIXES.items():

        marker = prefix + "\n\n"

        if answer.startswith(marker):
            body = answer[len(marker):]
            style = candidate
            break

    if not body.startswith("Stored protocol overview: "):
        return None

    try:
        # Never construct navigation from source metadata alone.
        records = load_protocol_records(protocol_id)

        if not records:
            return None

        if any(
            type(record.get("protocol_id")) is not int
            or record["protocol_id"] != protocol_id
            for record in records
        ):
            return None

        expected = build_protocol_overview(
            protocol_id,
            communication_style=style,
            corpus_records=records,
        )

        if expected is None:
            return None

        if answer != expected["answer"]:
            return None

        # Compare serialized source metadata to avoid accepting
        # values such as True as equivalent to integer IDs.
        if json.dumps(
            sources,
            sort_keys=True,
            allow_nan=False,
        ) != json.dumps(
            expected["sources"],
            sort_keys=True,
            allow_nan=False,
        ):
            return None

        navigation = build_topic_navigation(
            records,
            protocol_id=protocol_id,
        )

        if navigation is None:
            return None

        if navigation.get("needs_clinical_team") is not False:
            return None

        if navigation.get("sources") != []:
            return None

        menu = navigation.get("answer")

        if not isinstance(menu, str) or not menu.strip():
            return None

        compact = (
            "Your complete preparation instructions are too long "
            "for one WhatsApp message. You can review them one "
            "topic at a time."
            "\n\n"
            + menu
            + "\n\n"
            "Please follow your complete official preparation "
            "instructions."
        )

        if message_units(compact) > MAX_ASSISTANT_MESSAGE_UNITS:
            return None

        return compact

    except Exception:
        # Fail closed without exposing patient or protocol content.
        logging.getLogger(__name__).warning(
            "Compact protocol overview validation failed."
        )
        return None


def format_assistant_reply(result, *, protocol_id=None):

    answer = result.get("answer", "")

    if not isinstance(answer, str) or not answer.strip():
        return EMPTY_ANSWER

    sources = result.get("sources", [])

    answer = humanize_grounded_reply(
        answer,
        sources,
        result.get("needs_clinical_team"),
    )

    if isinstance(sources, list) and sources:

        source = sources[0]

        if isinstance(source, dict):

            step = source.get("step")

            if (
                isinstance(step, str)
                and step.strip()
                and step not in answer
            ):
                answer = f"{answer}\n\nPreparation step: {step}"

    if message_units(answer) > MAX_ASSISTANT_MESSAGE_UNITS:

        compact = compact_protocol_overview(
            result,
            protocol_id=protocol_id,
        )

        if compact is not None:
            return compact

        return LONG_ANSWER

    return answer
