"""Safety tests for targeted synthetic reminder delivery."""

from datetime import timedelta
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from django.test import RequestFactory
from django.utils import timezone

from config.scheduler_api import scheduler_tick
from config.scheduler_execution import run_demo_reminder_tick

from notifications.demo_reminder import (
    configured_demo_reminder_id,
    get_demo_reminder_scope,
    validate_claimed_demo_reminder,
)

from notifications.tasks import process_due_reminders


@pytest.fixture
def demo(settings):
    settings.STAGING_MODE = True
    settings.STAGING_WHATSAPP_DEMO_ENABLED = True
    settings.STAGING_OPENWA_WEBHOOK_ENABLED = True
    settings.HTTPS_SCHEDULER_ENABLED = True
    settings.WHATSAPP_SEND_ENABLED = True

    settings.HTTPS_SCHEDULER_RECONCILE_ENABLED = False
    settings.HTTPS_SCHEDULER_DELIVERY_ENABLED = False
    settings.EMAIL_SEND_ENABLED = False
    settings.ANN_RECORD_EXPERIENCES = False

    settings.HTTPS_SCHEDULER_DEMO_REMINDER_ID = "466"
    settings.DEMO_ALLOWED_PHONE = "15550123456"

    settings.HTTPS_SCHEDULER_TOKEN = "S" * 48
    settings.STAGING_ACCESS_TOKEN = "A" * 48
    settings.ANN_SERVICE_TOKEN = "B" * 48
    settings.ALLOWED_HOSTS = ["testserver"]

    return settings


@pytest.fixture
def records(demo):
    now = timezone.now()

    patient = SimpleNamespace(
        pk=100,
        phone_number=demo.DEMO_ALLOWED_PHONE,
    )

    procedure = SimpleNamespace(
        pk=200,
        patient=patient,
        protocol_id=17,
        procedure_name="PrepBuddy Live WhatsApp Test",
        status="scheduled",
        scheduled_at=now + timedelta(hours=1),
    )

    step = SimpleNamespace(
        protocol_id=17,
        title="Read Demo Notice",
        instruction=(
            "This is a synthetic demonstration notice. "
            "No medical action is required."
        ),
        is_critical=False,
    )

    reminder = SimpleNamespace(
        pk=466,
        id=466,
        procedure=procedure,
        prep_step=step,
        scheduled_at=now - timedelta(minutes=1),
        status="pending",
        delivery_attempts=1,
    )

    return reminder


@pytest.fixture
def selection(records):
    with patch(
        "notifications.demo_reminder.select_registered_patient",
        return_value=(records.procedure.patient, "selected"),
    ) as patient_selector, patch(
        "notifications.demo_reminder.select_upcoming_procedure",
        return_value=(records.procedure, "selected"),
    ) as procedure_selector:

        yield patient_selector, procedure_selector


def test_valid_configured_id(demo):
    assert configured_demo_reminder_id() == 466


@pytest.mark.parametrize("value", [
    "", "0", "-1", "abc", "466.0",
    "0466", "4 66", "9" * 19, 466, True,
])
def test_invalid_id_rejected(demo, value):
    demo.HTTPS_SCHEDULER_DEMO_REMINDER_ID = value

    with pytest.raises(PermissionError):
        configured_demo_reminder_id()


@pytest.mark.parametrize("flag", [
    "STAGING_MODE",
    "STAGING_WHATSAPP_DEMO_ENABLED",
    "STAGING_OPENWA_WEBHOOK_ENABLED",
    "HTTPS_SCHEDULER_ENABLED",
    "WHATSAPP_SEND_ENABLED",
])
def test_missing_prerequisite_rejected(demo, flag):
    setattr(demo, flag, False)

    with pytest.raises(PermissionError):
        configured_demo_reminder_id()


@pytest.mark.parametrize("flag", [
    "HTTPS_SCHEDULER_RECONCILE_ENABLED",
    "HTTPS_SCHEDULER_DELIVERY_ENABLED",
    "EMAIL_SEND_ENABLED",
    "ANN_RECORD_EXPERIENCES",
])
def test_conflicting_configuration_rejected(demo, flag):
    setattr(demo, flag, True)

    with pytest.raises(PermissionError):
        configured_demo_reminder_id()


