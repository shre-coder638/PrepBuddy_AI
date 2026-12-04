"""Regression tests for protocol-independent scheduling."""

from datetime import timedelta
from types import SimpleNamespace

import pytest
from django.utils import timezone

from patients.models import Patient
from procedures.models import Procedure
from protocols.models import PrepProtocol, PrepStep
from reminders.models import Reminder
from reminders.services import generate_reminders_for_procedure

from notifications.protocol_scheduling import (
    get_protocol_reminder_scope,
)


@pytest.fixture
def protocol_records(db, settings):
    phone = "15550100101"

    flags = {
        "STAGING_MODE": True,
        "STAGING_WHATSAPP_DEMO_ENABLED": True,
        "STAGING_OPENWA_WEBHOOK_ENABLED": True,
        "HTTPS_SCHEDULER_ENABLED": True,
        "HTTPS_SCHEDULER_DEMO_AUTO_ENABLED": True,
        "HTTPS_SCHEDULER_PRESENTATION_ENABLED": False,
        "HTTPS_SCHEDULER_DEMO_REMINDER_ID": "",
        "HTTPS_SCHEDULER_RECONCILE_ENABLED": False,
        "HTTPS_SCHEDULER_DELIVERY_ENABLED": False,
        "WHATSAPP_SEND_ENABLED": True,
        "EMAIL_SEND_ENABLED": False,
        "ANN_RECORD_EXPERIENCES": False,
        "DEMO_ALLOWED_PHONE": phone,
    }

    for key, value in flags.items():
        setattr(settings, key, value)

    patient = Patient.objects.create(
        first_name="Synthetic",
        last_name="ProtocolTest",
        phone_number=phone,
    )

    protocol = PrepProtocol.objects.create(
        name="Newly Created Arbitrary Protocol",
        is_active=True,
    )

    specifications = [
        ("earlier", 45, True, False),
        ("critical", 15, True, True),
        ("informational", 5, False, False),
        ("at_procedure", 0, False, False),
    ]

    steps = {}

    for order, (name, offset, confirm, critical) in enumerate(
        specifications, start=1
    ):
        steps[name] = PrepStep.objects.create(
            protocol=protocol,
            title=name,
            instruction="Software test instruction only.",
            minutes_before_procedure=offset,
            requires_confirmation=confirm,
            is_critical=critical,
            order=order,
        )

    procedure = Procedure.objects.create(
        patient=patient,
        protocol=protocol,
        procedure_name="Ordinary Appointment Name",
        scheduled_at=timezone.now() + timedelta(minutes=30),
        status="scheduled",
    )

    generate_reminders_for_procedure(procedure)

    reminders = {
        name: Reminder.objects.get(
            procedure=procedure,
            prep_step=step,
        )
        for name, step in steps.items()
    }

    return SimpleNamespace(
        patient=patient,
        protocol=protocol,
        procedure=procedure,
        steps=steps,
        reminders=reminders,
        phone=phone,
    )


def test_arbitrary_new_protocol_is_eligible(protocol_records):
    records = protocol_records

    scope = get_protocol_reminder_scope()

    assert scope is not None

    assert scope["procedure_id"] == records.procedure.pk

    assert scope["procedure__protocol_id"] == (
        records.protocol.pk
    )

    assert set(scope["pk__in"]) == {
        records.reminders["critical"].pk,
        records.reminders["informational"].pk,
    }

    assert records.steps["critical"].is_critical is True

    # Discovery is read-only.
    assert Reminder.objects.filter(
        procedure=records.procedure,
        status="pending",
        delivery_attempts=0,
    ).count() == 4


@pytest.mark.parametrize("status", [
    "cancelled",
    "completed",
    "attention_needed",
])
def test_ineligible_procedure_status(protocol_records, status):
    procedure = protocol_records.procedure
    procedure.status = status
    procedure.save(update_fields=["status"])

    assert get_protocol_reminder_scope() is None


def test_inactive_protocol_is_rejected(protocol_records):
    protocol = protocol_records.protocol
    protocol.is_active = False
    protocol.save(update_fields=["is_active"])

    assert get_protocol_reminder_scope() is None


def test_ambiguous_appointments_are_rejected(protocol_records):
    records = protocol_records

    Procedure.objects.create(
        patient=records.patient,
        protocol=records.protocol,
        procedure_name="Second ordinary appointment",
        scheduled_at=timezone.now() + timedelta(minutes=40),
        status="scheduled",
    )

    assert get_protocol_reminder_scope() is None


def test_changed_reminder_timing_is_rejected(protocol_records):
    reminder = protocol_records.reminders["critical"]

    reminder.scheduled_at += timedelta(minutes=1)
    reminder.save(update_fields=["scheduled_at"])

    assert get_protocol_reminder_scope() is None


def test_missing_protocol_reminder_is_rejected(protocol_records):
    protocol_records.reminders["critical"].delete()

    assert get_protocol_reminder_scope() is None


