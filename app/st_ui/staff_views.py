"""Department Staff Streamlit views: Dashboard, Ticket Queues, Priority Management, Reports."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timezone

import streamlit as st
from sqlalchemy.orm import Session

from app.ai_triage import CATEGORY_TO_DEPARTMENT
from app.models import Assignment, Complaint, Department, User
from app.st_ui.shared_views import render_ticket_detail_panel
from app.st_ui.theme import format_dt, priority_label, render_stat_card, status_label, t


def _staff_dept_complaints(db: Session, user: User) -> list[Complaint]:
    dept_id = user.staff_profile.department_id if user.staff_profile else None
    q = db.query(Complaint)
    if user.role == "staff":
        q = q.filter(Complaint.department_id == dept_id)
    return q.order_by(Complaint.created_at.desc()).all()


def render_staff_dashboard(db: Session, user: User) -> None:
    """Department Staff Dashboard showing assigned department KPIs, overdue tickets, and quick ticket inspector."""
    dept_name = "All Departments"
    if user.staff_profile and user.staff_profile.department_id:
        dept = db.query(Department).filter(Department.id == user.staff_profile.department_id).first()
        if dept:
            dept_name = dept.name

    st.markdown(f"## {t('welcome', 'Welcome')}, {user.full_name}")
    st.caption(f"Department Staff Portal — Assignment Group: **{dept_name}**")

    tickets = _staff_dept_complaints(db, user)
    now = datetime.now(timezone.utc)
    open_cnt = sum(1 for c in tickets if c.status not in ("Resolved", "Closed"))
    high_cnt = sum(1 for c in tickets if c.priority == "High" and c.status not in ("Resolved", "Closed"))
    resolved_cnt = sum(1 for c in tickets if c.status in ("Resolved", "Closed"))
    overdue_cnt = 0
    for c in tickets:
        if c.status in ("Resolved", "Closed"):
            continue
        dl = c.sla_deadline_at
        if dl and dl.tzinfo is None:
            dl = dl.replace(tzinfo=timezone.utc)
        if (dl and now > dl) or c.status == "Escalated":
            overdue_cnt += 1

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_stat_card("Open Dept Queue", open_cnt, "#0b1736")
    with k2:
        render_stat_card("High Priority Open", high_cnt, "#d97706")
    with k3:
        render_stat_card("Overdue / Escalated", overdue_cnt, "#dc2626")
    with k4:
        render_stat_card("Resolved / Closed", resolved_cnt, "#16a34a")

    st.markdown("### Department Complaint Queue")
    if not tickets:
        st.info("No complaints assigned to your department yet.")
        return

    rows = [
        {
            "Ticket ID": c.ticket_id,
            "Title": c.title,
            "Category": c.category,
            "Priority": priority_label(c.priority),
            "Status": status_label(c.status),
            "Reporter": "Anonymous" if c.is_anonymous else (c.student.full_name if c.student else "Student"),
            "SLA Due": format_dt(c.sla_deadline_at),
        }
        for c in tickets[:20]
    ]
    st.dataframe(rows, use_container_width=True, hide_index=True)

    sel = st.selectbox("Open Ticket for Action / Translation / Attachments", [c.ticket_id for c in tickets], key="staff_dash_select")
    if sel:
        render_ticket_detail_panel(db, user, sel, key_prefix="staff_dash")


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

    rows = [
        {
            "Ticket ID": c.ticket_id,
            "Title": c.title,
            "Category": c.category,
            "Priority": priority_label(c.priority),
            "Status": status_label(c.status),
            "Language": c.original_language.upper(),
            "Sentiment": c.sentiment,
            "SLA Due": format_dt(c.sla_deadline_at),
        }
        for c in filtered
    ]
    st.dataframe(rows, use_container_width=True, hide_index=True)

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
