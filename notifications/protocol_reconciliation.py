"""Database-only reconciliation for the approved protocol test recipient."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.utils import timezone

from patients.models import Patient
from procedures.models import Procedure
from protocols.models import PrepStep
from reminders.models import Reminder
from .assistant_selection import (
    ELIGIBLE_PREPARATION_STATUSES, select_registered_patient,
)
from .models import WhatsAppOutboundMessage
from .presentation_reminders import is_reserved_presentation_reminder
from .whatsapp import _payload_hash, format_whatsapp_reminder


def _selected_procedure(patient, at):
    # Reconcile the unique ongoing appointment, or one recently expired
    # appointment. Never sweep historical or other patients' records.
    matches = list(Procedure.objects.filter(
        patient_id=patient.pk,
        status__in=ELIGIBLE_PREPARATION_STATUSES,
        scheduled_at__gte=at - timedelta(hours=2),
    ).order_by("scheduled_at", "pk")[:2])
    return matches[0] if len(matches) == 1 else None


def _verified_information_delivery(reminder):
    if (
        reminder.status != "sent"
        or reminder.prep_step.requires_confirmation
        or not reminder.sent_at
        or not reminder.openwa_message_id
        or reminder.delivery_status not in ("delivered", "read")
    ):
        return False
    patient = reminder.procedure.patient
    text = format_whatsapp_reminder(
        patient.first_name, reminder.procedure.procedure_name,
        reminder.prep_step.title, reminder.prep_step.instruction,
        requires_confirmation=False,
    )
    session = str(settings.OPENWA_SESSION_ID)
    chat = f"{settings.DEMO_ALLOWED_PHONE}@c.us"
    return WhatsAppOutboundMessage.objects.filter(
        dedupe_key=f"reminder:{reminder.pk}:standard",
        purpose="standard_reminder", status="accepted",
        openwa_session_id=session, chat_id=chat,
        message_text=text, payload_sha256=_payload_hash(session, chat, text),
        openwa_message_id=reminder.openwa_message_id,
        delivery_status__in=("delivered", "read"),
        accepted_at__gte=reminder.scheduled_at,
        accepted_at__lte=reminder.sent_at,
    ).exists()


def protocol_tracking_status(rows):
    """Read-only tracking calculation; never fabricate completion."""
    if not rows:
        return None
    if any(r.prep_step.is_critical and r.status in ("missed", "failed")
           for r in rows):
        return "attention_needed"
    if all(
        (r.status == "confirmed" and r.confirmed_at is not None)
        if r.prep_step.requires_confirmation else _verified_information_delivery(r)
        for r in rows
    ):
        return "ready"
    return "prep_in_progress"


def is_scoped_protocol_patient(procedure):
    """Apply new staff tracking rules only to the configured staging recipient."""
    phone = getattr(settings, "DEMO_ALLOWED_PHONE", "")
    return bool(
        getattr(settings, "STAGING_MODE", False)
        and getattr(settings, "HTTPS_SCHEDULER_PROTOCOL_ENABLED", False)
        and isinstance(phone, str) and phone
        and procedure.patient.phone_number in (phone, "+" + phone)
    )


def scoped_staff_tracking_status(procedure):
    """Use the same tracking rules without acquiring new row locks.

    Caller owns the existing procedure lock. Do not invoke the scheduler
    reconciliation transaction from the staff confirmation transaction.
    """
    from .protocol_scheduling import get_protocol_reminder_scope

    try:
        scope = get_protocol_reminder_scope()
    except PermissionError:
        return None
    if scope is None or scope["procedure_id"] != procedure.pk:
        return None
    rows = list(Reminder.objects.filter(procedure_id=procedure.pk)
                .select_related("procedure__patient", "prep_step").order_by("pk"))
    return protocol_tracking_status(rows)


def reconcile_protocol_tick():
    """Reconcile a single approved test appointment; never send externally.

    Return True only if the uniquely selected appointment remains eligible
    for scheduling. An expired appointment is reconciled but cannot send.
    """
    from .demo_reminder import validate_automatic_demo_mode
    from .tasks import _queue_missed_reminder_alert, _mark_procedure_attention_needed
    import re

    validate_automatic_demo_mode()
    if (
        not getattr(settings, "HTTPS_SCHEDULER_PROTOCOL_ENABLED", False)
        or getattr(settings, "HTTPS_SCHEDULER_PRESENTATION_ENABLED", False)
    ):
        raise PermissionError("Protocol reconciliation mode unavailable.")
    phone = getattr(settings, "DEMO_ALLOWED_PHONE", "")
    if not isinstance(phone, str) or not re.fullmatch(r"[1-9][0-9]{7,14}", phone):
        raise PermissionError("Invalid staging recipient.")
    patient, selection = select_registered_patient(phone)
    if selection != "selected":
        raise PermissionError("Staging recipient not uniquely identified.")

    with transaction.atomic():
        Patient.objects.select_for_update().get(pk=patient.pk)
        approved, selection = select_registered_patient(phone)
        if selection != "selected" or approved.pk != patient.pk:
            raise PermissionError("Staging recipient changed.")
        at = timezone.now()
        selected = _selected_procedure(patient, at)
        if selected is None:
            return False
        ids = list(Reminder.objects.filter(procedure_id=selected.pk)
                   .order_by("pk").values_list("pk", flat=True))
        if not ids:
            return False
        # Match existing staff confirmation lock order: reminder, procedure.
        locked = list(Reminder.objects.select_for_update().filter(pk__in=ids).order_by("pk"))
        procedure = Procedure.objects.select_for_update().get(pk=selected.pk)
        at = timezone.now()
        current = _selected_procedure(patient, at)
        if (
            current is None or current.pk != procedure.pk
            or procedure.patient_id != patient.pk
            or not procedure.protocol.is_active
            or procedure.procedure_name.startswith("PrepBuddy Presentation -")
            or len(locked) != len(ids)
        ):
            return False
        steps = {s.pk: s for s in PrepStep.objects.select_for_update()
                 .filter(protocol_id=procedure.protocol_id).order_by("pk")}
        rows = list(Reminder.objects.filter(procedure_id=procedure.pk)
                    .select_related("procedure__patient", "prep_step").order_by("pk"))
        if (
            [r.pk for r in rows] != ids
            or len(rows) != len(steps)
            or {r.prep_step_id for r in rows} != set(steps)
            or any(r.scheduled_at != procedure.scheduled_at - timedelta(
                minutes=steps[r.prep_step_id].minutes_before_procedure
            ) for r in rows)
            or any(is_reserved_presentation_reminder(r) for r in rows)
        ):
            return False

        expired = procedure.scheduled_at <= at
        for reminder in rows:
            step = reminder.prep_step
            verified_info = _verified_information_delivery(reminder)
            timed_out = (
                reminder.status == "sent" and step.requires_confirmation
                and reminder.confirmed_at is None and reminder.sent_at is not None
                and (expired or reminder.sent_at <= at - timedelta(hours=2))
            )
            # An unacknowledged information message is not a missed completion.
            # If there is no verified delivery by the appointment deadline,
            # record a delivery problem instead of pretending it was received.
            information_delivery_problem = (
                reminder.status == "sent" and not step.requires_confirmation
                and not verified_info and (expired or reminder.delivery_status == "failed")
            )
            # A past-due step which could never be dispatched under the
            # current scheduler policy must become a staff-review item,
            # not remain pending until the appointment expires. Do not
            # overwrite an outstanding claim/retry timestamp.
            pending_unsendable = (
                reminder.status == "pending"
                and reminder.scheduled_at <= at
                and (reminder.next_attempt_at is None or reminder.next_attempt_at <= at)
                and (
                    expired
                    or reminder.scheduled_at <= procedure.created_at
                    or reminder.created_at > reminder.scheduled_at
                    or reminder.scheduled_at < at - timedelta(hours=2)
                )
            )
            if timed_out or information_delivery_problem or pending_unsendable:
                updated = Reminder.objects.filter(
                    pk=reminder.pk, status=reminder.status,
                    confirmed_at__isnull=True,
                ).update(status="missed", next_attempt_at=None)
                if updated != 1:
                    raise RuntimeError("Reminder changed during reconciliation.")
                reminder.status = "missed"
            if reminder.status in ("missed", "failed"):
                _queue_missed_reminder_alert(reminder)

        target = protocol_tracking_status(rows)
        if target == "attention_needed":
            _mark_procedure_attention_needed(procedure)
        elif target is not None and procedure.status != "attention_needed" and not expired:
            if procedure.status != target:
                procedure.status = target
                procedure.save(update_fields=["status", "updated_at"])
        return not expired and procedure.status in ("scheduled", "prep_in_progress", "ready")
