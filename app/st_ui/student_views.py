"""Student Streamlit views: Dashboard, My Requests, Unified Submit + Voice Complaint, Ask AI, KB, Feedback."""

from __future__ import annotations

import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import streamlit as st
from sqlalchemy.orm import Session

from app.ai_triage import CATEGORY_TO_DEPARTMENT, triage_engine
from app.assistant import answer_student_query
from app.config import settings
from app.models import (
    Attachment,
    Complaint,
    ComplaintStatusHistory,
    Department,
    Feedback,
    KnowledgeBaseArticle,
    User,
)
from app.multilingual import LANGUAGE_META, SUPPORTED_LANGUAGES
from app.st_ui.shared_views import render_ticket_detail_panel
from app.st_ui.theme import (
    LANG_CODES,
    LANG_LABELS,
    current_lang,
    format_dt,
    priority_label,
    render_stat_card,
    status_label,
    t,
)
from app.voice_stt import transcribe_audio_bytes
from app.workflows import submit_complaint_workflow


def _ticket_rows_for_table(complaints: list[Complaint]) -> list[dict[str, Any]]:
    return [
        {
            "Ticket ID": c.ticket_id,
            "Title": c.title,
            "Category": c.category,
            "Priority": priority_label(c.priority),
            "Status": status_label(c.status),
            "Department": c.department.name if c.department else "Unassigned",
            "Submitted": format_dt(c.created_at),
        }
        for c in complaints
    ]


def render_student_dashboard(db: Session, user: User) -> None:
    """Student Dashboard matching EduMate KPI cards, 4 Quick Actions, and recent requests."""
    st.markdown(f"## {t('welcome', 'Welcome')}, {user.full_name}")
    st.caption("Track your support requests, submit typed or voice complaints, consult the AI Assistant, and navigate campus.")

    my_tickets = (
        db.query(Complaint)
        .filter(Complaint.student_id == user.id)
        .order_by(Complaint.created_at.desc())
        .all()
    )
    total_cnt = len(my_tickets)
    resolved_cnt = sum(1 for c in my_tickets if c.status in ("Resolved", "Closed"))
    pending_cnt = total_cnt - resolved_cnt

    k1, k2, k3 = st.columns(3)
    with k1:
        render_stat_card(t("total_complaints", "Total Complaints"), total_cnt, "#0b1736")
    with k2:
        render_stat_card(t("pending_complaints", "Pending Complaints"), pending_cnt, "#d97706")
    with k3:
        render_stat_card(t("resolved_complaints", "Resolved Complaints"), resolved_cnt, "#16a34a")

    st.markdown("### Quick Actions")
    qa1, qa2, qa3, qa4 = st.columns(4)
    if qa1.button("Submit a Complaint", use_container_width=True, type="primary"):
        st.session_state["nav_page"] = "submit_complaint"
        st.rerun()
    if qa2.button("Track Your Request", use_container_width=True):
        st.session_state["nav_page"] = "my_requests"
        st.rerun()
    if qa3.button("Ask AI Assistant", use_container_width=True):
        st.session_state["nav_page"] = "ask_ai"
        st.rerun()
    if qa4.button("Browse Knowledge Base", use_container_width=True):
        st.session_state["nav_page"] = "knowledge_base"
        st.rerun()

    st.markdown("### Recent Complaints")
    if not my_tickets:
        st.info("You have not submitted any complaints yet. Use 'Submit a Complaint' to create your first support ticket.")
        return

    st.dataframe(_ticket_rows_for_table(my_tickets[:8]), use_container_width=True, hide_index=True)

    sel = st.selectbox(
        "Track / Inspect a Recent Ticket",
        [c.ticket_id for c in my_tickets[:15]],
        key="student_dash_inspect",
    )
    if sel:
        render_ticket_detail_panel(db, user, sel, key_prefix="sdash")