def test_legacy_presentation_appointment_is_rejected(
    protocol_records,
):
    procedure = protocol_records.procedure

    procedure.procedure_name = "PrepBuddy Presentation - X-ray"

    procedure.save(update_fields=["procedure_name"])

    assert get_protocol_reminder_scope() is None


def test_historical_presentation_ledger_is_rejected(
    protocol_records,
):
    from notifications.models import WhatsAppOutboundMessage

    records = protocol_records

    reminder = records.reminders["critical"]

    WhatsAppOutboundMessage.objects.create(
        purpose="presentation_reminder",
        dedupe_key=f"reminder:{reminder.pk}:standard",
        openwa_session_id="synthetic-session",
        chat_id=f"{records.phone}@c.us",
        message_text="Historical demonstration",
        payload_sha256="0" * 64,
        status="accepted",
    )

    assert get_protocol_reminder_scope() is None


def test_conflicting_presentation_mode_is_rejected(
    protocol_records, settings
):
    settings.HTTPS_SCHEDULER_PRESENTATION_ENABLED = True

    with pytest.raises(PermissionError):
        get_protocol_reminder_scope()


def test_unapproved_recipient_is_rejected(
    protocol_records, settings
):
    settings.DEMO_ALLOWED_PHONE = "15550100999"

    with pytest.raises(PermissionError):
        get_protocol_reminder_scope()


def test_generalized_standard_delivery(
    protocol_records,
    settings,
    monkeypatch,
):
    from unittest.mock import Mock

    from notifications import whatsapp
    from notifications.tasks import process_due_reminders

    records = protocol_records

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True

    critical = records.reminders["critical"]
    informational = records.reminders["informational"]

    outbound = Mock(side_effect=[
        {
            "success": True,
            "messageId": "generalized-critical-001",
        },
        {
            "success": True,
            "messageId": "generalized-informational-001",
        },
    ])

    monkeypatch.setattr(
        whatsapp, "send_openwa_message", outbound
    )

    # No preparation reminder is due initially.
    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    outbound.assert_not_called()

    first_due = (
        critical.scheduled_at + timedelta(seconds=1)
    )

    monkeypatch.setattr(
        timezone, "now", lambda: first_due
    )

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    critical.refresh_from_db()

    assert critical.status == "sent"
    assert critical.openwa_message_id == (
        "generalized-critical-001"
    )

    outbound.assert_called_once()

    first = outbound.call_args.kwargs

    assert first["purpose"] == "standard_reminder"
    assert first["chat_id"] == f"{records.phone}@c.us"
    assert first["dedupe_key"] == (
        f"reminder:{critical.pk}:standard"
    )

    assert "PrepBuddy Reminder" in first["text"]
    assert records.procedure.procedure_name in first["text"]
    assert critical.prep_step.instruction in first["text"]

    assert "reply DONE when finished." in first["text"]
    assert "TALK TO ASSISTANT" in first["text"]

    assert "DEMONSTRATION ONLY" not in first["text"]
    assert "Reply DONE P" not in first["text"]

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    outbound.assert_called_once()

    second_due = (
        informational.scheduled_at + timedelta(seconds=1)
    )

    monkeypatch.setattr(
        timezone, "now", lambda: second_due
    )

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    informational.refresh_from_db()

    assert informational.status == "sent"
    assert informational.confirmed_at is None
    assert outbound.call_count == 2

    second = outbound.call_args.kwargs

    assert second["purpose"] == "standard_reminder"
    assert "No confirmation required." in second["text"]
    assert "reply DONE when finished." not in second["text"]
    assert "TALK TO ASSISTANT" in second["text"]

    records.reminders["earlier"].refresh_from_db()
    records.reminders["at_procedure"].refresh_from_db()

    assert records.reminders["earlier"].delivery_attempts == 0
    assert records.reminders["at_procedure"].delivery_attempts == 0

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    assert outbound.call_count == 2


def test_generalized_mode_disabled(
    protocol_records,
    settings,
    monkeypatch,
):
    from unittest.mock import Mock

    from notifications import whatsapp
    from notifications.tasks import process_due_reminders

    records = protocol_records

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = False

    due = (
        records.reminders["critical"].scheduled_at
        + timedelta(seconds=1)
    )

    monkeypatch.setattr(
        timezone, "now", lambda: due
    )

    outbound = Mock()

    monkeypatch.setattr(
        whatsapp, "send_openwa_message", outbound
    )

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    outbound.assert_not_called()


def test_generalized_mode_blocks_unscoped_delivery(
    protocol_records, settings
):
    from notifications.tasks import process_due_reminders

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True

    with pytest.raises(PermissionError):
        process_due_reminders.run(batch_size=1)


