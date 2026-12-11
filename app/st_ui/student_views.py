"""Student Streamlit views: Dashboard (StudyPortal-inspired 2-col layout), Requests, Submit+Voice, AI, KB, Feedback."""

from __future__ import annotations

import html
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
    Notification,
    User,
)
from app.st_ui.shared_views import render_ticket_detail_panel
from app.st_ui.theme import (
    LANG_CODES,
    LANG_LABELS,
    _render_raw_html,
    current_lang,
    format_dt,
    greeting_phrase,
    render_accent_category_card,
    render_dark_highlight_card,
    render_hero_banner,
    render_pastel_kpi_card,
    render_rail_item_card,
    render_tickets_html_table,
    t,
)
from app.workflows import submit_complaint_workflow


def render_student_dashboard(db: Session, user: User) -> None:
    """Student Dashboard combining EduMate Navy/Royal/Purple branding with StudyPortal-inspired layout."""
    my_tickets = (
        db.query(Complaint)
        .filter(Complaint.student_id == user.id)
        .order_by(Complaint.created_at.desc())
        .all()
    )
    total_cnt = len(my_tickets)
    resolved_cnt = sum(1 for c in my_tickets if c.status in ("Resolved", "Closed"))
    pending_cnt = total_cnt - resolved_cnt
    res_rate = round(100 * resolved_cnt / total_cnt) if total_cnt else 0
    first_name = (user.full_name or "Student").split()[0]

    render_hero_banner(
        title=f"{greeting_phrase()}, {first_name}! Ready to resolve your campus support needs?",
        subtitle=f"You currently have {pending_cnt} active ticket(s) and {resolved_cnt} resolved ticket(s). Submit support requests in 7 languages — AI Smart Triage routes them instantly.",
        eyebrow=f"Welcome back, {first_name} • Student Support Portal",
    )

    # Top Search & Quick Navigation Bar
    s1, s2, s3 = st.columns([3.2, 1.35, 1.35])
    dash_query = s1.text_input(
        "Quick Search",
        placeholder="Search tickets, departments, KB articles, or campus locations...",
        label_visibility="collapsed",
        key="student_dash_search",
    )
    if s2.button("+ Submit Complaint", type="primary", use_container_width=True, key="sd_cta_submit"):
        st.session_state["nav_page"] = "submit_complaint"
        st.rerun()
    if s3.button("Track My Requests", use_container_width=True, key="sd_cta_track"):
        if dash_query.strip():
            st.session_state["sreq_prefill_search"] = dash_query.strip()
        st.session_state["nav_page"] = "my_requests"
        st.rerun()

    # Main 2-Column Asymmetric Body (68% primary workspace | 32% right SLA/alerts rail)
    main_col, rail_col = st.columns([2.15, 1.0], gap="large")

    with main_col:
        # 2x2 Color-Accented Support Category Grid (real per-category DB counts & resolution progress)
        sec_l, sec_r = st.columns([3.2, 1.1])
        with sec_l:
            st.markdown("### Support Categories & Quick Filing")
        with sec_r:
            if st.button("View All ->", key="sd_view_all_cats", use_container_width=True):
                st.session_state["nav_page"] = "submit_complaint"
                st.rerun()

        cat_specs = [
            ("Academics", "Academics & Attendance", "Academic Department", "#2563eb", "Coursework, attendance updates, and schedules."),
            ("Examination and Results", "Examination & Results", "Examination Cell", "#f59e0b", "Hall tickets, revaluation, and exam fee issues."),
            ("Hostel", "Hostel & Mess Services", "Hostel & Mess Admin", "#10b981", "Room maintenance, mess feedback, and gate passes."),
            ("Technical Support", "IT & Technical Support", "IT Helpdesk", "#7c3aed", "Campus Wi-Fi, ERP login, and LMS portal fixes."),
        ]

        for r_idx in (0, 2):
            c_pair = st.columns(2)
            for col, (cat_key, title, dept_lbl, color, sub) in zip(c_pair, cat_specs[r_idx : r_idx + 2]):
                cat_tickets = [c for c in my_tickets if c.category == cat_key or (cat_key == "Academics" and c.category == "Attendance")]
                cat_total = len(cat_tickets)
                cat_done = sum(1 for c in cat_tickets if c.status in ("Resolved", "Closed"))
                cat_pct = round(100 * cat_done / cat_total) if cat_total else 0
                with col:
                    render_accent_category_card(
                        title=title,
                        subtitle=f"{dept_lbl} • {sub}",
                        badge_text=f"{cat_total} Ticket{'s' if cat_total != 1 else ''}",
                        accent_color=color,
                        progress_pct=cat_pct,
                        footer_left=f"{cat_done}/{cat_total} resolved" if cat_total else "No active tickets",
                        footer_right="File Ticket ->",
                    )
                    if st.button(f"Report {title.split('&')[0].strip()}", key=f"sd_svc_{cat_key}", use_container_width=True):
                        st.session_state["submit_cat"] = cat_key
                        st.session_state["nav_page"] = "submit_complaint"
                        st.rerun()

        # Pastel Activity KPI Row
        st.markdown("### Your Support Activity")
        k1, k2, k3 = st.columns(3)
        with k1:
            render_pastel_kpi_card(t("total_complaints", "Total Requests"), total_cnt, variant="sky", icon="🗂️")
        with k2:
            render_pastel_kpi_card(t("pending_complaints", "In Progress"), pending_cnt, variant="lavender", icon="🕒")
        with k3:
            render_pastel_kpi_card(t("resolved_complaints", "Resolved"), resolved_cnt, variant="mint", icon="✅")

        # Recent Requests Table + Inspector
        rq_l, rq_r = st.columns([3.2, 1.1])
        with rq_l:
            st.markdown("### Recent Complaints")
        with rq_r:
            if st.button("View All ->", use_container_width=True, key="sd_view_all_req"):
                st.session_state["nav_page"] = "my_requests"
                st.rerun()

        shown_tickets = my_tickets
        if dash_query.strip():
            sq = dash_query.strip().lower()
            shown_tickets = [
                c for c in my_tickets
                if sq in c.ticket_id.lower() or sq in c.title.lower() or sq in c.category.lower()
            ]

        if not shown_tickets:
            st.info("No matching complaints yet. Click '+ Submit Complaint' to create your first support ticket.")
        else:
            render_tickets_html_table(shown_tickets[:6], show_department=True, show_reporter=False)
            sel = st.selectbox(
                "Track / Inspect a Recent Ticket",
                [c.ticket_id for c in shown_tickets[:15]],
                key="student_dash_inspect",
            )
            if sel:
                render_ticket_detail_panel(db, user, sel, key_prefix="sdash")

    with rail_col:
        # Right Rail Card 1: Upcoming SLA Deadlines & Notifications (real DB data)
        st.markdown("### Pending Deadlines & Alerts")
        active_open = [c for c in my_tickets if c.status not in ("Resolved", "Closed")][:3]
        if active_open:
            for tc in active_open:
                is_hi = tc.priority == "High" or tc.status == "Escalated"
                render_rail_item_card(
                    title=f"{tc.ticket_id}: {(tc.title or '')[:40]}",
                    meta=f"{tc.status} • Due {format_dt(tc.sla_deadline_at)}",
                    badge_bg="#fee2e2" if is_hi else "#eff6ff",
                    badge_fg="#b91c1c" if is_hi else "#1d4ed8",
                    icon="🚨" if is_hi else "🕒",
                )
        else:
            render_rail_item_card(
                title="All Caught Up!",
                meta="No pending complaint deadlines right now.",
                badge_bg="#ecfdf5",
                badge_fg="#15803d",
                icon="✅",
            )

        if st.button("+ New Support Request", use_container_width=True, key="sd_rail_new"):
            st.session_state["nav_page"] = "submit_complaint"
            st.rerun()

        # Right Rail Card 2: Dark Navy Real Resolution Rate Card
        unread_notifs = (
            db.query(Notification)
            .filter(Notification.user_id == user.id, Notification.is_read.is_(False))
            .count()
        )
        render_dark_highlight_card(
            eyebrow="Support Resolution Rate",
            big_value=f"{res_rate}%",
            subtext=f"{resolved_cnt} of {total_cnt} submitted ticket(s) resolved • {unread_notifs} unread notification(s).",
        )

        # Right Rail Card 3: Quick Tools (KB, AI Assistant, Campus Navigation)
        st.markdown("### Campus & AI Shortcuts")
        lang = current_lang()
        top_kb = (
            db.query(KnowledgeBaseArticle)
            .order_by(KnowledgeBaseArticle.helpful_count.desc(), KnowledgeBaseArticle.id.asc())
            .limit(3)
            .all()
        )
        kb_rows_html = ""
        for a in top_kb:
            a_title = getattr(a, f"title_{lang}", None) or a.title_en
            kb_rows_html += f'<div class="edu-kb-row"><span>{html.escape(a_title)}</span><span style="color:#94a3b8;">&rsaquo;</span></div>'
        _render_raw_html(
            f"""
            <div class="edu-kb-card">
                <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
                    <span style="background:#ecfdf5;color:#047857;padding:4px 8px;border-radius:8px;">📖</span>
                    <strong style="color:#0b1736;font-size:0.98rem;">Knowledge Base</strong>
                </div>
                {kb_rows_html or '<div class="edu-kb-row">No Knowledge Base articles seeded yet.</div>'}
            </div>
            """
        )
        b_kb, b_nav = st.columns(2)
        if b_kb.button("Browse KB", key="sd_bot_kb_all", use_container_width=True):
            st.session_state["nav_page"] = "knowledge_base"
            st.rerun()
        if b_nav.button("Campus Map", key="sd_bot_map", use_container_width=True):
            st.session_state["nav_page"] = "campus_nav"
            st.rerun()
        if st.button("Ask EduMate AI Assistant", type="primary", key="sd_bot_ask_ai", use_container_width=True):
            st.session_state["nav_page"] = "ask_ai"
            st.rerun()