def render_student_requests(db: Session, user: User) -> None:
    """Student My Requests with search, category/priority/status filters, and full ticket inspector."""
    st.markdown(f"## {t('my_requests', 'My Requests')}")
    my_tickets = (
        db.query(Complaint)
        .filter(Complaint.student_id == user.id)
        .order_by(Complaint.created_at.desc())
        .all()
    )

    f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
    search_q = f1.text_input("Search Ticket ID or Title", placeholder="EDU-2026-...")
    cat_opt = f2.selectbox("Category", ["All"] + list(CATEGORY_TO_DEPARTMENT.keys()))
    prio_opt = f3.selectbox("Priority", ["All", "High", "Medium", "Low"])
    st_opt = f4.selectbox("Status", ["All", "Submitted", "Assigned", "In Progress", "Escalated", "Resolved", "Closed"])

    filtered = my_tickets
    if search_q.strip():
        sq = search_q.strip().lower()
        filtered = [c for c in filtered if sq in c.ticket_id.lower() or sq in c.title.lower()]
    if cat_opt != "All":
        filtered = [c for c in filtered if c.category == cat_opt]
    if prio_opt != "All":
        filtered = [c for c in filtered if c.priority == prio_opt]
    if st_opt != "All":
        filtered = [c for c in filtered if c.status == st_opt]

    if not filtered:
        st.info("No matching complaints found.")
        return

    st.dataframe(_ticket_rows_for_table(filtered), use_container_width=True, hide_index=True)
    sel = st.selectbox(
        "Select Ticket to View Details & Timeline",
        [c.ticket_id for c in filtered],
        key="student_req_inspect",
    )
    if sel:
        render_ticket_detail_panel(db, user, sel, key_prefix="sreq")