@pytest.mark.parametrize("change", [
    "cancelled",
    "inactive_protocol",
    "lost_claim",
])
def test_generalized_post_claim_revalidation(
    protocol_records,
    settings,
    monkeypatch,
    change,
):
    from notifications.protocol_scheduling import (
        validate_claimed_protocol_reminder,
    )

    from notifications.tasks import _claim_reminder

    records = protocol_records

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True

    reminder = records.reminders["critical"]

    due = reminder.scheduled_at + timedelta(seconds=1)

    monkeypatch.setattr(
        timezone, "now", lambda: due
    )

    scope = get_protocol_reminder_scope()

    assert scope is not None

    claimed = _claim_reminder(
        reminder.pk,
        due,
        scope=scope,
    )

    assert claimed is not None

    if change == "cancelled":
        records.procedure.status = "cancelled"
        records.procedure.save(update_fields=["status"])

    elif change == "inactive_protocol":
        records.protocol.is_active = False
        records.protocol.save(update_fields=["is_active"])

    elif change == "lost_claim":
        Reminder.objects.filter(pk=reminder.pk).update(
            next_attempt_at=(
                claimed.next_attempt_at
                + timedelta(seconds=1)
            )
        )

    with pytest.raises(PermissionError):
        validate_claimed_protocol_reminder(
            claimed, scope
        )


@pytest.fixture
def confirmation_records(protocol_records, settings, monkeypatch):
    from unittest.mock import Mock
    from notifications import views
    from notifications.whatsapp import (
        _get_or_create_outbound, format_whatsapp_reminder,
    )

    records = protocol_records
    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    settings.OPENWA_SESSION_ID = "phase81-confirmation-test"
    due = records.reminders["informational"].scheduled_at + timedelta(seconds=1)
    monkeypatch.setattr(timezone, "now", lambda: due)
    sender = f"{records.phone}@c.us"
    outbound = Mock(return_value={"success": True, "messageId": "mock-ack"})
    monkeypatch.setattr(views, "send_openwa_message", outbound)

    def sent(reminder, *, ledger=True):
        reminder.status = "sent"
        reminder.sent_at = due
        reminder.openwa_message_id = f"mock-message-{reminder.pk}"
        reminder.delivery_status = "accepted"
        reminder.save(update_fields=["status", "sent_at", "openwa_message_id", "delivery_status"])
        if ledger:
            record = _get_or_create_outbound(
                dedupe_key=f"reminder:{reminder.pk}:standard",
                purpose="standard_reminder", chat_id=sender,
                text=format_whatsapp_reminder(
                    records.patient.first_name, records.procedure.procedure_name,
                    reminder.prep_step.title, reminder.prep_step.instruction,
                    requires_confirmation=reminder.prep_step.requires_confirmation,
                ),
            )
            record.status = "accepted"
            record.accepted_at = due
            record.openwa_message_id = reminder.openwa_message_id
            record.save(update_fields=["status", "accepted_at", "openwa_message_id"])
        return reminder

    def done(message_id="phase81-done-1"):
        import json
        from notifications.views import claim_whatsapp_message
        from notifications.protocol_confirmation import handle_protocol_done

        record, claimed = claim_whatsapp_message(message_id)
        assert claimed
        response = handle_protocol_done(records.patient, record, sender)
        return response.status_code, json.loads(response.content)

    records.sent = sent
    records.done = done
    records.outbound = outbound
    records.sender = sender
    return records


def test_protocol_done_single(confirmation_records):
    r = confirmation_records
    reminder = r.sent(r.reminders["critical"])
    info = r.sent(r.reminders["informational"])
    status, result = r.done()
    assert status == 200 and result["confirmed"] is True
    assert result["reminder_id"] == reminder.pk
    reminder.refresh_from_db()
    info.refresh_from_db()
    assert reminder.status == "confirmed" and reminder.confirmed_at
    assert info.status == "sent" and info.confirmed_at is None
    assert r.outbound.call_args.kwargs["purpose"] == "done_ack"


@pytest.mark.parametrize("condition", [
    "no_ledger", "changed_instruction", "failed_delivery", "cancelled", "informational_only",
])
def test_protocol_done_rejects_unverified(confirmation_records, condition):
    r = confirmation_records
    reminder = r.reminders["critical"]
    if condition == "informational_only":
        reminder = r.reminders["informational"]
    r.sent(reminder, ledger=condition != "no_ledger")
    if condition == "changed_instruction":
        step = reminder.prep_step
        step.instruction = "Changed test text"
        step.save(update_fields=["instruction"])
    elif condition == "failed_delivery":
        reminder.delivery_status = "failed"
        reminder.save(update_fields=["delivery_status"])
    elif condition == "cancelled":
        r.procedure.status = "cancelled"
        r.procedure.save(update_fields=["status"])
    status, result = r.done()
    assert status == 200 and result["confirmed"] is False
    reminder.refresh_from_db()
    assert reminder.status == "sent" and reminder.confirmed_at is None
    assert r.outbound.call_args.kwargs["purpose"] == "done_notice"


