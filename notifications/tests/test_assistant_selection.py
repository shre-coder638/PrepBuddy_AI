from unittest.mock import Mock, patch

import pytest
from django.utils import timezone

from notifications.assistant_selection import (
    select_registered_patient,
    select_upcoming_procedure,
    ELIGIBLE_PREPARATION_STATUSES,
)


@pytest.mark.parametrize("count, expected", [
    (0, "missing"),
    (1, "selected"),
    (2, "ambiguous"),
])
def test_patient_identity_selection(count, expected):
    patients = [Mock() for _ in range(count)]

    with patch(
        "notifications.assistant_selection.Patient.objects.filter"
    ) as query:

        query.return_value.order_by.return_value.__getitem__.return_value = patients

        patient, status = select_registered_patient(
            "919000000000"
        )

        query.assert_called_once_with(
            phone_number__in=[
                "919000000000",
                "+919000000000",
            ]
        )

        assert status == expected

        if count == 1:
            assert patient is patients[0]
        else:
            assert patient is None


@pytest.mark.parametrize("phone", [
    None, "", True, 123, "abc", "+919000000000",
])
def test_invalid_phone_rejected(phone):

    with patch(
        "notifications.assistant_selection.Patient.objects.filter"
    ) as query:

        assert select_registered_patient(phone) == (
            None, "invalid"
        )

        query.assert_not_called()


@pytest.mark.parametrize("count, expected", [
    (0, "missing"),
    (1, "selected"),
    (2, "ambiguous"),
])
def test_procedure_selection(count, expected):

    patient = Mock()
    procedures = [Mock() for _ in range(count)]
    at = timezone.now()

    with patch(
        "notifications.assistant_selection.Procedure.objects.filter"
    ) as query:

        related = query.return_value.select_related
        ordered = related.return_value.order_by

        ordered.return_value.__getitem__.return_value = procedures

        procedure, status = select_upcoming_procedure(
            patient,
            at=at,
        )

        query.assert_called_once_with(
            patient=patient,
            status__in=ELIGIBLE_PREPARATION_STATUSES,
            scheduled_at__gte=at,
        )

        related.assert_called_once_with("protocol")
        ordered.assert_called_once_with("scheduled_at", "pk")

        assert status == expected

        if count == 1:
            assert procedure is procedures[0]
        else:
            assert procedure is None


def test_eligible_status_policy():

    assert set(ELIGIBLE_PREPARATION_STATUSES) == {
        "scheduled",
        "prep_in_progress",
        "ready",
        "attention_needed",
    }

    assert "cancelled" not in ELIGIBLE_PREPARATION_STATUSES
    assert "completed" not in ELIGIBLE_PREPARATION_STATUSES
