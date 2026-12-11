"""Shared Streamlit views: Ticket Inspector, AI Triage, Escalations, Notifications, Campus Nav, Profile."""

from __future__ import annotations

import base64
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy import func
from sqlalchemy.orm import Session

from app.ai_triage import sync_benchmark_to_db
from app.auth import hash_password, verify_password, validate_password_strength
from app.campus_nav import CAMPUS_CATEGORIES, find_campus_route, get_campus_config
from app.config import settings
from app.models import (
    AIClassificationRecord,
    Assignment,
    Attachment,
    CampusLocation,
    CampusPath,
    Complaint,
    ComplaintStatusHistory,
    Department,
    EscalationRecord,
    Notification,
    SystemSetting,
    User,
)
from app.multilingual import LANGUAGE_META, SUPPORTED_LANGUAGES, translate_text
from app.st_ui.theme import (
    LANG_CODES,
    LANG_LABELS,
    current_lang,
    format_dt,
    priority_label,
    render_meta_card,
    render_stat_card,
    status_label,
    t,
)
from app.workflows import create_notification, review_duplicate_complaint, run_auto_escalation_check

STATUS_OPTIONS = ["Submitted", "Assigned", "In Progress", "Escalated", "Resolved", "Closed"]
PRIORITY_OPTIONS = ["High", "Medium", "Low"]


def _get_attachment_bytes(att: Attachment) -> bytes | None:
    if att.file_data is not None:
        return bytes(att.file_data)
    disk_path = settings.UPLOAD_DIR / att.stored_filename
    if disk_path.exists():
        return disk_path.read_bytes()
    return None


def _get_campus_map_image_bytes(db: Session, map_url: str | None) -> bytes | None:
    row = db.query(SystemSetting).filter(SystemSetting.key == "campus_map_image_b64").first()
    if row and row.value:
        try:
            return base64.b64decode(row.value)
        except Exception:
            pass
    if map_url and map_url.startswith("/static/uploads/"):
        fname = map_url.replace("/static/uploads/", "")
        fpath = settings.UPLOAD_DIR / fname
        if fpath.exists():
            return fpath.read_bytes()
    return None


