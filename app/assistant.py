"""AI Student Assistant grounded strictly in EduMate Knowledge Base & live ticket data across 7 languages."""

from __future__ import annotations

import re
from typing import Any

from sqlalchemy.orm import Session

from app.ai_triage import triage_engine
from app.models import Complaint, KnowledgeBaseArticle
from app.multilingual import SUPPORTED_LANGUAGES, detect_script_language, translate_text

TRACK_GUIDE_TRANSLATIONS: dict[str, str] = {
    "en": "You can track any submitted complaint in 'My Requests' from the left sidebar or click 'Track Your Requests' on your Dashboard. Each ticket shows its real-time status (Submitted -> Assigned -> In Progress -> Resolved/Closed), assigned department, and expected resolution deadline.",
    "te": "మీరు సమర్పించిన ఫిర్యాదును ఎడమ వైపు ఉన్న 'నా అభ్యర్థనలు (My Requests)' లో లేదా డ్యాష్‌బోర్డ్‌లోని 'Track Your Requests' ద్వారా ట్రాక్ చేయవచ్చు. ప్రతి టికెట్ ప్రస్తుత స్థితి, విభాగం మరియు పరిష్కార గడువును చూపిస్తుంది.",
    "hi": "आप अपनी दर्ज शिकायत को बाएँ मेनू में 'मेरे अनुरोध (My Requests)' या डैशबोर्ड पर 'Track Your Requests' से ट्रैक कर सकते हैं। प्रत्येक टिकट में लाइव स्थिति, विभाग और समाधान समय-सीमा दिखती है।",
    "ta": "நீங்கள் சமர்ப்பித்த புகாரை இடது பக்க மெனுவில் உள்ள 'என் கோரிக்கைகள் (My Requests)' அல்லது டாஷ்போர்டில் 'Track Your Requests' மூலம் கண்காணிக்கலாம்.",
    "kn": "ನೀವು ಸಲ್ಲಿಸಿದ ದೂರನ್ನು ಎಡಭಾಗದ ಮೆನುವಿನಲ್ಲಿರುವ 'ನನ್ನ ವಿನಂತಿಗಳು (My Requests)' ಅಥವಾ ಡ್ಯಾಶ್‌ಬೋರ್ಡ್‌ನಲ್ಲಿ 'Track Your Requests' ಮೂಲಕ ಟ್ರ್ಯಾಕ್ ಮಾಡಬಹುದು.",
    "ml": "നിങ്ങൾ സമർപ്പിച്ച പരാതി ഇടതുവശത്തെ മെനുവിലെ 'എന്റെ അഭ്യർത്ഥനകൾ (My Requests)' വഴിയോ ഡാഷ്‌ബോർഡിലെ 'Track Your Requests' വഴിയോ ട്രാക്ക് ചെയ്യാം.",
    "mr": "तुम्ही सादर केलेली तक्रार डाव्या बाजूच्या मेनूमधील 'माझ्या विनंत्या (My Requests)' किंवा डॅशबोर्डवरील 'Track Your Requests' द्वारे ट्रॅक करू शकता.",
}


