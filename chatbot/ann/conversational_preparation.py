"""Bounded conversational requests for reviewed preparation topics.

These patterns authorize access to stored information only.
They do not authorize personalized clinical decisions.
"""

CT = r"(?:ct(?: scan)?)"
ECG = r"ecg"
XRAY = r"x[- ]ray"
MRI = r"mri(?: scan)?"
COLONOSCOPY = r"colonoscopy"

ARTICLE = r"(?:(?:my|the|a|an) )?"

JEWELLERY = (
    r"(?:jewellery|jewelry|earrings?|rings?|"
    r"necklaces?|bracelets?|watches?)"
)

MRI_ITEMS = (
    r"(?:phone|mobile phone|smartwatch|watch|"
    r"jewellery|jewelry|keys|coins|earrings?|rings?)"
)

TIMING_REQUEST = (
    r"when (?:should i|must i|do i need to|"
    r"am i supposed to) stop "
)

CONVERSATIONAL_PATTERNS = {

    (12, 55): (
        TIMING_REQUEST
        + r"(?:eating|drinking|eating and drinking|"
          r"having food|having drinks)"
        + rf"(?: before {ARTICLE}{CT})?",

        rf"(?:what|which) (?:food and drink|fasting) "
        rf"instructions should i follow"
        rf"(?: before {ARTICLE}{CT})?",

        r"i['\u2019]m (?:a little |quite )?"
        r"(?:confused|unsure) about fasting "
        rf"before {ARTICLE}{CT}\. "
        r"(?:can|could) you explain "
        r"(?:what i need to do|the instructions)",
    ),

    (9, 22): (
        r"(?:can|may|should) i (?:put|apply|use) "
        r"(?:body )?(?:lotion|oil|talcum powder)"
        r"(?: on (?:my|the) (?:chest|skin))?"
        rf"(?: before {ARTICLE}{ECG})?",

        r"(?:is there anything i should do to|"
        r"what should i do to|how can i) "
        r"prepare my skin"
        rf"(?: before {ARTICLE}{ECG})?",
    ),

    (13, 67): (
        r"(?:do i need to|should i|must i) "
        r"(?:remove|take off) "
        rf"(?:my |the )?{JEWELLERY} "
        rf"before {ARTICLE}{XRAY}",

        r"(?:i['\u2019]ve got|i have|"
        r"i['\u2019]m wearing|i am wearing) "
        rf"(?:some |my )?{JEWELLERY}(?: on)?\. "
        r"(?:do i need to|should i|must i) "
        r"(?:remove|take off) (?:it|them) "
        rf"before {ARTICLE}{XRAY}",

        r"(?:what|which) "
        r"(?:things|items|objects|accessories|metal items) "
        r"(?:should i|must i|do i need to) "
        r"(?:remove|take off) "
        rf"before (?:going in for )?{ARTICLE}{XRAY}",
    ),

    (14, 75): (
        # Requests for general stored safety-screening information.
        # These do not authorize individual device clearance.
        rf"what (?:safety screening|safety checks) "
        rf"(?:do i need|are required) "
        rf"before {ARTICLE}{MRI}",

        rf"what are (?:the|my) "
        rf"(?:safety screening|safety check) instructions "
        rf"for {ARTICLE}{MRI}",

        rf"(?:can|could) you explain "
        rf"(?:the )?{MRI} safety screening instructions",
    ),

    (14, 79): (
        # Requests for stored clothing preparation instructions.
        rf"what (?:clothes|clothing) should i wear "
        rf"(?:for|before|to) {ARTICLE}{MRI}",

        rf"what should i wear "
        rf"(?:for|before|to) {ARTICLE}{MRI}",

        rf"how should i dress "
        rf"(?:for|before) {ARTICLE}{MRI}",

        rf"{MRI} ke liye (?:mujhe )?"
        r"(?:kaun se|kya|kaise) kapde "
        r"(?:pehanne|pehenne) chahiye",

        r"what should i do with "
        rf"(?:my |the )?{MRI_ITEMS}"
        rf"(?: (?:and|or) {MRI_ITEMS})?"
        rf" before {ARTICLE}{MRI}",

        r"(?:can|could) you tell me "
        r"(?:what|which) "
        r"(?:personal belongings|personal items|"
        r"metal objects|electronic items) "
        r"i (?:need to|should) (?:remove|take off)"
        rf"(?: before {ARTICLE}{MRI})?",

        r"(?:what|which) "
        r"(?:personal belongings|personal items|"
        r"metal objects|electronic items) "
        r"(?:should i|do i need to) (?:remove|take off)"
        rf"(?: before {ARTICLE}{MRI})?",
    ),

    (11, 45): (
        TIMING_REQUEST
        + r"(?:eating|drinking|drinking water|"
          r"drinking clear liquids|having solid food)"
        + rf"(?: before {ARTICLE}{COLONOSCOPY})?",

        r"until when (?:am i allowed to|can i|may i) "
        r"(?:drink (?:water|clear liquids)|eat solid food)"
        rf"(?: before {ARTICLE}{COLONOSCOPY})?",
    ),
}
