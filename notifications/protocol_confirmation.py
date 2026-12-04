"""Conservative plain-DONE confirmation for restricted staging."""
from datetime import timedelta

from django.conf import settings
from django.db import transaction
from django.http import JsonResponse
from django.utils import timezone

from patients.models import Patient
from procedures.models import Procedure
from reminders.models import Reminder
from .models import ProcessedWhatsAppMessage, WhatsAppOutboundMessage
from .presentation_reminders import is_reserved_presentation_reminder
from .protocol_scheduling import get_protocol_reminder_scope
from .whatsapp import (
    _get_or_create_outbound, _payload_hash, format_whatsapp_reminder,
)


ACK = (
    "\u2705 Your preparation step has been confirmed!\n\n"
    "Thank you. PrepBuddy has recorded your confirmation."
)
NOTICE = (
    "I could not safely identify exactly one preparation step to confirm. "
    "No new confirmation has been recorded. Please contact your care team "
    "to clarify which step has been completed."
)


def _authorized_message(reminder, phone, at):
    """Check the durable outbound identity and exact current message."""
    if (
        not reminder.prep_step.requires_confirmation
        or not reminder.sent_at
        or not reminder.openwa_message_id
        or reminder.delivery_status == "failed"
        or not reminder.scheduled_at <= reminder.sent_at <= at
        or reminder.sent_at <= at - timedelta(hours=2)
    ):
        return False

    expected = format_whatsapp_reminder(
        reminder.procedure.patient.first_name,
        reminder.procedure.procedure_name,
        reminder.prep_step.title,
        reminder.prep_step.instruction,
        requires_confirmation=True,
    )
    session = str(settings.OPENWA_SESSION_ID)
    chat = f"{phone}@c.us"
    return WhatsAppOutboundMessage.objects.filter(
        dedupe_key=f"reminder:{reminder.pk}:standard",
        purpose="standard_reminder",
        openwa_session_id=session,
        chat_id=chat,
        message_text=expected,
        payload_sha256=_payload_hash(session, chat, expected),
        status="accepted",
        openwa_message_id=reminder.openwa_message_id,
        accepted_at__gte=reminder.scheduled_at,
        accepted_at__lte=reminder.sent_at,
    ).exclude(delivery_status="failed").exists()


def _select_candidate(patient, scope):
    # Count all outstanding confirmation-required sent reminders for
    # the selected appointment before filtering for valid delivery.
    # Invalid or ambiguous records must not silently disappear.
    candidates = list(
        Reminder.objects.select_for_update(of=("self",))
        .filter(
            procedure_id=scope["procedure_id"],
            procedure__patient_id=patient.pk,
            status="sent",
            confirmed_at__isnull=True,
            prep_step__requires_confirmation=True,
        )
        .order_by("pk")[:2]
    )
    if len(candidates) != 1:
        return None

    candidate = candidates[0]
    # Match existing staff-confirmation lock order (reminder, procedure).
    Procedure.objects.select_for_update().get(pk=scope["procedure_id"])
    current_scope = get_protocol_reminder_scope()
    if current_scope != scope:
        return None

    fresh = (
        Reminder.objects.filter(**scope)
        .filter(pk=candidate.pk, status="sent", confirmed_at__isnull=True,
                prep_step__requires_confirmation=True)
        .select_related("procedure__patient", "prep_step")
        .first()
    )
    if fresh is None:
        return None

    # An unresolved earlier send may actually have reached the patient.
    # Do not attribute a bare DONE to another step while that is possible.
    unresolved_ids = Reminder.objects.filter(
        procedure_id=scope["procedure_id"], status="pending",
        prep_step__requires_confirmation=True,
    ).values_list("pk", flat=True)
    if WhatsAppOutboundMessage.objects.filter(
        dedupe_key__in=[f"reminder:{pk}:standard" for pk in unresolved_ids],
        purpose="standard_reminder",
        status__in=("sending", "unknown", "accepted"),
    ).exists():
        return None

    if not _authorized_message(fresh, settings.DEMO_ALLOWED_PHONE, timezone.now()):
        return None
    return fresh


