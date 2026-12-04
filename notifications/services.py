
from django.conf import settings

from reminders.models import Reminder

from .whatsapp import send_whatsapp_template


def send_reminder(reminder: Reminder):
    from .presentation_reminders import (
        is_reserved_presentation_reminder,
    )

    if is_reserved_presentation_reminder(reminder):
        raise PermissionError(
            "Presentation reminders require scoped delivery."
        )

    patient = reminder.procedure.patient
    step = reminder.prep_step
    procedure = reminder.procedure

    confirmation_options = {}

    if (
        getattr(settings, "HTTPS_SCHEDULER_PROTOCOL_ENABLED", False)
        and not step.requires_confirmation
    ):
        confirmation_options["requires_confirmation"] = False

    result = send_whatsapp_template(
        phone_number=patient.phone_number,
        patient_name=patient.first_name,
        procedure_name=procedure.procedure_name,
        preparation_step=step.title,
        instructions=step.instruction,
        dedupe_key=f"reminder:{reminder.pk}:standard",
        purpose="standard_reminder",
        **confirmation_options,
    )

    return result