def test_other_reminder_id_rejected(demo):
    with pytest.raises(PermissionError):
        get_demo_reminder_scope(465)


def test_valid_scope(records, selection):
    scope = get_demo_reminder_scope(466)

    assert scope["procedure_id"] == 200
    assert scope["procedure__patient_id"] == 100
    assert scope["procedure__protocol_id"] == 17
    assert scope["prep_step__is_critical"] is False
    assert scope["procedure__protocol__is_active"] is True


@pytest.mark.parametrize("status", ["missing", "ambiguous"])
def test_patient_selection_rejected(selection, status):
    patient_selector, _ = selection
    patient_selector.return_value = (None, status)

    with pytest.raises(PermissionError):
        get_demo_reminder_scope(466)


@pytest.mark.parametrize("status", ["missing", "ambiguous"])
def test_procedure_selection_rejected(selection, status):
    _, procedure_selector = selection
    procedure_selector.return_value = (None, status)

    with pytest.raises(PermissionError):
        get_demo_reminder_scope(466)


def test_wrong_protocol_rejected(records, selection):
    records.procedure.protocol_id = 16

    with pytest.raises(PermissionError):
        get_demo_reminder_scope(466)


def test_wrong_procedure_name_rejected(records, selection):
    records.procedure.procedure_name = "Other procedure"

    with pytest.raises(PermissionError):
        get_demo_reminder_scope(466)


def test_valid_claim(records, selection):
    scope = get_demo_reminder_scope(466)

    validate_claimed_demo_reminder(
        records, 466, scope
    )


@pytest.mark.parametrize("target, field, value", [
    ("patient", "phone_number", "15550999999"),
    ("patient", "pk", 101),
    ("procedure", "protocol_id", 16),
    ("procedure", "pk", 201),
    ("procedure", "status", "cancelled"),
    ("procedure", "status", "completed"),
    ("procedure", "status", "attention_needed"),
    ("procedure", "procedure_name", "Other procedure"),
    ("step", "protocol_id", 16),
    ("step", "is_critical", True),
    ("step", "title", "Other step"),
    ("step", "instruction", "Different instruction"),
    ("reminder", "status", "confirmed"),
    ("reminder", "pk", 467),
])
def test_changed_claim_rejected(
    records, selection, target, field, value
):
    scope = get_demo_reminder_scope(466)

    objects = {
        "patient": records.procedure.patient,
        "procedure": records.procedure,
        "step": records.prep_step,
        "reminder": records,
    }

    setattr(objects[target], field, value)

    with pytest.raises(PermissionError):
        validate_claimed_demo_reminder(records, 466, scope)


def test_expired_procedure_rejected(records, selection):
    scope = get_demo_reminder_scope(466)

    records.procedure.scheduled_at = (
        timezone.now() - timedelta(minutes=1)
    )

    with pytest.raises(PermissionError):
        validate_claimed_demo_reminder(records, 466, scope)


def test_future_reminder_rejected(records, selection):
    scope = get_demo_reminder_scope(466)

    records.scheduled_at = (
        timezone.now() + timedelta(minutes=1)
    )

    with pytest.raises(PermissionError):
        validate_claimed_demo_reminder(records, 466, scope)


def test_targeted_scheduler_dispatch(demo):
    with patch(
        "config.scheduler_execution.connection"
    ) as connection, patch(
        "notifications.tasks.process_due_reminders.run"
    ) as delivery, patch(
        "notifications.tasks.check_missed_reminders.run"
    ) as reconciliation, patch(
        "notifications.tasks._send_pending_missed_reminder_whatsapp_alerts"
    ) as alerts:

        connection.vendor = "postgresql"
        connection.in_atomic_block = False
        connection.get_autocommit.return_value = True

        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.side_effect = [(True,), (True,)]

        result = run_demo_reminder_tick()

        assert result == {
            "status": "ok",
            "mode": "targeted-demo-reminder",
        }

        delivery.assert_called_once_with(
            batch_size=1,
            demo_reminder_id=466,
        )

        reconciliation.assert_not_called()
        alerts.assert_not_called()