def render_ticket_detail_panel(db: Session, user: User, ticket_id: str, key_prefix: str = "detail") -> None:
    """Render full RBAC-protected complaint details, attachments, timeline, translation, and Staff/Admin actions."""
    c = db.query(Complaint).filter(Complaint.ticket_id == ticket_id).first()
    if not c:
        st.warning("Selected ticket was not found.")
        return

    # Strict RBAC
    if user.role == "student" and c.student_id != user.id:
        st.error("Access denied. You can only view your own complaints.")
        return
    if user.role == "staff":
        staff_dept = user.staff_profile.department_id if user.staff_profile else None
        if c.department_id != staff_dept:
            st.error("Access denied. This complaint belongs to another department.")
            return

    latest_assign = (
        db.query(Assignment)
        .filter(Assignment.complaint_id == c.id)
        .order_by(Assignment.assigned_at.desc())
        .first()
    )
    ai_rec = (
        db.query(AIClassificationRecord)
        .filter(AIClassificationRecord.complaint_id == c.id)
        .order_by(AIClassificationRecord.created_at.desc())
        .first()
    )

    if c.is_anonymous and user.role != "admin":
        reporter_label = "Anonymous Student (Identity Protected)"
    elif c.is_anonymous and user.role == "admin":
        reporter_label = "Anonymous Student (Confidential — Admin Restricted)"
    else:
        reporter_label = f"{c.student.full_name} ({c.student.email})" if c.student else "Student"

    with st.container(border=True):
        h1, h2 = st.columns([3, 1])
        with h1:
            st.markdown(f"### `{c.ticket_id}` — {c.title}")
            st.caption(
                f"Category: **{c.category}** | Department: **{c.department.name if c.department else 'Unassigned'}** "
                f"| Reporter: **{reporter_label}** | Channel: `{c.submission_channel}`"
            )
        with h2:
            st.markdown(
                f"**{t('status', 'Status')}:** `{status_label(c.status)}`  \n"
                f"**{t('priority', 'Priority')}:** `{priority_label(c.priority)}`  \n"
                f"**Sentiment:** `{c.sentiment}`"
            )

        st.markdown("**Original Description** (`" + c.original_language.upper() + "`)")
        st.info(c.description)

        if c.translated_description_en and c.original_language != "en":
            st.markdown("**Saved English Translation (for Staff Triage)**")
            st.write(c.translated_description_en)

        # On-demand multilingual translation
        with st.expander("Translate Complaint On Demand (7 Languages)", expanded=False):
            t_col1, t_col2 = st.columns([2, 1])
            with t_col1:
                tr_lang = st.selectbox(
                    "Target Language",
                    LANG_CODES,
                    index=LANG_CODES.index(current_lang()) if current_lang() in LANG_CODES else 0,
                    format_func=lambda code: LANG_LABELS.get(code, code),
                    key=f"{key_prefix}_tr_lang_{c.ticket_id}",
                )
            with t_col2:
                do_tr = st.button("Translate Now", key=f"{key_prefix}_tr_btn_{c.ticket_id}", use_container_width=True)
            if do_tr:
                tr_title = translate_text(c.title, tr_lang, source_lang=c.original_language, db=db)
                tr_desc = translate_text(c.description, tr_lang, source_lang=c.original_language, db=db)
                db.commit()
                if not tr_desc.get("translation_available", False):
                    st.warning(tr_desc.get("notice") or "Translation unavailable without an external API key for this text.")
                st.write(f"**Translated Title ({LANG_LABELS.get(tr_lang, tr_lang)}):** {tr_title['translated_text']}")
                st.write(f"**Translated Description:** {tr_desc['translated_text']}")
                st.caption(f"Provider: {tr_desc.get('provider', 'none')}")

        # AI Triage + SLA details (2x2 non-truncating grid)
        m1, m2 = st.columns(2)
        with m1:
            render_meta_card("SLA Deadline", format_dt(c.sla_deadline_at))
            render_meta_card("Urgency Score", f"{round((c.urgency_score or 0.5) * 100)}%")
        with m2:
            render_meta_card("Expected Resolution", format_dt(c.expected_resolution_at))
            render_meta_card("Assignment Group", latest_assign.assignment_group if latest_assign else "Support Queue")

        if c.is_flagged_human_review:
            st.warning("Human Review Flag: Sentiment/urgency threshold triggered human escalation review.")
        if c.potential_duplicate_of:
            dup_ref = db.query(Complaint).filter(Complaint.ticket_id == c.potential_duplicate_of).first()
            can_see_ref = bool(dup_ref and (user.role in ("staff", "admin") or dup_ref.student_id == user.id))
            if can_see_ref and dup_ref:
                ref_dept = dup_ref.department.name if dup_ref.department else "Unassigned"
                st.info(
                    f"Potential Duplicate Alert: Similar to `{dup_ref.ticket_id}` ({dup_ref.category} • {ref_dept} • "
                    f"Status: {dup_ref.status} • Similarity {round((c.similarity_score or 0) * 100)}%)."
                )
            else:
                st.info(
                    f"Potential Duplicate Alert: Similar to `{c.potential_duplicate_of}` "
                    f"(similarity {round((c.similarity_score or 0) * 100)}%)."
                )

            if user.role in ("staff", "admin"):
                with st.container(border=True):
                    ver_label = (
                        "Confirmed by reviewer"
                        if (ai_rec and ai_rec.verified_accurate is True)
                        else "Pending staff/admin review"
                    )
                    st.markdown(f"**Suspected Duplicate Review** (`{ver_label}`)")
                    if dup_ref:
                        st.caption(
                            f"Linked Complaint `{dup_ref.ticket_id}` — \"{dup_ref.title}\" "
                            f"({dup_ref.category} • {dup_ref.status})"
                        )
                    dup_note = st.text_input(
                        "Duplicate Review Note (Optional)",
                        key=f"{key_prefix}_dup_note_{c.ticket_id}",
                        placeholder="e.g., Confirmed same portal outage / Distinct billing term",
                    )
                    dr1, dr2 = st.columns(2)
                    if dr1.button(
                        "Confirm Duplicate Reference",
                        key=f"{key_prefix}_dup_confirm_{c.ticket_id}",
                        use_container_width=True,
                    ):
                        res_dup = review_duplicate_complaint(db, c.ticket_id, user, "confirm", note=dup_note)
                        if res_dup["ok"]:
                            db.commit()
                            st.success(res_dup["message"])
                            st.rerun()
                        else:
                            st.error(res_dup["error"])
                    if dr2.button(
                        "Dismiss as Separate Issue",
                        key=f"{key_prefix}_dup_dismiss_{c.ticket_id}",
                        use_container_width=True,
                    ):
                        res_dup = review_duplicate_complaint(db, c.ticket_id, user, "dismiss", note=dup_note)
                        if res_dup["ok"]:
                            db.commit()
                            st.success(res_dup["message"])
                            st.rerun()
                        else:
                            st.error(res_dup["error"])
                    st.caption("Both original complaint records and status histories are always preserved (never merged).")
        if ai_rec:
            st.caption(
                f"AI Triage Record: Model `{ai_rec.model_used}` | Confidence {round(ai_rec.confidence_score * 100)}% | "
                f"Latency {ai_rec.classification_time_ms} ms | {ai_rec.explanation or ''}"
            )

        # Attachments (persistent DB BLOB + disk fallback)
        atts = sorted(c.attachments or [], key=lambda a: a.id)
        st.markdown(f"**Attachments ({len(atts)})**")
        if not atts:
            st.caption("No attachments uploaded for this complaint.")
        else:
            for att in atts:
                raw = _get_attachment_bytes(att)
                ac1, ac2 = st.columns([3, 1])
                with ac1:
                    size_kb = max(1, round((att.file_size or 0) / 1024))
                    st.write(f"- `{att.original_filename}` ({size_kb} KB, `{att.content_type or 'file'}`)")
                    if raw and (att.content_type or "").startswith("image/"):
                        try:
                            st.image(raw, caption=att.original_filename, width=260)
                        except Exception:
                            st.caption("Image preview unavailable (unreadable image format).")
                with ac2:
                    if raw is not None:
                        st.download_button(
                            "Download",
                            data=raw,
                            file_name=att.original_filename,
                            mime=att.content_type or "application/octet-stream",
                            key=f"{key_prefix}_dl_{c.ticket_id}_{att.id}",
                            use_container_width=True,
                        )
                    else:
                        st.caption("File unavailable")

        # Timeline
        with st.expander("Complaint Status Timeline", expanded=True):
            history = sorted(c.status_history or [], key=lambda h: h.created_at or datetime.min.replace(tzinfo=timezone.utc))
            for h in history:
                if user.role == "student" and not h.is_public:
                    continue
                who = h.changed_by.full_name if h.changed_by else "EduMate Workflow"
                st.write(
                    f"- **{format_dt(h.created_at)}** | `{h.old_status or '-'}` -> **`{h.new_status}`** "
                    f"by *{who}*: {h.note or ''}"
                )

        # Staff & Admin actions
        if user.role in ("staff", "admin"):
            st.divider()
            st.markdown("#### Staff / Admin Action Panel")
            act_c1, act_c2 = st.columns([1, 2])
            with act_c1:
                if st.button("Accept Assignment", key=f"{key_prefix}_accept_{c.ticket_id}", use_container_width=True):
                    if latest_assign:
                        latest_assign.accepted_by_staff = True
                        latest_assign.staff_id = user.id
                    if c.status in ("Submitted", "Assigned"):
                        old = c.status
                        c.status = "In Progress"
                        db.add(
                            ComplaintStatusHistory(
                                complaint_id=c.id,
                                old_status=old,
                                new_status="In Progress",
                                changed_by_user_id=user.id,
                                note=f"Assignment accepted by {user.full_name}.",
                                is_public=True,
                            )
                        )
                        create_notification(
                            db,
                            user_id=c.student_id,
                            complaint_id=c.id,
                            title=f"Ticket In Progress: {c.ticket_id}",
                            message=f"{user.full_name} has accepted your ticket and begun working on it.",
                            notification_type="info",
                        )
                    db.commit()
                    st.success("Assignment accepted.")
                    st.rerun()

            with st.form(key=f"{key_prefix}_update_form_{c.ticket_id}"):
                u1, u2 = st.columns(2)
                new_status = u1.selectbox(
                    "Update Status",
                    STATUS_OPTIONS,
                    index=STATUS_OPTIONS.index(c.status) if c.status in STATUS_OPTIONS else 0,
                )
                new_prio = u2.selectbox(
                    "Update Priority",
                    PRIORITY_OPTIONS,
                    index=PRIORITY_OPTIONS.index(c.priority) if c.priority in PRIORITY_OPTIONS else 1,
                )
                note = st.text_area("Resolution / Progress Note (visible to student)", placeholder="Add update or resolution details...")
                if st.form_submit_button("Save Status & Note", type="primary"):
                    old_status = c.status
                    c.status = new_status
                    c.priority = new_prio
                    c.updated_at = datetime.now(timezone.utc)
                    if new_status == "Resolved" and not c.resolved_at:
                        c.resolved_at = datetime.now(timezone.utc)
                        for esc in c.escalations:
                            esc.resolved_after_escalation = True
                    db.add(
                        ComplaintStatusHistory(
                            complaint_id=c.id,
                            old_status=old_status,
                            new_status=new_status,
                            changed_by_user_id=user.id,
                            note=note.strip() or f"Status changed from {old_status} to {new_status}.",
                            is_public=True,
                        )
                    )
                    ntype = "success" if new_status in ("Resolved", "Closed") else ("warning" if new_status == "Escalated" else "info")
                    create_notification(
                        db,
                        user_id=c.student_id,
                        complaint_id=c.id,
                        title=f"Ticket {new_status}: {c.ticket_id}",
                        message=f"Status updated to '{new_status}'." + (f" Staff note: {note.strip()}" if note.strip() else ""),
                        notification_type=ntype,
                    )
                    db.commit()
                    st.success(f"Updated {c.ticket_id} to {new_status}.")
                    st.rerun()

            # Manual Escalation
            with st.expander("Manual Escalate / ServiceNow Integration Payload", expanded=False):
                esc_reason = st.text_input("Escalation Reason", value="Escalated for urgent supervisory attention.", key=f"{key_prefix}_escr_{c.ticket_id}")
                if st.button("Escalate Ticket", key=f"{key_prefix}_esc_btn_{c.ticket_id}"):
                    old_st = c.status
                    c.status = "Escalated"
                    c.priority = "High"
                    c.updated_at = datetime.now(timezone.utc)
                    db.add(
                        EscalationRecord(
                            complaint_id=c.id,
                            from_department_id=c.department_id,
                            escalated_by=user.full_name,
                            reason=esc_reason.strip() or "Manual escalation",
                            escalation_level=(len(c.escalations) + 1),
                            is_auto_escalated=False,
                        )
                    )
                    db.add(
                        ComplaintStatusHistory(
                            complaint_id=c.id,
                            old_status=old_st,
                            new_status="Escalated",
                            changed_by_user_id=user.id,
                            note=f"Manually escalated by {user.full_name}: {esc_reason}",
                            is_public=True,
                        )
                    )
                    create_notification(
                        db,
                        user_id=c.student_id,
                        complaint_id=c.id,
                        title=f"Ticket Escalated: {c.ticket_id}",
                        message=f"Your complaint was escalated for priority review. Reason: {esc_reason}",
                        notification_type="warning",
                    )
                    db.commit()
                    st.warning("Ticket escalated.")
                    st.rerun()

                st.caption("ServiceNow Incident Mapping Preview (Integration-Ready Schema; live sync disabled unless SERVICENOW_* secrets are configured):")
                st.json({
                    "short_description": f"[{c.ticket_id}] {c.title}",
                    "description": c.translated_description_en or c.description,
                    "category": c.category,
                    "urgency": "1 - High" if c.priority == "High" else ("2 - Medium" if c.priority == "Medium" else "3 - Low"),
                    "assignment_group": c.department.assignment_group if c.department else "Support Desk",
                    "u_edumate_ticket_id": c.ticket_id,
                    "u_original_language": c.original_language,
                    "u_sentiment": c.sentiment,
                })