def render_student_requests(db: Session, user: User) -> None:
    """Student My Requests with search, category/priority/status filters, styled table, and full ticket inspector."""
    st.markdown(f"## {t('my_requests', 'My Requests')}")
    my_tickets = (
        db.query(Complaint)
        .filter(Complaint.student_id == user.id)
        .order_by(Complaint.created_at.desc())
        .all()
    )

    prefill_q = st.session_state.pop("sreq_prefill_search", "")
    f1, f2, f3, f4 = st.columns([2, 1, 1, 1])
    search_q = f1.text_input("Search Ticket ID or Title", value=prefill_q, placeholder="EDU-2026-...")
    cat_opt = f2.selectbox("Category", ["All"] + list(CATEGORY_TO_DEPARTMENT.keys()))
    prio_opt = f3.selectbox("Priority", ["All", "High", "Medium", "Low"])
    st_opt = f4.selectbox("Status", ["All", "Submitted", "Assigned", "In Progress", "Escalated", "Resolved", "Closed"])

    filtered = my_tickets
    if search_q.strip():
        sq = search_q.strip().lower()
        filtered = [c for c in filtered if sq in c.ticket_id.lower() or sq in c.title.lower() or sq in c.category.lower()]
    if cat_opt != "All":
        filtered = [c for c in filtered if c.category == cat_opt]
    if prio_opt != "All":
        filtered = [c for c in filtered if c.priority == prio_opt]
    if st_opt != "All":
        filtered = [c for c in filtered if c.status == st_opt]

    if not filtered:
        st.info("No matching complaints found.")
        return

    render_tickets_html_table(filtered, show_department=True, show_reporter=False)
    sel = st.selectbox(
        "Select Ticket to View Details & Timeline",
        [c.ticket_id for c in filtered],
        key="student_req_inspect",
    )
    if sel:
        render_ticket_detail_panel(db, user, sel, key_prefix="sreq")


