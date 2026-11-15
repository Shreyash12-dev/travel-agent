"""Deterministic explanation templates in English, Hindi and Marathi (Backend Guide 9, Agent 7).

Used as the explanation until the LLM writer exists (week 5), and afterwards as its fallback when
the LLM fails or its numbers do not match the facts. Placeholders are filled by
app/agents/decision/explain.py; numbers stay in ASCII digits so the number check can compare
them with the facts. Auto is "rickshaw" (रिक्षा) in Marathi usage.
"""

from __future__ import annotations

from app.schemas.common import Language

MODE_NAMES: dict[str, dict[str, str]] = {
    "en": {"walk": "walk", "bus": "Bus", "metro": "Metro", "train": "Train", "auto": "auto",
           "cab": "cab"},
    "hi": {"walk": "पैदल", "bus": "बस", "metro": "मेट्रो", "train": "ट्रेन", "auto": "ऑटो",
           "cab": "कैब"},
    "mr": {"walk": "चालत", "bus": "बस", "metro": "मेट्रो", "train": "ट्रेन", "auto": "रिक्षा",
           "cab": "कॅब"},
}  # fmt: skip

TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "money": "Rs {n}",
        "cost_unknown": "fare not known",
        "best": "Best: {label}. {cost}, about {minutes} min, {walk_m} m of walking in total.",
        "on_time": "{pct}% chance to arrive by {deadline}.",
        "removed": "{label} was removed: {why}.",
        "why.over_budget": "{value} is over your {limit} limit",
        "why.too_late": "it arrives at {value}, after your {limit} deadline",
        "why.over_walk_limit": "{value} m of walking is over your {limit} m limit",
        "why.low_on_time_prob": "only {value}% chance to be on time, below your {limit}%",
        "nothing": "No route meets all your limits.",
        "impossible.over_budget": "Cheapest route is {value}, over your {limit} limit.",
        "impossible.too_late": "Earliest arrival is {value}, after your {limit} deadline.",
        "impossible.over_walk_limit": "Least walking is {value} m, over your {limit} m limit.",
        "impossible.low_on_time_prob": (
            "Most reliable route is {value}% on time, below your {limit}% target."
        ),
        "closest_why": "Closest option: {label}: {why}.",
        "closest": "Closest option: {label}. {cost}, about {minutes} min, "
        "{walk_m} m of walking in total.",
        "none_found": "No routes found for this trip.",
        "clarify.chat_not_ready": "I cannot read typed or spoken trips yet. Please use the "
        "trip form to choose where you start and where you are going.",
        "error.routing_unavailable": "The route planner is not responding. Please retry in "
        "a moment.",
        "clarify.check_form": "Please check the start and destination in the trip form.",
        "join": "; ",
    },
    "hi": {
        "money": "₹{n}",
        "cost_unknown": "किराया ज्ञात नहीं",
        "best": "सबसे अच्छा विकल्प: {label}। {cost}, लगभग {minutes} मिनट, कुल {walk_m} मीटर पैदल।",
        "on_time": "{deadline} तक पहुँचने की संभावना {pct}%।",
        "removed": "{label} हटाया गया: {why}।",
        "why.over_budget": "{value} आपकी {limit} की सीमा से ज़्यादा है",
        "why.too_late": "यह {value} बजे पहुँचता है, आपकी {limit} की समय सीमा के बाद",
        "why.over_walk_limit": "{value} मीटर पैदल चलना आपकी {limit} मीटर की सीमा से ज़्यादा है",
        "why.low_on_time_prob": "समय पर पहुँचने की संभावना केवल {value}% है, आपके {limit}% से कम",
        "nothing": "कोई भी रास्ता आपकी सभी शर्तें पूरी नहीं करता।",
        "impossible.over_budget": "सबसे सस्ता रास्ता {value} का है, आपकी {limit} की सीमा से ज़्यादा।",
        "impossible.too_late": "सबसे जल्दी {value} बजे पहुँच सकते हैं, आपकी {limit} की समय सीमा के बाद।",
        "impossible.over_walk_limit": (
            "सबसे कम पैदल चलना {value} मीटर है, आपकी {limit} मीटर की सीमा से ज़्यादा।"
        ),
        "impossible.low_on_time_prob": (
            "सबसे भरोसेमंद रास्ता {value}% समय पर है, आपके {limit}% लक्ष्य से कम।"
        ),
        "closest_why": "सबसे नज़दीकी विकल्प: {label}: {why}।",
        "closest": "सबसे नज़दीकी विकल्प: {label}। {cost}, लगभग {minutes} मिनट, कुल {walk_m} मीटर पैदल।",
        "none_found": "इस यात्रा के लिए कोई रास्ता नहीं मिला।",
        "clarify.chat_not_ready": (
            "मैं अभी लिखे या बोले गए अनुरोध नहीं समझ सकता। कृपया यात्रा फ़ॉर्म में शुरुआत और मंज़िल चुनें।"
        ),
        "error.routing_unavailable": "रूट प्लानर जवाब नहीं दे रहा है। कृपया थोड़ी देर में फिर कोशिश करें।",
        "clarify.check_form": "कृपया यात्रा फ़ॉर्म में शुरुआत और मंज़िल जाँच लें।",
        "join": "; ",
    },
    "mr": {
        "money": "₹{n}",
        "cost_unknown": "भाडे माहीत नाही",
        "best": "सर्वोत्तम पर्याय: {label}. {cost}, सुमारे {minutes} मिनिटे, एकूण {walk_m} मीटर चालणे.",
        "on_time": "{deadline} पर्यंत पोहोचण्याची शक्यता {pct}%.",
        "removed": "{label} वगळला: {why}.",
        "why.over_budget": "{value} तुमच्या {limit} मर्यादेपेक्षा जास्त आहे",
        "why.too_late": "तो {value} वाजता पोहोचतो, तुमच्या {limit} च्या मुदतीनंतर",
        "why.over_walk_limit": "{value} मीटर चालणे तुमच्या {limit} मीटर मर्यादेपेक्षा जास्त आहे",
        "why.low_on_time_prob": "वेळेवर पोहोचण्याची शक्यता फक्त {value}% आहे, तुमच्या {limit}% पेक्षा कमी",
        "nothing": "कोणताही मार्ग तुमच्या सर्व अटी पूर्ण करत नाही.",
        "impossible.over_budget": "सर्वात स्वस्त मार्ग {value} चा आहे, तुमच्या {limit} मर्यादेपेक्षा जास्त.",
        "impossible.too_late": "सर्वात लवकर {value} वाजता पोहोचता येते, तुमच्या {limit} च्या मुदतीनंतर.",
        "impossible.over_walk_limit": (
            "सर्वात कमी चालणे {value} मीटर आहे, तुमच्या {limit} मीटर मर्यादेपेक्षा जास्त."
        ),
        "impossible.low_on_time_prob": (
            "सर्वात विश्वासार्ह मार्ग {value}% वेळेवर आहे, तुमच्या {limit}% लक्ष्यापेक्षा कमी."
        ),
        "closest_why": "सर्वात जवळचा पर्याय: {label}: {why}.",
        "closest": "सर्वात जवळचा पर्याय: {label}. {cost}, सुमारे {minutes} मिनिटे, "
        "एकूण {walk_m} मीटर चालणे.",
        "none_found": "या प्रवासासाठी कोणताही मार्ग सापडला नाही.",
        "clarify.chat_not_ready": (
            "मला अजून लिहिलेल्या किंवा बोललेल्या विनंत्या समजत नाहीत. कृपया प्रवास फॉर्ममध्ये सुरुवात आणि "
            "ठिकाण निवडा."
        ),
        "error.routing_unavailable": "मार्ग नियोजक प्रतिसाद देत नाही. कृपया थोड्या वेळाने पुन्हा प्रयत्न करा.",
        "clarify.check_form": "कृपया प्रवास फॉर्ममधील सुरुवात आणि ठिकाण तपासा.",
        "join": "; ",
    },
}


def t(lang: Language | str, key: str, **values: object) -> str:
    """Template `key` in `lang` (English when the language or key is missing), filled in."""
    table = TEMPLATES.get(str(lang), TEMPLATES["en"])
    return table.get(key, TEMPLATES["en"][key]).format(**values)


def mode_name(lang: Language | str, mode: str) -> str:
    return MODE_NAMES.get(str(lang), MODE_NAMES["en"]).get(mode, mode)


def money(lang: Language | str, amount: float) -> str:
    return t(lang, "money", n=f"{amount:g}")