def render_ai_triage_view(db: Session, user: User) -> None:
    """AI Smart Triage Dashboard (real DB metrics + verified benchmark only)."""
    st.markdown(f"## {t('ai_triage', 'AI Smart Triage Analytics')}")
    benchmark = sync_benchmark_to_db(db)
    db.commit()

    records = db.query(AIClassificationRecord).order_by(AIClassificationRecord.created_at.desc()).all()
    total_analyzed = len(records)
    avg_ms = round(sum(r.classification_time_ms for r in records) / total_analyzed, 2) if total_analyzed else 0.0
    total_complaints = db.query(Complaint).count()
    routed_count = db.query(Complaint).filter(Complaint.department_id.isnot(None)).count()
    routing_rate = round(100.0 * routed_count / total_complaints, 1) if total_complaints else 0.0

    c1, c2, c3, c4 = st.columns(4)
    with c1:
        render_stat_card("Total Analyzed", total_analyzed, "#0b1736", "Real DB AI triage records")
    with c2:
        render_stat_card(
            "Verified Benchmark Accuracy",
            f"{benchmark.accuracy_pct}%",
            "#2563eb",
            f"{benchmark.correct_predictions}/{benchmark.total_test_samples} verified test cases ({benchmark.model_name})",
        )
    with c3:
        render_stat_card("Avg Classification Time", f"{avg_ms} ms", "#0ea5e9", "Live average per ticket")
    with c4:
        render_stat_card("Routing Success Rate", f"{routing_rate}%", "#16a34a", f"{routed_count}/{total_complaints} routed to dept")

    cat_rows = db.query(Complaint.category, func.count(Complaint.id)).group_by(Complaint.category).all()
    prio_rows = db.query(Complaint.priority, func.count(Complaint.id)).group_by(Complaint.priority).all()

    ch1, ch2 = st.columns(2)
    with ch1:
        if cat_rows:
            fig_cat = px.bar(
                x=[r[0] for r in cat_rows],
                y=[r[1] for r in cat_rows],
                title="Issue Categories Distribution",
                labels={"x": "Category", "y": "Tickets"},
                color_discrete_sequence=["#2563eb"],
            )
            fig_cat.update_layout(margin=dict(l=20, r=20, t=48, b=20), height=340)
            st.plotly_chart(fig_cat, use_container_width=True, config={"displayModeBar": False})
        else:
            st.info("No category data yet.")
    with ch2:
        if prio_rows:
            fig_prio = px.pie(
                names=[r[0] for r in prio_rows],
                values=[r[1] for r in prio_rows],
                hole=0.45,
                title="Priority Distribution",
                color=[r[0] for r in prio_rows],
                color_discrete_map={"High": "#dc2626", "Medium": "#d97706", "Low": "#16a34a"},
            )
            fig_prio.update_layout(margin=dict(l=20, r=20, t=48, b=20), height=340)
            st.plotly_chart(fig_prio, use_container_width=True, config={"displayModeBar": False})

    st.markdown("### Recent AI Classifications")
    rows = []
    for r in records[:15]:
        comp = r.complaint
        rows.append({
            "Ticket ID": comp.ticket_id if comp else f"#{r.complaint_id}",
            "Title": (comp.title if comp else "")[:55],
            "Category": r.predicted_category,
            "Priority": r.predicted_priority,
            "Department": r.predicted_department,
            "Confidence": f"{round(r.confidence_score * 100)}%",
            "Sentiment": r.sentiment,
            "Time (ms)": r.classification_time_ms,
            "Duplicate Of": r.duplicate_ticket_id or "-",
            "Model": r.model_used,
        })
    if rows:
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info("No AI classification records yet.")


