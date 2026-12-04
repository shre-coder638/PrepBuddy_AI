"""Regression tests for presentation content authorization."""

from types import SimpleNamespace

import pytest

from notifications.presentation_reminders import (
    PRESENTATION_STEP_HASHES,
    is_presentation_step_authorized,
    presentation_step_fingerprint,
)


REVIEWED_STEPS = [{'instruction': 'Check the date, time, location, and body part listed on your X-ray '
                 'appointment or referral. Follow any specific instructions from the '
                 'imaging department. Contact the department if your appointment '
                 'details are unclear or you need to reschedule.',
  'is_critical': False,
  'minutes_before_procedure': 1440,
  'order': 1,
  'protocol_id': 13,
  'protocol_name': 'Routine X-ray Preparation',
  'requires_confirmation': True,
  'sha256': '07974cc77bba585197eb484db4c3690b0620e156e9ce4ca1946489552d4520bb',
  'step_id': 62,
  'title': 'Confirm Your X-ray Appointment'},
 {'instruction': 'Wear comfortable clothing that is easy to adjust or remove if '
                 'needed. Clothing around the body part being examined may need to be '
                 'removed if it interferes with the images. The imaging department can '
                 'provide a gown when necessary. Tell staff if you need help changing '
                 'or have difficulty moving.',
  'is_critical': False,
  'minutes_before_procedure': 90,
  'order': 5,
  'protocol_id': 13,
  'protocol_name': 'Routine X-ray Preparation',
  'requires_confirmation': True,
  'sha256': 'e889ab3d6f61c3b40922e5e783c63bace2282ef05acfe9e7465e15dad51133cc',
  'step_id': 66,
  'title': 'Wear Comfortable Clothing'},
 {'instruction': 'Metal objects can interfere with some X-ray images. Depending on the '
                 'body part being examined, staff may ask you to remove jewellery, '
                 'watches, hair clips, glasses, removable dental appliances, or '
                 "clothing containing metal. Follow the radiographer's instructions "
                 'and tell them if an item cannot be removed. Do not remove a medical '
                 'device or aid without guidance.',
  'is_critical': False,
  'minutes_before_procedure': 60,
  'order': 6,
  'protocol_id': 13,
  'protocol_name': 'Routine X-ray Preparation',
  'requires_confirmation': True,
  'sha256': '6a8445fc71e342ab0e0ef74ee8719952fa87d9a66a0125b46d5c08a0a9402091',
  'step_id': 67,
  'title': 'Remove Metal Objects When Requested'},
 {'instruction': 'Arrive at the time specified by your imaging department and check in '
                 'at reception. Bring your appointment or referral details and any '
                 'documents the department has requested. Inform staff if you have '
                 'mobility difficulties, need communication assistance, or require '
                 'help transferring to or from the examination table.',
  'is_critical': False,
  'minutes_before_procedure': 15,
  'order': 7,
  'protocol_id': 13,
  'protocol_name': 'Routine X-ray Preparation',
  'requires_confirmation': True,
  'sha256': '94aca68d9ed597cb6a47e5ac115a92d700a6bce238e5742b36258cdfee70d19d',
  'step_id': 68,
  'title': 'Arrive and Check In'},
 {'instruction': 'The radiographer will explain the examination and position you '
                 'standing, sitting, or lying down, depending on the body part being '
                 'imaged. The X-ray equipment will be positioned around the area being '
                 'examined. You may be asked to remain still or briefly hold your '
                 "breath while an image is taken. Follow the radiographer's "
                 'instructions and tell them if you are uncomfortable or cannot '
                 'maintain a requested position. The image itself is not usually felt.',
  'is_critical': False,
  'minutes_before_procedure': 5,
  'order': 8,
  'protocol_id': 13,
  'protocol_name': 'Routine X-ray Preparation',
  'requires_confirmation': False,
  'sha256': '58e606e47e23f9398e8b51abf299599680361037c00082183d0a34f941630cb2',
  'step_id': 69,
  'title': 'Understand What Happens During the X-ray'},
 {'instruction': 'If you feel uncomfortable, cannot hold the required position, or '
                 'need assistance during the examination, tell the radiographer. If '
                 'you have questions about radiation exposure, pregnancy, or why the '
                 'examination is needed, ask the clinical team. The radiographer can '
                 'explain the procedure and discuss appropriate support with you.',
  'is_critical': False,
  'minutes_before_procedure': 4,
  'order': 9,
  'protocol_id': 13,
  'protocol_name': 'Routine X-ray Preparation',
  'requires_confirmation': False,
  'sha256': '33330e447842c2f0c4c1fdda7a3fe8137ed01b69df2c3dab771e2ed6522866e1',
  'step_id': 70,
  'title': 'Tell Staff About Discomfort or Concerns'},
 {'instruction': 'Check the appointment time, location, body area being scanned, and '
                 'contact details for the imaging department. Because this is a '
                 'short-notice appointment, contact the department promptly if you '
                 'cannot attend or need clarification. Check whether the department '
                 'has provided specific preparation or arrival instructions. Do not '
                 'assume that instructions for another MRI examination apply to yours.',
  'is_critical': False,
  'minutes_before_procedure': 1440,
  'order': 1,
  'protocol_id': 14,
  'protocol_name': 'Short-Notice MRI Preparation',
  'requires_confirmation': True,
  'sha256': '72d7751e34949dbe8c0bab33fb0590d8de811ace9fbfd027aef4d5078fbdbadb',
  'step_id': 73,
  'title': 'Confirm Your MRI Appointment'},
 {'instruction': 'If you are anxious in enclosed spaces, have difficulty lying still, '
                 'experience pain when positioned, or need mobility or communication '
                 'assistance, tell the imaging team before the scan. They can explain '
                 'available support and discuss options. If you have been prescribed a '
                 'sedative, follow the specific instructions and arrange an escort or '
                 'transport if required. Do not drive after sedation when your care '
                 'team has told you not to drive.',
  'is_critical': False,
  'minutes_before_procedure': 60,
  'order': 8,
  'protocol_id': 14,
  'protocol_name': 'Short-Notice MRI Preparation',
  'requires_confirmation': False,
  'sha256': 'b50e31e58de19ec0075f0baac0834741ff78b9c52ee6d0ddaf3780c140b0c1a0',
  'step_id': 80,
  'title': 'Tell Staff About Anxiety or Mobility Needs'},
 {'instruction': 'The MRI staff will position you on a table that moves into the '
                 'scanner. You may receive earplugs or headphones because the machine '
                 'makes loud knocking or tapping sounds. You will need to remain still '
                 'and may sometimes be asked to hold your breath. Staff can '
                 'communicate with you during the examination. Use the call device or '
                 'tell staff if you need help, feel unwell, or experience concerning '
                 "heating or discomfort. Follow the radiographer's instructions "
                 'throughout the scan.',
  'is_critical': False,
  'minutes_before_procedure': 5,
  'order': 10,
  'protocol_id': 14,
  'protocol_name': 'Short-Notice MRI Preparation',
  'requires_confirmation': False,
  'sha256': '48ed82d514aa8871a0e8aa0e7659764f4ab6bbf0d1fcbf747b297f29e786999d',
  'step_id': 82,
  'title': 'Understand What Happens During the MRI'}]


