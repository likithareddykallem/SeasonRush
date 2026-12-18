"""Item catalogues: hours of work per piece. Replace with the real tailor's numbers (PLAN.md §0).

The engine is catalogue-driven, so the same app works for a Christmas home baker
(hours of oven + decorating time per cake) by switching presets.
"""

TAILOR_PRESET: dict[str, float] = {
    "blouse": 2.5,
    "designer_blouse": 5.0,
    "salwar_suit": 4.0,
    "kurta": 2.5,
    "kurta_pyjama": 3.5,
    "lehenga": 12.0,
    "sherwani": 10.0,
    "saree_fall_pico": 0.75,
    "alteration": 0.5,
    "other": 3.0,
}

BAKER_PRESET: dict[str, float] = {
    "plum_cake_1kg": 2.0,
    "custom_cake_1kg": 3.5,
    "tiered_cake": 8.0,
    "cookies_box": 1.0,
    "cupcakes_dozen": 1.5,
    "other": 2.0,
}

PRESETS = {"tailor": TAILOR_PRESET, "baker": BAKER_PRESET}

# Display names used by prompts and the UI.
LABELS: dict[str, dict[str, str]] = {
    "blouse": {"en": "Blouse", "hi": "ब्लाउज़", "te": "బ్లౌజ్"},
    "designer_blouse": {"en": "Designer blouse", "hi": "डिज़ाइनर ब्लाउज़", "te": "డిజైనర్ బ్లౌజ్"},
    "salwar_suit": {"en": "Salwar suit", "hi": "सलवार सूट", "te": "సల్వార్ సూట్"},
    "kurta": {"en": "Kurta", "hi": "कुर्ता", "te": "కుర్తా"},
    "kurta_pyjama": {"en": "Kurta pyjama", "hi": "कुर्ता पजामा", "te": "కుర్తా పైజామా"},
    "lehenga": {"en": "Lehenga", "hi": "लहंगा", "te": "లెహంగా"},
    "sherwani": {"en": "Sherwani", "hi": "शेरवानी", "te": "షేర్వానీ"},
    "saree_fall_pico": {"en": "Saree fall & pico", "hi": "साड़ी फॉल पीको", "te": "చీర ఫాల్ పీకో"},
    "alteration": {"en": "Alteration", "hi": "आल्टरेशन", "te": "ఆల్టరేషన్"},
    "other": {"en": "Other", "hi": "अन्य", "te": "ఇతర"},
    "plum_cake_1kg": {"en": "Plum cake 1 kg", "hi": "प्लम केक 1 किलो", "te": "ప్లమ్ కేక్ 1 కిలో"},
    "custom_cake_1kg": {"en": "Custom cake 1 kg", "hi": "कस्टम केक 1 किलो", "te": "కస్టమ్ కేక్ 1 కిలో"},
    "tiered_cake": {"en": "Tiered cake", "hi": "टियर केक", "te": "టైర్డ్ కేక్"},
    "cookies_box": {"en": "Cookies box", "hi": "कुकीज़ डिब्बा", "te": "కుకీస్ డబ్బా"},
    "cupcakes_dozen": {"en": "Cupcakes (12)", "hi": "कपकेक (12)", "te": "కప్‌కేక్స్ (12)"},
}


def label(item_type: str, lang: str = "en") -> str:
    return LABELS.get(item_type, {}).get(lang) or item_type.replace("_", " ").title()