def handle_protocol_done(patient, message_record, sender):
    """Persist one decision per inbound ID before performing network I/O."""
    from .demo_reminder import validate_automatic_demo_mode
    from .assistant_selection import select_registered_patient
    from .views import (
        mark_whatsapp_message_processed, release_whatsapp_message_claim,
        send_openwa_message,
    )

    try:
        validate_automatic_demo_mode()
        if not getattr(settings, "HTTPS_SCHEDULER_PROTOCOL_ENABLED", False):
            raise PermissionError("Protocol scheduling disabled.")
        if getattr(settings, "HTTPS_SCHEDULER_PRESENTATION_ENABLED", False):
            raise PermissionError("Conflicting presentation mode.")
        approved, selection = select_registered_patient(settings.DEMO_ALLOWED_PHONE)
        if selection != "selected" or approved.pk != patient.pk:
            raise PermissionError("Recipient mismatch.")
    except PermissionError:
        mark_whatsapp_message_processed(message_record)
        return JsonResponse({"received": True, "confirmed": False}, status=403)

    notice_key = f"inbound:{message_record.message_id}:done_notice"
    ack_key = f"inbound:{message_record.message_id}:done_ack"
    with transaction.atomic():
        inbound = ProcessedWhatsAppMessage.objects.select_for_update().get(
            pk=message_record.pk
        )
        at = timezone.now()
        if (
            inbound.is_processed
            or inbound.processing_started_at is None
            or inbound.processing_started_at != message_record.processing_started_at
            or inbound.processing_started_at <= at - timedelta(minutes=5)
        ):
            return JsonResponse({"received": True, "confirmed": False,
                                 "reason": "Inbound claim lost"}, status=409)

        # Serialize separate inbound DONE messages for the same patient.
        Patient.objects.select_for_update().get(pk=patient.pk)
        approved, selection = select_registered_patient(settings.DEMO_ALLOWED_PHONE)
        if selection != "selected" or approved.pk != patient.pk:
            mark_whatsapp_message_processed(message_record)
            return JsonResponse({"received": True, "confirmed": False}, status=403)

        reminder = None
        if inbound.confirmed_reminder_id:
            # Retry only the already committed acknowledgement, never select again.
            reminder = inbound.confirmed_reminder
            if (
                reminder.procedure.patient_id != patient.pk
                or reminder.status != "confirmed"
                or not reminder.confirmed_at
                or is_reserved_presentation_reminder(reminder)
            ):
                mark_whatsapp_message_processed(message_record)
                return JsonResponse({"received": True, "confirmed": False}, status=403)
        elif not WhatsAppOutboundMessage.objects.filter(dedupe_key=notice_key).exists():
            scope = get_protocol_reminder_scope()
            if scope is not None and scope["procedure__patient_id"] == patient.pk:
                reminder = _select_candidate(patient, scope)
            if reminder is not None:
                confirmed_at = timezone.now()
                updated = Reminder.objects.filter(
                    pk=reminder.pk, status="sent", confirmed_at__isnull=True,
                    procedure__scheduled_at__gt=confirmed_at,
                    sent_at__gt=confirmed_at - timedelta(hours=2),
                    procedure__patient_id=patient.pk,
                    procedure__protocol__is_active=True,
                    prep_step__requires_confirmation=True,
                ).update(status="confirmed", confirmed_at=confirmed_at)
                if updated != 1:
                    reminder = None
                else:
                    inbound.confirmed_reminder = reminder
                    inbound.save(update_fields=["confirmed_reminder"])

        if reminder is None:
            text, key, purpose = NOTICE, notice_key, "done_notice"
        else:
            text, key, purpose = ACK, ack_key, "done_ack"

        # A negative decision is durable as well: a provider retry must not
        # turn an earlier ambiguous DONE into a later successful confirmation.
        _get_or_create_outbound(
            dedupe_key=key, purpose=purpose, chat_id=sender, text=text
        )

    response = {"received": True, "confirmed": reminder is not None}
    if reminder is not None:
        response["reminder_id"] = reminder.pk
    try:
        send_openwa_message(chat_id=sender, text=text, dedupe_key=key, purpose=purpose)
    except Exception:
        release_whatsapp_message_claim(message_record)
        response["acknowledgement_sent"] = False
        return JsonResponse(response, status=500)

    mark_whatsapp_message_processed(message_record)
    response["acknowledgement_sent"] = True
    return JsonResponse(response)