def build_records(row):
    protocol = SimpleNamespace(
        pk=row["protocol_id"],
        name=row["protocol_name"],
        is_active=True,
    )

    step = SimpleNamespace(
        pk=row["step_id"],
        protocol_id=row["protocol_id"],
        title=row["title"],
        instruction=row["instruction"],
        minutes_before_procedure=row["minutes_before_procedure"],
        requires_confirmation=row["requires_confirmation"],
        is_critical=row["is_critical"],
        order=row["order"],
    )

    return protocol, step


@pytest.mark.parametrize(
    "row",
    REVIEWED_STEPS,
    ids=lambda row: str(row["step_id"]),
)
def test_reviewed_step_authorized(row):
    protocol, step = build_records(row)

    assert presentation_step_fingerprint(
        protocol, step
    ) == row["sha256"]

    assert is_presentation_step_authorized(
        protocol, step
    )


@pytest.mark.parametrize("target,field,value", [
    ("protocol", "pk", 999),
    ("protocol", "name", "Modified protocol"),
    ("protocol", "is_active", False),
    ("step", "pk", 999),
    ("step", "protocol_id", 999),
    ("step", "title", "Modified title"),
    ("step", "instruction", "Modified instruction"),
    ("step", "minutes_before_procedure", 16),
    ("step", "minutes_before_procedure", 0),
    ("step", "requires_confirmation", False),
    ("step", "is_critical", True),
    ("step", "order", 999),
])
def test_modified_step_rejected(target, field, value):
    row = next(
        item for item in REVIEWED_STEPS
        if item["step_id"] == 68
    )

    protocol, step = build_records(row)

    selected = protocol if target == "protocol" else step

    setattr(selected, field, value)

    assert not is_presentation_step_authorized(
        protocol, step
    )


def test_manifest_scope():
    assert set(PRESENTATION_STEP_HASHES) == {
        (13, 62),
        (13, 66),
        (13, 67),
        (13, 68),
        (13, 69),
        (13, 70),
        (14, 73),
        (14, 80),
        (14, 82),
    }


@pytest.fixture
def presentation_records(db, monkeypatch):
    from datetime import timedelta

    from django.utils import timezone

    from patients.models import Patient
    from procedures.models import Procedure
    from protocols.models import PrepProtocol, PrepStep
    from reminders.models import Reminder
    from reminders.services import generate_reminders_for_procedure
    from notifications import presentation_reminders as presentation

    now = timezone.now()

    phone = "15550100101"

    patient = Patient.objects.create(
        first_name="Synthetic",
        last_name="Presentation",
        phone_number=phone,
    )

    protocol = PrepProtocol.objects.create(
        name="Routine X-ray Preparation",
        is_active=True,
    )

    steps = {}
    hashes = {}

    for row in REVIEWED_STEPS:
        if row["step_id"] not in (66, 68, 69):
            continue

        step = PrepStep.objects.create(
            protocol=protocol,
            title=row["title"],
            instruction=row["instruction"],
            minutes_before_procedure=row[
                "minutes_before_procedure"
            ],
            requires_confirmation=row["requires_confirmation"],
            is_critical=row["is_critical"],
            order=row["order"],
        )

        steps[row["step_id"]] = step

        hashes[(protocol.pk, step.pk)] = (
            presentation.presentation_step_fingerprint(
                protocol, step
            )
        )

    name = "PrepBuddy Presentation - X-ray"

    monkeypatch.setattr(
        presentation,
        "PRESENTATION_STEP_HASHES",
        hashes,
    )

    monkeypatch.setattr(
        presentation,
        "PRESENTATION_PROCEDURE_NAMES",
        {protocol.pk: name},
    )

    procedure = Procedure.objects.create(
        patient=patient,
        protocol=protocol,
        procedure_name=name,
        scheduled_at=now + timedelta(minutes=10),
        status="scheduled",
    )

    created = now - timedelta(minutes=20)

    Procedure.objects.filter(pk=procedure.pk).update(
        created_at=created
    )

    procedure.refresh_from_db()

    generate_reminders_for_procedure(procedure)

    Reminder.objects.filter(procedure=procedure).update(
        created_at=created + timedelta(seconds=1)
    )

    reminders = {
        key: Reminder.objects.get(
            procedure=procedure,
            prep_step=step,
        )
        for key, step in steps.items()
    }

    return SimpleNamespace(
        phone=phone,
        patient=patient,
        protocol=protocol,
        procedure=procedure,
        steps=steps,
        reminders=reminders,
        now=now,
    )


def discover(records):
    from notifications.presentation_reminders import (
        get_presentation_reminder_scope,
    )

    return get_presentation_reminder_scope(
        records.procedure,
        records.patient,
        records.phone,
    )


def test_discovery_excludes_precreation_reminders(
    presentation_records,
):
    records = presentation_records

    scope = discover(records)

    assert scope is not None

    assert set(scope["pk__in"]) == {
        records.reminders[68].pk,
        records.reminders[69].pk,
    }

    assert records.reminders[66].pk not in scope["pk__in"]


def test_discovery_rejects_ordinary_appointment(
    presentation_records,
):
    records = presentation_records

    records.procedure.procedure_name = "Routine X-ray"

    assert discover(records) is None


def test_discovery_rejects_wrong_recipient(
    presentation_records,
):
    records = presentation_records

    records.phone = "15550100102"

    assert discover(records) is None


def test_discovery_rejects_modified_protocol_content(
    presentation_records,
):
    records = presentation_records

    step = records.steps[68]

    step.instruction = "Unauthorized replacement"

    step.save(update_fields=["instruction"])

    assert discover(records) is None


def test_discovery_rejects_missing_reviewed_step(
    presentation_records,
):
    from protocols.models import PrepStep
    from reminders.models import Reminder

    records = presentation_records

    step_id = records.steps[68].pk

    Reminder.objects.filter(prep_step_id=step_id).delete()
    PrepStep.objects.filter(pk=step_id).delete()

    assert discover(records) is None


