"""Content-pinned authorization for presentation reminders.

This module authorizes software demonstrations only.
It does not establish clinical approval.
"""

import hashlib
import hmac
import json


PRESENTATION_STEP_HASHES = {(13, 62): '07974cc77bba585197eb484db4c3690b0620e156e9ce4ca1946489552d4520bb',
 (13, 66): 'e889ab3d6f61c3b40922e5e783c63bace2282ef05acfe9e7465e15dad51133cc',
 (13, 67): '6a8445fc71e342ab0e0ef74ee8719952fa87d9a66a0125b46d5c08a0a9402091',
 (13, 68): '94aca68d9ed597cb6a47e5ac115a92d700a6bce238e5742b36258cdfee70d19d',
 (13, 69): '58e606e47e23f9398e8b51abf299599680361037c00082183d0a34f941630cb2',
 (13, 70): '33330e447842c2f0c4c1fdda7a3fe8137ed01b69df2c3dab771e2ed6522866e1',
 (14, 73): '72d7751e34949dbe8c0bab33fb0590d8de811ace9fbfd027aef4d5078fbdbadb',
 (14, 80): 'b50e31e58de19ec0075f0baac0834741ff78b9c52ee6d0ddaf3780c140b0c1a0',
 (14, 82): '48ed82d514aa8871a0e8aa0e7659764f4ab6bbf0d1fcbf747b297f29e786999d'}


def presentation_step_payload(protocol, step):
    return {
        "protocol_id": protocol.pk,
        "protocol_name": protocol.name,
        "step_id": step.pk,
        "title": step.title,
        "instruction": step.instruction,
        "minutes_before_procedure": step.minutes_before_procedure,
        "requires_confirmation": step.requires_confirmation,
        "is_critical": step.is_critical,
        "order": step.order,
    }


def presentation_step_fingerprint(protocol, step):
    canonical = json.dumps(
        presentation_step_payload(protocol, step),
        sort_keys=True,
        ensure_ascii=False,
        separators=(",", ":"),
    ).encode("utf-8")

    return hashlib.sha256(canonical).hexdigest()


def is_presentation_step_authorized(protocol, step):
    """Reject unknown, changed, critical or inactive content."""

    expected = PRESENTATION_STEP_HASHES.get(
        (protocol.pk, step.pk)
    )

    if expected is None:
        return False

    if protocol.is_active is not True:
        return False

    if step.protocol_id != protocol.pk:
        return False

    if step.is_critical is not False:
        return False

    if step.minutes_before_procedure <= 0:
        return False

    actual = presentation_step_fingerprint(protocol, step)

    return hmac.compare_digest(actual, expected)


PRESENTATION_PROCEDURE_NAMES = {
    13: "PrepBuddy Presentation - X-ray",
    14: "PrepBuddy Presentation - MRI",
}

PRESENTATION_ELIGIBLE_STATUSES = (
    "scheduled",
    "prep_in_progress",
    "ready",
)


