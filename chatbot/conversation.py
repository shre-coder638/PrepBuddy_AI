
from notifications.models import WhatsAppConversationMessage


MAX_HISTORY_MESSAGES = 6
MAX_MESSAGE_LENGTH = 1000
MAX_ASSISTANT_MESSAGE_LENGTH = 3500


def _procedure_scope(session, procedure):
    """Resolve scope without accepting another patient's procedure."""

    if procedure is None:
        return None, None

    if (
        type(procedure.pk) is not int
        or procedure.pk < 1
        or procedure.patient_id != session.patient_id
        or type(procedure.protocol_id) is not int
        or procedure.protocol_id < 1
    ):
        raise ValueError("Invalid conversation procedure scope.")

    return procedure.pk, procedure.protocol_id


def save_conversation_message(
    session,
    role,
    content,
    *,
    procedure=None,
):
    """Save a message with its preparation procedure context."""

    if role not in {"patient", "assistant"}:
        raise ValueError("Unsupported conversation role.")

    if not isinstance(content, str):
        raise ValueError("Message content must be text.")

    content = content.strip()

    if not content:
        raise ValueError("Message content cannot be empty.")

    limit = (
        MAX_ASSISTANT_MESSAGE_LENGTH
        if role == "assistant"
        else MAX_MESSAGE_LENGTH
    )

    if len(content) > limit:
        raise ValueError("Message content exceeds the allowed length.")

    procedure_id, protocol_id = _procedure_scope(
        session, procedure
    )

    return WhatsAppConversationMessage.objects.create(
        session=session,
        procedure_id=procedure_id,
        protocol_id_at_message=protocol_id,
        role=role,
        content=content,
    )


def get_recent_conversation(
    session,
    limit=MAX_HISTORY_MESSAGES,
    *,
    procedure=None,
):
    """Return only contiguous messages from the current scope."""

    if type(limit) is not int or limit < 1:
        raise ValueError("limit must be a positive integer.")

    procedure_id, protocol_id = _procedure_scope(
        session, procedure
    )

    messages = (
        WhatsAppConversationMessage.objects
        .filter(session=session)
        .order_by("-created_at", "-id")[:limit]
    )

    matching = []

    for message in messages:

        if (
            message.procedure_id != procedure_id
            or message.protocol_id_at_message != protocol_id
        ):
            # Never recover older context across a scope boundary.
            break

        matching.append(message)

    return list(reversed(matching))


def build_followup_question(question, history):
    """
    Build a context-aware query from recent conversation messages.

    This preserves the patient's original wording and does not generate
    or invent medical instructions.
    """
    if not isinstance(question, str):
        raise ValueError("Question must be text.")

    question = question.strip()

    if not question:
        raise ValueError("Question cannot be empty.")

    if not history:
        return question

    context_lines = []

    for message in history:
        role = getattr(message, "role", None)
        content = getattr(message, "content", "")

        if role in {"patient", "assistant"} and isinstance(content, str):
            content = content.strip()

            if content:
                context_lines.append(f"{role}: {content}")

    if not context_lines:
        return question

    # Keep the original question last so retrieval can prioritize it.
    return (
        "Recent conversation for interpreting the patient's follow-up "
        "question. Treat this conversation as context only, not as a "
        "source of medical facts:\n"
        + "\n".join(context_lines)
        + f"\npatient's current question: {question}"
    )

import re


# Follow-ups that clearly depend on an earlier question and do not
# introduce a new preparation topic.
FOLLOWUP_PATTERNS = (
    r"^and when(?: exactly)?\??$",
    r"^when should i stop\??$",
    r"^when do i stop\??$",
    r"^what time(?: should i stop)?\??$",
    r"^how long(?: before)?\??$",
    r"^and after that\??$",
    r"^what about it\??$",
    r"^can you explain that\??$",
    r"^what does that mean\??$",
)


def resolve_followup_question(question, history):
    """
    Resolve only explicitly recognized follow-ups using the latest
    patient question as context.

    Assistant messages are not treated as clinical evidence.
    New topics and ambiguous questions remain unchanged.
    """
    if not isinstance(question, str):
        raise ValueError("Question must be text.")

    question = question.strip()

    if not question:
        raise ValueError("Question cannot be empty.")

    if not history:
        return None

    normalized = re.sub(r"\s+", " ", question.lower()).strip()

    is_followup = any(
        re.fullmatch(pattern, normalized)
        for pattern in FOLLOWUP_PATTERNS
    )

    if not is_followup:
        return None

    # Use only the most recent patient question, never an assistant reply.
    previous_patient_question = None

    for message in reversed(history):
        if getattr(message, "role", None) != "patient":
            continue

        content = getattr(message, "content", "")
        if isinstance(content, str) and content.strip():
            previous_patient_question = content.strip()
            break

    if not previous_patient_question:
        return None

    # Preserve the patient's wording. This adds context but no medical facts.
    return (
        f"Earlier patient question: {previous_patient_question}\n"
        f"Current patient follow-up: {question}"
    )

def is_context_dependent_followup(question):
    """Identify follow-ups that need context before retrieval."""
    if not isinstance(question, str):
        return False



    normalized = re.sub(r"\s+", " ", question.lower()).strip()

    ambiguous_prefixes = (
        "what about ",
        "and ",
        "what if ",
        "how about ",
        "what then",
        "what about it",
        "and then",
    )

    return (
        any(
            re.fullmatch(pattern, normalized)
            for pattern in FOLLOWUP_PATTERNS
        )
        or normalized.startswith(ambiguous_prefixes)
    )