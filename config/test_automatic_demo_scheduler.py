"""Regression tests for restricted automatic demo scheduling."""

import json
from datetime import timedelta
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch

import pytest

from django.db import connection, connections, transaction
from django.utils import timezone

from config.test_targeted_demo_reminder import (
    demo,
    demo_database_records,
    reminder_snapshot,
)
from config.test_https_scheduler import scheduler_client, tick
from config.test_https_scheduler_client import fake_session, TOKEN

from notifications.tasks import process_due_reminders
from notifications.demo_reminder import (
    get_automatic_demo_reminder_scope,
    validate_automatic_demo_mode,
)
from config.scheduler_execution import (
    SCHEDULER_LOCK_ID,
    run_demo_reminder_tick,
)
from deploy.https_scheduler import (
    run_tick,
    SchedulerError,
    SchedulerConfigurationError,
)


AUTO_BODY = '{"mode":"automatic-demo"}'
AUTO_MODE = "automatic-demo-reminders"
SEND = "notifications.whatsapp.send_openwa_message"


def enable_automatic(settings):
    settings.HTTPS_SCHEDULER_DEMO_AUTO_ENABLED = True
    settings.HTTPS_SCHEDULER_DEMO_REMINDER_ID = ""


@pytest.fixture
def automatic_config(demo):
    enable_automatic(demo)
    return demo


@pytest.fixture
def automatic_records(demo_database_records, demo):
    enable_automatic(demo)
    return demo_database_records


def execute_automatic():
    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )


def test_automatic_requires_explicit_enablement(automatic_config):
    automatic_config.HTTPS_SCHEDULER_DEMO_AUTO_ENABLED = False

    with pytest.raises(PermissionError):
        validate_automatic_demo_mode()


@pytest.mark.parametrize("name,value", [
    ("HTTPS_SCHEDULER_DEMO_REMINDER_ID", "528"),
    ("HTTPS_SCHEDULER_ENABLED", False),
    ("STAGING_MODE", False),
    ("STAGING_WHATSAPP_DEMO_ENABLED", False),
    ("STAGING_OPENWA_WEBHOOK_ENABLED", False),
    ("WHATSAPP_SEND_ENABLED", False),
    ("HTTPS_SCHEDULER_RECONCILE_ENABLED", True),
    ("HTTPS_SCHEDULER_DELIVERY_ENABLED", True),
    ("EMAIL_SEND_ENABLED", True),
    ("ANN_RECORD_EXPERIENCES", True),
])
def test_automatic_configuration_rejected(
    automatic_config, name, value,
):
    setattr(automatic_config, name, value)

    with pytest.raises(PermissionError):
        validate_automatic_demo_mode()


def test_unscoped_delivery_blocked(automatic_config):
    with pytest.raises(PermissionError):
        process_due_reminders.run(batch_size=1)


def test_combined_selection_modes_blocked(automatic_config):
    with pytest.raises(PermissionError):
        process_due_reminders.run(
            batch_size=1,
            demo_auto=True,
            demo_reminder_id=528,
        )


def test_automatic_large_batch_blocked(automatic_config):
    with pytest.raises(PermissionError):
        process_due_reminders.run(
            batch_size=2,
            demo_auto=True,
        )


@pytest.mark.django_db
def test_automatic_delivery_and_duplicate_prevention(
    automatic_records,
):
    records = automatic_records
    unrelated_before = reminder_snapshot(records.unrelated)

    with patch(
        SEND,
        return_value={"messageId": "automatic-demo-001"},
    ) as sender:

        execute_automatic()

        sender.assert_called_once()

        payload = sender.call_args.kwargs

        assert payload["dedupe_key"] == (
            f"reminder:{records.target.pk}:standard"
        )

        assert records.step.instruction in payload["text"]

        records.target.refresh_from_db()

        assert records.target.status == "sent"
        assert records.target.delivery_attempts == 1
        assert records.target.delivery_status == "accepted"

        assert records.target.openwa_message_id == (
            "automatic-demo-001"
        )

        after = reminder_snapshot(records.target)

        execute_automatic()

        sender.assert_called_once()

        assert reminder_snapshot(records.target) == after

    assert reminder_snapshot(
        records.unrelated
    ) == unrelated_before