def render_submit_complaint(db: Session, user: User) -> None:
    """
    Unified Complaint Submission page with:
    - Typed & Voice recording (`st.audio_input()` -> honest Whisper/Gemini STT, editable text)
    - Live AI Triage Preview (Category, Sentiment, Urgency, Priority, Department, Duplicate check)
    - Optional Multi-file Attachments (PDF, JPG, JPEG, PNG, DOCX/DOC/TXT) stored in PostgreSQL LargeBinary + disk
    - All 7 languages supported
    """
    st.markdown(f"## {t('submit_complaint', 'Submit Complaint')}")
    st.caption("Describe your issue by typing or recording audio. AI Smart Triage automatically prioritizes and routes it.")

    if "submit_title" not in st.session_state:
        st.session_state["submit_title"] = ""
    if "submit_desc" not in st.session_state:
        st.session_state["submit_desc"] = ""
    if "submit_channel" not in st.session_state:
        st.session_state["submit_channel"] = "web"

    depts = db.query(Department).order_by(Department.name.asc()).all()
    categories = ["Auto Detect (Recommended)"] + list(CATEGORY_TO_DEPARTMENT.keys())
    priorities = ["Auto Detect (Recommended)", "High", "Medium", "Low"]
    dept_options = [0] + [d.id for d in depts]
    dept_labels = {0: "Auto Route via AI Triage", **{d.id: d.name for d in depts}}

    lang = st.selectbox(
        "Complaint Language",
        LANG_CODES,
        index=LANG_CODES.index(current_lang()) if current_lang() in LANG_CODES else 0,
        format_func=lambda c: LANG_LABELS.get(c, c),
        key="submit_pref_lang",
    )

    title = st.text_input("Complaint Title *", key="submit_title", placeholder="e.g., Examination fee paid but receipt not reflected")
    description = st.text_area(
        "Detailed Description *",
        key="submit_desc",
        height=150,
        placeholder="Type your complaint here in English, Telugu, Hindi, Tamil, Kannada, Malayalam, or Marathi...",
    )

    # Integrated Voice Input section right below Complaint Description (unified page, not separate menu item)
    with st.expander("Voice Complaint Input (Record Audio -> Transcribe into Description)", expanded=False):
        st.caption(
            f"Selected speech language: **{LANG_LABELS.get(lang, lang)}**. "
            "Record audio below and click Transcribe. If no speech API key is configured, an honest fallback notice is shown so you can type or paste manually."
        )
        audio_val = st.audio_input("Record Voice Complaint", key="voice_audio_recorder") if hasattr(st, "audio_input") else None
        vc1, vc2 = st.columns(2)
        if vc1.button("Transcribe Recording into Description", disabled=(audio_val is None), use_container_width=True):
            if audio_val is not None:
                raw_audio = audio_val.getvalue()
                mime_t = getattr(audio_val, "type", "audio/wav") or "audio/wav"
                res = transcribe_audio_bytes(raw_audio, language_code=lang, mime_type=mime_t)
                if res.get("transcribed") and res.get("text"):
                    existing = (st.session_state.get("submit_desc") or "").strip()
                    st.session_state["submit_desc"] = f"{existing}\n{res['text']}".strip() if existing else res["text"]
                    st.session_state["submit_channel"] = "voice"
                    st.success(f"Transcribed ({res.get('provider')}). Review or edit the text above before submitting.")
                    st.rerun()
                else:
                    st.warning(res.get("notice") or res.get("error") or "Voice transcription unavailable; please type your complaint directly.")
        if vc2.button("Clear Description Text", use_container_width=True):
            st.session_state["submit_desc"] = ""
            st.session_state["submit_channel"] = "web"
            st.rerun()

    c1, c2, c3 = st.columns(3)
    sel_cat = c1.selectbox("Category (Optional Override)", categories, key="submit_cat")
    sel_prio = c2.selectbox("Priority (Optional Override)", priorities, key="submit_prio")
    sel_dept = c3.selectbox(
        "Department (Optional Override)",
        dept_options,
        format_func=lambda did: dept_labels.get(did, "Auto Route"),
        key="submit_dept",
    )
    is_anon = st.checkbox("Submit Anonymously (Protects student identity on sensitive concerns)", key="submit_anon")

    # Optional multiple attachments
    st.markdown("**Supporting Attachments (Optional — up to 5 files, max 5 MB each: PDF, JPG, JPEG, PNG, DOCX, DOC, TXT)**")
    uploads = st.file_uploader(
        "Attach supporting documents or screenshots",
        type=["pdf", "jpg", "jpeg", "png", "docx", "doc", "txt"],
        accept_multiple_files=True,
        key="submit_attachments",
    )
    if uploads:
        if len(uploads) > 5:
            st.error("Maximum 5 attachments allowed per complaint. Please remove extra files.")
        for uf in uploads[:5]:
            sz_kb = max(1, round(uf.size / 1024))
            st.caption(f"Selected: `{uf.name}` ({sz_kb} KB)")
            if uf.type and uf.type.startswith("image/"):
                try:
                    st.image(uf.getvalue(), caption=uf.name, width=220)
                except Exception:
                    st.caption("Image preview unavailable.")

    # Live AI Triage Preview button
    b1, b2 = st.columns([1, 2])
    if b1.button("Preview AI Triage", use_container_width=True):
        if len((description or "").strip()) < 5:
            st.warning("Enter at least 5 characters in the description to preview AI Triage.")
        else:
            preview = triage_engine.triage(
                title=title or "",
                description_en=description,
                db=db,
                requested_category=None if sel_cat == "Auto Detect (Recommended)" else sel_cat,
                requested_priority=None if sel_prio == "Auto Detect (Recommended)" else sel_prio,
            )
            with st.container(border=True):
                st.markdown("#### AI Smart Triage Preview")
                p1, p2, p3, p4 = st.columns(4)
                p1.metric("Predicted Category", preview["category"])
                p2.metric("Priority", preview["priority"])
                p3.metric("Recommended Dept", preview["department_name"])
                p4.metric("Sentiment", preview["sentiment"])
                if preview.get("duplicate_ticket_id"):
                    st.info(f"Similar existing ticket detected: `{preview['duplicate_ticket_id']}`")
                st.caption(preview.get("explanation", ""))

    if b2.button("Submit Complaint", type="primary", use_container_width=True):
        clean_title = (title or "").strip()
        clean_desc = (description or "").strip()
        if len(clean_title) < 3 or len(clean_desc) < 5:
            st.error("Please enter a complaint title (3+ characters) and description (5+ characters).")
            return
        if uploads and len(uploads) > 5:
            st.error("You can attach at most 5 files per complaint.")
            return

        staged_files: list[dict[str, Any]] = []
        for uf in (uploads or []):
            orig_name = Path(uf.name).name.replace('"', "").strip()
            ext = Path(orig_name).suffix.lower()
            raw_bytes = uf.getvalue()
            if ext not in settings.ALLOWED_EXTENSIONS:
                st.error(f"Unsupported file extension `{ext}` for `{orig_name}`.")
                return
            if len(raw_bytes) == 0:
                st.error(f"Attachment `{orig_name}` is empty.")
                return
            if len(raw_bytes) > settings.MAX_UPLOAD_BYTES:
                st.error(f"Attachment `{orig_name}` exceeds the 5 MB size limit.")
                return
            staged_files.append({
                "original_filename": orig_name,
                "stored_filename": f"{uuid.uuid4().hex}{ext}",
                "content_type": getattr(uf, "type", "application/octet-stream") or "application/octet-stream",
                "file_size": len(raw_bytes),
                "bytes": raw_bytes,
            })

        settings.UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
        for sf in staged_files:
            (settings.UPLOAD_DIR / sf["stored_filename"]).write_bytes(sf["bytes"])

        res = submit_complaint_workflow(
            db=db,
            student=user,
            title=clean_title,
            description=clean_desc,
            requested_category=None if sel_cat == "Auto Detect (Recommended)" else sel_cat,
            requested_priority=None if sel_prio == "Auto Detect (Recommended)" else sel_prio,
            requested_department_id=None if sel_dept == 0 else sel_dept,
            preferred_language=lang,
            is_anonymous=is_anon,
            submission_channel=st.session_state.get("submit_channel", "web"),
        )
        complaint: Complaint = res["complaint"]

        if staged_files:
            for sf in staged_files:
                db.add(
                    Attachment(
                        complaint_id=complaint.id,
                        uploaded_by=user.id,
                        original_filename=sf["original_filename"],
                        stored_filename=sf["stored_filename"],
                        content_type=sf["content_type"],
                        file_size=sf["file_size"],
                        file_data=sf["bytes"],
                    )
                )
            names = ", ".join(sf["original_filename"] for sf in staged_files)
            db.add(
                ComplaintStatusHistory(
                    complaint_id=complaint.id,
                    old_status="Submitted",
                    new_status="Submitted",
                    changed_by_user_id=user.id,
                    note=f"Attached {len(staged_files)} supporting file(s): {names}",
                    is_public=True,
                )
            )
        db.commit()

        st.session_state["last_created_ticket"] = complaint.ticket_id
        st.session_state["submit_channel"] = "web"
        st.success(
            f"Complaint submitted successfully! Ticket ID: **`{complaint.ticket_id}`** | "
            f"Category: **{complaint.category}** | Priority: **{complaint.priority}** | "
            f"Routed to: **{res['department'].name if res['department'] else 'Support Queue'}**"
        )
        if complaint.potential_duplicate_of:
            st.info(f"Note: Similar complaint `{complaint.potential_duplicate_of}` was flagged by AI duplicate detection.")

    if st.session_state.get("last_created_ticket"):
        st.markdown("### Latest Submitted Ticket Details")
        render_ticket_detail_panel(db, user, st.session_state["last_created_ticket"], key_prefix="just_sub")


