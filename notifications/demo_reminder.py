"""Restricted reminder delivery for synthetic staging tests."""

import re

from django.conf import settings
from django.utils import timezone

from .assistant_selection import (
    select_registered_patient,
    select_upcoming_procedure,
)


DEMO_PROTOCOL_ID = 17
DEMO_PROCEDURE_NAME = "PrepBuddy Live WhatsApp Test"
DEMO_STEP_TITLE = "Read Demo Notice"
DEMO_INSTRUCTION = (
    "This is a synthetic demonstration notice. "
    "No medical action is required."
)


def configured_demo_reminder_id():
    required = (
        "STAGING_MODE",
        "STAGING_WHATSAPP_DEMO_ENABLED",
        "STAGING_OPENWA_WEBHOOK_ENABLED",
        "HTTPS_SCHEDULER_ENABLED",
        "WHATSAPP_SEND_ENABLED",
    )

    forbidden = (
        "HTTPS_SCHEDULER_RECONCILE_ENABLED",
        "HTTPS_SCHEDULER_DELIVERY_ENABLED",
        "EMAIL_SEND_ENABLED",
        "ANN_RECORD_EXPERIENCES",
    )

    if not all(getattr(settings, name, False) for name in required):
        raise PermissionError("Demo delivery prerequisites missing.")

    if any(getattr(settings, name, False) for name in forbidden):
        raise PermissionError("Conflicting demo delivery configuration.")

    value = getattr(
        settings, "HTTPS_SCHEDULER_DEMO_REMINDER_ID", ""
    )

    if not isinstance(value, str) or not re.fullmatch(
        r"[1-9][0-9]{0,17}", value
    ):
        raise PermissionError("Invalid configured demo reminder.")

    return int(value)


def get_demo_reminder_scope(reminder_id):
    if (
        type(reminder_id) is not int
        or reminder_id != configured_demo_reminder_id()
    ):
        raise PermissionError("Reminder not authorized.")

    phone = getattr(settings, "DEMO_ALLOWED_PHONE", "")

    if not re.fullmatch(r"[1-9][0-9]{7,14}", phone):
        raise PermissionError("Invalid demo recipient.")

    patient, status = select_registered_patient(phone)

    if status != "selected":
        raise PermissionError("Demo patient not uniquely identified.")

    procedure, status = select_upcoming_procedure(patient)

    if (
        status != "selected"
        or procedure.protocol_id != DEMO_PROTOCOL_ID
        or procedure.procedure_name != DEMO_PROCEDURE_NAME
    ):
        raise PermissionError("Demo procedure not uniquely identified.")

    return {
        "procedure_id": procedure.pk,
        "procedure__patient_id": patient.pk,
        "procedure__patient__phone_number__in": (
            phone, "+" + phone
        ),
        "procedure__procedure_name": DEMO_PROCEDURE_NAME,
        "procedure__protocol_id": DEMO_PROTOCOL_ID,
        "procedure__protocol__is_active": True,
        "prep_step__protocol_id": DEMO_PROTOCOL_ID,
        "prep_step__title": DEMO_STEP_TITLE,
        "prep_step__instruction": DEMO_INSTRUCTION,
        "prep_step__is_critical": False,
    }


def validate_claimed_demo_reminder(reminder, reminder_id, scope):
    procedure = reminder.procedure
    patient = procedure.patient
    step = reminder.prep_step
    now = timezone.now()

    if not (
        reminder.pk == reminder_id
        and reminder_id == configured_demo_reminder_id()
        and procedure.pk == scope["procedure_id"]
        and patient.pk == scope["procedure__patient_id"]
        and patient.phone_number
            in scope["procedure__patient__phone_number__in"]
        and procedure.protocol_id == DEMO_PROTOCOL_ID
        and procedure.procedure_name == DEMO_PROCEDURE_NAME
        and procedure.status not in (
            "cancelled", "completed", "attention_needed"
        )
        and procedure.scheduled_at > now
        and reminder.scheduled_at <= now
        and reminder.status == "pending"
        and step.protocol_id == DEMO_PROTOCOL_ID
        and step.title == DEMO_STEP_TITLE
        and step.instruction == DEMO_INSTRUCTION
        and step.is_critical is False
    ):
        raise PermissionError("Claimed reminder outside demo scope.")