def test_protocol_done_ambiguous_retry(confirmation_records):
    r = confirmation_records
    critical = r.sent(r.reminders["critical"])
    info = r.reminders["informational"]
    step = info.prep_step
    step.requires_confirmation = True
    step.save(update_fields=["requires_confirmation"])
    r.sent(info)
    r.outbound.side_effect = RuntimeError("simulated send failure")
    status, result = r.done()
    assert status == 500 and result["confirmed"] is False
    # Even if ambiguity disappears, retry of the same message is still negative.
    Reminder.objects.filter(pk=info.pk).update(status="confirmed", confirmed_at=timezone.now())
    r.outbound.side_effect = None
    status, result = r.done()
    assert status == 200 and result["confirmed"] is False
    critical.refresh_from_db()
    assert critical.status == "sent" and critical.confirmed_at is None
    assert r.outbound.call_args.kwargs["purpose"] == "done_notice"


def test_protocol_done_ack_retry(confirmation_records):
    r = confirmation_records
    critical = r.sent(r.reminders["critical"])
    r.outbound.side_effect = RuntimeError("simulated send failure")
    status, result = r.done()
    assert status == 500 and result["confirmed"] is True
    critical.refresh_from_db()
    original_time = critical.confirmed_at
    r.outbound.side_effect = None
    status, result = r.done()
    assert status == 200 and result["reminder_id"] == critical.pk
    critical.refresh_from_db()
    assert critical.confirmed_at == original_time
    assert r.outbound.call_count == 2
    assert r.outbound.call_args_list[0].kwargs == r.outbound.call_args_list[1].kwargs


def test_protocol_retry_rejects_changed_text(confirmation_records):
    from notifications.whatsapp import _get_or_create_outbound, WhatsAppPayloadConflict

    r = confirmation_records
    reminder = r.sent(r.reminders["critical"])
    with pytest.raises(WhatsAppPayloadConflict):
        _get_or_create_outbound(
            dedupe_key=f"reminder:{reminder.pk}:standard",
            purpose="standard_reminder", chat_id=r.sender,
            text="Different instruction",
        )


def _record_protocol_information(records, delivery="delivered"):
    from django.conf import settings
    from notifications.models import WhatsAppOutboundMessage
    from notifications.whatsapp import _payload_hash, format_whatsapp_reminder

    reminder = records.reminders["informational"]
    reminder.status = "sent"
    reminder.sent_at = reminder.scheduled_at + timedelta(seconds=1)
    reminder.delivery_status = delivery
    reminder.openwa_message_id = "info-reconcile-001"
    reminder.save(update_fields=["status", "sent_at", "delivery_status", "openwa_message_id"])
    session = str(settings.OPENWA_SESSION_ID)
    chat = f"{records.phone}@c.us"
    text = format_whatsapp_reminder(
        records.patient.first_name, records.procedure.procedure_name,
        reminder.prep_step.title, reminder.prep_step.instruction,
        requires_confirmation=False,
    )
    WhatsAppOutboundMessage.objects.create(
        dedupe_key=f"reminder:{reminder.pk}:standard",
        purpose="standard_reminder", status="accepted",
        delivery_status=delivery if delivery != "accepted" else "pending",
        openwa_session_id=session, chat_id=chat, message_text=text,
        payload_sha256=_payload_hash(session, chat, text),
        openwa_message_id=reminder.openwa_message_id,
        accepted_at=reminder.sent_at,
    )
    return reminder


@pytest.mark.parametrize("delivery,expected", [
    ("delivered", "sent"), ("read", "sent"),
    ("accepted", "missed"), ("failed", "missed"),
])
def test_reconciliation_verified_information(protocol_records, settings, monkeypatch, delivery, expected):
    from notifications.models import MissedReminderAlert
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    reminder = _record_protocol_information(records, delivery)
    at = records.procedure.scheduled_at + timedelta(seconds=2)
    monkeypatch.setattr(timezone, "now", lambda: at)
    assert reconcile_protocol_tick() is False
    reminder.refresh_from_db()
    assert reminder.status == expected
    assert reminder.confirmed_at is None
    assert MissedReminderAlert.objects.filter(reminder=reminder).exists() == (expected == "missed")


def test_reconciliation_critical_timeout(protocol_records, settings, monkeypatch):
    from notifications.models import MissedReminderAlert
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    reminder = records.reminders["critical"]
    reminder.status = "sent"
    reminder.sent_at = reminder.scheduled_at + timedelta(seconds=1)
    reminder.save(update_fields=["status", "sent_at"])
    at = records.procedure.scheduled_at + timedelta(seconds=2)
    monkeypatch.setattr(timezone, "now", lambda: at)
    assert reconcile_protocol_tick() is False
    assert reconcile_protocol_tick() is False
    reminder.refresh_from_db()
    records.procedure.refresh_from_db()
    assert reminder.status == "missed"
    assert records.procedure.status == "attention_needed"
    assert MissedReminderAlert.objects.filter(reminder=reminder).count() == 1