def render_ask_ai(db: Session, user: User) -> None:
    """Multilingual AI Student Assistant using Knowledge Base + live ticket lookup."""
    st.markdown(f"## {t('ask_ai', 'Ask AI Student Assistant')}")
    st.caption("Ask about attendance, exam fee issues, ticket status (mention EDU-2026-...), hostel, or transport in any of the 7 languages.")

    if "ai_chat_history" not in st.session_state:
        st.session_state["ai_chat_history"] = []

    q1, q2, q3 = st.columns(3)
    quick_q = None
    if q1.button("How can I report an attendance issue?", use_container_width=True):
        quick_q = "How can I report an attendance issue?"
    if q2.button("Where should I report a fee payment issue?", use_container_width=True):
        quick_q = "Where should I report a fee payment issue?"
    if q3.button("How do I track my complaint?", use_container_width=True):
        quick_q = "How do I track my complaint?"

    user_q = st.chat_input("Ask EduMate AI Assistant...")
    final_q = quick_q or user_q
    if final_q:
        res = answer_student_query(query=final_q, user_id=user.id, language=current_lang(), db=db)
        db.commit()
        st.session_state["ai_chat_history"].append({"q": final_q, "res": res})

    for item in reversed(st.session_state["ai_chat_history"][-10:]):
        with st.container(border=True):
            st.markdown(f"**You:** {item['q']}")
            r = item["res"]
            st.markdown(f"**EduMate AI:** {r['reply']}")
            if not r.get("translation_available", True) and current_lang() != "en":
                st.caption("Translation service is not configured for full dynamic conversion; showing curated KB / English fallback.")
            if r.get("recommended_department"):
                st.caption(f"Recommended Department: **{r['recommended_department']}**")
            if r.get("suggested_articles"):
                with st.expander("Related Knowledge Base Articles"):
                    for a in r["suggested_articles"]:
                        st.write(f"- **{a.get('title')}** ({a.get('category')}): {a.get('snippet', '')}")