def test_discovery_rejects_duplicate_reminder_records(
    presentation_records,
):
    from reminders.models import Reminder

    records = presentation_records

    original = records.reminders[68]

    Reminder.objects.create(
        procedure=records.procedure,
        prep_step=original.prep_step,
        scheduled_at=original.scheduled_at,
    )

    assert discover(records) is None


def test_discovery_excludes_modified_reminder_time(
    presentation_records,
):
    from datetime import timedelta

    records = presentation_records

    reminder = records.reminders[68]

    reminder.scheduled_at += timedelta(minutes=1)

    reminder.save(update_fields=["scheduled_at"])

    scope = discover(records)

    assert scope is not None
    assert reminder.pk not in scope["pk__in"]


@pytest.mark.parametrize("status", [
    "cancelled",
    "completed",
    "attention_needed",
])
def test_discovery_rejects_ineligible_procedure(
    presentation_records, status,
):
    records = presentation_records

    records.procedure.status = status

    assert discover(records) is None


def test_discovery_rejects_expired_procedure(
    presentation_records,
):
    from datetime import timedelta

    records = presentation_records

    records.procedure.scheduled_at = (
        records.now - timedelta(minutes=1)
    )

    assert discover(records) is None


def test_claimed_due_reminder_authorized(
    presentation_records,
):
    from notifications.presentation_reminders import (
        validate_claimed_presentation_reminder,
    )

    records = presentation_records

    validate_claimed_presentation_reminder(
        records.reminders[68],
        discover(records),
    )


def test_claimed_future_reminder_rejected(
    presentation_records,
):
    from notifications.presentation_reminders import (
        validate_claimed_presentation_reminder,
    )

    records = presentation_records

    with pytest.raises(PermissionError):
        validate_claimed_presentation_reminder(
            records.reminders[69],
            discover(records),
        )


def test_claimed_confirmed_reminder_rejected(
    presentation_records,
):
    from notifications.presentation_reminders import (
        validate_claimed_presentation_reminder,
    )

    records = presentation_records

    scope = discover(records)

    reminder = records.reminders[68]
    reminder.status = "confirmed"

    with pytest.raises(PermissionError):
        validate_claimed_presentation_reminder(
            reminder, scope
        )


def test_confirmation_required_message(
    presentation_records,
):
    from notifications.presentation_reminders import (
        format_presentation_reminder,
    )

    reminder = presentation_records.reminders[68]

    message = format_presentation_reminder(reminder)

    assert message.startswith(
        "PrepBuddy - DEMONSTRATION ONLY"
    )

    assert "No medical action is required." in message
    assert reminder.prep_step.instruction in message
    assert f"Reply DONE P{reminder.pk}" in message

    assert reminder.confirmation_token not in message


def test_informational_message(
    presentation_records,
):
    from notifications.presentation_reminders import (
        format_presentation_reminder,
    )

    reminder = presentation_records.reminders[69]

    message = format_presentation_reminder(reminder)

    assert "DEMONSTRATION ONLY" in message
    assert "No confirmation required." in message
    assert reminder.prep_step.instruction in message
    assert "Reply DONE" not in message


def test_formatter_rejects_modified_instruction(
    presentation_records,
):
    from notifications.presentation_reminders import (
        format_presentation_reminder,
    )

    reminder = presentation_records.reminders[68]

    reminder.prep_step.instruction = "Modified instruction"

    with pytest.raises(PermissionError):
        format_presentation_reminder(reminder)


def test_formatter_rejects_ordinary_appointment(
    presentation_records,
):
    from notifications.presentation_reminders import (
        format_presentation_reminder,
    )

    reminder = presentation_records.reminders[68]

    reminder.procedure.procedure_name = "Ordinary X-ray"

    with pytest.raises(PermissionError):
        format_presentation_reminder(reminder)


def test_message_contains_actual_newlines(
    presentation_records,
):
    from notifications.presentation_reminders import (
        format_presentation_reminder,
    )

    message = format_presentation_reminder(
        presentation_records.reminders[68]
    )

    assert message.count("\n\n") >= 5
    assert r"\n" not in message


@pytest.mark.parametrize("message,expected", [
    ("DONE P532", 532),
    ("  done   p532  ", 532),
    ("DONE P1", 1),
    ("DONE", None),
    ("DONE P0", None),
    ("DONE P0532", None),
    ("DONE P-532", None),
    ("DONE P532 extra", None),
    ("DONE P9999999999999999999", None),
    (None, None),
])
def test_presentation_confirmation_parser(message, expected):
    from notifications.presentation_reminders import (
        parse_presentation_confirmation,
    )

    assert parse_presentation_confirmation(
        message
    ) == expected


@pytest.fixture
def presentation_confirmation_records(
    presentation_records,
    settings,
):
    records = presentation_records

    flags = {
        "STAGING_MODE": True,
        "STAGING_WHATSAPP_DEMO_ENABLED": True,
        "STAGING_OPENWA_WEBHOOK_ENABLED": True,
        "HTTPS_SCHEDULER_ENABLED": True,
        "HTTPS_SCHEDULER_DEMO_AUTO_ENABLED": True,
        "HTTPS_SCHEDULER_PRESENTATION_ENABLED": True,
        "HTTPS_SCHEDULER_DEMO_REMINDER_ID": "",
        "HTTPS_SCHEDULER_RECONCILE_ENABLED": False,
        "HTTPS_SCHEDULER_DELIVERY_ENABLED": False,
        "WHATSAPP_SEND_ENABLED": True,
        "EMAIL_SEND_ENABLED": False,
        "ANN_RECORD_EXPERIENCES": False,
        "DEMO_ALLOWED_PHONE": records.phone,
    }

    for key, value in flags.items():
        setattr(settings, key, value)

    reminder = records.reminders[68]

    reminder.status = "sent"
    reminder.sent_at = records.now

    reminder.save(
        update_fields=["status", "sent_at"]
    )

    return records


def confirmation_candidate(records, reminder_id):
    from notifications.presentation_reminders import (
        get_presentation_confirmation_candidate,
    )

    return get_presentation_confirmation_candidate(
        records.patient,
        reminder_id,
    )


def test_authorized_confirmation_candidate(
    presentation_confirmation_records,
):
    records = presentation_confirmation_records

    reminder = records.reminders[68]

    candidate = confirmation_candidate(
        records, reminder.pk
    )

    assert candidate is not None
    assert candidate.pk == reminder.pk

    reminder.refresh_from_db()

    # Authorization must not modify the reminder.
    assert reminder.status == "sent"
    assert reminder.confirmed_at is None