def test_reconciliation_other_patient_untouched(protocol_records, settings, monkeypatch):
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    other = Patient.objects.create(first_name="Other", last_name="Test", phone_number="15550100102")
    procedure = Procedure.objects.create(
        patient=other, protocol=records.protocol, procedure_name="Unrelated test",
        scheduled_at=records.procedure.scheduled_at, status="scheduled",
    )
    generate_reminders_for_procedure(procedure)
    at = records.procedure.scheduled_at + timedelta(seconds=2)
    monkeypatch.setattr(timezone, "now", lambda: at)
    reconcile_protocol_tick()
    assert procedure.reminders.filter(status="pending").count() == 4
    procedure.refresh_from_db()
    assert procedure.status == "scheduled"


def test_reconciliation_ambiguous_appointments(protocol_records, settings):
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    Procedure.objects.create(patient=records.patient, protocol=records.protocol,
        procedure_name="Second test", scheduled_at=records.procedure.scheduled_at)
    assert reconcile_protocol_tick() is False
    records.procedure.refresh_from_db()
    assert records.procedure.status == "scheduled"
    assert records.procedure.reminders.filter(status="pending").count() == 4


def test_reconciliation_preserves_historical_presentation(protocol_records, settings):
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    records.procedure.procedure_name = "PrepBuddy Presentation - X-ray"
    records.procedure.save(update_fields=["procedure_name"])
    assert reconcile_protocol_tick() is False
    assert records.procedure.reminders.filter(status="pending").count() == 4


def test_protocol_blocks_unscoped_reconciliation(protocol_records, settings):
    from notifications.tasks import check_missed_reminders
    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    with pytest.raises(PermissionError):
        check_missed_reminders.run(batch_size=10)


def test_protocol_reconciliation_keeps_information_unconfirmed(protocol_records, settings, monkeypatch):
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    information = _record_protocol_information(records)
    at = information.sent_at + timedelta(seconds=1)
    monkeypatch.setattr(timezone, "now", lambda: at)
    assert reconcile_protocol_tick() is True
    information.refresh_from_db()
    records.procedure.refresh_from_db()
    assert information.status == "sent"
    assert information.confirmed_at is None
    assert records.procedure.status == "prep_in_progress"


def test_protocol_reconciliation_ready_without_fake_confirmation(protocol_records, settings, monkeypatch):
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    # Use a two-step test protocol so there are no excluded offsets.
    for key in ("earlier", "at_procedure"):
        records.reminders[key].delete()
        records.steps[key].delete()
    reminder = records.reminders["critical"]
    reminder.status = "confirmed"
    reminder.confirmed_at = reminder.scheduled_at + timedelta(seconds=2)
    reminder.save(update_fields=["status", "confirmed_at"])
    information = _record_protocol_information(records)
    at = information.sent_at + timedelta(seconds=1)
    monkeypatch.setattr(timezone, "now", lambda: at)
    assert reconcile_protocol_tick() is True
    records.procedure.refresh_from_db()
    information.refresh_from_db()
    assert records.procedure.status == "ready"
    assert information.status == "sent"
    assert information.confirmed_at is None


def test_protocol_reconciliation_acceptance_is_not_delivery(protocol_records, settings, monkeypatch):
    from notifications.models import MissedReminderAlert
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    information = _record_protocol_information(records, "accepted")
    at = information.sent_at + timedelta(seconds=1)
    monkeypatch.setattr(timezone, "now", lambda: at)
    assert reconcile_protocol_tick() is True
    information.refresh_from_db()
    records.procedure.refresh_from_db()
    assert information.status == "sent"
    assert not MissedReminderAlert.objects.filter(reminder=information).exists()
    assert records.procedure.status == "prep_in_progress"


def _signed_protocol_done(records, settings, monkeypatch, *,
                          message_id="phase81-signed-done", valid=True,
                          phone=None):
    import hashlib
    import hmac
    import json
    from unittest.mock import Mock
    from django.test import RequestFactory
    from notifications import contact_relay, views

    settings.OPENWA_WEBHOOK_SECRET = "isolated-phase81-test-secret"
    settings.OPENWA_CONTACT_RELAY_URL = "https://relay.invalid/contact"
    resolver = Mock(return_value={"phone": phone or records.phone})
    monkeypatch.setattr(contact_relay, "resolve_contact_via_relay", resolver)
    body = json.dumps({"event": "message.received", "data": {
        "id": message_id, "from": records.sender, "body": "DONE",
    }}).encode("utf-8")
    digest = hmac.new(settings.OPENWA_WEBHOOK_SECRET.encode(), body,
                      hashlib.sha256).hexdigest()
    request = RequestFactory().post(
        "/api/notifications/openwa/webhook/", data=body,
        content_type="application/json",
        HTTP_X_OPENWA_SIGNATURE="sha256=" + (digest if valid else "0" * 64),
    )
    response = views.openwa_webhook(request)
    return response.status_code, json.loads(response.content), resolver