def test_busy_scheduler_does_not_deliver(demo):
    with patch(
        "config.scheduler_execution.connection"
    ) as connection, patch(
        "notifications.tasks.process_due_reminders.run"
    ) as delivery:

        connection.vendor = "postgresql"
        connection.in_atomic_block = False
        connection.get_autocommit.return_value = True

        cursor = connection.cursor.return_value.__enter__.return_value
        cursor.fetchone.return_value = (False,)

        result = run_demo_reminder_tick()

        assert result["status"] == "busy"
        delivery.assert_not_called()


def scheduler_request(demo, body=b"{}", token=None):
    return RequestFactory().post(
        "/internal/scheduler/v1/tick/",
        data=body,
        content_type="application/json",
        HTTP_AUTHORIZATION=(
            "Bearer " + (
                demo.HTTPS_SCHEDULER_TOKEN
                if token is None else token
            )
        ),
    )


def test_api_dispatches_targeted_mode(demo):
    with patch(
        "notifications.tasks.scheduler_heartbeat.run",
        return_value={"success": True},
    ), patch(
        "config.scheduler_execution.run_demo_reminder_tick",
        return_value={
            "status": "ok",
            "mode": "targeted-demo-reminder",
        },
    ) as target, patch(
        "config.scheduler_execution.run_delivery_tick"
    ) as general:

        response = scheduler_tick(scheduler_request(demo))

        assert response.status_code == 200
        target.assert_called_once_with()
        general.assert_not_called()


def test_api_rejects_supplied_reminder_id(demo):
    with patch(
        "config.scheduler_execution.run_demo_reminder_tick"
    ) as target:

        response = scheduler_tick(
            scheduler_request(
                demo,
                body=b'{"reminder_id":465}',
            )
        )

        assert response.status_code == 400
        target.assert_not_called()


def test_api_rejects_invalid_token(demo):
    with patch(
        "config.scheduler_execution.run_demo_reminder_tick"
    ) as target:

        response = scheduler_tick(
            scheduler_request(demo, token="invalid")
        )

        assert response.status_code == 401
        target.assert_not_called()


def test_invalid_batch_size_rejected(demo):
    with pytest.raises(PermissionError):
        process_due_reminders.run(
            batch_size=2,
            demo_reminder_id=466,
        )


# Database-backed targeted reminder integration tests.

@pytest.fixture
def demo_database_records(demo, monkeypatch):
    from patients.models import Patient
    from protocols.models import PrepProtocol, PrepStep
    from procedures.models import Procedure
    from reminders.models import Reminder

    now = timezone.now()

    protocol = PrepProtocol.objects.create(
        name="Synthetic demonstration protocol",
        description="Non-clinical testing only",
        is_active=True,
    )

    # Use the test database protocol ID.
    # Production remains restricted to protocol 17.
    monkeypatch.setattr(
        "notifications.demo_reminder.DEMO_PROTOCOL_ID",
        protocol.pk,
    )

    step = PrepStep.objects.create(
        protocol=protocol,
        title="Read Demo Notice",
        instruction=(
            "This is a synthetic demonstration notice. "
            "No medical action is required."
        ),
        minutes_before_procedure=10,
        requires_confirmation=True,
        is_critical=False,
    )

    patient = Patient.objects.create(
        first_name="Synthetic",
        last_name="Patient",
        phone_number=demo.DEMO_ALLOWED_PHONE,
    )

    other_patient = Patient.objects.create(
        first_name="Unrelated",
        last_name="Patient",
        phone_number="15550999999",
    )

    procedure = Procedure.objects.create(
        patient=patient,
        protocol=protocol,
        procedure_name="PrepBuddy Live WhatsApp Test",
        scheduled_at=now + timedelta(minutes=5),
        status="scheduled",
    )

    other_procedure = Procedure.objects.create(
        patient=other_patient,
        protocol=protocol,
        procedure_name="Unrelated appointment",
        scheduled_at=now + timedelta(minutes=5),
        status="scheduled",
    )

    # Create the unrelated reminder first so it has
    # priority under the normal ID-based ordering.
    unrelated = Reminder.objects.create(
        procedure=other_procedure,
        prep_step=step,
        scheduled_at=now - timedelta(minutes=5),
        status="pending",
    )

    target = Reminder.objects.create(
        procedure=procedure,
        prep_step=step,
        scheduled_at=now - timedelta(minutes=5),
        status="pending",
    )

    demo.HTTPS_SCHEDULER_DEMO_REMINDER_ID = str(target.pk)

    return SimpleNamespace(
        target=target,
        unrelated=unrelated,
        patient=patient,
        procedure=procedure,
        protocol=protocol,
        step=step,
    )


