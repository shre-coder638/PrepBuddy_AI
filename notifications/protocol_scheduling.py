"""Protocol-independent scheduling authorization for staging."""

import re
from datetime import timedelta

from django.conf import settings
from django.utils import timezone

from reminders.models import Reminder

from .assistant_selection import (
    select_registered_patient,
    select_upcoming_procedure,
)
from .models import WhatsAppOutboundMessage


DELIVERY_ELIGIBLE_STATUSES = (
    "scheduled",
    "prep_in_progress",
    "ready",
)


def get_protocol_reminder_scope():
    """Discover reminders from any valid assigned active protocol."""

    from .demo_reminder import validate_automatic_demo_mode

    validate_automatic_demo_mode()

    if getattr(
        settings,
        "HTTPS_SCHEDULER_PRESENTATION_ENABLED",
        False,
    ):
        raise PermissionError(
            "Legacy presentation mode must be disabled."
        )

    phone = getattr(settings, "DEMO_ALLOWED_PHONE", "")

    if not isinstance(phone, str) or not re.fullmatch(
        r"[1-9][0-9]{7,14}", phone
    ):
        raise PermissionError("Invalid staging recipient.")

    patient, selection = select_registered_patient(phone)

    if selection != "selected":
        raise PermissionError(
            "Staging recipient not uniquely identified."
        )

    now = timezone.now()

    procedure, selection = select_upcoming_procedure(
        patient, at=now
    )

    if selection != "selected":
        return None

    if (
        procedure.status not in DELIVERY_ELIGIBLE_STATUSES
        or procedure.scheduled_at <= now
        or not procedure.protocol.is_active
    ):
        return None

    # Retired Phase 79 appointments must not be silently
    # converted into ordinary preparation appointments.
    if procedure.procedure_name.startswith(
        "PrepBuddy Presentation -"
    ):
        return None

    steps = {
        step.pk: step
        for step in procedure.protocol.steps.all()
    }

    if not steps:
        return None

    reminders = list(
        Reminder.objects.filter(
            procedure_id=procedure.pk
        ).select_related("prep_step")
    )

    if not reminders:
        return None

    # Historical presentation deliveries must retain
    # their original outbound identity and meaning.
    historical_keys = [
        f"reminder:{reminder.pk}:standard"
        for reminder in reminders
    ]

    if WhatsAppOutboundMessage.objects.filter(
        purpose="presentation_reminder",
        dedupe_key__in=historical_keys,
    ).exists():
        return None

    seen = set()
    eligible_ids = []

    for reminder in reminders:
        step = steps.get(reminder.prep_step_id)

        # Reject mismatched and duplicate reminder records.
        if step is None or step.pk in seen:
            return None

        seen.add(step.pk)

        expected_time = (
            procedure.scheduled_at
            - timedelta(
                minutes=step.minutes_before_procedure
            )
        )

        if reminder.scheduled_at != expected_time:
            return None

        # Preserve the existing pre-procedure delivery
        # boundary. Do not issue instructions after expiry.
        if step.minutes_before_procedure <= 0:
            continue

        # Do not send preparation instructions that were
        # already overdue when the appointment was created.
        if expected_time <= procedure.created_at:
            continue

        if reminder.created_at > expected_time:
            continue

        eligible_ids.append(reminder.pk)

    # An appointment whose assigned protocol has changed
    # structurally requires review before automatic delivery.
    if seen != set(steps):
        return None

    if not eligible_ids:
        return None

    return {
        "pk__in": tuple(sorted(eligible_ids)),
        "procedure_id": procedure.pk,
        "procedure__patient_id": patient.pk,
        "procedure__patient__phone_number__in": (
            phone, "+" + phone
        ),
        "procedure__protocol_id": procedure.protocol_id,
        "procedure__protocol__is_active": True,
        "procedure__scheduled_at": procedure.scheduled_at,
        "procedure__created_at": procedure.created_at,
        "procedure__status__in": DELIVERY_ELIGIBLE_STATUSES,
        "prep_step__protocol_id": procedure.protocol_id,
        "scheduled_at__gt": procedure.created_at,
    }


def validate_claimed_protocol_reminder(reminder, scope):
    """Recheck recipient, appointment, timing and claim ownership."""

    if not getattr(
        settings, "HTTPS_SCHEDULER_PROTOCOL_ENABLED", False
    ):
        raise PermissionError("Protocol scheduling disabled.")

    current_scope = get_protocol_reminder_scope()

    if current_scope is None or current_scope != scope:
        raise PermissionError("Protocol reminder scope changed.")

    now = timezone.now()

    if (
        reminder.next_attempt_at is None
        or reminder.next_attempt_at <= now
        or reminder.delivery_attempts < 1
    ):
        raise PermissionError("Reminder claim unavailable.")

    fresh = (
        Reminder.objects
        .filter(**current_scope)
        .filter(
            pk=reminder.pk,
            status="pending",
            confirmed_at__isnull=True,
            scheduled_at__lte=now,
            scheduled_at__gte=now - timedelta(hours=2),
            procedure__scheduled_at__gt=now,
            next_attempt_at=reminder.next_attempt_at,
            delivery_attempts=reminder.delivery_attempts,
        )
        .select_related(
            "procedure__patient",
            "procedure__protocol",
            "prep_step",
        )
        .first()
    )

    if fresh is None:
        raise PermissionError(
            "Claimed reminder outside current protocol scope."
        )

    expected_time = (
        fresh.procedure.scheduled_at
        - timedelta(
            minutes=fresh.prep_step.minutes_before_procedure
        )
    )

    if (
        fresh.prep_step.minutes_before_procedure <= 0
        or fresh.scheduled_at != expected_time
        or fresh.created_at > expected_time
        or fresh.procedure.created_at >= expected_time
    ):
        raise PermissionError("Reminder timing changed.")

    return fresh