def test_confirmation_rejects_unknown_reference(
    presentation_confirmation_records,
):
    records = presentation_confirmation_records

    assert confirmation_candidate(
        records, 999999999
    ) is None


def test_confirmation_rejects_wrong_patient(
    presentation_confirmation_records,
):
    from notifications.presentation_reminders import (
        get_presentation_confirmation_candidate,
    )

    records = presentation_confirmation_records

    wrong_patient = SimpleNamespace(pk=-1)

    assert get_presentation_confirmation_candidate(
        wrong_patient,
        records.reminders[68].pk,
    ) is None


def test_confirmation_rejects_disabled_mode(
    presentation_confirmation_records,
    settings,
):
    records = presentation_confirmation_records

    settings.HTTPS_SCHEDULER_PRESENTATION_ENABLED = False

    assert confirmation_candidate(
        records, records.reminders[68].pk
    ) is None


@pytest.mark.parametrize("status", [
    "pending",
    "confirmed",
    "missed",
    "cancelled",
    "failed",
])
def test_confirmation_rejects_ineligible_reminder_status(
    presentation_confirmation_records,
    status,
):
    records = presentation_confirmation_records

    reminder = records.reminders[68]

    reminder.status = status
    reminder.save(update_fields=["status"])

    assert confirmation_candidate(
        records, reminder.pk
    ) is None


def test_confirmation_rejects_expired_procedure(
    presentation_confirmation_records,
):
    from datetime import timedelta

    records = presentation_confirmation_records

    procedure = records.procedure

    procedure.scheduled_at = (
        records.now - timedelta(minutes=1)
    )

    procedure.save(update_fields=["scheduled_at"])

    assert confirmation_candidate(
        records, records.reminders[68].pk
    ) is None


def test_confirmation_rejects_informational_reminder(
    presentation_confirmation_records,
    monkeypatch,
):
    from datetime import timedelta
    from django.utils import timezone

    records = presentation_confirmation_records

    reminder = records.reminders[69]

    later = records.now + timedelta(minutes=6)

    monkeypatch.setattr(
        timezone, "now", lambda: later
    )

    reminder.status = "sent"
    reminder.sent_at = later

    reminder.save(
        update_fields=["status", "sent_at"]
    )

    assert confirmation_candidate(
        records, reminder.pk
    ) is None


def test_confirmation_rejects_changed_instruction(
    presentation_confirmation_records,
):
    records = presentation_confirmation_records

    step = records.steps[68]

    step.instruction = "Unauthorized replacement"

    step.save(update_fields=["instruction"])

    assert confirmation_candidate(
        records, records.reminders[68].pk
    ) is None


@pytest.fixture
def presentation_delivery_records(
    presentation_confirmation_records,
    settings,
):
    from notifications.models import (
        ProcessedWhatsAppMessage,
        WhatsAppOutboundMessage,
    )

    from notifications.presentation_reminders import (
        format_presentation_reminder,
        presentation_dedupe_key,
        PRESENTATION_MESSAGE_PURPOSE,
    )

    records = presentation_confirmation_records

    settings.OPENWA_SESSION_ID = "test-presentation"

    reminder = records.reminders[68]

    reminder.openwa_message_id = "presentation-test-001"
    reminder.save(
        update_fields=["openwa_message_id"]
    )

    ledger = WhatsAppOutboundMessage.objects.create(
        purpose=PRESENTATION_MESSAGE_PURPOSE,
        dedupe_key=presentation_dedupe_key(reminder),
        openwa_session_id=settings.OPENWA_SESSION_ID,
        chat_id=f"{records.phone}@c.us",
        message_text=format_presentation_reminder(reminder),
        payload_sha256="0" * 64,
        status="accepted",
        delivery_status="delivered",
        accepted_at=records.now,
        openwa_message_id=reminder.openwa_message_id,
    )

    inbound = ProcessedWhatsAppMessage.objects.create(
        message_id="presentation-inbound-001",
        processing_started_at=records.now,
    )

    records.ledger = ledger
    records.inbound = inbound

    return records


def test_verified_presentation_delivery(
    presentation_delivery_records,
):
    from notifications.presentation_reminders import (
        has_verified_presentation_delivery,
    )

    records = presentation_delivery_records

    assert has_verified_presentation_delivery(
        records.reminders[68]
    )


@pytest.mark.parametrize("field,value", [
    ("purpose", "standard_reminder"),
    ("dedupe_key", "unrelated-reminder"),
    ("chat_id", "15550100102@c.us"),
    ("message_text", "Modified outbound content"),
    ("status", "unknown"),
    ("delivery_status", "failed"),
    ("openwa_message_id", "different-message"),
    ("openwa_session_id", "different-session"),
    ("accepted_at", None),
])
def test_invalid_outbound_record_rejected(
    presentation_delivery_records, field, value,
):
    from notifications.presentation_reminders import (
        has_verified_presentation_delivery,
    )

    records = presentation_delivery_records

    setattr(records.ledger, field, value)

    records.ledger.save(update_fields=[field])

    assert not has_verified_presentation_delivery(
        records.reminders[68]
    )


def apply_presentation_confirmation(records):
    from notifications.presentation_reminders import (
        confirm_presentation_message,
    )

    return confirm_presentation_message(
        records.patient,
        records.reminders[68].pk,
        records.inbound,
    )


def test_atomic_presentation_confirmation(
    presentation_delivery_records,
):
    records = presentation_delivery_records

    result = apply_presentation_confirmation(records)

    assert result is not None

    reminder = records.reminders[68]
    reminder.refresh_from_db()

    records.inbound.refresh_from_db()

    assert reminder.status == "confirmed"
    assert reminder.confirmed_at is not None

    assert (
        records.inbound.confirmed_reminder_id
        == reminder.pk
    )

    records.reminders[69].refresh_from_db()

    assert records.reminders[69].status == "pending"


def test_confirmation_requires_outbound_ledger(
    presentation_delivery_records,
):
    records = presentation_delivery_records

    records.ledger.delete()

    assert apply_presentation_confirmation(records) is None

    records.reminders[68].refresh_from_db()

    assert records.reminders[68].status == "sent"


def test_confirmation_rejects_stale_inbound_claim(
    presentation_delivery_records,
):
    from datetime import timedelta

    from notifications.models import (
        ProcessedWhatsAppMessage,
    )

    records = presentation_delivery_records

    ProcessedWhatsAppMessage.objects.filter(
        pk=records.inbound.pk
    ).update(
        processing_started_at=(
            records.now + timedelta(seconds=1)
        )
    )

    assert apply_presentation_confirmation(records) is None

    records.reminders[68].refresh_from_db()

    assert records.reminders[68].status == "sent"


