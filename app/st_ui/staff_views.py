"""Department Staff Streamlit views: StudyPortal-inspired 2-column layout, Queues, Priority, SLA & Reports."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

import streamlit as st
from sqlalchemy.orm import Session

from app.ai_triage import CATEGORY_TO_DEPARTMENT
from app.models import Assignment, Complaint, Department, Notification, User
from app.st_ui.shared_views import render_ticket_detail_panel
from app.st_ui.theme import (
    _render_raw_html,
    format_dt,
    greeting_phrase,
    render_accent_category_card,
    render_dark_highlight_card,
    render_hero_banner,
    render_pastel_kpi_card,
    render_rail_item_card,
    render_tickets_html_table,
)


def _staff_dept_complaints(db: Session, user: User) -> list[Complaint]:
    dept_id = user.staff_profile.department_id if user.staff_profile else None
    q = db.query(Complaint)
    if user.role == "staff":
        q = q.filter(Complaint.department_id == dept_id)
    return q.order_by(Complaint.created_at.desc()).all()


def render_staff_dashboard(db: Session, user: User) -> None:
    """Department Staff Dashboard matching EduMate StudyPortal-inspired 2-column SaaS layout."""
    dept_name = "All Departments"
    assign_group = "Support Desk"
    default_sla = 48
    if user.staff_profile and user.staff_profile.department_id:
        dept = db.query(Department).filter(Department.id == user.staff_profile.department_id).first()
        if dept:
            dept_name = dept.name
            assign_group = dept.assignment_group
            default_sla = dept.default_sla_hours

    tickets = _staff_dept_complaints(db, user)
    now = datetime.now(timezone.utc)
    total_cnt = len(tickets)
    open_cnt = sum(1 for c in tickets if c.status not in ("Resolved", "Closed"))
    high_cnt = sum(1 for c in tickets if c.priority == "High" and c.status not in ("Resolved", "Closed"))
    resolved_cnt = sum(1 for c in tickets if c.status in ("Resolved", "Closed"))
    res_rate = round(100 * resolved_cnt / total_cnt) if total_cnt else 0
    overdue_list: list[Complaint] = []
    for c in tickets:
        if c.status in ("Resolved", "Closed"):
            continue
        dl = c.sla_deadline_at
        if dl and dl.tzinfo is None:
            dl = dl.replace(tzinfo=timezone.utc)
        if (dl and now > dl) or c.status == "Escalated":
            overdue_list.append(c)

    render_hero_banner(
        title=f"{greeting_phrase()}, {user.full_name}!",
        subtitle=f"{dept_name} ({assign_group}) • {open_cnt} open ticket(s), {high_cnt} high-priority, and {len(overdue_list)} SLA alert(s). Target SLA: {default_sla}h.",
        eyebrow=f"Department Staff Portal • {assign_group}",
    )

    q1, q2, q3 = st.columns(3)
    if q1.button("Assigned Queue", type="primary", use_container_width=True, key="stf_hero_assigned"):
        st.session_state["nav_page"] = "assigned"
        st.rerun()
    if q2.button("Priority & Overdue", use_container_width=True, key="stf_hero_prio"):
        st.session_state["nav_page"] = "priority"
        st.rerun()
    if q3.button("Escalations Monitor", use_container_width=True, key="stf_hero_esc"):
        st.session_state["nav_page"] = "escalations"
        st.rerun()

    st.markdown("### Department Activity")
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_pastel_kpi_card("Open Queue", open_cnt, variant="sky", icon="📥")
    with k2:
        render_pastel_kpi_card("High Priority", high_cnt, variant="amber", icon="⚡")
    with k3:
        render_pastel_kpi_card("Overdue / SLA", len(overdue_list), variant="rose", icon="🚨")
    with k4:
        render_pastel_kpi_card("Resolved", resolved_cnt, variant="mint", icon="✅")

    main_col, rail_col = st.columns([2.15, 1.0], gap="large")

    with main_col:
        # Category Breakdown Cards inside Department Scope
        st.markdown("### Department Workload by Category")
        cat_groups: dict[str, list[Complaint]] = {}
        for c in tickets:
            cat_groups.setdefault(c.category, []).append(c)
        accents = ["#2563eb", "#7c3aed", "#10b981", "#f59e0b"]
        top_cats = list(cat_groups.items())[:4]
        if top_cats:
            for r_idx in range(0, len(top_cats), 2):
                pair = top_cats[r_idx : r_idx + 2]
                cols = st.columns(2)
                for idx, (col, (cname, clist)) in enumerate(zip(cols, pair)):
                    done_c = sum(1 for x in clist if x.status in ("Resolved", "Closed"))
                    pct_c = round(100 * done_c / len(clist)) if clist else 0
                    hi_c = sum(1 for x in clist if x.priority == "High" and x.status not in ("Resolved", "Closed"))
                    with col:
                        render_accent_category_card(
                            title=cname,
                            subtitle=f"Assigned to {dept_name}",
                            badge_text=f"{len(clist)} Total",
                            accent_color=accents[(r_idx + idx) % len(accents)],
                            progress_pct=pct_c,
                            footer_left=f"{hi_c} High Priority Open",
                            footer_right=f"{pct_c}% Resolved",
                        )
        else:
            st.info("No department tickets assigned yet.")

        st.markdown("### Department Complaint Queue")
        if tickets:
            render_tickets_html_table(tickets[:12], show_department=False, show_reporter=True, show_duplicate_flag=True)
            sel = st.selectbox("Open Ticket for Action / Translation / Attachments", [c.ticket_id for c in tickets], key="staff_dash_select")
            if sel:
                render_ticket_detail_panel(db, user, sel, key_prefix="staff_dash")

    with rail_col:
        st.markdown("### SLA & Escalation Watch")
        watch_list = overdue_list[:3] or [c for c in tickets if c.status not in ("Resolved", "Closed")][:3]
        if watch_list:
            for wc in watch_list:
                is_ov = wc in overdue_list
                render_rail_item_card(
                    title=f"{wc.ticket_id}: {(wc.title or '')[:38]}",
                    meta=f"{wc.priority} • Due {format_dt(wc.sla_deadline_at)}",
                    badge_bg="#ffe4e6" if is_ov else "#fef3c7",
                    badge_fg="#be123c" if is_ov else "#b45309",
                    icon="🚨" if is_ov else "⚡",
                )
        else:
            render_rail_item_card(
                title="Queue Clear",
                meta="No overdue or pending SLA tickets in your department.",
                badge_bg="#ecfdf5",
                badge_fg="#15803d",
                icon="✅",
            )

        if st.button("Open Escalations Monitor", type="primary", use_container_width=True, key="stf_bot_esc"):
            st.session_state["nav_page"] = "escalations"
            st.rerun()

        unread_notifs = (
            db.query(Notification)
            .filter(Notification.user_id == user.id, Notification.is_read.is_(False))
            .count()
        )
        render_dark_highlight_card(
            eyebrow="Department Resolution Rate",
            big_value=f"{res_rate}%",
            subtext=f"{resolved_cnt} of {total_cnt} dept ticket(s) resolved • {unread_notifs} unread notification(s).",
        )

        st.markdown("### Staff Tools")
        _render_raw_html(
            """
            <div class="edu-kb-card">
                <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
                    <span style="background:#eff6ff;color:#1d4ed8;padding:4px 8px;border-radius:8px;">📊</span>
                    <strong style="color:#0b1736;font-size:0.98rem;">Reports &amp; Navigation</strong>
                </div>
                <div class="edu-kb-row"><span>Export Department CSV</span><span style="color:#94a3b8;">&rsaquo;</span></div>
                <div class="edu-kb-row"><span>AI Triage Insights</span><span style="color:#94a3b8;">&rsaquo;</span></div>
            </div>
            """
        )
        c_rep, c_nav = st.columns(2)
        if c_rep.button("Reports CSV", key="stf_bot_rep", use_container_width=True):
            st.session_state["nav_page"] = "reports"
            st.rerun()
        if c_nav.button("Campus Map", key="stf_bot_nav", use_container_width=True):
            st.session_state["nav_page"] = "campus_nav"
            st.rerun()


def render_staff_tickets(db: Session, user: User, mode: str = "assigned") -> None:
    """Staff ticket management views: my_tickets (directly assigned to user), assigned (department), priority."""
    titles = {
        "my_tickets": "My Directly Assigned Tickets",
        "assigned": "Department Assigned Complaints",
        "priority": "Priority & Overdue Management",
    }
    st.markdown(f"## {titles.get(mode, 'Complaints Queue')}")

    tickets = _staff_dept_complaints(db, user)
    if mode == "my_tickets":
        my_ids = {
            a.complaint_id
            for a in db.query(Assignment).filter(Assignment.staff_id == user.id).all()
        }
        tickets = [c for c in tickets if c.id in my_ids]

    f1, f2, f3, f4, f5 = st.columns([2, 1, 1, 1, 1])
    search_q = f1.text_input("Search Ticket ID or Title", key=f"staff_{mode}_q")
    cat_opt = f2.selectbox("Category", ["All"] + list(CATEGORY_TO_DEPARTMENT.keys()), key=f"staff_{mode}_cat")
    default_prio = "High" if mode == "priority" else "All"
    prio_list = ["All", "High", "Medium", "Low"]
    prio_opt = f3.selectbox("Priority", prio_list, index=prio_list.index(default_prio), key=f"staff_{mode}_prio")
    st_opt = f4.selectbox("Status", ["All", "Submitted", "Assigned", "In Progress", "Escalated", "Resolved", "Closed"], key=f"staff_{mode}_st")
    overdue_only = f5.checkbox("Overdue Only", value=False, key=f"staff_{mode}_ov")

    now = datetime.now(timezone.utc)
    filtered = []
    for c in tickets:
        if search_q.strip():
            sq = search_q.strip().lower()
            if sq not in c.ticket_id.lower() and sq not in c.title.lower():
                continue
        if cat_opt != "All" and c.category != cat_opt:
            continue
        if prio_opt != "All" and c.priority != prio_opt:
            continue
        if st_opt != "All" and c.status != st_opt:
            continue
        if overdue_only:
            dl = c.sla_deadline_at
            if dl and dl.tzinfo is None:
                dl = dl.replace(tzinfo=timezone.utc)
            if c.status in ("Resolved", "Closed") or not dl or now <= dl:
                continue
        filtered.append(c)

    if not filtered:
        st.info("No complaints match the current filters.")
        return

    render_tickets_html_table(filtered, show_department=False, show_reporter=True, show_duplicate_flag=True)

    sel = st.selectbox("Select Ticket to Manage", [c.ticket_id for c in filtered], key=f"staff_{mode}_sel")
    if sel:
        render_ticket_detail_panel(db, user, sel, key_prefix=f"staff_{mode}")


def render_staff_reports(db: Session, user: User) -> None:
    """Department CSV export & performance summary."""
    st.markdown("## Department Reports & Export")
    tickets = _staff_dept_complaints(db, user)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(["Ticket ID", "Title", "Category", "Priority", "Status", "Language", "Sentiment", "SLA Deadline", "Created At", "Resolved At"])
    for c in tickets:
        writer.writerow([
            c.ticket_id,
            c.title,
            c.category,
            c.priority,
            c.status,
            c.original_language,
            c.sentiment,
            format_dt(c.sla_deadline_at),
            format_dt(c.created_at),
            format_dt(c.resolved_at),
        ])

    st.write(f"Total complaints in your department scope: **{len(tickets)}**")
    st.download_button(
        "Download Department Complaints CSV",
        data=buf.getvalue().encode("utf-8"),
        file_name="edumate_department_report.csv",
        mime="text/csv",
        type="primary",
    )
