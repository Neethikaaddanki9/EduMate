"""Multilingual translation and UI localization engine for 7 languages (EN, TE, HI, TA, KN, ML, MR)."""

from __future__ import annotations

import hashlib
import re
from typing import Any, Dict

import requests
from sqlalchemy.orm import Session

from app.config import settings
from app.models import Translation

SUPPORTED_LANGUAGES = ("en", "te", "hi", "ta", "kn", "ml", "mr")

LANGUAGE_META: list[dict[str, str]] = [
    {"code": "en", "name": "English", "native_name": "English", "speech_locale": "en-IN"},
    {"code": "te", "name": "Telugu", "native_name": "తెలుగు", "speech_locale": "te-IN"},
    {"code": "hi", "name": "Hindi", "native_name": "हिन्दी", "speech_locale": "hi-IN"},
    {"code": "ta", "name": "Tamil", "native_name": "தமிழ்", "speech_locale": "ta-IN"},
    {"code": "kn", "name": "Kannada", "native_name": "ಕನ್ನಡ", "speech_locale": "kn-IN"},
    {"code": "ml", "name": "Malayalam", "native_name": "മലയാളം", "speech_locale": "ml-IN"},
    {"code": "mr", "name": "Marathi", "native_name": "मराठी", "speech_locale": "mr-IN"},
]

MARATHI_MARKERS = {
    "माझी", "माझा", "माझे", "आहे", "नाही", "झाले", "झाली", "झालेली", "तक्रार",
    "मिळाले", "येत", "दिसत", "हॉस्टेलमध्ये", "महाविद्यालयाची", "अद्यतनित", "उपस्थिती",
}

# Known academic domain phrases across all 7 languages for deterministic offline translation
KNOWN_PHRASE_TRANSLATIONS: dict[str, dict[str, str]] = {
    # English <-> All
    "My attendance is not updated.": {
        "en": "My attendance is not updated.",
        "te": "నా అటెండెన్స్ అప్డేట్ కాలేదు.",
        "hi": "मेरी उपस्थिति अपडेट नहीं हुई है।",
        "ta": "எனது வருகைப்பதிவு புதுப்பிக்கப்படவில்லை.",
        "kn": "ನನ್ನ ಹಾಜರಾತಿ ಇನ್ನೂ ನವೀಕರಿಸಲಾಗಿಲ್ಲ.",
        "ml": "എന്റെ ഹാജർ ഇതുവരെ അപ്‌ഡേറ്റ് ചെയ്തിട്ടില്ല.",
        "mr": "माझी उपस्थिती अद्याप अद्यतनित झालेली नाही.",
    },
    # Telugu
    "నా అటెండెన్స్ అప్డేట్ కాలేదు.": {
        "en": "My attendance is not updated.",
        "hi": "मेरी उपस्थिति अपडेट नहीं हुई है।",
        "ta": "எனது வருகைப்பதிவு புதுப்பிக்கப்படவில்லை.",
        "kn": "ನನ್ನ ಹಾಜರಾತಿ ಇನ್ನೂ ನವೀಕರಿಸಲಾಗಿಲ್ಲ.",
        "ml": "എന്റെ ഹാജർ ഇതുവരെ അപ്‌ഡേറ്റ് ചെയ്തിട്ടില്ല.",
        "mr": "माझी उपस्थिती अद्याप अद्यतनित झालेली नाही.",
    },
    "పరీక్ష ఫీజు చెల్లించాను కానీ పోర్టల్ లో చూపించడం లేదు": {
        "en": "I paid the examination fee, but it is not showing on the portal.",
    },
    "హాస్టల్ లో నీటి సమస్య ఉంది": {
        "en": "There is a water problem in the hostel.",
    },
    # Hindi
    "मेरी उपस्थिति अपडेट नहीं हुई है।": {
        "en": "My attendance is not updated.",
        "te": "నా అటెండెన్స్ అప్డేట్ కాలేదు.",
        "ta": "எனது வருகைப்பதிவு புதுப்பிக்கப்படவில்லை.",
        "kn": "ನನ್ನ ಹಾಜರಾತಿ ಇನ್ನೂ ನವೀಕರಿಸಲಾಗಿಲ್ಲ.",
        "ml": "എന്റെ ഹാജർ ഇതുവരെ അപ്‌ഡേറ്റ് ചെയ്തിട്ടില്ല.",
        "mr": "माझी उपस्थिती अद्याप अद्यतनित झालेली नाही.",
    },
    "मैंने परीक्षा शुल्क जमा कर दिया है लेकिन भुगतान दिखाई नहीं दे रहा है": {
        "en": "I paid my examination fee, but the payment is not showing.",
    },
    # Tamil
    "எனது வருகைப்பதிவு புதுப்பிக்கப்படவில்லை.": {
        "en": "My attendance is not updated.",
    },
    "தேர்வு கட்டணம் செலுத்திவிட்டேன் ஆனால் போர்ட்டலில் காண்பிக்கவில்லை.": {
        "en": "I paid my examination fee, but it is not showing on the portal.",
    },
    "விடுதியில் தண்ணீர் மற்றும் மின்சார பிரச்சனை உள்ளது.": {
        "en": "There is a water and electricity problem in the hostel.",
    },
    # Kannada
    "ನನ್ನ ಹಾಜರಾತಿ ಇನ್ನೂ ನವೀಕರಿಸಲಾಗಿಲ್ಲ.": {
        "en": "My attendance is not updated.",
    },
    "ನಾನು ಪರೀಕ್ಷಾ ಶುಲ್ಕವನ್ನು ಪಾವತಿಸಿದ್ದೇನೆ ಆದರೆ ಪೋರ್ಟಲ್‌ನಲ್ಲಿ ತೋರಿಸುತ್ತಿಲ್ಲ.": {
        "en": "I paid my examination fee, but it is not showing on the portal.",
    },
    "ಹಾಸ್ಟೆಲ್‌ನಲ್ಲಿ ನೀರು ಮತ್ತು ವೈ-ಫೈ ಸಮಸ್ಯೆ ಇದೆ.": {
        "en": "There is a water and Wi-Fi problem in the hostel.",
    },
    # Malayalam
    "എന്റെ ഹാജർ ഇതുവരെ അപ്‌ഡേറ്റ് ചെയ്തിട്ടില്ല.": {
        "en": "My attendance is not updated.",
    },
    "ഞാൻ പരീക്ഷാ ഫീസ് അടച്ചു, പക്ഷേ പോർട്ടലിൽ കാണുന്നില്ല.": {
        "en": "I paid my examination fee, but it is not showing on the portal.",
    },
    "ഹോസ്റ്റലിൽ വെള്ളവും വൈഫൈയും ലഭിക്കുന്നില്ല.": {
        "en": "Water and Wi-Fi are not available in the hostel.",
    },
    # Marathi
    "माझी उपस्थिती अद्याप अद्यतनित झालेली नाही.": {
        "en": "My attendance is not updated.",
    },
    "मी परीक्षा शुल्क भरले आहे पण पोर्टलवर दिसत नाही.": {
        "en": "I paid my examination fee, but it is not showing on the portal.",
    },
    "वसतिगृहात पाणी आणि विजेची समस्या आहे.": {
        "en": "There is a water and electricity problem in the hostel.",
    },
}