def execute_targeted_delivery(records):
    process_due_reminders.run(
        batch_size=1,
        demo_reminder_id=records.target.pk,
    )


def reminder_snapshot(reminder):
    from reminders.models import Reminder

    return Reminder.objects.filter(
        pk=reminder.pk
    ).values().get()


@pytest.mark.django_db
def test_database_only_targeted_reminder_delivered(
    demo_database_records,
):
    records = demo_database_records
    unrelated_before = reminder_snapshot(records.unrelated)

    assert records.unrelated.pk < records.target.pk

    with patch(
        "notifications.whatsapp.send_openwa_message",
        return_value={"messageId": "synthetic-delivery-001"},
    ) as sender:

        execute_targeted_delivery(records)

        sender.assert_called_once()

        payload = sender.call_args.kwargs

        assert payload["chat_id"] == (
            records.patient.phone_number + "@c.us"
        )

        assert "Read Demo Notice" in payload["text"]
        assert records.step.instruction in payload["text"]

        assert payload["dedupe_key"] == (
            f"reminder:{records.target.pk}:standard"
        )

        assert payload["purpose"] == "standard_reminder"

    records.target.refresh_from_db()

    assert records.target.status == "sent"
    assert records.target.sent_at is not None
    assert records.target.delivery_attempts == 1
    assert records.target.delivery_status == "accepted"
    assert records.target.openwa_message_id == (
        "synthetic-delivery-001"
    )

    assert reminder_snapshot(
        records.unrelated
    ) == unrelated_before


@pytest.mark.django_db
def test_database_repeated_tick_does_not_resend(
    demo_database_records,
):
    records = demo_database_records

    with patch(
        "notifications.whatsapp.send_openwa_message",
        return_value={"messageId": "synthetic-repeat-001"},
    ) as sender:

        execute_targeted_delivery(records)

        after_first = reminder_snapshot(records.target)

        execute_targeted_delivery(records)

        sender.assert_called_once()

        assert reminder_snapshot(
            records.target
        ) == after_first


@pytest.mark.django_db
def test_database_failed_delivery_preserves_pending(
    demo_database_records,
):
    records = demo_database_records
    unrelated_before = reminder_snapshot(records.unrelated)

    with patch(
        "notifications.whatsapp.send_openwa_message",
        side_effect=RuntimeError("Simulated delivery failure"),
    ) as sender:

        execute_targeted_delivery(records)

        records.target.refresh_from_db()

        assert records.target.status == "pending"
        assert records.target.sent_at is None
        assert records.target.delivery_attempts == 1
        assert records.target.next_attempt_at > timezone.now()

        # Retry must not happen before the retry timestamp.
        execute_targeted_delivery(records)

        sender.assert_called_once()

    assert reminder_snapshot(
        records.unrelated
    ) == unrelated_before


@pytest.mark.django_db
def test_database_other_recipient_not_delivered(
    demo, demo_database_records,
):
    records = demo_database_records

    demo.HTTPS_SCHEDULER_DEMO_REMINDER_ID = str(
        records.unrelated.pk
    )

    before = reminder_snapshot(records.unrelated)
    target_before = reminder_snapshot(records.target)

    with patch(
        "notifications.whatsapp.send_openwa_message"
    ) as sender:

        process_due_reminders.run(
            batch_size=1,
            demo_reminder_id=records.unrelated.pk,
        )

        sender.assert_not_called()

    assert reminder_snapshot(records.unrelated) == before
    assert reminder_snapshot(records.target) == target_before