def test_protocol_signed_webhook(confirmation_records, settings, monkeypatch):
    from notifications.models import ProcessedWhatsAppMessage
    r = confirmation_records
    reminder = r.sent(r.reminders["critical"])
    info = r.sent(r.reminders["informational"])
    code, result, resolver = _signed_protocol_done(r, settings, monkeypatch)
    assert code == 200 and result["confirmed"] is True
    assert result["reminder_id"] == reminder.pk
    resolver.assert_called_once_with(r.sender)
    reminder.refresh_from_db()
    info.refresh_from_db()
    assert reminder.status == "confirmed" and reminder.confirmed_at
    assert info.status == "sent" and info.confirmed_at is None
    record = ProcessedWhatsAppMessage.objects.get(message_id="phase81-signed-done")
    assert record.is_processed and record.confirmed_reminder_id == reminder.pk
    code, result, resolver = _signed_protocol_done(r, settings, monkeypatch)
    assert code == 200 and result["duplicate"] is True
    resolver.assert_not_called()
    r.outbound.assert_called_once()


@pytest.mark.parametrize("reason", ["bad_signature", "wrong_recipient", "ambiguous"])
def test_protocol_signed_webhook_rejection(confirmation_records, settings, monkeypatch, reason):
    r = confirmation_records
    reminder = r.sent(r.reminders["critical"])
    if reason == "ambiguous":
        info = r.reminders["informational"]
        info.prep_step.requires_confirmation = True
        info.prep_step.save(update_fields=["requires_confirmation"])
        r.sent(info)
    code, result, resolver = _signed_protocol_done(
        r, settings, monkeypatch, valid=reason != "bad_signature",
        phone="15550100999" if reason == "wrong_recipient" else None,
    )
    reminder.refresh_from_db()
    assert reminder.status == "sent" and reminder.confirmed_at is None
    if reason == "bad_signature":
        assert code == 401
        resolver.assert_not_called()
        r.outbound.assert_not_called()
    elif reason == "wrong_recipient":
        assert code == 200 and result["authorized"] is False
        r.outbound.assert_not_called()
    else:
        assert code == 200 and result["confirmed"] is False
        assert r.outbound.call_args.kwargs["purpose"] == "done_notice"
        info.refresh_from_db()
        assert info.status == "sent" and info.confirmed_at is None


@pytest.mark.parametrize("seconds_before_deadline,expected", [(1, True), (0, False), (-1, False)])
def test_protocol_confirmation_deadline(confirmation_records, seconds_before_deadline, expected):
    from notifications.models import WhatsAppOutboundMessage
    r = confirmation_records
    at = timezone.now()
    # A long-lead preparation step, due well before the appointment.
    # Keep the appointment upcoming and the reminder generation consistent.
    reminder = r.reminders["critical"]
    step = reminder.prep_step
    step.minutes_before_procedure = 180
    step.save(update_fields=["minutes_before_procedure"])
    created = at - timedelta(hours=4)
    Procedure.objects.filter(pk=r.procedure.pk).update(created_at=created)
    due = r.procedure.scheduled_at - timedelta(minutes=180)
    Reminder.objects.filter(pk=reminder.pk).update(scheduled_at=due, created_at=created)
    reminder.refresh_from_db()
    r.sent(reminder)
    sent_at = at - timedelta(hours=2) + timedelta(seconds=seconds_before_deadline)
    Reminder.objects.filter(pk=reminder.pk).update(sent_at=sent_at)
    WhatsAppOutboundMessage.objects.filter(dedupe_key=f"reminder:{reminder.pk}:standard").update(accepted_at=sent_at)
    code, result = r.done()
    assert code == 200 and result["confirmed"] is expected
    reminder.refresh_from_db()
    assert reminder.status == ("confirmed" if expected else "sent")


@pytest.mark.parametrize("delivery,expected", [
    ("delivered", "ready"), ("accepted", "prep_in_progress"),
])
def test_scoped_staff_tracking(protocol_records, settings, monkeypatch, delivery, expected):
    from reminders.views import sync_procedure_status
    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    for key in ("earlier", "at_procedure"):
        records.reminders[key].delete()
        records.steps[key].delete()
    critical = records.reminders["critical"]
    critical.status = "confirmed"
    critical.confirmed_at = critical.scheduled_at + timedelta(seconds=2)
    critical.save(update_fields=["status", "confirmed_at"])
    info = _record_protocol_information(records, delivery)
    at = info.sent_at + timedelta(seconds=1)
    monkeypatch.setattr(timezone, "now", lambda: at)
    sync_procedure_status(records.procedure)
    records.procedure.refresh_from_db()
    info.refresh_from_db()
    assert records.procedure.status == expected
    assert info.status == "sent" and info.confirmed_at is None