def get_presentation_reminder_scope(procedure, patient, phone):
    """Discover only content-pinned presentation reminders."""

    from datetime import timedelta

    from django.utils import timezone

    from reminders.models import Reminder

    expected_name = PRESENTATION_PROCEDURE_NAMES.get(
        procedure.protocol_id
    )

    if expected_name is None:
        return None

    if (
        procedure.procedure_name != expected_name
        or procedure.patient_id != patient.pk
        or patient.phone_number not in (phone, "+" + phone)
        or procedure.status not in PRESENTATION_ELIGIBLE_STATUSES
        or procedure.scheduled_at <= timezone.now()
    ):
        return None

    protocol = procedure.protocol

    if protocol.pk != procedure.protocol_id:
        return None

    if protocol.is_active is not True:
        return None

    expected_steps = {
        step_id
        for protocol_id, step_id in PRESENTATION_STEP_HASHES
        if protocol_id == protocol.pk
    }

    steps = {
        step.pk: step
        for step in protocol.steps.all()
        if step.pk in expected_steps
    }

    # A missing or modified reviewed step blocks the protocol.
    if set(steps) != expected_steps:
        return None

    if not all(
        is_presentation_step_authorized(protocol, step)
        for step in steps.values()
    ):
        return None

    reminder_ids = []

    for step in steps.values():
        expected_time = (
            procedure.scheduled_at
            - timedelta(
                minutes=step.minutes_before_procedure
            )
        )

        # Never retrospectively deliver a step whose scheduled
        # time was already past when the appointment was created.
        if expected_time <= procedure.created_at:
            continue

        matches = list(
            Reminder.objects.filter(
                procedure_id=procedure.pk,
                prep_step_id=step.pk,
            ).order_by("pk")[:2]
        )

        # Duplicate reminder records are ambiguous.
        if len(matches) > 1:
            return None

        if not matches:
            continue

        reminder = matches[0]

        if (
            reminder.scheduled_at != expected_time
            or reminder.created_at > expected_time
        ):
            continue

        reminder_ids.append(reminder.pk)

    if not reminder_ids:
        return None

    return {
        "pk__in": tuple(sorted(reminder_ids)),
        "procedure_id": procedure.pk,
        "procedure__patient_id": patient.pk,
        "procedure__patient__phone_number__in": (
            phone, "+" + phone
        ),
        "procedure__procedure_name": expected_name,
        "procedure__protocol_id": protocol.pk,
        "procedure__protocol__is_active": True,
        "procedure__scheduled_at": procedure.scheduled_at,
        "procedure__created_at": procedure.created_at,
        "procedure__status__in": PRESENTATION_ELIGIBLE_STATUSES,
        "prep_step_id__in": tuple(sorted(expected_steps)),
        "prep_step__protocol_id": protocol.pk,
        "prep_step__is_critical": False,
        "scheduled_at__gt": procedure.created_at,
    }


def validate_claimed_presentation_reminder(reminder, scope):
    """Revalidate the actual claimed reminder before delivery."""

    from datetime import timedelta

    from django.utils import timezone

    procedure = reminder.procedure
    patient = procedure.patient
    protocol = procedure.protocol
    step = reminder.prep_step

    expected_time = (
        procedure.scheduled_at
        - timedelta(minutes=step.minutes_before_procedure)
    )

    now = timezone.now()

    if not (
        reminder.pk in scope["pk__in"]
        and procedure.pk == scope["procedure_id"]
        and patient.pk == scope["procedure__patient_id"]
        and patient.phone_number
            in scope["procedure__patient__phone_number__in"]
        and procedure.procedure_name
            == scope["procedure__procedure_name"]
        and procedure.protocol_id
            == scope["procedure__protocol_id"]
        and procedure.created_at
            == scope["procedure__created_at"]
        and procedure.scheduled_at
            == scope["procedure__scheduled_at"]
        and procedure.status in PRESENTATION_ELIGIBLE_STATUSES
        and procedure.scheduled_at > now
        and reminder.status == "pending"
        and reminder.confirmed_at is None
        and reminder.scheduled_at == expected_time
        and procedure.created_at < expected_time <= now
        and reminder.created_at <= expected_time
        and step.pk in scope["prep_step_id__in"]
        and is_presentation_step_authorized(protocol, step)
    ):
        raise PermissionError(
            "Claimed reminder outside presentation scope."
        )


def presentation_confirmation_reference(reminder):
    """Return a non-secret reference for a specific reminder."""

    if (
        type(reminder.pk) is not int
        or not 1 <= reminder.pk <= 999999999999999999
    ):
        raise ValueError("Invalid presentation reminder identity.")

    return f"P{reminder.pk}"


