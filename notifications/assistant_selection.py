"""Conservative identity and preparation procedure selection."""

from django.utils import timezone

from patients.models import Patient
from procedures.models import Procedure


ELIGIBLE_PREPARATION_STATUSES = (
    "scheduled",
    "prep_in_progress",
    "ready",
    "attention_needed",
)


def select_registered_patient(phone_number):
    """Resolve a unique patient across supported phone formats."""

    if (
        not isinstance(phone_number, str)
        or not phone_number
        or not phone_number.isascii()
        or not phone_number.isdigit()
    ):
        return None, "invalid"

    matches = list(
        Patient.objects.filter(
            phone_number__in=[
                phone_number,
                f"+{phone_number}",
            ]
        ).order_by("pk")[:2]
    )

    if not matches:
        return None, "missing"

    if len(matches) != 1:
        return None, "ambiguous"

    return matches[0], "selected"


def select_upcoming_procedure(patient, *, at=None):
    """Select only a uniquely assigned upcoming preparation procedure."""

    if at is None:
        at = timezone.now()

    matches = list(
        Procedure.objects.filter(
            patient=patient,
            status__in=ELIGIBLE_PREPARATION_STATUSES,
            scheduled_at__gte=at,
        )
        .select_related("protocol")
        .order_by("scheduled_at", "pk")[:2]
    )

    if not matches:
        return None, "missing"

    if len(matches) != 1:
        return None, "ambiguous"

    return matches[0], "selected"