@pytest.mark.parametrize("failure", ["missed", "failed"])
def test_scoped_staff_tracking_critical_failure(protocol_records, settings, failure):
    from reminders.views import sync_procedure_status
    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    critical = records.reminders["critical"]
    critical.status = failure
    critical.save(update_fields=["status"])
    sync_procedure_status(records.procedure)
    records.procedure.refresh_from_db()
    assert records.procedure.status == "attention_needed"


def test_scoped_staff_tracking_preserves_legacy_presentation(protocol_records, settings):
    from reminders.views import sync_procedure_status
    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    records.procedure.procedure_name = "PrepBuddy Presentation - X-ray"
    records.procedure.save(update_fields=["procedure_name"])
    sync_procedure_status(records.procedure)
    records.procedure.refresh_from_db()
    assert records.procedure.status == "scheduled"


def test_scoped_staff_cannot_confirm_information(protocol_records, settings, monkeypatch):
    from django.contrib.auth import get_user_model
    from rest_framework.test import APIRequestFactory, force_authenticate
    from reminders import views
    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    records = protocol_records
    user = get_user_model().objects.create_user(username="phase81-staff-test")
    monkeypatch.setattr(views, "get_authorized_staff_profile", lambda user: object())
    info = records.reminders["informational"]
    request = APIRequestFactory().post("/test/confirm/", {})
    force_authenticate(request, user=user)
    response = views.confirm_reminder(request, token=info.confirmation_token)
    assert response.status_code == 400
    info.refresh_from_db()
    assert info.status == "pending" and info.confirmed_at is None


@pytest.mark.parametrize("critical", [False, True])
def test_protocol_late_creation_review(protocol_records, settings, critical):
    from notifications.models import MissedReminderAlert
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    r = protocol_records
    early = r.reminders["earlier"]
    early.prep_step.is_critical = critical
    early.prep_step.save(update_fields=["is_critical"])
    assert early.scheduled_at < r.procedure.created_at
    assert reconcile_protocol_tick() is (not critical)
    assert reconcile_protocol_tick() is (not critical)
    early.refresh_from_db()
    r.procedure.refresh_from_db()
    assert early.status == "missed" and early.delivery_attempts == 0
    assert early.confirmed_at is None
    assert MissedReminderAlert.objects.filter(reminder=early).count() == 1
    assert r.procedure.status == ("attention_needed" if critical else "prep_in_progress")


@pytest.mark.parametrize("extra_seconds", [0, 1])
def test_protocol_stale_pending_boundary(protocol_records, settings, monkeypatch, extra_seconds):
    from notifications.models import MissedReminderAlert
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    r = protocol_records
    at = r.procedure.scheduled_at - timedelta(minutes=10)
    due = at - timedelta(hours=2, seconds=extra_seconds)
    # Move the fixed clock and appointment creation together, retaining
    # the exact database-driven minute offset. The one-second boundary
    # is in the clock rather than in the integer protocol offset.
    step = r.steps["critical"]
    step.minutes_before_procedure = 130
    step.save(update_fields=["minutes_before_procedure"])
    due = r.procedure.scheduled_at - timedelta(minutes=130)
    created = due - timedelta(minutes=10)
    Procedure.objects.filter(pk=r.procedure.pk).update(created_at=created)
    critical = r.reminders["critical"]
    Reminder.objects.filter(pk=critical.pk).update(scheduled_at=due, created_at=created)
    at = due + timedelta(hours=2, seconds=extra_seconds)
    monkeypatch.setattr(timezone, "now", lambda: at)
    assert reconcile_protocol_tick() is (extra_seconds == 0)
    critical.refresh_from_db()
    assert critical.status == ("pending" if extra_seconds == 0 else "missed")
    assert MissedReminderAlert.objects.filter(reminder=critical).exists() == bool(extra_seconds)


@pytest.mark.parametrize("seconds_before", [1, 0])
def test_protocol_zero_offset_boundary(protocol_records, settings, monkeypatch, seconds_before):
    from notifications.models import MissedReminderAlert
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    r = protocol_records
    zero = r.reminders["at_procedure"]
    at = r.procedure.scheduled_at - timedelta(seconds=seconds_before)
    monkeypatch.setattr(timezone, "now", lambda: at)
    assert reconcile_protocol_tick() is bool(seconds_before)
    zero.refresh_from_db()
    assert zero.status == ("pending" if seconds_before else "missed")
    assert zero.delivery_attempts == 0 and zero.confirmed_at is None
    assert MissedReminderAlert.objects.filter(reminder=zero).exists() == (seconds_before == 0)