def test_confirmation_rejects_processed_inbound(
    presentation_delivery_records,
):
    records = presentation_delivery_records

    records.inbound.is_processed = True

    records.inbound.save(update_fields=["is_processed"])

    assert apply_presentation_confirmation(records) is None


def test_acknowledgement_retry_preserves_timestamp(
    presentation_delivery_records,
):
    records = presentation_delivery_records

    first = apply_presentation_confirmation(records)

    assert first is not None

    original_timestamp = first.confirmed_at

    retry = apply_presentation_confirmation(records)

    assert retry is not None

    assert retry.pk == first.pk
    assert retry.confirmed_at == original_timestamp


def test_confirmation_rejects_second_inbound_message(
    presentation_delivery_records,
):
    from notifications.models import (
        ProcessedWhatsAppMessage,
    )

    records = presentation_delivery_records

    assert apply_presentation_confirmation(records)

    records.inbound = ProcessedWhatsAppMessage.objects.create(
        message_id="presentation-inbound-002",
        processing_started_at=records.now,
    )

    assert apply_presentation_confirmation(records) is None


def test_integrated_automatic_presentation_delivery(
    presentation_confirmation_records,
    monkeypatch,
):
    from unittest.mock import Mock

    from notifications import whatsapp
    from notifications.tasks import process_due_reminders

    records = presentation_confirmation_records

    reminder = records.reminders[68]
    reminder.status = "pending"
    reminder.sent_at = None

    reminder.save(
        update_fields=["status", "sent_at"]
    )

    outbound = Mock(return_value={
        "success": True,
        "messageId": "integrated-presentation-001",
    })

    monkeypatch.setattr(
        whatsapp, "send_openwa_message", outbound
    )

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    reminder.refresh_from_db()

    assert reminder.status == "sent"
    assert (
        reminder.openwa_message_id
        == "integrated-presentation-001"
    )

    outbound.assert_called_once()

    kwargs = outbound.call_args.kwargs

    assert kwargs["purpose"] == "presentation_reminder"
    assert kwargs["chat_id"] == f"{records.phone}@c.us"
    assert kwargs["dedupe_key"] == (
        f"reminder:{reminder.pk}:standard"
    )

    assert "DEMONSTRATION ONLY" in kwargs["text"]
    assert f"DONE P{reminder.pk}" in kwargs["text"]

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    outbound.assert_called_once()