# Token-level domain dictionary fallback to English across TE, HI, TA, KN, ML, MR
LEXICON_TO_EN: dict[str, str] = {
    # Telugu
    "అటెండెన్స్": "attendance", "హాజరు": "attendance", "అప్డేట్": "updated", "కాలేదు": "not done",
    "లేదు": "not", "పరీక్ష": "examination", "ఎగ్జామ్": "exam", "రిజల్ట్": "result",
    "ఫీజు": "fee", "చెల్లింపు": "payment", "చెల్లించాను": "paid", "స్కాలర్షిప్": "scholarship",
    "హాస్టల్": "hostel", "నీరు": "water", "నీటి": "water", "బస్సు": "bus",
    "వైఫై": "wifi", "పోర్టల్": "portal", "లాగిన్": "login", "లైబ్రరీ": "library",
    "పుస్తకాలు": "books", "సమస్య": "issue", "అత్యవసరం": "urgent",
    # Hindi & Marathi (Devanagari)
    "उपस्थिति": "attendance", "अटेंडेंस": "attendance", "अपडेट": "updated", "अद्यतनित": "updated",
    "नहीं": "not", "नाही": "not", "हुई": "happened", "झाली": "happened", "झाले": "happened",
    "परीक्षा": "examination", "रिजल्ट": "result", "परिणाम": "result", "अंक": "marks",
    "शुल्क": "fee", "फीस": "fee", "भुगतान": "payment", "भरले": "paid", "छात्रवृत्ति": "scholarship",
    "हॉस्टल": "hostel", "वसतिगृहात": "hostel", "छात्रावास": "hostel", "कमरा": "room",
    "मेस": "mess", "पानी": "water", "पाणी": "water", "बिजली": "electricity", "विजेची": "electricity",
    "बस": "bus", "परिवहन": "transport", "वाईफाई": "wifi", "पोर्टल": "portal", "पोर्टलवर": "portal",
    "लॉगिन": "login", "पुस्तकालय": "library", "लाइब्रेरी": "library", "किताबें": "books",
    "समस्या": "problem", "तक्रार": "complaint", "दिसत": "showing", "तुरंत": "urgent",
    # Tamil
    "வருகைப்பதிவு": "attendance", "வருகை": "attendance", "புதுப்பிக்கப்படவில்லை": "not updated",
    "தேர்வு": "examination", "கட்டணம்": "fee", "செலுத்திவிட்டேன்": "paid", "போர்ட்டலில்": "portal",
    "காண்பிக்கவில்லை": "not showing", "விடுதியில்": "hostel", "விடுதி": "hostel",
    "தண்ணீர்": "water", "மின்சார": "electricity", "மின்சாரம்": "electricity",
    "பேருந்து": "bus", "நூலகம்": "library", "புத்தகம்": "book", "வைஃபை": "wifi",
    "உதவித்தொகை": "scholarship", "பிரச்சனை": "problem", "அவசரம்": "urgent",
    # Kannada
    "ಹಾಜರಾತಿ": "attendance", "ನವೀಕರಿಸಲಾಗಿಲ್ಲ": "not updated", "ಪರೀಕ್ಷಾ": "examination",
    "ಪರೀಕ್ಷೆ": "examination", "ಶುಲ್ಕ": "fee", "ಶುಲ್ಕವನ್ನು": "fee", "ಪಾವತಿಸಿದ್ದೇನೆ": "paid",
    "ಪೋರ್ಟಲ್‌ನಲ್ಲಿ": "portal", "ತೋರಿಸುತ್ತಿಲ್ಲ": "not showing", "ಹಾಸ್ಟೆಲ್‌ನಲ್ಲಿ": "hostel",
    "ಹಾಸ್ಟೆಲ್": "hostel", "ನೀರು": "water", "ವಿದ್ಯುತ್": "electricity", "ಬಸ್": "bus",
    "ಗ್ರಂಥಾಲಯ": "library", "ಪುಸ್ತಕ": "book", "ವೈ-ಫೈ": "wifi", "ವಿದ್ಯಾರ್ಥಿವೇತನ": "scholarship",
    "ಸಮಸ್ಯೆ": "problem", "ತುರ್ತು": "urgent",
    # Malayalam
    "ഹാജർ": "attendance", "അപ്‌ഡേറ്റ്": "updated", "ചെയ്തിട്ടില്ല": "not done",
    "പരീക്ഷാ": "examination", "പരീക്ഷ": "examination", "ഫീസ്": "fee", "അടച്ചു": "paid",
    "പോർട്ടലിൽ": "portal", "കാണുന്നില്ല": "not showing", "ഹോസ്റ്റലിൽ": "hostel",
    "ഹോസ്റ്റൽ": "hostel", "വെള്ളവും": "water", "വെള്ളം": "water", "വൈദ്യുതി": "electricity",
    "ബസ്": "bus", "ലൈബ്രറി": "library", "പുസ്തകം": "book", "വൈഫൈയും": "wifi",
    "സ്കോളർഷിപ്പ്": "scholarship", "പ്രശ്നം": "problem", "അടിയന്തര": "urgent",
}


def detect_script_language(text: str, hint_lang: str | None = None) -> str:
    """Detect script among en, te, hi, ta, kn, ml, mr using Unicode ranges and lexical hints."""
    if not text:
        return hint_lang if hint_lang in SUPPORTED_LANGUAGES else "en"
    if re.search(r"[\u0C00-\u0C7F]", text):
        return "te"
    if re.search(r"[\u0B80-\u0BFF]", text):
        return "ta"
    if re.search(r"[\u0C80-\u0CFF]", text):
        return "kn"
    if re.search(r"[\u0D00-\u0D7F]", text):
        return "ml"
    if re.search(r"[\u0900-\u097F]", text):
        if hint_lang == "mr":
            return "mr"
        words = set(re.findall(r"[\u0900-\u097F]+", text))
        if words & MARATHI_MARKERS:
            return "mr"
        return "hi"
    return hint_lang if hint_lang in SUPPORTED_LANGUAGES else "en"


def _call_external_translate_api(text: str, source_lang: str, target_lang: str) -> tuple[str | None, str | None]:
    """Use Google Cloud Translation API or Gemini API if configured via environment variables."""
    if settings.TRANSLATE_API_KEY:
        try:
            resp = requests.post(
                "https://translation.googleapis.com/language/translate/v2",
                params={"key": settings.TRANSLATE_API_KEY},
                json={"q": text, "source": source_lang, "target": target_lang, "format": "text"},
                timeout=5,
            )
            if resp.status_code == 200:
                translations = resp.json().get("data", {}).get("translations", [])
                if translations:
                    return translations[0].get("translatedText"), "google_translate_api"
        except Exception:
            pass

    if settings.GEMINI_API_KEY:
        try:
            lang_names = {m["code"]: m["name"] for m in LANGUAGE_META}
            prompt = (
                f"Translate the following text accurately from {lang_names.get(source_lang, source_lang)} "
                f"to {lang_names.get(target_lang, target_lang)}. Return ONLY the translated text.\n\n{text}"
            )
            url = f"https://generativelanguage.googleapis.com/v1beta/models/gemini-2.0-flash:generateContent?key={settings.GEMINI_API_KEY}"
            resp = requests.post(url, json={"contents": [{"parts": [{"text": prompt}]}]}, timeout=6)
            if resp.status_code == 200:
                out = resp.json()["candidates"][0]["content"]["parts"][0]["text"].strip()
                if out:
                    return out, "gemini_translation_api"
        except Exception:
            pass

    return None, None


def translate_text(
    text: str,
    target_lang: str,
    source_lang: str | None = None,
    db: Session | None = None,
) -> dict[str, Any]:
    """
    Translate complaint or assistant text across en, te, hi, ta, kn, ml, mr.
    Honest about translation availability: never pretends free-text translation worked if no API is configured.
    """
    clean = (text or "").strip()
    src = source_lang if source_lang in SUPPORTED_LANGUAGES else detect_script_language(clean)
    tgt = target_lang if target_lang in SUPPORTED_LANGUAGES else "en"

    if not clean:
        return {
            "translated_text": "",
            "source_lang": src,
            "target_lang": tgt,
            "provider": "none",
            "translation_available": True,
            "notice": "",
        }

    if src == tgt:
        return {
            "translated_text": clean,
            "source_lang": src,
            "target_lang": tgt,
            "provider": "passthrough",
            "translation_available": True,
            "notice": "",
        }

    text_hash = hashlib.sha256(f"{src}:{tgt}:{clean}".encode("utf-8")).hexdigest()
    if db is not None:
        cached = (
            db.query(Translation)
            .filter(
                Translation.source_text_hash == text_hash,
                Translation.source_lang == src,
                Translation.target_lang == tgt,
            )
            .first()
        )
        if cached:
            return {
                "translated_text": cached.translated_text,
                "source_lang": src,
                "target_lang": tgt,
                "provider": cached.provider,
                "translation_available": cached.provider not in ("untranslated_no_api", "english_fallback_no_api"),
                "notice": "" if cached.provider not in ("untranslated_no_api", "english_fallback_no_api") else "External translation API not configured; fallback active.",
            }

    api_text, api_provider = _call_external_translate_api(clean, src, tgt)
    notice = ""
    available = True

    if api_text and api_provider:
        provider = api_provider
        translated = api_text
    elif clean in KNOWN_PHRASE_TRANSLATIONS and tgt in KNOWN_PHRASE_TRANSLATIONS[clean]:
        provider = "edumate_domain_phrasebook"
        translated = KNOWN_PHRASE_TRANSLATIONS[clean][tgt]
    elif clean.rstrip(".।") in KNOWN_PHRASE_TRANSLATIONS and tgt in KNOWN_PHRASE_TRANSLATIONS[clean.rstrip(".।")]:
        provider = "edumate_domain_phrasebook"
        translated = KNOWN_PHRASE_TRANSLATIONS[clean.rstrip(".।")][tgt]
    elif f"{clean}." in KNOWN_PHRASE_TRANSLATIONS and tgt in KNOWN_PHRASE_TRANSLATIONS[f"{clean}."]:
        provider = "edumate_domain_phrasebook"
        translated = KNOWN_PHRASE_TRANSLATIONS[f"{clean}."][tgt]
    elif tgt == "en":
        tokens = re.findall(r"[\w\u0900-\u0D7F-]+|[^\w\s]", clean)
        mapped_words = []
        matched_count = 0
        for tok in tokens:
            low = tok.lower()
            if tok in LEXICON_TO_EN:
                mapped_words.append(LEXICON_TO_EN[tok])
                matched_count += 1
            elif low in LEXICON_TO_EN:
                mapped_words.append(LEXICON_TO_EN[low])
                matched_count += 1
            elif tok.isascii() and re.match(r"^[a-zA-Z0-9_-]+$", tok):
                mapped_words.append(tok)
        if matched_count > 0:
            provider = "edumate_lexicon_fallback"
            joined = " ".join(mapped_words).strip()
            translated = joined[0].upper() + joined[1:] if joined else clean
            notice = "Translated using built-in academic keyword lexicon (set TRANSLATE_API_KEY for full neural translation)."
        else:
            provider = "untranslated_no_api"
            translated = f"[Original ({src.upper()}): {clean}]"
            available = False
            notice = "Translation unavailable: configure TRANSLATE_API_KEY or GEMINI_API_KEY for arbitrary free-text translation."
    else:
        provider = "untranslated_no_api"
        translated = clean
        available = False
        notice = f"Target language ({tgt.upper()}) free-text translation requires TRANSLATE_API_KEY or GEMINI_API_KEY."

    if db is not None:
        db.add(
            Translation(
                source_text_hash=text_hash,
                source_lang=src,
                target_lang=tgt,
                source_text=clean,
                translated_text=translated,
                provider=provider,
            )
        )
        db.flush()

    return {
        "translated_text": translated,
        "source_lang": src,
        "target_lang": tgt,
        "provider": provider,
        "translation_available": available,
        "notice": notice,
    }