def render_escalations_view(db: Session, user: User) -> None:
    """Escalation Monitor with SLA auto-escalation check and manual escalation inspector."""
    st.markdown(f"## {t('escalations', 'Escalation & SLA Monitor')}")
    newly = run_auto_escalation_check(db)
    db.commit()
    if newly:
        st.warning(f"SLA Business Rule triggered: {len(newly)} overdue complaint(s) automatically escalated.")

    now = datetime.now(timezone.utc)
    open_q = db.query(Complaint).filter(Complaint.status.in_(["Submitted", "Assigned", "In Progress", "Escalated"]))
    if user.role == "staff":
        staff_dept = user.staff_profile.department_id if user.staff_profile else None
        open_q = open_q.filter(Complaint.department_id == staff_dept)
    open_tickets = open_q.order_by(Complaint.sla_deadline_at.asc()).all()

    overdue_rows = []
    high_priority_count = 0
    for c in open_tickets:
        if c.priority == "High":
            high_priority_count += 1
        deadline = c.sla_deadline_at
        if deadline and deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        is_overdue = bool(deadline and now > deadline)
        days_overdue = round((now - deadline).total_seconds() / 86400, 1) if is_overdue and deadline else 0.0
        if is_overdue or c.status == "Escalated":
            overdue_rows.append({
                "Ticket ID": c.ticket_id,
                "Title": c.title,
                "Priority": c.priority,
                "Status": c.status,
                "Department": c.department.name if c.department else "Unassigned",
                "Deadline": format_dt(deadline),
                "Days Overdue": days_overdue,
            })

    esc_q = db.query(EscalationRecord).order_by(EscalationRecord.escalated_at.desc()).all()
    today_esc = sum(1 for e in esc_q if e.escalated_at and e.escalated_at.date() == now.date())

    k1, k2, k3 = st.columns(3)
    with k1:
        render_stat_card("Overdue / Escalated Open", len(overdue_rows), "#dc2626")
    with k2:
        render_stat_card("High-Priority Open", high_priority_count, "#d97706")
    with k3:
        render_stat_card("Escalated Today", today_esc, "#2563eb")

    st.markdown("### Active Overdue & Escalated Tickets")
    if overdue_rows:
        st.dataframe(overdue_rows, use_container_width=True, hide_index=True)
        sel = st.selectbox(
            "Inspect / Manage Escalated Ticket",
            [r["Ticket ID"] for r in overdue_rows],
            key="esc_ticket_select",
        )
        if sel:
            render_ticket_detail_panel(db, user, sel, key_prefix="esc")
    else:
        st.success("No overdue or escalated open complaints right now.")

    st.markdown("### Escalation History")
    hist_rows = []
    for e in esc_q[:25]:
        comp = e.complaint
        if user.role == "staff" and comp:
            staff_dept = user.staff_profile.department_id if user.staff_profile else None
            if comp.department_id != staff_dept:
                continue
        hist_rows.append({
            "Ticket ID": comp.ticket_id if comp else f"#{e.complaint_id}",
            "Escalated By": e.escalated_by,
            "Auto SLA?": "Yes" if e.is_auto_escalated else "No",
            "Level": e.escalation_level,
            "Reason": e.reason,
            "Escalated At": format_dt(e.escalated_at),
            "Resolved After?": "Yes" if e.resolved_after_escalation else "No",
        })
    if hist_rows:
        st.dataframe(hist_rows, use_container_width=True, hide_index=True)
    else:
        st.info("No escalation history recorded.")