def test_protocol_reconciliation_preserves_pending_claim(protocol_records, settings, monkeypatch):
    from notifications.models import MissedReminderAlert
    from notifications.protocol_reconciliation import reconcile_protocol_tick

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    r = protocol_records
    critical = r.reminders["critical"]
    at = r.procedure.scheduled_at + timedelta(seconds=1)
    lease = at + timedelta(minutes=1)
    Reminder.objects.filter(pk=critical.pk).update(next_attempt_at=lease, delivery_attempts=1)
    monkeypatch.setattr(timezone, "now", lambda: at)
    assert reconcile_protocol_tick() is False
    critical.refresh_from_db()
    assert critical.status == "pending" and critical.next_attempt_at == lease
    assert not MissedReminderAlert.objects.filter(reminder=critical).exists()
    monkeypatch.setattr(timezone, "now", lambda: lease)
    assert reconcile_protocol_tick() is False
    critical.refresh_from_db()
    assert critical.status == "missed" and critical.next_attempt_at is None
    assert MissedReminderAlert.objects.filter(reminder=critical).count() == 1


def test_protocol_mode_blocks_single_test_task(protocol_records, settings):
    from notifications.tasks import process_single_test_reminder

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    reminder = protocol_records.reminders["critical"]
    with pytest.raises(PermissionError):
        process_single_test_reminder.run(reminder.pk)
    reminder.refresh_from_db()
    assert reminder.status == "pending" and reminder.delivery_attempts == 0


def _run_two_protocol_workers(action):
    from concurrent.futures import ThreadPoolExecutor
    from threading import Barrier
    from django.db import connections

    barrier = Barrier(2, timeout=10)

    def worker(index):
        try:
            # Django connections are thread-local. Bound database waits
            # as well as the barrier so a locking regression cannot hang.
            with connections["default"].cursor() as cursor:
                cursor.execute("SET lock_timeout = '10s'")
                cursor.execute("SET statement_timeout = '20s'")
            barrier.wait()
            return action(index)
        finally:
            connections.close_all()

    with ThreadPoolExecutor(max_workers=2) as pool:
        futures = [pool.submit(worker, i) for i in range(2)]
        return [future.result(timeout=45) for future in futures]


@pytest.mark.django_db(transaction=True)
def test_protocol_concurrent_claims(protocol_records, settings, monkeypatch):
    from django.db import connection
    from notifications.tasks import _claim_reminder

    assert connection.vendor == "postgresql"
    assert connection.get_autocommit()
    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = True
    reminder = protocol_records.reminders["critical"]
    at = reminder.scheduled_at + timedelta(seconds=1)
    monkeypatch.setattr(timezone, "now", lambda: at)
    scope = get_protocol_reminder_scope()
    assert scope is not None

    def claim(index):
        return _claim_reminder(reminder.pk, at, scope=scope) is not None

    results = _run_two_protocol_workers(claim)
    assert sorted(results) == [False, True]
    reminder.refresh_from_db()
    assert reminder.status == "pending" and reminder.delivery_attempts == 1


@pytest.mark.django_db(transaction=True)
def test_protocol_concurrent_done(confirmation_records):
    from django.db import connection
    from notifications.models import ProcessedWhatsAppMessage

    assert connection.vendor == "postgresql"
    assert connection.get_autocommit()
    r = confirmation_records
    reminder = r.sent(r.reminders["critical"])
    results = _run_two_protocol_workers(lambda index: r.done(f"phase81-parallel-{index}"))
    assert all(code == 200 for code, result in results)
    assert sorted(result["confirmed"] for code, result in results) == [False, True]
    reminder.refresh_from_db()
    assert reminder.status == "confirmed" and reminder.confirmed_at is not None
    records = ProcessedWhatsAppMessage.objects.filter(message_id__startswith="phase81-parallel-")
    assert records.filter(is_processed=True).count() == 2
    assert records.filter(confirmed_reminder_id=reminder.pk).count() == 1
    assert sorted(call.kwargs["purpose"] for call in r.outbound.call_args_list) == ["done_ack", "done_notice"]


@pytest.mark.parametrize("enabled", [False, True])
def test_information_template_rollout_compatibility(
    protocol_records, settings, monkeypatch, enabled
):
    from unittest.mock import Mock

    from notifications import whatsapp
    from notifications.services import send_reminder

    settings.HTTPS_SCHEDULER_PROTOCOL_ENABLED = enabled

    outbound = Mock(return_value={
        "success": True,
        "messageId": "template-compatibility-test",
    })

    monkeypatch.setattr(
        whatsapp, "send_openwa_message", outbound
    )

    send_reminder(protocol_records.reminders["informational"])

    outbound.assert_called_once()

    text = outbound.call_args.kwargs["text"]

    assert "PrepBuddy Reminder" in text
    assert "TALK TO ASSISTANT" in text

    assert (
        "No confirmation required." in text
    ) is enabled

    assert (
        "reply DONE when finished." in text
    ) is not enabled
