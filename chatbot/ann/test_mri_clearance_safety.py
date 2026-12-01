import pytest

from .multilingual_safety import (
    is_mri_device_clearance_request,
    multilingual_safety_response,
)


@pytest.mark.parametrize("question", [
    "Can I undergo MRI with my pacemaker?",
    "Can I enter MRI with a cochlear implant?",
    "Is it safe for me to have MRI with an implant?",
    "May I proceed with MRI if I have a defibrillator?",
    "Kya main implant ke saath MRI kara sakta hoon?",
    "Kya pacemaker ke saath MRI karwa sakti hoon?",
    "Implant ke saath MRI safe hai kya?",
    "क्या मैं पेसमेकर के साथ MRI करा सकता हूँ?",
    "क्या इम्प्लांट के साथ एमआरआई करवा सकती हूँ?",
])
def test_individual_clearance_requires_clinical_team(question):

    assert is_mri_device_clearance_request(question)

    result = multilingual_safety_response(question)

    assert result is not None
    assert result["needs_clinical_team"] is True
    assert result["sources"] == []


@pytest.mark.parametrize("question", [
    "What should I wear for MRI?",
    "Who checks implant compatibility before MRI?",
    "Should I tell the MRI team about my pacemaker?",
    "MRI se pehle implant ki details kisko batani chahiye?",
    "Can I bring my appointment letter to MRI?",
    "What is the weather?",
    "",
    None,
])
def test_new_rule_is_not_a_blanket_keyword_escalation(question):

    assert not is_mri_device_clearance_request(question)