def answer_student_query(
    query: str,
    user_id: int,
    language: str,
    db: Session,
) -> dict[str, Any]:
    """
    Respond to student queries across EN, TE, HI, TA, KN, ML, MR using:
    1. Live ticket lookup if a ticket ID (EDU-YYYY-XXXX) is mentioned.
    2. Multilingual Knowledge Base article matching.
    3. AI Triage department routing recommendation without inventing policies.
    """
    clean_q = (query or "").strip()
    lang = language if language in SUPPORTED_LANGUAGES else "en"
    src_lang = detect_script_language(clean_q, hint_lang=lang)

    tr_in = translate_text(clean_q, "en", source_lang=src_lang, db=db)
    q_en = tr_in["translated_text"] if tr_in["provider"] != "untranslated_no_api" else clean_q
    q_low = q_en.lower()
    raw_low = clean_q.lower()

    # 1. Ticket status lookup
    ticket_match = re.search(r"EDU-\d{4}-\d{4}", clean_q.upper())
    if ticket_match:
        tid = ticket_match.group(0)
        comp = db.query(Complaint).filter(Complaint.ticket_id == tid, Complaint.student_id == user_id).first()
        if comp:
            dept_name = comp.department.name if comp.department else "Assigned Department"
            reply_en = (
                f"Ticket {comp.ticket_id} ('{comp.title}') is currently '{comp.status}' with {comp.priority} priority, "
                f"routed to {dept_name}. Expected resolution: "
                f"{comp.expected_resolution_at.strftime('%Y-%m-%d %H:%M UTC') if comp.expected_resolution_at else 'Pending SLA calculation'}."
            )
            return _localize_reply(reply_en, lang, [], dept_name, db)
        reply_en = f"I could not find ticket {tid} under your student account. Please verify the Ticket ID in 'My Requests'."
        return _localize_reply(reply_en, lang, [], None, db)

    # 2. Search Knowledge Base articles across all 7 languages + English translation
    articles = db.query(KnowledgeBaseArticle).all()
    q_tokens = set(re.findall(r"[a-z]{3,}", q_low))
    raw_tokens = set(re.findall(r"[\w\u0900-\u0D7F]{2,}", raw_low))
    scored_articles: list[tuple[int, KnowledgeBaseArticle]] = []
    for art in articles:
        all_titles = " ".join(
            getattr(art, f"title_{l}", "") or "" for l in SUPPORTED_LANGUAGES
        )
        all_contents = " ".join(
            getattr(art, f"content_{l}", "") or "" for l in SUPPORTED_LANGUAGES
        )
        haystack = f"{all_titles} {all_contents} {art.category} {art.tags or ''}".lower()
        score = sum(2 if tok in art.title_en.lower() else 1 for tok in q_tokens if tok in haystack)
        score += sum(2 for tok in raw_tokens if tok in haystack)
        if score > 0:
            scored_articles.append((score, art))
    scored_articles.sort(key=lambda x: x[0], reverse=True)
    top_articles = [a for _, a in scored_articles[:2]]

    # 3. Handle tracking questions, KB matches, or fallback routing
    if any(w in q_low for w in ("track", "status", "progress", "where is my complaint")):
        reply_en = TRACK_GUIDE_TRANSLATIONS["en"]
        if lang in TRACK_GUIDE_TRANSLATIONS and lang != "en":
            return {
                "reply": f"{TRACK_GUIDE_TRANSLATIONS[lang]}\n\n(EN: {reply_en})",
                "reply_en": reply_en,
                "language": lang,
                "recommended_department": None,
                "suggested_articles": [],
                "translation_available": True,
            }
        return _localize_reply(reply_en, lang, [], None, db)

    if top_articles:
        best = top_articles[0]
        reply_en = (
            f"From the EduMate Knowledge Base ({best.category}): {best.content_en}\n\n"
            f"If your issue requires manual verification, please submit a complaint to the {best.department_name} or contact them directly."
        )
        return _localize_reply(reply_en, lang, top_articles, best.department_name, db)

    triage_preview = triage_engine.triage("Assistant Inquiry", q_en, db)
    dept = triage_preview["predicted_department"]
    cat = triage_preview["predicted_category"]
    reply_en = (
        f"Based on your query, this falls under '{cat}' and is handled by the {dept}. "
        "I do not have an official college policy document matching that exact detail in the Knowledge Base, "
        f"so I recommend submitting a ticket via 'Submit Complaint' (by typing or using voice input) to reach the {dept} human staff directly."
    )
    return _localize_reply(reply_en, lang, [], dept, db)


def _localize_reply(
    reply_en: str,
    lang: str,
    articles: list[KnowledgeBaseArticle],
    recommended_dept: str | None,
    db: Session,
) -> dict[str, Any]:
    localized_articles = [
        {
            "id": a.id,
            "slug": a.slug,
            "category": a.category,
            "title": getattr(a, f"title_{lang}", None) or a.title_en,
            "department_name": a.department_name,
        }
        for a in articles
    ]

    translation_available = True
    if lang != "en" and articles:
        loc_title = getattr(articles[0], f"title_{lang}", None)
        loc_content = getattr(articles[0], f"content_{lang}", None)
        if loc_title and loc_content:
            reply_text = f"{loc_title}: {loc_content}\n\n(EN: {reply_en})"
        else:
            tr = translate_text(reply_en, lang, source_lang="en", db=db)
            reply_text = tr["translated_text"] if tr["translation_available"] else reply_en
            translation_available = tr["translation_available"]
    elif lang != "en":
        tr = translate_text(reply_en, lang, source_lang="en", db=db)
        if tr["translation_available"]:
            reply_text = tr["translated_text"]
        else:
            reply_text = f"{reply_en}\n\n[Note: Automatic translation to {lang.upper()} requires an external translation API key; showing English response.]"
            translation_available = False
    else:
        reply_text = reply_en

    return {
        "reply": reply_text,
        "reply_en": reply_en,
        "language": lang,
        "recommended_department": recommended_dept,
        "suggested_articles": localized_articles,
        "translation_available": translation_available,
    }