def render_submit_complaint(db: Session, user: User) -> None:
    """
    Complaint Submission page with:
    - Standard typed Complaint Title & Detailed Description across 7 languages
    - Live AI Triage Preview (Category, Sentiment, Urgency, Priority, Department, Duplicate check)
    - Optional Multi-file Attachments (PDF, JPG, JPEG, PNG, DOCX/DOC/TXT) stored in PostgreSQL LargeBinary + disk
    """
    st.markdown(f"## {t('submit_complaint', 'Submit Complaint')}")
    st.caption("Describe your issue below. AI Smart Triage automatically prioritizes and routes it to the right department.")

    if "submit_title" not in st.session_state:
        st.session_state["submit_title"] = ""
    if "submit_desc" not in st.session_state:
        st.session_state["submit_desc"] = ""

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

    c1, c2, c3 = st.columns(3)
    if st.session_state.get("submit_cat") not in categories:
        st.session_state["submit_cat"] = categories[0]
    sel_cat = c1.selectbox("Category (Optional Override)", categories, key="submit_cat")
    sel_prio = c2.selectbox("Priority (Optional Override)", priorities, key="submit_prio")
    sel_dept = c3.selectbox(
        "Department (Optional Override)",
        dept_options,
        format_func=lambda did: dept_labels.get(did, "Auto Route"),
        key="submit_dept",
    )
    is_anon = st.checkbox("Submit Anonymously (Protects student identity on sensitive concerns)", key="submit_anon")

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

    dup_candidates: list[dict[str, Any]] = []
    if len((description or "").strip()) >= 5:
        dup_candidates = triage_engine.find_duplicate_candidates(
            text=f"{title or ''} {description}".strip(),
            db=db,
            category=None if sel_cat == "Auto Detect (Recommended)" else sel_cat,
            department_id=None if not sel_dept else sel_dept,
            viewer_user_id=user.id,
            viewer_role=user.role,
            limit=3,
        )

    if dup_candidates:
        st.warning(
            "Possible Duplicate Complaint Detected — Please review your matching open/recent complaint(s) below before submitting."
        )
        for cand in dup_candidates:
            with st.container(border=True):
                dc1, dc2 = st.columns([3, 1])
                dc1.markdown(
                    f"**`{cand['ticket_id']}` — {cand['title']}**  \n"
                    f"Category: **{cand['category']}** | Department: **{cand['department']}** | "
                    f"Status: **{cand['status']}** | Similarity: **{round(cand['similarity_score'] * 100)}%**  \n"
                    f"{cand['description']}"
                )
                if dc2.button(
                    f"View Existing Complaint",
                    key=f"view_dup_{cand['ticket_id']}",
                    use_container_width=True,
                ):
                    st.session_state["submit_view_dup_ticket"] = cand["ticket_id"]
        st.caption(
            "You can still click 'Submit Complaint' below to file a separate ticket if your concern is different or requires independent follow-up."
        )

    if st.session_state.get("submit_view_dup_ticket"):
        view_tid = st.session_state["submit_view_dup_ticket"]
        owned_dup = db.query(Complaint).filter(Complaint.ticket_id == view_tid, Complaint.student_id == user.id).first()
        if owned_dup:
            with st.container(border=True):
                vc1, vc2 = st.columns([4, 1])
                vc1.markdown(f"#### Existing Complaint Preview: `{view_tid}`")
                if vc2.button("Close Preview", key="close_dup_preview_btn", use_container_width=True):
                    st.session_state.pop("submit_view_dup_ticket", None)
                    st.rerun()
                render_ticket_detail_panel(db, user, view_tid, key_prefix="submit_dup_view")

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
                student_id=user.id,
                viewer_role=user.role,
                requested_department_id=None if not sel_dept else sel_dept,
            )
            with st.container(border=True):
                st.markdown("#### AI Smart Triage Preview")
                p1, p2, p3, p4 = st.columns(4)
                p1.metric("Predicted Category", preview["final_category"])
                p2.metric("Priority", preview["final_priority"])
                p3.metric("Recommended Dept", preview["predicted_department"])
                p4.metric("Sentiment", preview["sentiment"])
                if preview.get("duplicate_ticket_id"):
                    st.info(
                        f"Similar existing ticket detected: `{preview['duplicate_ticket_id']}` "
                        f"({round((preview.get('duplicate_score') or 0) * 100)}% similarity)"
                    )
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
            submission_channel="web",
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