@pytest.mark.django_db
@pytest.mark.parametrize("change", [
    "critical",
    "instruction",
    "title",
    "inactive_protocol",
    "future_reminder",
    "stale_reminder",
    "exhausted_attempts",
    "retry_not_due",
])
def test_database_ineligible_reminder_unchanged(
    demo_database_records, change,
):
    records = demo_database_records

    if change == "critical":
        records.step.is_critical = True
        records.step.save(update_fields=["is_critical"])

    elif change == "instruction":
        records.step.instruction = "Modified instruction"
        records.step.save(update_fields=["instruction"])

    elif change == "title":
        records.step.title = "Modified title"
        records.step.save(update_fields=["title"])

    elif change == "inactive_protocol":
        records.protocol.is_active = False
        records.protocol.save(update_fields=["is_active"])

    elif change == "future_reminder":
        records.target.scheduled_at = (
            timezone.now() + timedelta(minutes=1)
        )
        records.target.save(update_fields=["scheduled_at"])

    elif change == "stale_reminder":
        records.target.scheduled_at = (
            timezone.now() - timedelta(hours=3)
        )
        records.target.save(update_fields=["scheduled_at"])

    elif change == "exhausted_attempts":
        from notifications.tasks import MAX_DELIVERY_ATTEMPTS

        records.target.delivery_attempts = MAX_DELIVERY_ATTEMPTS
        records.target.save(update_fields=["delivery_attempts"])

    elif change == "retry_not_due":
        records.target.next_attempt_at = (
            timezone.now() + timedelta(minutes=5)
        )
        records.target.save(update_fields=["next_attempt_at"])

    before = reminder_snapshot(records.target)
    unrelated_before = reminder_snapshot(records.unrelated)

    with patch(
        "notifications.whatsapp.send_openwa_message"
    ) as sender:

        execute_targeted_delivery(records)

        sender.assert_not_called()

    assert reminder_snapshot(records.target) == before
    assert reminder_snapshot(records.unrelated) == unrelated_before


@pytest.mark.django_db
@pytest.mark.parametrize("change", [
    "expired_procedure",
    "cancelled_procedure",
    "ambiguous_procedure",
    "ambiguous_patient",
    "incorrect_procedure_name",
])
def test_database_invalid_scope_rejected(
    demo_database_records, change,
):
    from patients.models import Patient
    from procedures.models import Procedure

    records = demo_database_records

    if change == "expired_procedure":
        records.procedure.scheduled_at = (
            timezone.now() - timedelta(minutes=1)
        )
        records.procedure.save(update_fields=["scheduled_at"])

    elif change == "cancelled_procedure":
        records.procedure.status = "cancelled"
        records.procedure.save(update_fields=["status"])

    elif change == "ambiguous_procedure":
        Procedure.objects.create(
            patient=records.patient,
            protocol=records.protocol,
            procedure_name="Second synthetic appointment",
            scheduled_at=timezone.now() + timedelta(hours=1),
            status="scheduled",
        )

    elif change == "ambiguous_patient":
        Patient.objects.create(
            first_name="Duplicate",
            last_name="Synthetic",
            phone_number="+" + records.patient.phone_number,
        )

    elif change == "incorrect_procedure_name":
        records.procedure.procedure_name = "Other appointment"
        records.procedure.save(update_fields=["procedure_name"])

    before = reminder_snapshot(records.target)
    unrelated_before = reminder_snapshot(records.unrelated)

    with patch(
        "notifications.whatsapp.send_openwa_message"
    ) as sender:

        with pytest.raises(PermissionError):
            execute_targeted_delivery(records)

        sender.assert_not_called()

    assert reminder_snapshot(records.target) == before
    assert reminder_snapshot(records.unrelated) == unrelated_before