def test_integrated_presentation_disabled(
    presentation_confirmation_records,
    settings,
    monkeypatch,
):
    from unittest.mock import Mock

    from notifications import whatsapp
    from notifications.tasks import process_due_reminders

    records = presentation_confirmation_records

    settings.HTTPS_SCHEDULER_PRESENTATION_ENABLED = False

    reminder = records.reminders[68]
    reminder.status = "pending"
    reminder.sent_at = None

    reminder.save(
        update_fields=["status", "sent_at"]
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

    reminder.refresh_from_db()
    assert reminder.status == "pending"


def test_standard_delivery_blocks_presentation(
    presentation_records,
    monkeypatch,
):
    from unittest.mock import Mock
    from notifications import services

    outbound = Mock()

    monkeypatch.setattr(
        services, "send_whatsapp_template", outbound
    )

    with pytest.raises(PermissionError):
        services.send_reminder(
            presentation_records.reminders[68]
        )

    outbound.assert_not_called()


def test_plain_done_blocks_presentation(
    presentation_delivery_records,
):
    from notifications.presentation_reminders import (
        legacy_done_candidates,
    )

    records = presentation_delivery_records

    assert not legacy_done_candidates(
        records.patient
    ).exists()


def test_plain_done_blocks_historical_presentation(
    presentation_delivery_records,
    settings,
):
    from notifications.presentation_reminders import (
        legacy_done_candidates,
    )

    records = presentation_delivery_records

    settings.HTTPS_SCHEDULER_PRESENTATION_ENABLED = False

    records.procedure.procedure_name = "Renamed procedure"

    records.procedure.save(
        update_fields=["procedure_name"]
    )

    assert not legacy_done_candidates(
        records.patient
    ).exists()


def test_integrated_presentation_acknowledgement(
    presentation_delivery_records,
    monkeypatch,
):
    import json

    from unittest.mock import Mock
    from notifications import views

    records = presentation_delivery_records

    outbound = Mock(return_value={
        "success": True,
        "messageId": "presentation-ack-001",
    })

    monkeypatch.setattr(
        views, "send_openwa_message", outbound
    )

    reminder = records.reminders[68]

    response = views.handle_presentation_done(
        records.patient,
        reminder.pk,
        records.inbound,
        f"{records.phone}@c.us",
    )

    assert response.status_code == 200

    data = json.loads(response.content)

    assert data["confirmed"] is True
    assert data["presentation"] is True
    assert data["reminder_id"] == reminder.pk

    reminder.refresh_from_db()
    records.inbound.refresh_from_db()

    assert reminder.status == "confirmed"
    assert records.inbound.is_processed is True

    outbound.assert_called_once()

    assert "No medical preparation has been verified." in (
        outbound.call_args.kwargs["text"]
    )


def test_integrated_acknowledgement_disabled(
    presentation_delivery_records,
    settings,
    monkeypatch,
):
    import json

    from unittest.mock import Mock
    from notifications import views

    records = presentation_delivery_records

    settings.HTTPS_SCHEDULER_PRESENTATION_ENABLED = False

    outbound = Mock()

    monkeypatch.setattr(
        views, "send_openwa_message", outbound
    )

    reminder = records.reminders[68]

    response = views.handle_presentation_done(
        records.patient,
        reminder.pk,
        records.inbound,
        f"{records.phone}@c.us",
    )

    assert response.status_code == 200
    assert json.loads(response.content)["confirmed"] is False

    reminder.refresh_from_db()

    assert reminder.status == "sent"

    outbound.assert_not_called()


def test_successive_presentation_steps(
    presentation_confirmation_records,
    monkeypatch,
):
    from datetime import timedelta
    from unittest.mock import Mock

    from django.utils import timezone

    from notifications import whatsapp
    from notifications.tasks import process_due_reminders

    records = presentation_confirmation_records

    first = records.reminders[68]
    second = records.reminders[69]
    overdue = records.reminders[66]

    first.status = "pending"
    first.sent_at = None

    first.save(
        update_fields=["status", "sent_at"]
    )

    outbound = Mock(side_effect=[
        {
            "success": True,
            "messageId": "presentation-first-001",
        },
        {
            "success": True,
            "messageId": "presentation-second-001",
        },
    ])

    monkeypatch.setattr(
        whatsapp, "send_openwa_message", outbound
    )

    # First confirmation-required preparation step.
    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    first.refresh_from_db()
    second.refresh_from_db()

    assert first.status == "sent"
    assert second.status == "pending"

    assert outbound.call_count == 1

    first_message = outbound.call_args.kwargs["text"]

    assert f"DONE P{first.pk}" in first_message

    first_sent_at = first.sent_at

    # Another tick before the second reminder is due.
    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    assert outbound.call_count == 1

    # Advance the test clock to the informational reminder.
    later = records.now + timedelta(minutes=6)

    monkeypatch.setattr(
        timezone, "now", lambda: later
    )

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    first.refresh_from_db()
    second.refresh_from_db()
    overdue.refresh_from_db()

    assert outbound.call_count == 2

    assert first.status == "sent"
    assert first.sent_at == first_sent_at

    assert second.status == "sent"
    assert second.openwa_message_id == (
        "presentation-second-001"
    )

    second_message = outbound.call_args.kwargs["text"]

    assert "DEMONSTRATION ONLY" in second_message
    assert "No confirmation required." in second_message
    assert "Reply DONE" not in second_message

    # Earlier preparation must not be sent retrospectively.
    assert overdue.status == "pending"
    assert overdue.delivery_attempts == 0

    # Subsequent ticks must not resend either reminder.
    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    assert outbound.call_count == 2

    # Once the procedure expires, delivery must stop.
    expired = records.now + timedelta(minutes=11)

    monkeypatch.setattr(
        timezone, "now", lambda: expired
    )

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    assert outbound.call_count == 2


def test_presentation_scope_change_blocks_delivery(
    presentation_confirmation_records,
    monkeypatch,
):
    from unittest.mock import Mock

    from notifications import whatsapp
    from notifications.demo_reminder import (
        get_automatic_demo_reminder_scope,
    )
    from notifications.presentation_reminders import (
        send_scoped_presentation_reminder,
    )
    from notifications.tasks import _claim_reminder
    from django.utils import timezone

    records = presentation_confirmation_records

    reminder = records.reminders[68]
    reminder.status = "pending"
    reminder.sent_at = None

    reminder.save(
        update_fields=["status", "sent_at"]
    )

    scope = get_automatic_demo_reminder_scope()

    assert scope is not None

    claimed = _claim_reminder(
        reminder.pk,
        timezone.now(),
        scope=scope,
    )

    assert claimed is not None

    records.procedure.status = "cancelled"

    records.procedure.save(
        update_fields=["status"]
    )

    outbound = Mock()

    monkeypatch.setattr(
        whatsapp, "send_openwa_message", outbound
    )

    with pytest.raises(PermissionError):
        send_scoped_presentation_reminder(
            claimed, scope
        )

    outbound.assert_not_called()


@pytest.mark.parametrize("ack_retry", [False, True])
def test_presentation_signed_webhook_end_to_end(
    presentation_confirmation_records,
    settings,
    monkeypatch,
    ack_retry,
):
    import hashlib
    import hmac
    import json

    import requests

    from django.test import Client
    from unittest.mock import Mock

    from notifications import staging_transport
    from notifications import contact_relay
    from notifications.models import (
        ProcessedWhatsAppMessage,
        WhatsAppOutboundMessage,
    )
    from notifications.tasks import process_due_reminders

    records = presentation_confirmation_records

    settings.OPENWA_SESSION_ID = "test-presentation"
    settings.OPENWA_WEBHOOK_SECRET = "w" * 64
    settings.STAGING_ACCESS_TOKEN = "b" * 64
    settings.OPENWA_PROXY_TOKEN = "p" * 64

    settings.OPENWA_RELAY_URL = (
        "https://example.test"
        "/api/notifications/openwa/relay/send-text/"
    )

    settings.OPENWA_CONTACT_RELAY_URL = (
        "https://example.test"
        "/api/notifications/openwa/relay/resolve-contact/"
    )

    settings.ALLOWED_HOSTS = ["testserver"]

    settings.MIDDLEWARE = [
        "config.staging.StagingAccessMiddleware",
        "django.middleware.csrf.CsrfViewMiddleware",
    ]

    client = Client(enforce_csrf_checks=True)

    reminder = records.reminders[68]
    informational = records.reminders[69]

    reminder.status = "pending"
    reminder.sent_at = None

    reminder.save(
        update_fields=["status", "sent_at"]
    )

    def accepted_response(message_id):
        response = requests.Response()
        response.status_code = 200
        response._content = json.dumps({
            "success": True,
            "messageId": message_id,
        }).encode("utf-8")

        return response

    responses = [
        accepted_response("presentation-e2e-reminder"),
    ]

    if ack_retry:
        responses.append(
            requests.Timeout("Synthetic acknowledgement timeout")
        )

    responses.append(
        accepted_response("presentation-e2e-ack")
    )

    transport = Mock(side_effect=responses)

    monkeypatch.setattr(
        staging_transport,
        "post_staging_relay",
        transport,
    )

    from notifications import views

    original_ack_sender = views.send_openwa_message
    acknowledgement_errors = []

    def traced_ack_sender(*args, **kwargs):
        try:
            return original_ack_sender(*args, **kwargs)
        except Exception as exc:
            acknowledgement_errors.append(
                f"{type(exc).__name__}: {exc}"
            )
            raise

    monkeypatch.setattr(
        views,
        "send_openwa_message",
        traced_ack_sender,
    )

    contact = Mock(return_value={
        "phone": records.phone,
    })

    monkeypatch.setattr(
        contact_relay,
        "resolve_contact_via_relay",
        contact,
    )

    def post_message(message_id, message, signed=True):
        body = json.dumps({
            "event": "message.received",
            "data": {
                "id": message_id,
                "from": f"{records.phone}@c.us",
                "body": message,
            },
        }).encode("utf-8")

        digest = hmac.new(
            settings.OPENWA_WEBHOOK_SECRET.encode("utf-8"),
            body,
            hashlib.sha256,
        ).hexdigest()

        return client.post(
            "/api/notifications/openwa/webhook/",
            data=body,
            content_type="application/json",
            HTTP_X_OPENWA_SIGNATURE=(
                f"sha256={digest}" if signed else "invalid"
            ),
            secure=True,
        )

    # 1. Actual automatic reminder task and durable ledger.
    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    reminder.refresh_from_db()

    assert reminder.status == "sent"

    ledger = WhatsAppOutboundMessage.objects.get(
        dedupe_key=f"reminder:{reminder.pk}:standard"
    )

    assert ledger.status == "accepted"
    assert ledger.purpose == "presentation_reminder"

    assert (
        ledger.openwa_message_id
        == reminder.openwa_message_id
        == "presentation-e2e-reminder"
    )

    assert ledger.chat_id == f"{records.phone}@c.us"

    assert "DEMONSTRATION ONLY" in ledger.message_text
    assert f"DONE P{reminder.pk}" in ledger.message_text

    assert transport.call_count == 1

    outbound_args = transport.call_args.args

    assert outbound_args[0] == settings.OPENWA_RELAY_URL

    assert outbound_args[1]["Idempotency-Key"] == str(
        ledger.pk
    )

    assert outbound_args[2]["text"] == ledger.message_text

    # 2. Repeated scheduler tick must not resend.
    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    assert transport.call_count == 1

    reference = f"DONE P{reminder.pk}"

    # 3. Invalid signature must not confirm or claim.
    response = post_message(
        "presentation-unsigned",
        reference,
        signed=False,
    )

    assert response.status_code == 401

    assert not ProcessedWhatsAppMessage.objects.filter(
        message_id="presentation-unsigned"
    ).exists()

    # 4. Plain DONE cannot confirm a presentation reminder.
    response = post_message(
        "presentation-plain-done",
        "DONE",
    )

    assert response.status_code == 200
    assert response.json()["confirmed"] is False

    # 5. Unknown reference must not confirm anything.
    response = post_message(
        "presentation-unknown",
        "DONE P999999999999",
    )

    assert response.status_code == 200
    assert response.json()["confirmed"] is False

    reminder.refresh_from_db()

    assert reminder.status == "sent"
    assert transport.call_count == 1

    # 6. Signed acknowledgement for the exact reminder.
    response = post_message(
        "presentation-valid-done",
        reference,
    )

    reminder.refresh_from_db()

    assert reminder.status == "confirmed"
    assert reminder.confirmed_at is not None

    confirmed_at = reminder.confirmed_at

    inbound = ProcessedWhatsAppMessage.objects.get(
        message_id="presentation-valid-done"
    )

    assert inbound.confirmed_reminder_id == reminder.pk

    if ack_retry:
        assert response.status_code == 500
        assert inbound.is_processed is False

        from datetime import timedelta
        from django.utils import timezone

        acknowledgement = WhatsAppOutboundMessage.objects.get(
            dedupe_key=(
                "inbound:presentation-valid-done:done_ack"
            )
        )

        assert acknowledgement.status == "unknown"
        assert acknowledgement.attempts == 1
        assert acknowledgement.lease_until is not None

        assert acknowledgement.lease_until > timezone.now()

        original_outbox_id = acknowledgement.pk
        original_payload = acknowledgement.message_text
        original_hash = acknowledgement.payload_sha256

        # An immediate retry must not bypass the active lease.
        response = post_message(
            "presentation-valid-done",
            reference,
        )

        assert response.status_code == 500
        assert response.json()["confirmed"] is True
        assert response.json()["acknowledgement_sent"] is False

        assert transport.call_count == 2

        acknowledgement.refresh_from_db()
        reminder.refresh_from_db()
        inbound.refresh_from_db()

        assert acknowledgement.status == "unknown"
        assert acknowledgement.attempts == 1
        assert reminder.confirmed_at == confirmed_at
        assert inbound.is_processed is False

        assert any(
            error.startswith("WhatsAppSendInProgress:")
            for error in acknowledgement_errors
        )

        # Advance the test clock beyond the actual retry lease.
        retry_time = (
            acknowledgement.lease_until
            + timedelta(seconds=1)
        )

        assert retry_time < reminder.procedure.scheduled_at

        monkeypatch.setattr(
            timezone, "now", lambda: retry_time
        )

        # The same inbound message can now retry safely.
        response = post_message(
            "presentation-valid-done",
            reference,
        )

        acknowledgement.refresh_from_db()

        assert acknowledgement.pk == original_outbox_id
        assert acknowledgement.message_text == original_payload
        assert acknowledgement.payload_sha256 == original_hash
        assert acknowledgement.attempts == 2
        assert acknowledgement.status == "accepted"

    assert response.status_code == 200, (
        response.content.decode("utf-8"),
        acknowledgement_errors,
        list(
            WhatsAppOutboundMessage.objects.filter(
                dedupe_key=(
                    "inbound:presentation-valid-done:done_ack"
                )
            ).values(
                "status",
                "attempts",
                "lease_until",
                "first_attempt_at",
                "last_attempt_at",
                "last_error",
            )
        ),
        transport.call_count,
    )
    assert response.json()["confirmed"] is True
    assert response.json()["presentation"] is True

    inbound.refresh_from_db()
    reminder.refresh_from_db()

    assert inbound.is_processed is True
    assert reminder.confirmed_at == confirmed_at

    # 7. The acknowledgement itself is durably recorded.
    acknowledgement = WhatsAppOutboundMessage.objects.get(
        dedupe_key=(
            "inbound:presentation-valid-done:done_ack"
        )
    )

    assert acknowledgement.status == "accepted"
    assert acknowledgement.purpose == "done_ack"

    assert acknowledgement.openwa_message_id == (
        "presentation-e2e-ack"
    )

    assert "No medical preparation has been verified." in (
        acknowledgement.message_text
    )

    expected_calls = 3 if ack_retry else 2

    assert transport.call_count == expected_calls

    if ack_retry:
        # Both acknowledgement attempts must have the
        # same durable idempotency identity.
        first_ack_headers = transport.call_args_list[1].args[1]
        retry_ack_headers = transport.call_args_list[2].args[1]

        assert (
            first_ack_headers["Idempotency-Key"]
            == retry_ack_headers["Idempotency-Key"]
            == str(acknowledgement.pk)
        )

    # 8. Duplicate inbound message must be ignored.
    response = post_message(
        "presentation-valid-done",
        reference,
    )

    assert response.status_code == 200
    assert response.json()["duplicate"] is True

    assert transport.call_count == expected_calls

    # 9. Unrelated preparation steps remain unchanged.
    informational.refresh_from_db()

    assert informational.status == "pending"
    assert informational.confirmed_at is None


def test_mri_presentation_gateway_workflow(
    presentation_confirmation_records,
    settings,
    monkeypatch,
):
    import io
    import json
    import requests

    from datetime import timedelta
    from unittest.mock import Mock
    from wsgiref.util import setup_testing_defaults

    from django.utils import timezone

    from deploy import hybrid_gateway
    from notifications import presentation_reminders as presentation
    from notifications import staging_transport
    from notifications.models import WhatsAppOutboundMessage
    from notifications.tasks import process_due_reminders

    from procedures.models import Procedure
    from protocols.models import PrepProtocol, PrepStep
    from reminders.models import Reminder
    from reminders.services import generate_reminders_for_procedure

    records = presentation_confirmation_records

    # Close the previous synthetic test appointment.
    records.procedure.status = "cancelled"
    records.procedure.save(update_fields=["status"])

    protocol = PrepProtocol.objects.create(
        name="Short-Notice MRI Preparation",
        is_active=True,
    )

    steps = {}
    hashes = {}

    for row in REVIEWED_STEPS:
        if row["protocol_id"] != 14:
            continue

        step = PrepStep.objects.create(
            protocol=protocol,
            title=row["title"],
            instruction=row["instruction"],
            minutes_before_procedure=row["minutes_before_procedure"],
            requires_confirmation=row["requires_confirmation"],
            is_critical=row["is_critical"],
            order=row["order"],
        )

        steps[row["step_id"]] = step

        hashes[(protocol.pk, step.pk)] = (
            presentation.presentation_step_fingerprint(
                protocol, step
            )
        )

    assert set(steps) == {73, 80, 82}

    name = "PrepBuddy Presentation - MRI"

    monkeypatch.setattr(
        presentation,
        "PRESENTATION_STEP_HASHES",
        hashes,
    )

    monkeypatch.setattr(
        presentation,
        "PRESENTATION_PROCEDURE_NAMES",
        {protocol.pk: name},
    )

    start = timezone.now()

    procedure = Procedure.objects.create(
        patient=records.patient,
        protocol=protocol,
        procedure_name=name,
        scheduled_at=start + timedelta(minutes=70),
        status="scheduled",
    )

    generate_reminders_for_procedure(procedure)

    reminders = {
        key: Reminder.objects.get(
            procedure=procedure,
            prep_step=step,
        )
        for key, step in steps.items()
    }

    settings.OPENWA_SESSION_ID = "test-mri"
    settings.OPENWA_PROXY_TOKEN = "p" * 64

    settings.OPENWA_RELAY_URL = (
        "https://example.test"
        "/api/notifications/openwa/relay/send-text/"
    )

    # Mock only the gateway's final OpenWA upstream.
    upstream = Mock(side_effect=[
        (
            201,
            b'{"messageId":"mri-step-80","timestamp":1796380000}',
        ),
        (
            201,
            b'{"messageId":"mri-step-82","timestamp":1796380001}',
        ),
    ])

    monkeypatch.setattr(
        hybrid_gateway, "upstream", upstream
    )

    app = hybrid_gateway.create_app(
        ann_token="a" * 64,
        proxy_token=settings.OPENWA_PROXY_TOKEN,
        openwa_key="synthetic-test-key",
        session_id=settings.OPENWA_SESSION_ID,
        allowed_phone=records.phone,
        allow_send=True,
    )

    # Connect the actual outbound ledger to the actual WSGI
    # gateway without opening a network connection.
    def gateway_transport(url, headers, payload):
        assert url == settings.OPENWA_RELAY_URL

        body = json.dumps(payload).encode("utf-8")

        env = {}
        setup_testing_defaults(env)

        env.update({
            "REQUEST_METHOD": "POST",
            "PATH_INFO": hybrid_gateway.SEND_PATH,
            "QUERY_STRING": "",
            "CONTENT_TYPE": "application/json",
            "CONTENT_LENGTH": str(len(body)),
            "HTTP_X_PROXY_TOKEN": headers["X-Proxy-Token"],
            "HTTP_IDEMPOTENCY_KEY": headers["Idempotency-Key"],
            "wsgi.input": io.BytesIO(body),
        })

        status = []

        def start_response(value, response_headers):
            status.append(value)

        result = b"".join(app(env, start_response))

        response = requests.Response()
        response.status_code = int(status[0].split()[0])
        response._content = result

        return response

    transport = Mock(side_effect=gateway_transport)

    monkeypatch.setattr(
        staging_transport,
        "post_staging_relay",
        transport,
    )

    # No reminder is due at the beginning.
    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    upstream.assert_not_called()

    # MRI step 80 becomes due.
    monkeypatch.setattr(
        timezone,
        "now",
        lambda: start + timedelta(minutes=11),
    )

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    reminders[80].refresh_from_db()

    assert reminders[80].status == "sent"
    assert reminders[80].openwa_message_id == "mri-step-80"
    assert upstream.call_count == 1

    # Repeated tick must not duplicate the first message.
    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    assert upstream.call_count == 1

    # MRI step 82 becomes due.
    monkeypatch.setattr(
        timezone,
        "now",
        lambda: start + timedelta(minutes=66),
    )

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    reminders[82].refresh_from_db()
    reminders[73].refresh_from_db()

    assert reminders[82].status == "sent"
    assert reminders[82].openwa_message_id == "mri-step-82"

    # The 24-hour reminder must not be sent retrospectively.
    assert reminders[73].status == "pending"
    assert reminders[73].delivery_attempts == 0

    assert upstream.call_count == 2
    assert transport.call_count == 2

    for index, step_id in enumerate((80, 82)):
        reminder = reminders[step_id]

        ledger = WhatsAppOutboundMessage.objects.get(
            dedupe_key=f"reminder:{reminder.pk}:standard"
        )

        assert ledger.status == "accepted"
        assert ledger.purpose == "presentation_reminder"

        assert presentation.has_verified_presentation_delivery(
            reminder
        )

        assert "DEMONSTRATION ONLY" in ledger.message_text
        assert "No confirmation required." in ledger.message_text
        assert "Reply DONE" not in ledger.message_text

        call = upstream.call_args_list[index]

        assert call.args[0] == "POST"
        assert call.args[2]["Idempotency-Key"] == str(ledger.pk)

        payload = json.loads(call.args[3])

        assert payload["chatId"] == f"{records.phone}@c.us"
        assert payload["text"] == ledger.message_text

        assert presentation.get_presentation_confirmation_candidate(
            records.patient, reminder.pk
        ) is None

    # No further sends before or after appointment expiry.
    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    monkeypatch.setattr(
        timezone,
        "now",
        lambda: start + timedelta(minutes=71),
    )

    process_due_reminders.run(
        batch_size=1,
        demo_auto=True,
    )

    assert upstream.call_count == 2