@pytest.mark.django_db
@pytest.mark.parametrize("change", [
    "future_reminder",
    "stale_reminder",
    "confirmed",
    "retry_not_due",
    "exhausted_attempts",
    "expired_procedure",
    "cancelled_procedure",
    "attention_needed",
    "incorrect_procedure_name",
    "ambiguous_procedure",
    "inactive_protocol",
    "critical_step",
    "modified_instruction",
])
def test_automatic_ineligible_records_unchanged(
    automatic_records, change,
):
    records = automatic_records

    from procedures.models import Procedure
    from notifications.tasks import MAX_DELIVERY_ATTEMPTS

    now = timezone.now()

    if change == "future_reminder":
        records.target.scheduled_at = now + timedelta(minutes=5)
        records.target.save(update_fields=["scheduled_at"])

    elif change == "stale_reminder":
        records.target.scheduled_at = now - timedelta(hours=3)
        records.target.save(update_fields=["scheduled_at"])

    elif change == "confirmed":
        records.target.status = "confirmed"
        records.target.save(update_fields=["status"])

    elif change == "retry_not_due":
        records.target.next_attempt_at = now + timedelta(minutes=5)
        records.target.save(update_fields=["next_attempt_at"])

    elif change == "exhausted_attempts":
        records.target.delivery_attempts = MAX_DELIVERY_ATTEMPTS
        records.target.save(update_fields=["delivery_attempts"])

    elif change == "expired_procedure":
        records.procedure.scheduled_at = now - timedelta(minutes=1)
        records.procedure.save(update_fields=["scheduled_at"])

    elif change in ("cancelled_procedure", "attention_needed"):
        records.procedure.status = (
            "cancelled"
            if change == "cancelled_procedure"
            else "attention_needed"
        )
        records.procedure.save(update_fields=["status"])

    elif change == "incorrect_procedure_name":
        records.procedure.procedure_name = "Other appointment"
        records.procedure.save(update_fields=["procedure_name"])

    elif change == "ambiguous_procedure":
        Procedure.objects.create(
            patient=records.patient,
            protocol=records.protocol,
            procedure_name="Second synthetic appointment",
            scheduled_at=now + timedelta(hours=1),
            status="scheduled",
        )

    elif change == "inactive_protocol":
        records.protocol.is_active = False
        records.protocol.save(update_fields=["is_active"])

    elif change == "critical_step":
        records.step.is_critical = True
        records.step.save(update_fields=["is_critical"])

    elif change == "modified_instruction":
        records.step.instruction = "Modified instruction"
        records.step.save(update_fields=["instruction"])

    before = reminder_snapshot(records.target)
    unrelated_before = reminder_snapshot(records.unrelated)

    with patch(SEND) as sender:
        execute_automatic()
        sender.assert_not_called()

    assert reminder_snapshot(records.target) == before
    assert reminder_snapshot(records.unrelated) == unrelated_before


@pytest.mark.django_db
def test_automatic_ambiguous_patient_blocked(automatic_records):
    from patients.models import Patient

    records = automatic_records

    Patient.objects.create(
        first_name="Duplicate",
        last_name="Synthetic",
        phone_number="+" + records.patient.phone_number,
    )

    before = reminder_snapshot(records.target)

    with patch(SEND) as sender:
        with pytest.raises(PermissionError):
            execute_automatic()

        sender.assert_not_called()

    assert reminder_snapshot(records.target) == before


@pytest.mark.django_db
def test_automatic_changed_scope_blocks_send(automatic_records):
    scope = get_automatic_demo_reminder_scope()

    assert scope is not None

    with patch(
        "notifications.demo_reminder.get_automatic_demo_reminder_scope",
        side_effect=[scope, None],
    ), patch(SEND) as sender:

        execute_automatic()

        sender.assert_not_called()

    automatic_records.target.refresh_from_db()

    assert automatic_records.target.status == "pending"
    assert automatic_records.target.sent_at is None


@pytest.mark.django_db
def test_automatic_successive_procedures(
    automatic_records, demo,
):
    from procedures.models import Procedure
    from reminders.models import Reminder

    records = automatic_records
    now = timezone.now()

    with patch(
        SEND,
        side_effect=[
            {"messageId": "automatic-first"},
            {"messageId": "automatic-second"},
        ],
    ) as sender:

        execute_automatic()

        sender.assert_called_once()

        records.target.refresh_from_db()
        assert records.target.status == "sent"

        Procedure.objects.filter(
            pk=records.procedure.pk
        ).update(
            scheduled_at=now - timedelta(minutes=1)
        )

        second = Procedure.objects.create(
            patient=records.patient,
            protocol=records.protocol,
            procedure_name="PrepBuddy Live WhatsApp Test",
            scheduled_at=now + timedelta(minutes=30),
            status="scheduled",
        )

        reminder, _ = Reminder.objects.get_or_create(
            procedure=second,
            prep_step=records.step,
            defaults={
                "scheduled_at": now - timedelta(minutes=1),
                "status": "pending",
            },
        )

        Reminder.objects.filter(pk=reminder.pk).update(
            scheduled_at=now - timedelta(minutes=1)
        )

        execute_automatic()

        assert sender.call_count == 2

        reminder.refresh_from_db()

        assert reminder.status == "sent"
        assert reminder.openwa_message_id == "automatic-second"

        assert demo.HTTPS_SCHEDULER_DEMO_REMINDER_ID == ""