def format_presentation_reminder(reminder):
    """Format demonstration content without requesting medical action."""

    procedure = reminder.procedure
    protocol = procedure.protocol
    step = reminder.prep_step

    if (
        PRESENTATION_PROCEDURE_NAMES.get(protocol.pk)
        != procedure.procedure_name
        or not is_presentation_step_authorized(protocol, step)
    ):
        raise PermissionError(
            "Unauthorized presentation reminder content."
        )

    sections = [
        "PrepBuddy - DEMONSTRATION ONLY",
        "This is a software demonstration, not medical advice. "
        "No medical action is required.",
        f"Protocol: {protocol.name}",
        f"Preparation step: {step.title}",
        "Stored example instruction (do not act on this example):",
        step.instruction,
    ]

    if step.requires_confirmation:
        reference = presentation_confirmation_reference(reminder)

        sections.append(
            f"Reply DONE {reference} to acknowledge this "
            "demonstration step only."
        )
    else:
        sections.append(
            "Informational demonstration message. "
            "No confirmation required."
        )

    return "\n\n".join(sections)


def parse_presentation_confirmation(message):
    """Parse an exact reminder-specific acknowledgement."""

    import re

    if not isinstance(message, str):
        return None

    normalized = " ".join(
        message.strip().upper().split()
    )

    match = re.fullmatch(
        r"DONE P([1-9][0-9]{0,17})",
        normalized,
    )

    if match is None:
        return None

    return int(match.group(1))


def get_presentation_confirmation_candidate(patient, reminder_id):
    """Find an authorized sent reminder without modifying it."""

    import re

    from django.conf import settings
    from django.db.models import F
    from django.utils import timezone

    from reminders.models import Reminder

    from .assistant_selection import (
        select_registered_patient,
        select_upcoming_procedure,
    )

    from .demo_reminder import validate_automatic_demo_mode

    if not getattr(
        settings,
        "HTTPS_SCHEDULER_PRESENTATION_ENABLED",
        False,
    ):
        return None

    if (
        type(reminder_id) is not int
        or not 1 <= reminder_id <= 999999999999999999
    ):
        return None

    try:
        validate_automatic_demo_mode()
    except PermissionError:
        return None

    phone = getattr(settings, "DEMO_ALLOWED_PHONE", "")

    if not isinstance(phone, str) or not re.fullmatch(
        r"[1-9][0-9]{7,14}", phone
    ):
        return None

    approved_patient, status = select_registered_patient(
        phone
    )

    if (
        status != "selected"
        or approved_patient.pk != patient.pk
    ):
        return None

    procedure, status = select_upcoming_procedure(
        approved_patient
    )

    if status != "selected":
        return None

    scope = get_presentation_reminder_scope(
        procedure,
        approved_patient,
        phone,
    )

    if scope is None:
        return None

    if reminder_id not in scope["pk__in"]:
        return None

    now = timezone.now()

    reminder = (
        Reminder.objects
        .filter(**scope)
        .filter(
            pk=reminder_id,
            status="sent",
            confirmed_at__isnull=True,
            prep_step__requires_confirmation=True,
            scheduled_at__lte=now,
            sent_at__isnull=False,
            sent_at__gte=F("scheduled_at"),
            sent_at__lte=now,
            procedure__scheduled_at__gt=now,
        )
        .select_related(
            "procedure__patient",
            "procedure__protocol",
            "prep_step",
        )
        .first()
    )

    if reminder is None:
        return None

    if not is_presentation_step_authorized(
        reminder.procedure.protocol,
        reminder.prep_step,
    ):
        return None

    return reminder


PRESENTATION_MESSAGE_PURPOSE = "presentation_reminder"


def presentation_dedupe_key(reminder):
    return f"reminder:{reminder.pk}:standard"