def render_knowledge_base(db: Session, user: User) -> None:
    """Searchable 7-language Knowledge Base."""
    st.markdown(f"## {t('knowledge_base', 'Knowledge Base')}")
    lang = current_lang()
    articles = db.query(KnowledgeBaseArticle).order_by(KnowledgeBaseArticle.category.asc()).all()
    cats = ["All Categories"] + sorted({a.category for a in articles})

    s1, s2 = st.columns([2, 1])
    q_text = s1.text_input("Search FAQs & Guides", placeholder="Search attendance, exam, hostel, scholarship...")
    sel_cat = s2.selectbox("Category", cats)

    for a in articles:
        if sel_cat != "All Categories" and a.category != sel_cat:
            continue
        title = getattr(a, f"title_{lang}", None) or a.title_en
        content = getattr(a, f"content_{lang}", None) or a.content_en
        if q_text.strip():
            sq = q_text.strip().lower()
            hay = f"{title} {content} {a.title_en} {a.content_en} {a.tags or ''}".lower()
            if sq not in hay:
                continue
        with st.expander(f"[{a.category}] {title} — ({a.department_name})", expanded=False):
            st.write(content)
            c1, c2 = st.columns([3, 1])
            c1.caption(f"Tags: {a.tags or '-'} | Helpful votes: {a.helpful_count}")
            if c2.button("Helpful 👍", key=f"kb_help_{a.id}"):
                a.helpful_count += 1
                db.commit()
                st.rerun()


def render_student_feedback(db: Session, user: User) -> None:
    """Student Feedback submission for resolved/closed complaints with duplicate guard."""
    st.markdown(f"## {t('feedback', 'Resolution Feedback')}")
    eligible = (
        db.query(Complaint)
        .filter(Complaint.student_id == user.id, Complaint.status.in_(["Resolved", "Closed"]))
        .order_by(Complaint.updated_at.desc())
        .all()
    )
    unreviewed = [c for c in eligible if c.feedback is None]

    if not eligible:
        st.info("You can submit feedback once at least one of your complaints reaches Resolved or Closed status.")
        return

    if unreviewed:
        st.markdown("### Submit Feedback for Resolved Ticket")
        with st.form("student_feedback_form"):
            ticket_map = {c.ticket_id: c for c in unreviewed}
            sel_tid = st.selectbox("Select Resolved Complaint", list(ticket_map.keys()), format_func=lambda tid: f"{tid} — {ticket_map[tid].title}")
            f1, f2 = st.columns(2)
            rating = f1.slider("Overall Resolution Rating (1-5 Stars)", min_value=1, max_value=5, value=5)
            dept_rating = f2.slider("Department Support Rating (1-5 Stars)", min_value=1, max_value=5, value=5)
            satisfied = st.checkbox("My issue was resolved satisfactorily", value=True)
            comment = st.text_area("Additional Comments (Optional)")
            if st.form_submit_button("Submit Feedback", type="primary"):
                comp = ticket_map[sel_tid]
                existing = db.query(Feedback).filter(Feedback.complaint_id == comp.id).first()
                if existing:
                    st.error("Feedback has already been submitted for this ticket.")
                else:
                    db.add(
                        Feedback(
                            complaint_id=comp.id,
                            student_id=user.id,
                            department_id=comp.department_id,
                            rating=rating,
                            department_rating=dept_rating,
                            resolution_satisfied=satisfied,
                            comment=comment.strip() or None,
                        )
                    )
                    db.commit()
                    st.success(f"Thank you! Feedback recorded for `{comp.ticket_id}`.")
                    st.rerun()
    else:
        st.success("You have submitted feedback for all of your resolved complaints.")

    st.markdown("### Your Submitted Feedback")
    reviewed = [c for c in eligible if c.feedback is not None]
    if reviewed:
        rows = [
            {
                "Ticket ID": c.ticket_id,
                "Title": c.title,
                "Overall Rating": f"{c.feedback.rating} / 5",
                "Department Rating": f"{c.feedback.department_rating} / 5",
                "Satisfied?": "Yes" if c.feedback.resolution_satisfied else "No",
                "Comment": c.feedback.comment or "-",
                "Submitted At": format_dt(c.feedback.created_at),
            }
            for c in reviewed
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)