@pytest.mark.parametrize("status", ["ok", "busy"])
def test_automatic_api_dispatch(
    scheduler_client, settings, status,
):
    enable_automatic(settings)

    with patch(
        "config.scheduler_execution.run_demo_reminder_tick",
        return_value={"status": status, "mode": AUTO_MODE},
    ) as automatic, patch(
        "config.scheduler_execution.run_delivery_tick"
    ) as general, patch(
        "config.scheduler_execution.run_reconciliation_tick"
    ) as reconcile:

        response = tick(scheduler_client, body=AUTO_BODY)

        assert response.status_code == 200
        assert response.json() == {
            "status": status,
            "mode": AUTO_MODE,
        }

        automatic.assert_called_once_with(automatic=True)
        general.assert_not_called()
        reconcile.assert_not_called()


@pytest.mark.parametrize("enabled,body", [
    (True, "{}"),
    (False, AUTO_BODY),
])
def test_scheduler_mode_mismatch(
    scheduler_client, settings, enabled, body,
):
    settings.HTTPS_SCHEDULER_DEMO_AUTO_ENABLED = enabled

    with patch(
        "config.scheduler_execution.run_demo_reminder_tick"
    ) as automatic, patch(
        "config.scheduler_execution.run_delivery_tick"
    ) as general:

        response = tick(scheduler_client, body=body)

        assert response.status_code == 403
        automatic.assert_not_called()
        general.assert_not_called()


def test_unauthorized_automatic_request(
    scheduler_client, settings,
):
    enable_automatic(settings)

    with patch(
        "config.scheduler_execution.run_demo_reminder_tick"
    ) as automatic:

        response = tick(
            scheduler_client,
            token="invalid",
            body=AUTO_BODY,
        )

        assert response.status_code == 401
        automatic.assert_not_called()


@pytest.mark.parametrize("status", ["ok", "busy"])
def test_automatic_client_request(status):
    result = {"status": status, "mode": AUTO_MODE}

    session = fake_session(
        body=json.dumps(result).encode()
    )

    assert run_tick(
        session, TOKEN, automatic=True
    ) == result

    assert session.post.call_args.kwargs["data"] == (
        AUTO_BODY.encode()
    )


@pytest.mark.parametrize("mode", [
    "heartbeat-only",
    "reconciliation",
    "reconciliation-and-delivery",
    "targeted-demo-reminder",
])
def test_automatic_client_rejects_other_modes(mode):
    session = fake_session(
        body=json.dumps(
            {"status": "ok", "mode": mode}
        ).encode()
    )

    with pytest.raises(SchedulerError):
        run_tick(session, TOKEN, automatic=True)


def test_automatic_client_configuration_rejection():
    session = fake_session(status=403)

    with pytest.raises(SchedulerConfigurationError):
        run_tick(session, TOKEN, automatic=True)


@pytest.mark.django_db(transaction=True)
def test_automatic_execution_is_bounded(automatic_config):
    if connection.vendor != "postgresql":
        pytest.skip("Requires PostgreSQL.")

    with patch(
        "notifications.tasks.process_due_reminders.run"
    ) as deliver:

        result = run_demo_reminder_tick(automatic=True)

        assert result == {
            "status": "ok",
            "mode": AUTO_MODE,
        }

        deliver.assert_called_once_with(
            batch_size=1,
            demo_auto=True,
        )


@pytest.mark.django_db(transaction=True)
def test_automatic_respects_scheduler_lock(automatic_config):
    if connection.vendor != "postgresql":
        pytest.skip("Requires PostgreSQL.")

    def competing_tick():
        try:
            return run_demo_reminder_tick(automatic=True)
        finally:
            connections.close_all()

    with patch(
        "notifications.tasks.process_due_reminders.run"
    ) as deliver:

        with transaction.atomic():
            with connection.cursor() as cursor:
                cursor.execute(
                    "SELECT pg_try_advisory_xact_lock(%s)",
                    [SCHEDULER_LOCK_ID],
                )

                assert cursor.fetchone()[0] is True

            with ThreadPoolExecutor(max_workers=1) as pool:
                result = pool.submit(
                    competing_tick
                ).result(timeout=10)

            assert result == {
                "status": "busy",
                "mode": AUTO_MODE,
            }

            deliver.assert_not_called()

@pytest.mark.parametrize("function_name", [
    "run_reconciliation_tick",
    "run_delivery_tick",
])
def test_general_execution_blocked_in_automatic_mode(
    automatic_config, function_name,
):
    from config import scheduler_execution

    execute = getattr(scheduler_execution, function_name)

    with patch(
        "notifications.tasks.check_missed_reminders.run"
    ) as reconcile, patch(
        "notifications.tasks.process_due_reminders.run"
    ) as deliver, patch(
        "notifications.tasks._send_pending_missed_reminder_whatsapp_alerts"
    ) as alerts:

        with pytest.raises(PermissionError):
            execute()

        reconcile.assert_not_called()
        deliver.assert_not_called()
        alerts.assert_not_called()