def render_notifications_view(db: Session, user: User) -> None:
    """In-app notifications inbox with unread counter and mark-as-read actions."""
    st.markdown(f"## {t('notifications', 'Notifications')}")
    notifs = (
        db.query(Notification)
        .filter(Notification.user_id == user.id)
        .order_by(Notification.created_at.desc())
        .limit(60)
        .all()
    )
    unread = sum(1 for n in notifs if not n.is_read)
    top1, top2 = st.columns([3, 1])
    top1.write(f"You have **{unread}** unread notification(s).")
    if top2.button("Mark All Read", disabled=(unread == 0), use_container_width=True):
        db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).update({"is_read": True})
        db.commit()
        st.rerun()

    if not notifs:
        st.info("No notifications yet.")
        return

    for n in notifs:
        badge = "UNREAD" if not n.is_read else "Read"
        with st.container(border=True):
            c1, c2 = st.columns([5, 1])
            with c1:
                st.markdown(f"**[{badge}] {n.title}** — *{format_dt(n.created_at)}*")
                st.write(n.message)
            with c2:
                if not n.is_read:
                    if st.button("Mark Read", key=f"notif_read_{n.id}", use_container_width=True):
                        n.is_read = True
                        db.commit()
                        st.rerun()


def render_campus_nav_view(db: Session, user: User) -> None:
    """Smart Campus Navigation with Plotly interactive map, Dijkstra routing, and Admin CRUD."""
    st.markdown(f"## {t('campus_nav', 'Smart Campus Navigation')}")
    config = get_campus_config(db)
    locs = (
        db.query(CampusLocation)
        .order_by(CampusLocation.name.asc())
        .all()
    )

    if config.get("is_sample_data", True):
        st.warning(
            "**Sample Campus Map Notice:** Displaying **Sample Campus Map** data "
            f"(`{config.get('campus_name')}`). Directions below follow the configured sample campus layout and "
            "are **not** guaranteed physical directions for your college unless an Administrator configures real campus map data."
        )
    else:
        st.success(f"**Verified Campus Map:** {config.get('campus_name')}")

    # Filters & Route Controls
    f1, f2, f3 = st.columns([2, 2, 2])
    search_q = f1.text_input("Search location / building / room", placeholder="e.g. Library, Exam Cell, Hostel...")
    cat_filter = f2.selectbox("Filter by Category", ["All Categories"] + CAMPUS_CATEGORIES)
    accessible_only = f3.checkbox("Accessible Route Only (Wheelchair / Ramp / Elevator)", value=False)

    filtered_locs = locs
    if cat_filter != "All Categories":
        filtered_locs = [l for l in filtered_locs if l.category == cat_filter]
    if search_q.strip():
        sq = search_q.strip().lower()
        filtered_locs = [
            l for l in filtered_locs
            if sq in l.name.lower() or sq in (l.code or "").lower() or sq in (l.description or "").lower()
        ]

    # Route Planner
    route_result: dict[str, Any] | None = None
    if len(locs) >= 2:
        r1, r2, r3 = st.columns([2, 2, 1])
        loc_map = {l.id: l for l in locs}
        loc_ids = [l.id for l in locs]
        from_id = r1.selectbox(
            "Starting Point",
            loc_ids,
            index=0,
            format_func=lambda lid: f"{loc_map[lid].code} — {loc_map[lid].name}",
            key="nav_from_id",
        )
        default_to_idx = 1 if len(loc_ids) > 1 else 0
        to_id = r2.selectbox(
            "Destination",
            loc_ids,
            index=default_to_idx,
            format_func=lambda lid: f"{loc_map[lid].code} — {loc_map[lid].name}",
            key="nav_to_id",
        )
        find_btn = r3.button("Find Route", type="primary", use_container_width=True)
        if find_btn or st.session_state.get("_last_nav_pair") == (from_id, to_id, accessible_only):
            st.session_state["_last_nav_pair"] = (from_id, to_id, accessible_only)
            route_result = find_campus_route(db, from_id=from_id, to_id=to_id, accessible_only=accessible_only)

    # Interactive Plotly Campus Map
    fig = go.Figure()
    img_bytes = _get_campus_map_image_bytes(db, config.get("campus_map_image_url"))
    if img_bytes:
        b64 = base64.b64encode(img_bytes).decode("ascii")
        fig.add_layout_image(
            dict(
                source=f"data:image/png;base64,{b64}",
                xref="x",
                yref="y",
                x=0,
                y=0,
                sizex=100,
                sizey=100,
                sizing="stretch",
                opacity=0.88,
                layer="below",
            )
        )

    # Draw base network edges faintly
    all_paths = db.query(CampusPath).all()
    id_to_loc = {l.id: l for l in locs}
    for p in all_paths:
        a = id_to_loc.get(p.from_location_id)
        b = id_to_loc.get(p.to_location_id)
        if a and b:
            fig.add_trace(
                go.Scatter(
                    x=[a.x_pct, b.x_pct],
                    y=[a.y_pct, b.y_pct],
                    mode="lines",
                    line=dict(color="rgba(148,163,184,0.45)", width=2, dash="dot"),
                    hoverinfo="skip",
                    showlegend=False,
                )
            )

    # Highlight selected route
    if route_result and route_result.get("found") and route_result.get("waypoints"):
        pts = route_result["waypoints"]
        fig.add_trace(
            go.Scatter(
                x=[pt["x_pct"] for pt in pts],
                y=[pt["y_pct"] for pt in pts],
                mode="lines+markers",
                name="Recommended Route",
                line=dict(color="#2563eb", width=5),
                marker=dict(size=10, color="#1d4ed8"),
            )
        )

    # Plot filtered campus locations
    if filtered_locs:
        fig.add_trace(
            go.Scatter(
                x=[l.x_pct for l in filtered_locs],
                y=[l.y_pct for l in filtered_locs],
                mode="markers+text",
                text=[l.code for l in filtered_locs],
                textposition="top center",
                name="Campus Locations",
                marker=dict(size=13, color="#0b1736", line=dict(color="#ffffff", width=2)),
                customdata=[[l.name, l.category, l.building_floor or "-", "Accessible" if l.is_accessible else "Stairs/Limited"] for l in filtered_locs],
                hovertemplate="<b>%{customdata[0]}</b><br>Category: %{customdata[1]}<br>Floor: %{customdata[2]}<br>%{customdata[3]}<extra></extra>",
            )
        )

    fig.update_xaxes(range=[0, 100], showgrid=True, gridcolor="rgba(37,99,235,0.08)", title="Campus East-West (%)")
    fig.update_yaxes(range=[100, 0], showgrid=True, gridcolor="rgba(37,99,235,0.08)", title="Campus North-South (%)")
    fig.update_layout(
        title=f"{config.get('campus_name', 'EduMate Campus Map')} ({len(filtered_locs)} locations shown)",
        plot_bgcolor="#f8fbff",
        paper_bgcolor="#ffffff",
        height=480,
        margin=dict(l=20, r=20, t=50, b=30),
    )
    st.plotly_chart(fig, use_container_width=True)

    # Route Step-by-Step Output + External Map Link
    if route_result:
        if route_result.get("found"):
            st.success(
                f"**Route Found:** {route_result['total_distance_meters']} meters | "
                f"~{route_result['estimated_walk_minutes']} min walk | "
                f"Accessible: {'Yes' if route_result.get('is_fully_accessible') else 'Contains stairs/limited steps'}"
            )
            for idx, step in enumerate(route_result.get("segments", []), start=1):
                st.write(
                    f"{idx}. **{step['from_name']}** -> **{step['to_name']}** "
                    f"({step['distance_meters']} m) — {step.get('path_note') or ''}"
                )
            ext_url = route_result.get("external_map_url")
            if ext_url:
                st.link_button("Open Directions in External Map Service", ext_url)
            else:
                st.caption("External map directions link appears when GPS coordinates and an external map provider are configured by Admin.")
        else:
            st.warning(route_result.get("error") or "No connecting path found between those locations.")

    # Searchable Campus Directory Table
    st.markdown("### Campus Directory")
    dir_rows = [
        {
            "Code": l.code,
            "Name": l.name,
            "Category": l.category,
            "Floor": l.building_floor or "-",
            "Accessible": "Yes" if l.is_accessible else "No",
            "Elevator": "Yes" if l.has_elevator else "No",
            "Ramp": "Yes" if l.has_ramp else "No",
            "Contact": l.contact_info or "-",
            "Sample?": "Sample" if l.is_sample else "Verified",
        }
        for l in filtered_locs
    ]
    st.dataframe(dir_rows, use_container_width=True, hide_index=True)

    # Admin Campus Map Manager
    if user.role == "admin":
        with st.expander("Admin: Manage Campus Locations, Map Image & Configuration", expanded=False):
            with st.form("admin_campus_cfg_form"):
                c_name = st.text_input("Campus Name", value=config.get("campus_name", ""))
                c_sample = st.checkbox("Mark Map as Sample / Demo Data", value=bool(config.get("is_sample_data", True)))
                c_ext = st.selectbox(
                    "External Map Provider",
                    ["", "openstreetmap", "google_maps"],
                    index=["", "openstreetmap", "google_maps"].index(config.get("external_map_provider", ""))
                    if config.get("external_map_provider", "") in ("", "openstreetmap", "google_maps")
                    else 0,
                )
                map_upload = st.file_uploader("Upload Custom Campus Map Floorplan / Aerial PNG/JPG (stored persistently in DB)", type=["png", "jpg", "jpeg", "webp"])
                if st.form_submit_button("Save Campus Config", type="primary"):
                    for k, v in [
                        ("campus_name", c_name.strip() or "EduMate Sample Campus"),
                        ("campus_is_sample_data", "true" if c_sample else "false"),
                        ("campus_external_map_provider", c_ext),
                    ]:
                        row = db.query(SystemSetting).filter(SystemSetting.key == k).first()
                        if row:
                            row.value = v
                        else:
                            db.add(SystemSetting(key=k, value=v, description="Campus navigation setting"))
                    if map_upload is not None:
                        img_raw = map_upload.getvalue()
                        b64_val = base64.b64encode(img_raw).decode("ascii")
                        brow = db.query(SystemSetting).filter(SystemSetting.key == "campus_map_image_b64").first()
                        if brow:
                            brow.value = b64_val
                        else:
                            db.add(SystemSetting(key="campus_map_image_b64", value=b64_val, description="Persistent campus map image"))
                    db.commit()
                    st.success("Campus navigation configuration updated.")
                    st.rerun()

            st.markdown("#### Add New Campus Location")
            with st.form("admin_add_campus_loc_form"):
                la1, la2, la3 = st.columns(3)
                new_name = la1.text_input("Location Name")
                new_code = la2.text_input("Short Code (unique)", placeholder="e.g. LAB-AI")
                new_cat = la3.selectbox("Category", CAMPUS_CATEGORIES)
                lb1, lb2, lb3 = st.columns(3)
                new_floor = lb1.text_input("Building / Floor", value="Ground Floor")
                new_x = lb2.number_input("Map X (0-100%)", min_value=0.0, max_value=100.0, value=50.0)
                new_y = lb3.number_input("Map Y (0-100%)", min_value=0.0, max_value=100.0, value=50.0)
                lc1, lc2, lc3 = st.columns(3)
                new_acc = lc1.checkbox("Wheelchair Accessible", value=True)
                new_elev = lc2.checkbox("Elevator", value=False)
                new_ramp = lc3.checkbox("Ramp", value=True)
                new_desc = st.text_input("Description")
                new_contact = st.text_input("Contact Info / Hours")
                if st.form_submit_button("Add Campus Location"):
                    if len(new_name.strip()) < 2 or len(new_code.strip()) < 2:
                        st.error("Provide valid location name and short code.")
                    elif db.query(CampusLocation).filter(CampusLocation.code == new_code.strip().upper()).first():
                        st.error("Code already exists.")
                    else:
                        loc = CampusLocation(
                            name=new_name.strip(),
                            code=new_code.strip().upper(),
                            category=new_cat,
                            building_floor=new_floor.strip(),
                            x_pct=float(new_x),
                            y_pct=float(new_y),
                            is_accessible=new_acc,
                            has_elevator=new_elev,
                            has_ramp=new_ramp,
                            description=new_desc.strip(),
                            contact_info=new_contact.strip(),
                            is_sample=False,
                        )
                        db.add(loc)
                        db.commit()
                        st.success(f"Added campus location `{loc.code}`.")
                        st.rerun()