def has_verified_presentation_delivery(reminder):
    """Verify acceptance of the exact presentation message."""

    from django.conf import settings

    from .models import WhatsAppOutboundMessage

    if (
        not reminder.openwa_message_id
        or reminder.sent_at is None
    ):
        return False

    phone = reminder.procedure.patient.phone_number
    phone = phone.removeprefix("+")

    try:
        expected_text = format_presentation_reminder(
            reminder
        )
    except (PermissionError, ValueError):
        return False

    return WhatsAppOutboundMessage.objects.filter(
        purpose=PRESENTATION_MESSAGE_PURPOSE,
        dedupe_key=presentation_dedupe_key(reminder),
        openwa_session_id=str(settings.OPENWA_SESSION_ID),
        chat_id=f"{phone}@c.us",
        message_text=expected_text,
        status="accepted",
        openwa_message_id=reminder.openwa_message_id,
        accepted_at__gte=reminder.scheduled_at,
        accepted_at__lte=reminder.sent_at,
    ).exclude(
        delivery_status="failed"
    ).exists()


def confirm_presentation_message(
    patient, reminder_id, message_record
):
    """Atomically acknowledge an authorized demonstration step."""

    from django.db import transaction
    from django.utils import timezone

    from procedures.models import Procedure
    from protocols.models import PrepProtocol, PrepStep
    from reminders.models import Reminder

    from .models import ProcessedWhatsAppMessage

    if message_record.processing_started_at is None:
        return None

    with transaction.atomic():
        inbound = (
            ProcessedWhatsAppMessage.objects
            .select_for_update()
            .filter(
                pk=message_record.pk,
                is_processed=False,
                processing_started_at=(
                    message_record.processing_started_at
                ),
            )
            .first()
        )

        if inbound is None:
            return None

        if inbound.confirmed_reminder_id is not None:
            # Retry acknowledgement without confirming a second step.
            if inbound.confirmed_reminder_id != reminder_id:
                return None

            reminder = (
                Reminder.objects
                .select_related(
                    "procedure__patient",
                    "procedure__protocol",
                    "prep_step",
                )
                .filter(
                    pk=reminder_id,
                    procedure__patient_id=patient.pk,
                    status="confirmed",
                    confirmed_at__isnull=False,
                )
                .first()
            )

            if (
                reminder is not None
                and has_verified_presentation_delivery(
                    reminder
                )
            ):
                return reminder

            return None

        locked = (
            Reminder.objects
            .select_for_update()
            .filter(
                pk=reminder_id,
                procedure__patient_id=patient.pk,
                status="sent",
                confirmed_at__isnull=True,
            )
            .first()
        )

        if locked is None:
            return None

        procedure = (
            Procedure.objects
            .select_for_update()
            .get(pk=locked.procedure_id)
        )

        # Prevent concurrent changes to the reviewed content.
        PrepProtocol.objects.select_for_update().get(
            pk=procedure.protocol_id
        )

        PrepStep.objects.select_for_update().get(
            pk=locked.prep_step_id
        )

        reminder = get_presentation_confirmation_candidate(
            patient,
            reminder_id,
        )

        if reminder is None:
            return None

        if not has_verified_presentation_delivery(reminder):
            return None

        confirmed_at = timezone.now()

        if reminder.procedure.scheduled_at <= confirmed_at:
            return None

        updated = Reminder.objects.filter(
            pk=reminder.pk,
            procedure__patient_id=patient.pk,
            status="sent",
            confirmed_at__isnull=True,
            prep_step__requires_confirmation=True,
        ).update(
            status="confirmed",
            confirmed_at=confirmed_at,
        )

        if updated != 1:
            return None

        inbound.confirmed_reminder = reminder
        inbound.save(
            update_fields=["confirmed_reminder"]
        )

        message_record.confirmed_reminder = reminder

        reminder.status = "confirmed"
        reminder.confirmed_at = confirmed_at

        return reminder


def is_reserved_presentation_reminder(reminder):
    """Identify presentation reminders, including historical deliveries."""

    from .models import WhatsAppOutboundMessage

    if reminder.procedure.procedure_name.startswith(
        "PrepBuddy Presentation -"
    ):
        return True

    return WhatsAppOutboundMessage.objects.filter(
        dedupe_key=presentation_dedupe_key(reminder),
        purpose=PRESENTATION_MESSAGE_PURPOSE,
    ).exists()