def get_i18n_bundle() -> Dict[str, Dict[str, str]]:
    """Return complete UI localization dictionary for EN, TE, HI, TA, KN, ML, MR."""
    en = {
        "app_name": "EduMate",
        "tagline": "AI-Powered Smart Student Support System",
        "slogan": "Your Campus. Your Support. One Smart Platform.",
        "sign_in": "Sign In",
        "sign_up": "Sign Up",
        "welcome_back": "Welcome Back",
        "signin_sub": "Sign in with your registered college email ID and password",
        "signup_sub": "Register for EduMate Student & Campus Support",
        "email": "Email Address",
        "password": "Password",
        "confirm_password": "Confirm Password",
        "full_name": "Full Name",
        "remember_me": "Remember me",
        "forgot_password": "Forgot password?",
        "create_account": "Create Account",
        "continue_google": "Continue with Google",
        "role": "Select Role",
        "role_student": "Student",
        "role_staff": "Department Staff",
        "role_admin": "Admin (Requires Authorization)",
        "roll_number": "Roll Number",
        "language": "Language",
        "dashboard": "Dashboard",
        "my_requests": "My Requests",
        "submit_complaint": "Submit Complaint",
        "voice_complaint": "Voice Complaint",
        "ask_ai": "Ask AI",
        "knowledge_base": "Knowledge Base",
        "notifications": "Notifications",
        "feedback": "Feedback",
        "profile": "Profile",
        "logout": "Logout",
        "ai_triage": "AI Triage",
        "escalations": "Escalations",
        "my_tickets": "My Tickets",
        "assigned_complaints": "Assigned Complaints",
        "priority_management": "Priority Management",
        "reports": "Reports",
        "settings": "Settings",
        "users": "Users",
        "departments": "Departments",
        "analytics": "Analytics",
        "total_complaints": "Total Complaints",
        "pending_complaints": "Pending Complaints",
        "resolved_complaints": "Resolved Complaints",
        "overdue_sla": "Overdue SLA",
        "total_requests": "Total Requests",
        "resolved_requests": "Resolved Requests",
        "pending_requests": "Pending Requests",
        "avg_satisfaction": "Avg Satisfaction Rating",
        "track_requests": "Track Your Requests",
        "recent_complaints": "Recent Complaints",
        "quick_actions": "Quick Actions",
        "submit_a_complaint": "Submit a Complaint",
        "track_your_request": "Track Your Request",
        "ask_ai_assistant": "Ask AI Assistant",
        "browse_knowledge_base": "Browse Knowledge Base",
        "complaint_title": "Complaint Title",
        "detailed_description": "Detailed Description",
        "category": "Category",
        "priority": "Priority",
        "department": "Department",
        "attachment": "Supporting Attachment",
        "preferred_language": "Preferred Language",
        "submit_button": "Submit Complaint",
        "preview_triage": "Preview AI Triage",
        "start_recording": "Start Recording",
        "stop_recording": "Stop Recording",
        "listen_back": "Listen Back",
        "submit_voice_btn": "Submit Voice Complaint",
        "status": "Status",
        "ticket_id": "Ticket ID",
        "date_submitted": "Date Submitted",
        "title_col": "Title",
        "action_col": "Action",
        "view_btn": "View",
        "close_btn": "Close",
        "send_btn": "Send",
        "save_changes": "Save Changes",
        "translate_btn": "Translate",
        "anonymous_report": "Submit Anonymously (Restricts student identity for sensitive concerns)",
        "search_placeholder": "Search tickets, articles, or topics...",
        "voice_heading": "Voice Complaint Submission",
        "voice_sub": "Speak your complaint in English, Telugu, Hindi, Tamil, Kannada, Malayalam, or Marathi.",
        "assistant_sub": "Grounded in EduMate Knowledge Base & Live Ticket Status",
        "status_submitted": "Submitted",
        "status_assigned": "Assigned",
        "status_in_progress": "In Progress",
        "status_escalated": "Escalated",
        "status_resolved": "Resolved",
        "status_closed": "Closed",
        "priority_high": "High",
        "priority_medium": "Medium",
        "priority_low": "Low",
        "err_invalid_email": "Please enter a valid email address.",
        "err_password_mismatch": "Passwords do not match.",
        "err_short_complaint": "Please enter a title (3+ chars) and description (5+ chars).",
        "err_feedback_comment": "Please select a rating between 1 and 5.",
        "msg_mark_all_read": "Mark All Read",
        "msg_no_notifs": "No notifications yet.",
        "msg_rate_resolved": "Rate a Resolved Complaint",
        "msg_submit_feedback": "Submit Feedback",
        "campus_navigation": "Campus Navigation",
        "campus_nav_sub": "Interactive campus map, location directory, and shortest/accessible walking directions",
        "starting_point": "Starting Point",
        "destination": "Destination",
        "find_route": "Show Directions",
        "accessible_route_only": "Shortest Accessible Route (Step-Free / Ramp / Lift)",
        "sample_map_notice": "Sample Campus Data Active: These locations and routes are illustrative demo placeholders, not actual college directions. Administrators can upload a real campus map and configure verified coordinates.",
        "open_external_map": "Open in External Maps",
        "set_as_start": "Set Start",
        "set_as_dest": "Set Destination",
        "directions_title": "Step-by-Step Directions",
        "manage_campus_map": "Campus Map Manager",
        "all_categories": "All Categories",
        "accessible_only": "Accessible Only",
    }

    te = {
        **en,
        "tagline": "AI-ఆధారిత స్మార్ట్ విద్యార్థి సహాయ వ్యవస్థ",
        "slogan": "మీ క్యాంపస్. మీ సహాయం. ఒకే స్మార్ట్ ప్లాట్‌ఫారమ్.",
        "sign_in": "సైన్ ఇన్", "sign_up": "సైన్ అప్", "welcome_back": "తిరిగి స్వాగతం",
        "signin_sub": "మీ EduMate సహాయ పోర్టల్‌కు సైన్ ఇన్ చేయండి",
        "signup_sub": "EduMate విద్యార్థి & క్యాంపస్ సహాయం కోసం నమోదు చేయండి",
        "email": "ఇమెయిల్ చిరునామా", "password": "పాస్‌వర్డ్", "confirm_password": "పాస్‌వర్డ్ నిర్ధారించండి",
        "full_name": "పూర్తి పేరు", "remember_me": "నన్ను గుర్తుంచుకో", "forgot_password": "పాస్‌వర్డ్ మర్చిపోయారా?",
        "create_account": "ఖాతా సృష్టించండి", "continue_google": "Google తో కొనసాగండి",
        "role": "పాత్రను ఎంచుకోండి", "role_student": "విద్యార్థి", "role_staff": "విభాగ సిబ్బంది",
        "role_admin": "అడ్మిన్ (అధికారం అవసరం)", "roll_number": "రోల్ నంబర్", "language": "భాష",
        "dashboard": "డ్యాష్‌బోర్డ్", "my_requests": "నా అభ్యర్థనలు", "submit_complaint": "ఫిర్యాదు సమర్పించండి",
        "voice_complaint": "వాయిస్ ఫిర్యాదు", "ask_ai": "AI ను అడగండి", "knowledge_base": "నాలెడ్జ్ బేస్",
        "notifications": "నోటిఫికేషన్లు", "feedback": "అభిప్రాయం", "profile": "ప్రొఫైల్", "logout": "లాగౌట్",
        "ai_triage": "AI ట్రయాజ్", "escalations": "ఎస్కలేషన్లు", "my_tickets": "నా టికెట్లు",
        "assigned_complaints": "కేటాయించిన ఫిర్యాదులు", "priority_management": "ప్రాధాన్యత నిర్వహణ",
        "reports": "నివేదికలు", "settings": "సెట్టింగులు", "users": "వినియోగదారులు",
        "departments": "విభాగాలు", "analytics": "విశ్లేషణలు",
        "total_complaints": "మొత్తం ఫిర్యాదులు", "pending_complaints": "పెండింగ్ ఫిర్యాదులు",
        "resolved_complaints": "పరిష్కరించిన ఫిర్యాదులు", "overdue_sla": "గడువు దాటినవి",
        "total_requests": "మొత్తం అభ్యర్థనలు", "resolved_requests": "పరిష్కరించినవి",
        "pending_requests": "పెండింగ్ అభ్యర్థనలు", "avg_satisfaction": "సగటు సంతృప్తి రేటింగ్",
        "track_requests": "మీ అభ్యర్థనలను ట్రాక్ చేయండి", "recent_complaints": "ఇటీవలి ఫిర్యాదులు",
        "quick_actions": "త్వరిత చర్యలు", "submit_a_complaint": "ఫిర్యాదు సమర్పించండి",
        "track_your_request": "మీ అభ్యర్థనను ట్రాక్ చేయండి", "ask_ai_assistant": "AI సహాయకుడిని అడగండి",
        "browse_knowledge_base": "నాలెడ్జ్ బేస్ చూడండి", "complaint_title": "ఫిర్యాదు శీర్షిక",
        "detailed_description": "వివరణాత్మక వివరణ", "category": "వర్గం", "priority": "ప్రాధాన్యత",
        "department": "విభాగం", "attachment": "సహాయక ఫైల్", "preferred_language": "ఇష్టమైన భాష",
        "submit_button": "ఫిర్యాదు సమర్పించండి", "preview_triage": "AI ట్రయాజ్ ప్రివ్యూ",
        "start_recording": "రికార్డింగ్ ప్రారంభించండి", "stop_recording": "రికార్డింగ్ ఆపండి",
        "listen_back": "వినండి", "submit_voice_btn": "వాయిస్ ఫిర్యాదు సమర్పించండి",
        "status": "స్థితి", "ticket_id": "టికెట్ ఐడి", "date_submitted": "సమర్పించిన తేదీ",
        "title_col": "శీర్షిక", "action_col": "చర్య", "view_btn": "చూడండి", "close_btn": "మూసివేయండి",
        "send_btn": "పంపండి", "save_changes": "మార్పులు సేవ్ చేయండి", "translate_btn": "అనువదించండి",
        "anonymous_report": "అజ్ఞాతంగా సమర్పించండి (గోప్య సమస్యల కోసం)",
        "search_placeholder": "టికెట్లు లేదా వ్యాసాలను శోధించండి...",
        "voice_heading": "వాయిస్ ఫిర్యాదు సమర్పణ",
        "voice_sub": "ఇంగ్లీష్, తెలుగు, హిందీ, తమిళం, కన్నడ, మలయాళం లేదా మరాఠీలో మాట్లాడండి.",
        "assistant_sub": "EduMate నాలెడ్జ్ బేస్ మరియు లైవ్ టికెట్ స్థితి ఆధారంగా",
        "status_submitted": "సమర్పించబడింది", "status_assigned": "కేటాయించబడింది",
        "status_in_progress": "ప్రగతిలో ఉంది", "status_escalated": "ఎస్కలేట్ చేయబడింది",
        "status_resolved": "పరిష్కరించబడింది", "status_closed": "మూసివేయబడింది",
        "priority_high": "అధికం", "priority_medium": "మధ్యస్థం", "priority_low": "తక్కువ",
        "err_invalid_email": "దయచేసి చెల్లుబాటు అయ్యే ఇమెయిల్ చిరునామాను నమోదు చేయండి.",
        "err_password_mismatch": "పాస్‌వర్డ్‌లు సరిపోలడం లేదు.",
        "err_short_complaint": "దయచేసి శీర్షిక మరియు వివరణను నమోదు చేయండి.",
        "msg_mark_all_read": "అన్నీ చదివినట్లు గుర్తించు", "msg_no_notifs": "నోటిఫికేషన్లు లేవు.",
        "msg_rate_resolved": "పరిష్కరించబడిన ఫిర్యాదుకు రేటింగ్ ఇవ్వండి", "msg_submit_feedback": "అభిప్రాయం సమర్పించండి",
        "campus_navigation": "క్యాంపస్ నావిగేషన్",
        "campus_nav_sub": "ఇంటరాక్టివ్ క్యాంపస్ మ్యాప్, స్థానాల శోధన మరియు సులభమైన మార్గాలు",
        "starting_point": "ప్రారంభ స్థానం", "destination": "గమ్యస్థానం",
        "find_route": "మార్గం చూపించు", "accessible_route_only": "అత్యంత తక్కువ వీల్‌చైర్/ర్యాంప్ మార్గం",
        "sample_map_notice": "నమూనా క్యాంపస్ డేటా: ఇవి ప్రదర్శన కోసం ఉంచిన ఉదాహరణలు మాత్రమే, నిజమైన కళాశాల మార్గాలు కావు. అడ్మిన్‌లు అసలైన క్యాంపస్ మ్యాప్‌ను అప్‌లోడ్ చేయవచ్చు.",
        "open_external_map": "బాహ్య మ్యాప్‌లో తెరవండి", "set_as_start": "ప్రారంభం",
        "set_as_dest": "గమ్యం", "directions_title": "దశల వారీ మార్గదర్శకాలు",
        "manage_campus_map": "క్యాంపస్ మ్యాప్ నిర్వహణ", "all_categories": "అన్ని వర్గాలు", "accessible_only": "యాక్సెసిబుల్ మాత్రమే",
    }

    hi = {
        **en,
        "tagline": "एआई-संचालित स्मार्ट छात्र सहायता प्रणाली",
        "slogan": "आपका कैंपस। आपका सहयोग। एक स्मार्ट प्लेटफॉर्म।",
        "sign_in": "साइन इन", "sign_up": "साइन अप", "welcome_back": "वापसी पर स्वागत है",
        "signin_sub": "अपने EduMate सहायता पोर्टल में साइन इन करें",
        "signup_sub": "EduMate छात्र और कैंपस सहायता के लिए पंजीकरण करें",
        "email": "ईमेल पता", "password": "पासवर्ड", "confirm_password": "पासवर्ड की पुष्टि करें",
        "full_name": "पूरा नाम", "remember_me": "मुझे याद रखें", "forgot_password": "पासवर्ड भूल गए?",
        "create_account": "खाता बनाएं", "continue_google": "Google के साथ जारी रखें",
        "role": "भूमिका चुनें", "role_student": "छात्र", "role_staff": "विभाग कर्मचारी",
        "role_admin": "एडमिन (अनुमति आवश्यक)", "roll_number": "रोल नंबर", "language": "भाषा",
        "dashboard": "डैशबोर्ड", "my_requests": "मेरे अनुरोध", "submit_complaint": "शिकायत दर्ज करें",
        "voice_complaint": "वॉइस शिकायत", "ask_ai": "AI से पूछें", "knowledge_base": "ज्ञान केंद्र",
        "notifications": "सूचनाएं", "feedback": "प्रतिक्रिया", "profile": "प्रोफ़ाइल", "logout": "लॉगआउट",
        "ai_triage": "AI ट्राइएज", "escalations": "एस्केलेशन", "my_tickets": "मेरे टिकट",
        "assigned_complaints": "सौंपी गई शिकायतें", "priority_management": "प्राथमिकता प्रबंधन",
        "reports": "रिपोर्ट", "settings": "सेटिंग्स", "users": "उपयोगकर्ता",
        "departments": "विभाग", "analytics": "विश्लेषण",
        "total_complaints": "कुल शिकायतें", "pending_complaints": "लंबित शिकायतें",
        "resolved_complaints": "हल की गई शिकायतें", "overdue_sla": "समय-सीमा पार",
        "total_requests": "कुल अनुरोध", "resolved_requests": "हल किए गए अनुरोध",
        "pending_requests": "लंबित अनुरोध", "avg_satisfaction": "औसत संतुष्टि रेटिंग",
        "track_requests": "अपने अनुरोध ट्रैक करें", "recent_complaints": "हाल की शिकायतें",
        "quick_actions": "त्वरित कार्य", "submit_a_complaint": "शिकायत दर्ज करें",
        "track_your_request": "अपना अनुरोध ट्रैक करें", "ask_ai_assistant": "AI सहायक से पूछें",
        "browse_knowledge_base": "ज्ञान केंद्र देखें", "complaint_title": "शिकायत का शीर्षक",
        "detailed_description": "विस्तृत विवरण", "category": "श्रेणी", "priority": "प्राथमिकता",
        "department": "विभाग", "attachment": "सहायक दस्तावेज़", "preferred_language": "पसंदीदा भाषा",
        "submit_button": "शिकायत दर्ज करें", "preview_triage": "AI ट्राइएज पूर्वावलोकन",
        "start_recording": "रिकॉर्डिंग शुरू करें", "stop_recording": "रिकॉर्डिंग रोकें",
        "listen_back": "सुनें", "submit_voice_btn": "वॉइस शिकायत दर्ज करें",
        "status": "स्थिति", "ticket_id": "टिकट आईडी", "date_submitted": "जमा करने की तिथि",
        "title_col": "शीर्षक", "action_col": "कार्रवाई", "view_btn": "देखें", "close_btn": "बंद करें",
        "send_btn": "भेजें", "save_changes": "परिवर्तन सहेजें", "translate_btn": "अनुवाद करें",
        "anonymous_report": "गुमनाम रूप से दर्ज करें (संवेदनशील विषयों के लिए)",
        "search_placeholder": "टिकट, लेख या विषय खोजें...",
        "voice_heading": "वॉइस शिकायत सबमिशन",
        "voice_sub": "अंग्रेजी, तेलुगु, हिंदी, तमिल, कन्नड़, मलयालम या मराठी में बोलें।",
        "assistant_sub": "EduMate ज्ञान केंद्र और लाइव टिकट स्थिति पर आधारित",
        "status_submitted": "दर्ज", "status_assigned": "असाइन किया गया",
        "status_in_progress": "प्रगति में", "status_escalated": "एस्केलेटेड",
        "status_resolved": "हल हो गया", "status_closed": "बंद",
        "priority_high": "उच्च", "priority_medium": "मध्यम", "priority_low": "कम",
        "err_invalid_email": "कृपया एक मान्य ईमेल पता दर्ज करें।",
        "err_password_mismatch": "पासवर्ड मेल नहीं खाते।",
        "err_short_complaint": "कृपया शीर्षक और विवरण दर्ज करें।",
        "msg_mark_all_read": "सभी को पढ़ा हुआ चिह्नित करें", "msg_no_notifs": "अभी कोई सूचना नहीं है।",
        "msg_rate_resolved": "हल की गई शिकायत को रेट करें", "msg_submit_feedback": "प्रतिक्रिया सबमिट करें",
        "campus_navigation": "कैंपस नेविगेशन",
        "campus_nav_sub": "इंटरैक्टिव कैंपस मानचित्र, स्थान निर्देशिका और सबसे छोटा/सुलभ पैदल मार्ग",
        "starting_point": "प्रारंभिक स्थान", "destination": "गंतव्य स्थान",
        "find_route": "दिशा-निर्देश दिखाएं", "accessible_route_only": "सबसे छोटा सुलभ मार्ग (रैंप / लिफ्ट)",
        "sample_map_notice": "नमूना कैंपस डेटा: ये स्थान और मार्ग केवल डेमो उदाहरण हैं, वास्तविक कॉलेज दिशा-निर्देश नहीं। व्यवस्थापक वास्तविक कैंपस मानचित्र और निर्देशांक कॉन्फ़िगर कर सकते हैं।",
        "open_external_map": "बाहरी मानचित्र में खोलें", "set_as_start": "शुरुआत चुनें",
        "set_as_dest": "गंतव्य चुनें", "directions_title": "चरण-दर-चरण दिशा-निर्देश",
        "manage_campus_map": "कैंपस मानचित्र प्रबंधन", "all_categories": "सभी श्रेणियां", "accessible_only": "केवल सुलभ",
    }

    ta = {
        **en,
        "tagline": "AI-ஆதரவு ஸ்மார்ட் மாணவர் உதவி அமைப்பு",
        "slogan": "உங்கள் வளாகம். உங்கள் உதவி. ஒரே ஸ்மார்ட் தளம்.",
        "sign_in": "உள்நுழைக", "sign_up": "பதிவு செய்க", "welcome_back": "மீண்டும் வருக",
        "signin_sub": "உங்கள் EduMate உதவி போர்ட்டலில் உள்நுழையவும்",
        "signup_sub": "EduMate மாணவர் & வளாக உதவிக்காக பதிவு செய்யவும்",
        "email": "மின்னஞ்சல் முகவரி", "password": "கடவுச்சொல்", "confirm_password": "கடவுச்சொல்லை உறுதிப்படுத்தவும்",
        "full_name": "முழு பெயர்", "remember_me": "என்னை நினைவில் கொள்", "forgot_password": "கடவுச்சொல் மறந்துவிட்டதா?",
        "create_account": "கணக்கை உருவாக்கவும்", "continue_google": "Google மூலம் தொடரவும்",
        "role": "பங்கு தேர்வு", "role_student": "மாணவர்", "role_staff": "துறை பணியாளர்",
        "role_admin": "நிர்வாகி (அங்கீகாரம் தேவை)", "roll_number": "பதிவு எண்", "language": "மொழி",
        "dashboard": "டாஷ்போர்டு", "my_requests": "என் கோரிக்கைகள்", "submit_complaint": "புகார் சமர்ப்பிக்கவும்",
        "voice_complaint": "குரல் புகார்", "ask_ai": "AI-ஐக் கேளுங்கள்", "knowledge_base": "அறிவுத் தளம்",
        "notifications": "அறிவிப்புகள்", "feedback": "கருத்து", "profile": "சுயவிவரம்", "logout": "வெளியேறு",
        "ai_triage": "AI வகைப்பாடு", "escalations": "மேல்முறையீடுகள்", "my_tickets": "என் டிக்கெட்டுகள்",
        "assigned_complaints": "ஒதுக்கப்பட்ட புகார்கள்", "priority_management": "முன்னுரிமை மேலாண்மை",
        "reports": "அறிக்கைகள்", "settings": "அமைப்புகள்", "users": "பயனர்கள்",
        "departments": "துறைகள்", "analytics": "பகுப்பாய்வு",
        "total_complaints": "மொத்த புகார்கள்", "pending_complaints": "நிலுவையில் உள்ள புகார்கள்",
        "resolved_complaints": "தீர்க்கப்பட்ட புகார்கள்", "overdue_sla": "காலாவதியான SLA",
        "total_requests": "மொத்த கோரிக்கைகள்", "resolved_requests": "தீர்க்கப்பட்ட கோரிக்கைகள்",
        "pending_requests": "நிலுவை கோரிக்கைகள்", "avg_satisfaction": "சராசரி திருப்தி மதிப்பீடு",
        "track_requests": "உங்கள் கோரிக்கைகளைக் கண்காணிக்கவும்", "recent_complaints": "சமீபத்திய புகார்கள்",
        "quick_actions": "விரைவு செயல்கள்", "submit_a_complaint": "புகார் சமர்ப்பிக்கவும்",
        "track_your_request": "கோரிக்கையைக் கண்காணிக்கவும்", "ask_ai_assistant": "AI உதவியாளரிடம் கேளுங்கள்",
        "browse_knowledge_base": "அறிவுத் தளத்தைப் பார்க்கவும்", "complaint_title": "புகார் தலைப்பு",
        "detailed_description": "விரிவான விளக்கம்", "category": "வகை", "priority": "முன்னுரிமை",
        "department": "துறை", "attachment": "இணைப்பு கோப்பு", "preferred_language": "விருப்ப மொழி",
        "submit_button": "புகார் சமர்ப்பிக்கவும்", "preview_triage": "AI வகைப்பாடு முன்னோட்டம்",
        "start_recording": "பதிவைத் தொடங்கு", "stop_recording": "பதிவை நிறுத்து",
        "listen_back": "மீண்டும் கேளுங்கள்", "submit_voice_btn": "குரல் புகாரைச் சமர்ப்பிக்கவும்",
        "status": "நிலை", "ticket_id": "டிக்கெட் ஐடி", "date_submitted": "சமர்ப்பித்த தேதி",
        "title_col": "தலைப்பு", "action_col": "செயல்", "view_btn": "பார்க்க", "close_btn": "மூடு",
        "send_btn": "அனுப்பு", "save_changes": "மாற்றங்களைச் சேமி", "translate_btn": "மொழிபெயர்",
        "anonymous_report": "அடையாளமின்றி சமர்ப்பிக்கவும் (ரகசிய புகார்களுக்கு)",
        "search_placeholder": "டிக்கெட்டுகள் அல்லது கட்டுரைகளைத் தேடுங்கள்...",
        "voice_heading": "குரல் புகார் சமர்ப்பிப்பு",
        "voice_sub": "தமிழ், ஆங்கிலம், தெலுங்கு, இந்தி, கன்னடம், மலையாளம் அல்லது மராத்தியில் பேசுங்கள்.",
        "assistant_sub": "EduMate அறிவுத் தளம் & நேரடி டிக்கெட் நிலையை அடிப்படையாகக் கொண்டது",
        "status_submitted": "சமர்ப்பிக்கப்பட்டது", "status_assigned": "ஒதுக்கப்பட்டது",
        "status_in_progress": "செயல்பாட்டில்", "status_escalated": "உயர்த்தப்பட்டது",
        "status_resolved": "தீர்க்கப்பட்டது", "status_closed": "மூடப்பட்டது",
        "priority_high": "அதிகம்", "priority_medium": "நடுத்தரம்", "priority_low": "குறைவு",
        "err_invalid_email": "சரியான மின்னஞ்சல் முகவரியை உள்ளிடவும்.",
        "err_password_mismatch": "கடவுச்சொற்கள் பொருந்தவில்லை.",
        "err_short_complaint": "புகார் தலைப்பு மற்றும் விளக்கத்தை உள்ளிடவும்.",
        "msg_mark_all_read": "அனைத்தையும் படித்ததாகக் குறிக்கவும்", "msg_no_notifs": "அறிவிப்புகள் இல்லை.",
        "msg_rate_resolved": "தீர்க்கப்பட்ட புகாருக்கு மதிப்பளிக்கவும்", "msg_submit_feedback": "கருத்தைச் சமர்ப்பிக்கவும்",
        "campus_navigation": "வளாக வழிகாட்டி",
        "campus_nav_sub": "ஊடாடும் வளாக வரைபடம், இடங்கள் தேடல் மற்றும் குறுகிய/அணுகக்கூடிய வழிகள்",
        "starting_point": "தொடக்க இடம்", "destination": "சேருமிடம்",
        "find_route": "வழியைக் காட்டு", "accessible_route_only": "அணுகக்கூடிய குறுகிய வழி (சாய்தளம் / லிஃப்ட்)",
        "sample_map_notice": "மாதிரி வளாகத் தரவு: இவை டெமோ எடுத்துக்காட்டுகள் மட்டுமே, உண்மையான கல்லூரி வழிகள் அல்ல. நிர்வாகிகள் உண்மையான வரைபடத்தை உள்ளமைக்கலாம்.",
        "open_external_map": "வெளிப்புற வரைபடத்தில் திற", "set_as_start": "தொடக்கம்",
        "set_as_dest": "சேருமிடம்", "directions_title": "படிப்படியான வழிகாட்டுதல்",
        "manage_campus_map": "வளாக வரைபட மேலாண்மை", "all_categories": "அனைத்து வகைகள்", "accessible_only": "அணுகக்கூடியவை மட்டும்",
    }

    kn = {
        **en,
        "tagline": "AI-ಆಧಾರಿತ ಸ್ಮಾರ್ಟ್ ವಿದ್ಯಾರ್ಥಿ ಸಹಾಯ ವ್ಯವಸ್ಥೆ",
        "slogan": "ನಿಮ್ಮ ಕ್ಯಾಂಪಸ್. ನಿಮ್ಮ ಸಹಾಯ. ಒಂದೇ ಸ್ಮಾರ್ಟ್ ವೇದಿಕೆ.",
        "sign_in": "ಸೈನ್ ಇನ್", "sign_up": "ಸೈನ್ ಅಪ್", "welcome_back": "ಮರಳಿ ಸ್ವಾಗತ",
        "signin_sub": "ನಿಮ್ಮ EduMate ಸಹಾಯ ಪೋರ್ಟಲ್‌ಗೆ ಸೈನ್ ಇನ್ ಮಾಡಿ",
        "signup_sub": "EduMate ವಿದ್ಯಾರ್ಥಿ ಮತ್ತು ಕ್ಯಾಂಪಸ್ ಸಹಾಯಕ್ಕಾಗಿ ನೋಂದಾಯಿಸಿ",
        "email": "ಇಮೇಲ್ ವಿಳಾಸ", "password": "ಪಾಸ್‌ವರ್ಡ್", "confirm_password": "ಪಾಸ್‌ವರ್ಡ್ ದೃಢೀಕರಿಸಿ",
        "full_name": "ಪೂರ್ಣ ಹೆಸರು", "remember_me": "ನನ್ನನ್ನು ನೆನಪಿಟ್ಟುಕೋ", "forgot_password": "ಪಾಸ್‌ವರ್ಡ್ ಮರೆತಿದ್ದೀರಾ?",
        "create_account": "ಖಾತೆ ರಚಿಸಿ", "continue_google": "Google ನೊಂದಿಗೆ ಮುಂದುವರಿಸಿ",
        "role": "ಪಾತ್ರವನ್ನು ಆಯ್ಕೆಮಾಡಿ", "role_student": "ವಿದ್ಯಾರ್ಥಿ", "role_staff": "ವಿಭಾಗದ ಸಿಬ್ಬಂದಿ",
        "role_admin": "ನಿರ್ವಾಹಕ (ಅನುಮತಿ ಅಗತ್ಯ)", "roll_number": "ನೋಂದಣಿ ಸಂಖ್ಯೆ", "language": "ಭಾಷೆ",
        "dashboard": "ಡ್ಯಾಶ್‌ಬೋರ್ಡ್", "my_requests": "ನನ್ನ ವಿನಂತಿಗಳು", "submit_complaint": "ದೂರು ಸಲ್ಲಿಸಿ",
        "voice_complaint": "ಧ್ವನಿ ದೂರು", "ask_ai": "AI ಅನ್ನು ಕೇಳಿ", "knowledge_base": "ಜ್ಞಾನ ಕೋಶ",
        "notifications": "ಅಧಿಸೂಚನೆಗಳು", "feedback": "ಪ್ರತಿಕ್ರಿಯೆ", "profile": "ಪ್ರೊಫೈಲ್", "logout": "ಲಾಗ್‌ಔಟ್",
        "ai_triage": "AI ಟ್ರಯಾಜ್", "escalations": "ಎಸ್ಕಲೇಶನ್‌ಗಳು", "my_tickets": "ನನ್ನ ಟಿಕೆಟ್‌ಗಳು",
        "assigned_complaints": "ನಿಯೋಜಿತ ದೂರುಗಳು", "priority_management": "ಆದ್ಯತೆ ನಿರ್ವಹಣೆ",
        "reports": "ವರದಿಗಳು", "settings": "ಸೆಟ್ಟಿಂಗ್‌ಗಳು", "users": "ಬಳಕೆದಾರರು",
        "departments": "ವಿಭಾಗಗಳು", "analytics": "ವಿಶ್ಲೇಷಣೆ",
        "total_complaints": "ಒಟ್ಟು ದೂರುಗಳು", "pending_complaints": "ಬಾಕಿ ಇರುವ ದೂರುಗಳು",
        "resolved_complaints": "ಪರಿಹರಿಸಿದ ದೂರುಗಳು", "overdue_sla": "SLA ಮೀರಿದೆ",
        "total_requests": "ಒಟ್ಟು ವಿನಂತಿಗಳು", "resolved_requests": "ಪರಿಹರಿಸಿದ ವಿನಂತಿಗಳು",
        "pending_requests": "ಬಾಕಿ ವಿನಂತಿಗಳು", "avg_satisfaction": "ಸರಾಸರಿ ತೃಪ್ತಿ ರೇಟಿಂಗ್",
        "track_requests": "ನಿಮ್ಮ ವಿನಂತಿಗಳನ್ನು ಟ್ರ್ಯಾಕ್ ಮಾಡಿ", "recent_complaints": "ಇತ್ತೀಚಿನ ದೂರುಗಳು",
        "quick_actions": "ತ್ವರಿತ ಕ್ರಿಯೆಗಳು", "submit_a_complaint": "ದೂರು ಸಲ್ಲಿಸಿ",
        "track_your_request": "ವಿನಂತಿಯನ್ನು ಟ್ರ್ಯಾಕ್ ಮಾಡಿ", "ask_ai_assistant": "AI ಸಹಾಯಕನನ್ನು ಕೇಳಿ",
        "browse_knowledge_base": "ಜ್ಞಾನ ಕೋಶವನ್ನು ನೋಡಿ", "complaint_title": "ದೂರಿನ ಶೀರ್ಷಿಕೆ",
        "detailed_description": "ವಿವರವಾದ ವಿವರಣೆ", "category": "ವರ್ಗ", "priority": "ಆದ್ಯತೆ",
        "department": "ವಿಭಾಗ", "attachment": "ಸಹಾಯಕ ಫೈಲ್", "preferred_language": "ಆದ್ಯತೆಯ ಭಾಷೆ",
        "submit_button": "ದೂರು ಸಲ್ಲಿಸಿ", "preview_triage": "AI ಟ್ರಯಾಜ್ ಮುನ್ನೋಟ",
        "start_recording": "ರೆಕಾರ್ಡಿಂಗ್ ಪ್ರಾರಂಭಿಸಿ", "stop_recording": "ರೆಕಾರ್ಡಿಂಗ್ ನಿಲ್ಲಿಸಿ",
        "listen_back": "ಕೇಳಿ", "submit_voice_btn": "ಧ್ವನಿ ದೂರು ಸಲ್ಲಿಸಿ",
        "status": "ಸ್ಥಿತಿ", "ticket_id": "ಟಿಕೆಟ್ ಐಡಿ", "date_submitted": "ಸಲ್ಲಿಸಿದ ದಿನಾಂಕ",
        "title_col": "ಶೀರ್ಷಿಕೆ", "action_col": "ಕ್ರಿಯೆ", "view_btn": "ನೋಡಿ", "close_btn": "ಮುಚ್ಚಿ",
        "send_btn": "ಕಳುಹಿಸಿ", "save_changes": "ಬದಲಾವಣೆಗಳನ್ನು ಉಳಿಸಿ", "translate_btn": "ಅನುವಾದಿಸಿ",
        "anonymous_report": "ಅನಾಮಧೇಯವಾಗಿ ಸಲ್ಲಿಸಿ (ಸೂಕ್ಷ್ಮ ವಿಷಯಗಳಿಗೆ)",
        "search_placeholder": "ಟಿಕೆಟ್‌ಗಳು ಅಥವಾ ಲೇಖನಗಳನ್ನು ಹುಡುಕಿ...",
        "voice_heading": "ಧ್ವನಿ ದೂರು ಸಲ್ಲಿಕೆ",
        "voice_sub": "ಕನ್ನಡ, ಇಂಗ್ಲಿಷ್, ತೆಲುಗು, ಹಿಂದಿ, ತಮಿಳು, ಮಲಯಾಳಂ ಅಥವಾ ಮರಾಠಿಯಲ್ಲಿ ಮಾತನಾಡಿ.",
        "assistant_sub": "EduMate ಜ್ಞಾನ ಕೋಶ ಮತ್ತು ಲೈವ್ ಟಿಕೆಟ್ ಸ್ಥಿತಿಯನ್ನು ಆಧರಿಸಿದೆ",
        "status_submitted": "ಸಲ್ಲಿಸಲಾಗಿದೆ", "status_assigned": "ನಿಯೋಜಿಸಲಾಗಿದೆ",
        "status_in_progress": "ಪ್ರಗತಿಯಲ್ಲಿದೆ", "status_escalated": "ಎಸ್ಕಲೇಟ್ ಆಗಿದೆ",
        "status_resolved": "ಪರಿಹರಿಸಲಾಗಿದೆ", "status_closed": "ಮುಚ್ಚಲಾಗಿದೆ",
        "priority_high": "ಹೆಚ್ಚು", "priority_medium": "ಮಧ್ಯಮ", "priority_low": "ಕಡಿಮೆ",
        "err_invalid_email": "ದಯವಿಟ್ಟು ಮಾನ್ಯ ಇಮೇಲ್ ವಿಳಾಸವನ್ನು ನಮೂದಿಸಿ.",
        "err_password_mismatch": "ಪಾಸ್‌ವರ್ಡ್‌ಗಳು ಹೊಂದಿಕೆಯಾಗುತ್ತಿಲ್ಲ.",
        "err_short_complaint": "ದಯವಿಟ್ಟು ಶೀರ್ಷಿಕೆ ಮತ್ತು ವಿವರಣೆಯನ್ನು ನಮೂದಿಸಿ.",
        "msg_mark_all_read": "ಎಲ್ಲವನ್ನೂ ಓದಿದಂತೆ ಗುರುತಿಸಿ", "msg_no_notifs": "ಯಾವುದೇ ಅಧಿಸೂಚನೆಗಳಿಲ್ಲ.",
        "msg_rate_resolved": "ಪರಿಹರಿಸಿದ ದೂರಿಗೆ ರೇಟಿಂಗ್ ನೀಡಿ", "msg_submit_feedback": "ಪ್ರತಿಕ್ರಿಯೆ ಸಲ್ಲಿಸಿ",
        "campus_navigation": "ಕ್ಯಾಂಪಸ್ ನ್ಯಾವಿಗೇಷನ್",
        "campus_nav_sub": "ಸಂವಾದಾತ್ಮಕ ಕ್ಯಾಂಪಸ್ ನಕ್ಷೆ, ಸ್ಥಳ ಹುಡುಕಾಟ ಮತ್ತು ಕಡಿಮೆ ದೂರದ/ಸುಲಭ ಮಾರ್ಗಗಳು",
        "starting_point": "ಪ್ರಾರಂಭದ ಸ್ಥಳ", "destination": "ಗಮ್ಯಸ್ಥಾನ",
        "find_route": "ಮಾರ್ಗ ತೋರಿಸಿ", "accessible_route_only": "ಸುಲಭ ಪ್ರವೇಶದ ಕಡಿಮೆ ಮಾರ್ಗ (ರ್ಯಾಂಪ್ / ಲಿಫ್ಟ್)",
        "sample_map_notice": "ಮಾದರಿ ಕ್ಯಾಂಪಸ್ ಡೇಟಾ: ಇವು ಡೆಮೊ ಉದಾಹರಣೆಗಳು ಮಾತ್ರ, ನಿಜವಾದ ಕಾಲೇಜು ಮಾರ್ಗಗಳಲ್ಲ. ನಿರ್ವಾಹಕರು ನಿಜವಾದ ಕ್ಯಾಂಪಸ್ ನಕ್ಷೆಯನ್ನು ಕಾನ್ಫಿಗರ್ ಮಾಡಬಹುದು.",
        "open_external_map": "ಬಾಹ್ಯ ನಕ್ಷೆಯಲ್ಲಿ ತೆರೆಯಿರಿ", "set_as_start": "ಪ್ರಾರಂಭ",
        "set_as_dest": "ಗಮ್ಯ", "directions_title": "ಹಂತ-ಹಂತದ ಮಾರ್ಗದರ್ಶನ",
        "manage_campus_map": "ಕ್ಯಾಂಪಸ್ ನಕ್ಷೆ ನಿರ್ವಹಣೆ", "all_categories": "ಎಲ್ಲಾ ವರ್ಗಗಳು", "accessible_only": "ಪ್ರವೇಶಿಸಬಹುದಾದ ಮಾತ್ರ",
    }

    ml = {
        **en,
        "tagline": "AI-അധിഷ്ഠിത സ്മാർട്ട് വിദ്യാർത്ഥി സഹായ സംവിധാനം",
        "slogan": "നിങ്ങളുടെ ക്യാമ്പസ്. നിങ്ങളുടെ സഹായം. ഒരു സ്മാർട്ട് പ്ലാറ്റ്‌ഫോം.",
        "sign_in": "സൈൻ ഇൻ", "sign_up": "സൈൻ അപ്പ്", "welcome_back": "വീണ്ടും സ്വാഗതം",
        "signin_sub": "നിങ്ങളുടെ EduMate സപ്പോർട്ട് പോർട്ടലിലേക്ക് സൈൻ ഇൻ ചെയ്യുക",
        "signup_sub": "EduMate വിദ്യാർത്ഥി & ക്യാമ്പസ് പിന്തുണയ്ക്കായി രജിസ്റ്റർ ചെയ്യുക",
        "email": "ഇമെയിൽ വിലാസം", "password": "പാസ്‌വേഡ്", "confirm_password": "പാസ്‌വേഡ് സ്ഥിരീകരിക്കുക",
        "full_name": "മുഴുവൻ പേര്", "remember_me": "എന്നെ ഓർക്കുക", "forgot_password": "പാസ്‌വേഡ് മറന്നോ?",
        "create_account": "അക്കൗണ്ട് സൃഷ്ടിക്കുക", "continue_google": "Google ഉപയോഗിച്ച് തുടരുക",
        "role": "റോൾ തിരഞ്ഞെടുക്കുക", "role_student": "വിദ്യാർത്ഥി", "role_staff": "വകുപ്പ് ജീവനക്കാർ",
        "role_admin": "അഡ്മിൻ (അനുമതി ആവശ്യമാണ്)", "roll_number": "റോൾ നമ്പർ", "language": "ഭാഷ",
        "dashboard": "ഡാഷ്‌ബോർഡ്", "my_requests": "എന്റെ അഭ്യർത്ഥനകൾ", "submit_complaint": "പരാതി സമർപ്പിക്കുക",
        "voice_complaint": "വോയ്‌സ് പരാതി", "ask_ai": "AI-യോട് ചോദിക്കുക", "knowledge_base": "വിജ്ഞാന ശേഖരം",
        "notifications": "അറിയിപ്പുകൾ", "feedback": "പ്രതികരണം", "profile": "പ്രൊഫൈൽ", "logout": "ലോഗൗട്ട്",
        "ai_triage": "AI ട്രയാജ്", "escalations": "എസ്കലേഷനുകൾ", "my_tickets": "എന്റെ ടിക്കറ്റുകൾ",
        "assigned_complaints": "ഏൽപ്പിച്ച പരാതികൾ", "priority_management": "മുൻഗണന മാനേജ്‌മെന്റ്",
        "reports": "റിപ്പോർട്ടുകൾ", "settings": "ക്രമീകരണങ്ങൾ", "users": "ഉപയോക്താക്കൾ",
        "departments": "വകുപ്പുകൾ", "analytics": "വിശകലനം",
        "total_complaints": "ആകെ പരാതികൾ", "pending_complaints": "തീർപ്പാക്കാനുള്ള പരാതികൾ",
        "resolved_complaints": "പരിഹരിച്ച പരാതികൾ", "overdue_sla": "കാലാവധി കഴിഞ്ഞവ",
        "total_requests": "ആകെ അഭ്യർത്ഥനകൾ", "resolved_requests": "പരിഹരിച്ച അഭ്യർത്ഥനകൾ",
        "pending_requests": "ബാക്കിയുള്ള അഭ്യർത്ഥനകൾ", "avg_satisfaction": "ശരാശരി സംതൃപ്തി റേറ്റിംഗ്",
        "track_requests": "നിങ്ങളുടെ അഭ്യർത്ഥനകൾ ട്രാക്ക് ചെയ്യുക", "recent_complaints": "സമീപകാല പരാതികൾ",
        "quick_actions": "വേഗത്തിലുള്ള നടപടികൾ", "submit_a_complaint": "പരാതി സമർപ്പിക്കുക",
        "track_your_request": "അഭ്യർത്ഥന ട്രാക്ക് ചെയ്യുക", "ask_ai_assistant": "AI അസിസ്റ്റന്റിനോട് ചോദിക്കുക",
        "browse_knowledge_base": "വിജ്ഞാന ശേഖരം കാണുക", "complaint_title": "പരാതിയുടെ തലക്കെട്ട്",
        "detailed_description": "വിശദമായ വിവരണം", "category": "വിഭാഗം", "priority": "മുൻഗണന",
        "department": "വകുപ്പ്", "attachment": "അനുബന്ധ ഫയൽ", "preferred_language": "ഇഷ്ട ഭാഷ",
        "submit_button": "പരാതി സമർപ്പിക്കുക", "preview_triage": "AI ട്രയാജ് പ്രിവ്യൂ",
        "start_recording": "റെക്കോർഡിംഗ് തുടങ്ങുക", "stop_recording": "റെക്കോർഡിംഗ് നിർത്തുക",
        "listen_back": "കേൾക്കുക", "submit_voice_btn": "വോയ്‌സ് പരാതി സമർപ്പിക്കുക",
        "status": "നില", "ticket_id": "ടിക്കറ്റ് ഐഡി", "date_submitted": "സമർപ്പിച്ച തീയതി",
        "title_col": "തലക്കെട്ട്", "action_col": "നടപടി", "view_btn": "കാണുക", "close_btn": "അടയ്ക്കുക",
        "send_btn": "അയയ്ക്കുക", "save_changes": "മാറ്റങ്ങൾ സേവ് ചെയ്യുക", "translate_btn": "വിവർത്തനം ചെയ്യുക",
        "anonymous_report": "അജ്ഞാതമായി സമർപ്പിക്കുക (രഹസ്യ വിഷയങ്ങൾക്ക്)",
        "search_placeholder": "ടിക്കറ്റുകളോ ലേഖനങ്ങളോ തിരയുക...",
        "voice_heading": "വോയ്‌സ് പരാതി സമർപ്പിക്കൽ",
        "voice_sub": "മലയാളം, ഇംഗ്ലീഷ്, തെലുങ്ക്, ഹിന്ദി, തമിഴ്, കന്നഡ അല്ലെങ്കിൽ മറാത്തിയിൽ സംസാരിക്കുക.",
        "assistant_sub": "EduMate വിജ്ഞാന ശേഖരവും തത്സമയ ടിക്കറ്റ് നിലയും അടിസ്ഥാനമാക്കി",
        "status_submitted": "സമർപ്പിച്ചു", "status_assigned": "ഏൽപ്പിച്ചു",
        "status_in_progress": "പുരോഗതിയിൽ", "status_escalated": "എസ്കലേറ്റ് ചെയ്തു",
        "status_resolved": "പരിഹരിച്ചു", "status_closed": "അടച്ചു",
        "priority_high": "ഉയർന്നത്", "priority_medium": "മിതമായത്", "priority_low": "കുറഞ്ഞത്",
        "err_invalid_email": "ദയവായി സാധുവായ ഇമെയിൽ വിലാസം നൽകുക.",
        "err_password_mismatch": "പാസ്‌വേഡുകൾ പൊരുത്തപ്പെടുന്നില്ല.",
        "err_short_complaint": "ദയവായി തലക്കെട്ടും വിവരണവും നൽകുക.",
        "msg_mark_all_read": "എല്ലാം വായിച്ചതായി അടയാളപ്പെടുത്തുക", "msg_no_notifs": "അറിയിപ്പുകളൊന്നുമില്ല.",
        "msg_rate_resolved": "പരിഹരിച്ച പരാതിയ്ക്ക് റേറ്റിംഗ് നൽകുക", "msg_submit_feedback": "പ്രതികരണം സമർപ്പിക്കുക",
        "campus_navigation": "ക്യാമ്പസ് നാവിഗേഷൻ",
        "campus_nav_sub": "ഇന്ററാക്ടീവ് ക്യാമ്പസ് മാപ്പ്, സ്ഥല തിരയൽ, ഏറ്റവും ചെറിയ/സൗകര്യപ്രദമായ വഴികൾ",
        "starting_point": "ആരംഭ സ്ഥലം", "destination": "ലക്ഷ്യസ്ഥാനം",
        "find_route": "വഴി കാണിക്കുക", "accessible_route_only": "തടസ്സമില്ലാത്ത എളുപ്പവഴി (റാംപ് / ലിഫ്റ്റ്)",
        "sample_map_notice": "മാതൃകാ ക്യാമ്പസ് ഡാറ്റ: ഇവ ഡെമോ ഉദാഹരണങ്ങൾ മാത്രമാണ്, യഥാർത്ഥ കോളേജ് വഴികളല്ല. അഡ്മിനുകൾക്ക് യഥാർത്ഥ ക്യാമ്പസ് മാപ്പ് അപ്‌ലോഡ് ചെയ്യാം.",
        "open_external_map": "ബാഹ്യ മാപ്പിൽ തുറക്കുക", "set_as_start": "ആരംഭം",
        "set_as_dest": "ലക്ഷ്യം", "directions_title": "ഘട്ടം ഘട്ടമായുള്ള വഴികാട്ടി",
        "manage_campus_map": "ക്യാമ്പസ് മാപ്പ് മാനേജ്‌മെന്റ്", "all_categories": "എല്ലാ വിഭാഗങ്ങളും", "accessible_only": "ആക്സസിബിൾ മാത്രം",
    }

    mr = {
        **en,
        "tagline": "AI-आधारित स्मार्ट विद्यार्थी सहाय्य प्रणाली",
        "slogan": "तुमचा कॅम्पस. तुमचा आधार. एकच स्मार्ट प्लॅटफॉर्म.",
        "sign_in": "साइन इन", "sign_up": "साइन अप", "welcome_back": "पुन्हा स्वागत आहे",
        "signin_sub": "तुमच्या EduMate सहाय्य पोर्टलमध्ये साइन इन करा",
        "signup_sub": "EduMate विद्यार्थी आणि कॅम्पस सहाय्यासाठी नोंदणी करा",
        "email": "ईमेल पत्ता", "password": "पासवर्ड", "confirm_password": "पासवर्डची पुष्टी करा",
        "full_name": "पूर्ण नाव", "remember_me": "मला लक्षात ठेवा", "forgot_password": "पासवर्ड विसरलात?",
        "create_account": "खाते तयार करा", "continue_google": "Google सह पुढे जा",
        "role": "भूमिका निवडा", "role_student": "विद्यार्थी", "role_staff": "विभाग कर्मचारी",
        "role_admin": "प्रशासक (अधिकार आवश्यक)", "roll_number": "रोल नंबर", "language": "भाषा",
        "dashboard": "डॅशबोर्ड", "my_requests": "माझ्या विनंत्या", "submit_complaint": "तक्रार नोंदवा",
        "voice_complaint": "व्हॉइस तक्रार", "ask_ai": "AI ला विचारा", "knowledge_base": "ज्ञान भांडार",
        "notifications": "सूचना", "feedback": "अभिप्राय", "profile": "प्रोफाइल", "logout": "लॉगआउट",
        "ai_triage": "AI ट्रायेज", "escalations": "एस्केलेशन", "my_tickets": "माझी तिकिटे",
        "assigned_complaints": "नेमलेल्या तक्रारी", "priority_management": "प्राधान्य व्यवस्थापन",
        "reports": "अहवाल", "settings": "सेटिंग्ज", "users": "वापरकर्ते",
        "departments": "विभाग", "analytics": "विश्लेषण",
        "total_complaints": "एकूण तक्रारी", "pending_complaints": "प्रलंबित तक्रारी",
        "resolved_complaints": "सोडवलेल्या तक्रारी", "overdue_sla": "मुदत संपलेली",
        "total_requests": "एकूण विनंत्या", "resolved_requests": "सोडवलेल्या विनंत्या",
        "pending_requests": "प्रलंबित विनंत्या", "avg_satisfaction": "सरासरी समाधान रेटिंग",
        "track_requests": "तुमच्या विनंत्या ट्रॅक करा", "recent_complaints": "अलीकडील तक्रारी",
        "quick_actions": "जलद कृती", "submit_a_complaint": "तक्रार नोंदवा",
        "track_your_request": "तुमची विनंती ट्रॅक करा", "ask_ai_assistant": "AI सहाय्यकाला विचारा",
        "browse_knowledge_base": "ज्ञान भांडार पहा", "complaint_title": "तक्रारीचे शीर्षक",
        "detailed_description": "सविस्तर वर्णन", "category": "श्रेणी", "priority": "प्राधान्य",
        "department": "विभाग", "attachment": "सहाय्यक दस्तऐवज", "preferred_language": "पसंतीची भाषा",
        "submit_button": "तक्रार नोंदवा", "preview_triage": "AI ट्रायेज पूर्वावलोकन",
        "start_recording": "रेकॉर्डिंग सुरू करा", "stop_recording": "रेकॉर्डिंग थांबवा",
        "listen_back": "ऐका", "submit_voice_btn": "व्हॉइस तक्रार सबमिट करा",
        "status": "स्थिती", "ticket_id": "तिकीट आयडी", "date_submitted": "सादर केलेली तारीख",
        "title_col": "शीर्षक", "action_col": "कृती", "view_btn": "पहा", "close_btn": "बंद करा",
        "send_btn": "पाठवा", "save_changes": "बदल जतन करा", "translate_btn": "भाषांतर करा",
        "anonymous_report": "निनावीपणे सादर करा (संवेदनशील विषयांसाठी)",
        "search_placeholder": "तिकिटे, लेख किंवा विषय शोधा...",
        "voice_heading": "व्हॉइस तक्रार सादरीकरण",
        "voice_sub": "मराठी, इंग्रजी, तेलुगू, हिंदी, तमिळ, कन्नड किंवा मल्याळममध्ये बोला.",
        "assistant_sub": "EduMate ज्ञान भांडार आणि थेट तिकीट स्थितीवर आधारित",
        "status_submitted": "सादर केले", "status_assigned": "नेमलेले",
        "status_in_progress": "प्रगतीपथावर", "status_escalated": "एस्केलेटेड",
        "status_resolved": "सोडवले", "status_closed": "बंद",
        "priority_high": "उच्च", "priority_medium": "मध्यम", "priority_low": "कमी",
        "err_invalid_email": "कृपया वैध ईमेल पत्ता प्रविष्ट करा.",
        "err_password_mismatch": "पासवर्ड जुळत नाहीत.",
        "err_short_complaint": "कृपया शीर्षक आणि वर्णन प्रविष्ट करा.",
        "msg_mark_all_read": "सर्व वाचलेले म्हणून चिन्हांकित करा", "msg_no_notifs": "कोणत्याही सूचना नाहीत.",
        "msg_rate_resolved": "सोडवलेल्या तक्रारीला रेट करा", "msg_submit_feedback": "अभिप्राय सबमिट करा",
        "campus_navigation": "कॅम्पस नेव्हिगेशन",
        "campus_nav_sub": "परस्परसंवादी कॅम्पस नकाशा, ठिकाणे शोध आणि सर्वात लहान/सुलभ मार्ग",
        "starting_point": "प्रारंभिक ठिकाण", "destination": "गंतव्यस्थान",
        "find_route": "दिशा दाखवा", "accessible_route_only": "सुलभ लहान मार्ग (रॅम्प / लिफ्ट)",
        "sample_map_notice": "नमुना कॅम्पस डेटा: ही ठिकाणे आणि मार्ग फक्त डेमो उदाहरणे आहेत, प्रत्यक्ष कॉलेज मार्ग नाहीत. प्रशासक खरा कॅम्पस नकाशा आणि निर्देशांक जोडू शकतात.",
        "open_external_map": "बाह्य नकाशात उघडा", "set_as_start": "सुरुवात",
        "set_as_dest": "गंतव्य", "directions_title": "टप्प्याटप्प्याने दिशा-निर्देश",
        "manage_campus_map": "कॅम्पस नकाशा व्यवस्थापन", "all_categories": "सर्व श्रेणी", "accessible_only": "फक्त सुलभ",
    }

    return {"en": en, "te": te, "hi": hi, "ta": ta, "kn": kn, "ml": ml, "mr": mr}
