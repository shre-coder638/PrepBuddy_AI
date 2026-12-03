"""Source-bound authorization for preparation information."""

import re
from .appointment_context import strip_appointment_context
import unicodedata

from .evidence import is_valid_stored_evidence


REVIEWED_TOPICS = {

    (12, 55): {
        "title": "Follow Your Specific Food and Drink Instructions",
        "instruction": (
            "Do not assume that every CT scan requires fasting. "
            "Some scans require food or drink restrictions, while others do not. "
            "Follow the exact instructions from your radiology department "
            "about when to stop eating or drinking and whether water is permitted. "
            "If you have diabetes, are at risk of low blood sugar, "
            "or are unsure how fasting affects your medicines, "
            "contact the clinical team for individual advice. "
            "Do not independently change diabetes medication or insulin."
        ),
        "patterns": (
            r"do all (?:types of )?ct(?: scans?)? require "
            r"(?:patients to )?(?:fasting|fast|avoid food)",

            r"is fasting (?:required|necessary) for "
            r"(?:all|every) ct(?: scans?)?",

            r"does every ct scan require fasting",

            r"क्या हर CT स्कैन में उपवास करना ज़रूरी है",

            r"kya har ct scan mein fasting zaroori hai",

            r"kya sabhi ct scans ke liye fasting required hai",
        ),
    },

    (9, 22): {
        "title": "Prepare Your Skin",
        "instruction": (
            "Where possible, avoid applying body lotion, oil, "
            "or talcum powder to the skin where electrodes may be "
            "attached before your appointment. These products can "
            "interfere with electrode contact. The healthcare "
            "professional will prepare the skin if needed. "
            "Do not shave or abrade your skin yourself for the test "
            "unless your clinical team has instructed you to."
        ),
        "patterns": (
            r"how should i prepare my skin before (?:an? |my )?ecg",

            r"what should i avoid applying to my skin before "
            r"(?:an? |my )?ecg",

            r"what products should i avoid before (?:an? |my )?ecg",

            r"ecg से पहले त्वचा की तैयारी कैसे करनी चाहिए",

            r"ecg se pehle skin kaise prepare karni chahiye",

            r"ecg se pehle skin par kya nahi lagana chahiye",
        ),
    },

    (13, 67): {
        "title": "Remove Metal Objects When Requested",
        "instruction": (
            "Metal objects can interfere with some X-ray images. "
            "Depending on the body part being examined, staff may "
            "ask you to remove jewellery, watches, hair clips, glasses, "
            "removable dental appliances, or clothing containing metal. "
            "Follow the radiographer's instructions and tell them "
            "if an item cannot be removed. Do not remove a medical "
            "device or aid without guidance."
        ),
        "patterns": (
            r"(?:what|which) (?:metal|personal|removable) "
            r"(?:objects|items|accessories) "
            r"(?:might|may|can) (?:the )?(?:staff|radiographer) "
            r"ask me to remove(?: (?:before|for) (?:an? )?x-ray)?",

            r"what metal objects are removed before (?:an? )?x-ray",

            r"x-ray के समय कौन सी चीज़ें हटाने के लिए कहा जा सकता है",

            r"x-ray se pehle kaun se metal items remove "
            r"karne ko kaha ja sakta hai",
        ),
    },

    (14, 79): {
        "title": "Prepare Clothing and Personal Belongings",
        "instruction": (
            "Leave jewellery and unnecessary valuables at home if possible. "
            "Before entering the MRI scanner room, follow staff "
            "instructions to remove metal and electronic items such "
            "as watches, jewellery, phones, keys, coins, hearing aids, "
            "and removable metal accessories. You may need to change "
            "into a gown because some clothing contains metallic parts "
            "or fibres. Tell staff about medical patches, wearable devices, "
            "or items you cannot remove. Do not remove medical devices "
            "or patches without professional guidance."
        ),
        "patterns": (
            r"what are the (?:clothing|personal belongings|electronic items) "
            r"instructions for (?:an? |my )?mri",

            r"what personal belongings should i leave at home "
            r"before (?:an? |my )?mri",

            r"what should i do with my phone and smartwatch "
            r"before (?:an? |my )?mri",

            r"mri के लिए कपड़ों के क्या निर्देश हैं",

            r"mri se pehle phone aur smartwatch ka kya karna chahiye",
        ),
    },
}