def legacy_done_candidates(patient):
    """Exclude presentation reminders from plain DONE selection."""

    from django.conf import settings
    from django.db.models import (
        CharField, Exists, OuterRef, Value,
    )
    from django.db.models.functions import Cast, Concat

    from reminders.models import Reminder

    from .models import WhatsAppOutboundMessage

    ledger = WhatsAppOutboundMessage.objects.filter(
        purpose=PRESENTATION_MESSAGE_PURPOSE,
        dedupe_key=Concat(
            Value("reminder:"),
            Cast(OuterRef("pk"), CharField()),
            Value(":standard"),
        ),
    )

    candidates = (
        Reminder.objects.filter(
            status="sent",
            procedure__patient=patient,
            confirmed_at__isnull=True,
        )
        .exclude(
            procedure__procedure_name__startswith=(
                "PrepBuddy Presentation -"
            )
        )
        .annotate(
            _has_presentation_delivery=Exists(ledger)
        )
        .filter(_has_presentation_delivery=False)
    )

    if getattr(
        settings,
        "HTTPS_SCHEDULER_PRESENTATION_ENABLED",
        False,
    ):
        from .demo_reminder import (
            get_automatic_demo_reminder_scope,
        )

        try:
            scope = get_automatic_demo_reminder_scope()
        except PermissionError:
            return candidates.none()

        # In presentation mode, plain DONE is reserved
        # for the uniquely selected synthetic appointment.
        if (
            scope is None
            or "pk__in" in scope
            or scope["procedure__patient_id"] != patient.pk
        ):
            return candidates.none()

        candidates = candidates.filter(**scope)

    return candidates


def send_scoped_presentation_reminder(reminder, scope):
    """Deliver the exact authorized demonstration message."""

    from django.conf import settings

    from reminders.models import Reminder

    from .demo_reminder import (
        get_automatic_demo_reminder_scope,
        validate_automatic_demo_mode,
    )

    from .whatsapp import send_openwa_message

    validate_automatic_demo_mode()

    if not getattr(
        settings,
        "HTTPS_SCHEDULER_PRESENTATION_ENABLED",
        False,
    ):
        raise PermissionError("Presentation delivery disabled.")

    current_scope = get_automatic_demo_reminder_scope()

    if (
        current_scope is None
        or "pk__in" not in current_scope
        or current_scope != scope
    ):
        raise PermissionError("Presentation scope changed.")

    fresh = (
        Reminder.objects
        .select_related(
            "procedure__patient",
            "procedure__protocol",
            "prep_step",
        )
        .filter(
            pk=reminder.pk,
            status="pending",
            next_attempt_at=reminder.next_attempt_at,
            delivery_attempts=reminder.delivery_attempts,
        )
        .first()
    )

    if (
        fresh is None
        or fresh.next_attempt_at is None
        or fresh.delivery_attempts < 1
    ):
        raise PermissionError("Presentation claim unavailable.")

    from django.utils import timezone

    if fresh.next_attempt_at <= timezone.now():
        raise PermissionError("Presentation claim expired.")

    validate_claimed_presentation_reminder(
        fresh, current_scope
    )

    phone = fresh.procedure.patient.phone_number.removeprefix("+")

    result = send_openwa_message(
        chat_id=f"{phone}@c.us",
        text=format_presentation_reminder(fresh),
        dedupe_key=presentation_dedupe_key(fresh),
        purpose=PRESENTATION_MESSAGE_PURPOSE,
    )

    if not isinstance(result, dict):
        raise RuntimeError("Unexpected presentation delivery result.")

    if result.get("success") is False or result.get("sent") is False:
        raise RuntimeError("Presentation delivery failed.")

    return result