def render_profile_view(db: Session, user: User) -> None:
    """User profile, language preference, and password change."""
    st.markdown(f"## {t('profile', 'Profile & Preferences')}")
    with st.container(border=True):
        st.write(f"**Full Name:** {user.full_name}")
        st.write(f"**Email:** {user.email}")
        st.write(f"**Role:** {user.role.title()}")
        if user.role == "student" and user.student_profile:
            st.write(f"**Roll Number:** {user.student_profile.roll_number or '-'} | **Program:** {user.student_profile.program or '-'}")
        if user.role == "staff" and user.staff_profile:
            dept = db.query(Department).filter(Department.id == user.staff_profile.department_id).first()
            st.write(f"**Employee ID:** {user.staff_profile.employee_id or '-'} | **Department:** {dept.name if dept else '-'}")

        st.divider()
        pref_lang = st.selectbox(
            "Saved Preferred Language",
            LANG_CODES,
            index=LANG_CODES.index(user.preferred_language) if user.preferred_language in LANG_CODES else 0,
            format_func=lambda c: LANG_LABELS.get(c, c),
            key="profile_pref_lang",
        )
        if st.button("Save Language Preference", type="primary"):
            user.preferred_language = pref_lang
            st.session_state["lang"] = pref_lang
            db.commit()
            st.success("Language preference saved.")
            st.rerun()

    with st.form("profile_change_pw_form"):
        st.markdown("### Change Password")
        cur_pw = st.text_input("Current Password", type="password")
        new_pw = st.text_input("New Password", type="password")
        conf_pw = st.text_input("Confirm New Password", type="password")
        if st.form_submit_button("Update Password"):
            if not verify_password(cur_pw, user.password_hash):
                st.error("Current password is incorrect.")
            elif new_pw != conf_pw:
                st.error("New passwords do not match.")
            else:
                ok, msg = validate_password_strength(new_pw)
                if not ok:
                    st.error(msg)
                else:
                    user.password_hash = hash_password(new_pw)
                    db.commit()
                    st.success("Password updated securely.")