REVIEWED_TOPICS.update({
    (11, 45): {
        "title": "Follow the Procedure-Day Eating and Drinking Cutoff",
        "instruction": (
            "On the day of your colonoscopy, follow the exact "
            "instructions from your endoscopy unit about when "
            "to stop solid food and when to stop all drinks, "
            "including water and bowel-preparation solution. "
            "These cutoffs depend on your procedure and sedation plan. "
            "Do not use a general timetable from this chatbot. "
            "If you accidentally eat or drink after your specified "
            "cutoff, tell the endoscopy team before the procedure "
            "rather than concealing it or deciding on your own to cancel."
        ),
        "patterns": (
            r"(?:for my colonoscopy,? )?"
            r"(?:where|how) can i confirm "
            r"(?:the )?exact (?:time|cutoff time) "
            r"to stop (?:solids|solid food) and (?:liquids|drinks)",

            r"(?:meri colonoscopy ke liye )?"
            r"food aur liquids ka exact cutoff time kaise confirm karun",

            r"कोलोनोस्कोपी के लिए खाने और पीने का सही समय "
            r"किससे पूछूँ",
        ),
    },

    (14, 75): {
        "title": "Complete MRI Safety Screening",
        "instruction": (
            "Tell the MRI team about any metal or electronic "
            "device in or on your body, including a pacemaker, "
            "defibrillator, cochlear implant, neurostimulator, "
            "medication pump, surgical clip, or metal fragment. "
            "Mention previous metal injuries, including possible "
            "metal in your eyes. Bring implant cards or device "
            "documentation if available. Never assume a device "
            "is safe for MRI. The MRI team must verify its "
            "compatibility and any required scanning conditions "
            "before you enter the scanner room. If a device's "
            "details are unknown, tell staff and wait for their assessment."
        ),
        "patterns": (
            r"who (?:checks|verifies|should check|should verify) "
            r"(?:my )?(?:implant|device) compatibility before mri",

            r"what should the mri safety team check "
            r"before i enter the scanner area",

            r"(?:mere paas cochlear implant hai\. )?"
            r"mri se pehle device ki compatibility kaun verify karega",

            r"mri से पहले इम्प्लांट की सुरक्षा की जाँच कौन करेगा",
        ),
    },
})


from .conversational_preparation import CONVERSATIONAL_PATTERNS


for _scope, _patterns in CONVERSATIONAL_PATTERNS.items():
    REVIEWED_TOPICS[_scope]["patterns"] += _patterns


def authorize_reviewed_preparation(
    question,
    record,
    *,
    protocol_id,
):
    """Authorize a bounded request against the verified full instruction."""

    if not isinstance(question, str) or not question.strip():
        return False

    if not is_valid_stored_evidence(record, protocol_id):
        return False

    topic = REVIEWED_TOPICS.get(
        (protocol_id, record["step_id"])
    )

    if topic is None:
        return False

    if (
        record["step"] != topic["title"]
        or record["instruction"].strip() != topic["instruction"]
    ):
        return False

    normalized = unicodedata.normalize(
        "NFKC", question
    ).casefold()

    normalized = " ".join(normalized.split())
    normalized = normalized.rstrip("?.!।").strip()

    normalized = strip_appointment_context(
        normalized,
        protocol_id=protocol_id,
    )

    return any(
        re.fullmatch(
            pattern,
            normalized,
            flags=re.IGNORECASE,
        )
        for pattern in topic["patterns"]
    )
