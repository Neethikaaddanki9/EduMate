"""Admin Streamlit views: StudyPortal-inspired 2-column Command Center, Analytics, Users, Departments, Feedback, Reports, Settings."""

from __future__ import annotations

import csv
import io
from datetime import datetime, timedelta, timezone

import plotly.express as px
import plotly.graph_objects as go
import streamlit as st
from sqlalchemy.orm import Session

from app.auth import hash_password, validate_password_strength, verify_password
from app.config import settings
from app.models import (
    AIClassificationRecord,
    Complaint,
    Department,
    Feedback,
    ServiceLevelAgreement,
    StaffProfile,
    StudentProfile,
    SystemSetting,
    User,
)
from app.st_ui.shared_views import render_ticket_detail_panel
from app.st_ui.theme import (
    LANG_CODES,
    LANG_LABELS,
    _render_raw_html,
    format_dt,
    greeting_phrase,
    render_accent_category_card,
    render_dark_highlight_card,
    render_hero_banner,
    render_pastel_kpi_card,
    render_rail_item_card,
    render_stat_card,
    render_tickets_html_table,
    t,
)
from app.workflows import run_auto_escalation_check


def render_admin_dashboard(db: Session, user: User, analytics_only: bool = False) -> None:
    """Admin Command Center & Live Analytics using StudyPortal-inspired 2-column layout and real DB data."""
    run_auto_escalation_check(db)
    db.commit()

    complaints = db.query(Complaint).order_by(Complaint.created_at.desc()).all()
    feedbacks = db.query(Feedback).all()
    total_req = len(complaints)
    resolved_req = sum(1 for c in complaints if c.status in ("Resolved", "Closed"))
    pending_req = total_req - resolved_req
    routed_cnt = sum(1 for c in complaints if c.department_id is not None)
    routing_rate = round(100 * routed_cnt / total_req) if total_req else 0
    avg_sat = f"{round(sum(f.rating for f in feedbacks) / len(feedbacks), 2)} / 5" if feedbacks else "No reviews"

    if not analytics_only:
        render_hero_banner(
            title=f"{greeting_phrase()}, {user.full_name}!",
            subtitle=f"Admin Command Center — {total_req} total campus ticket(s), {pending_req} active, {resolved_req} resolved, and {routing_rate}% AI department routing coverage.",
            eyebrow="Track 1 — Student Triage & Routing Control Tower",
        )
        a1, a2, a3 = st.columns(3)
        if a1.button("Provision Users", type="primary", use_container_width=True, key="adm_hero_users"):
            st.session_state["nav_page"] = "users"
            st.rerun()
        if a2.button("AI Triage Monitor", use_container_width=True, key="adm_hero_ai"):
            st.session_state["nav_page"] = "ai_triage"
            st.rerun()
        if a3.button("Escalations Monitor", use_container_width=True, key="adm_hero_esc"):
            st.session_state["nav_page"] = "escalations"
            st.rerun()
    else:
        st.markdown(f"## {t('analytics', 'Platform Analytics')}")

    st.markdown("### Platform Overview")
    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_pastel_kpi_card(t("total_requests", "Total Requests"), total_req, variant="sky", icon="🗂️")
    with k2:
        render_pastel_kpi_card(t("resolved_requests", "Resolved Requests"), resolved_req, variant="mint", icon="✅")
    with k3:
        render_pastel_kpi_card(t("pending_requests", "Pending Requests"), pending_req, variant="amber", icon="🕒")
    with k4:
        render_pastel_kpi_card(t("avg_satisfaction", "Avg Satisfaction"), avg_sat, variant="lavender", icon="⭐")

    today = datetime.now(timezone.utc).date()
    days = [today - timedelta(days=offset) for offset in range(6, -1, -1)]
    labels = [d.strftime("%b %d") for d in days]
    submitted_counts = [sum(1 for c in complaints if c.created_at and c.created_at.date() == d) for d in days]
    resolved_counts = [sum(1 for c in complaints if c.resolved_at and c.resolved_at.date() == d) for d in days]

    dept_counts: dict[str, int] = {}
    cat_counts: dict[str, int] = {}
    prio_counts = {"High": 0, "Medium": 0, "Low": 0}
    for c in complaints:
        dname = c.department.name if c.department else "Unassigned"
        dept_counts[dname] = dept_counts.get(dname, 0) + 1
        cat_counts[c.category] = cat_counts.get(c.category, 0) + 1
        prio_counts[c.priority] = prio_counts.get(c.priority, 0) + 1

    if analytics_only:
        ch1, ch2 = st.columns(2)
        with ch1:
            with st.container(border=True):
                fig_week = go.Figure()
                fig_week.add_trace(go.Scatter(x=labels, y=submitted_counts, mode="lines+markers", name="Submitted", line=dict(color="#2563eb", width=3)))
                fig_week.add_trace(go.Scatter(x=labels, y=resolved_counts, mode="lines+markers", name="Resolved", line=dict(color="#16a34a", width=3)))
                fig_week.update_layout(title="Weekly Request & Resolution Trends", height=320, margin=dict(l=20, r=20, t=48, b=20))
                st.plotly_chart(fig_week, use_container_width=True, config={"displayModeBar": False})
        with ch2:
            with st.container(border=True):
                if dept_counts:
                    fig_dept = px.bar(
                        x=list(dept_counts.keys()),
                        y=list(dept_counts.values()),
                        title="Department-wise Complaints",
                        labels={"x": "Department", "y": "Tickets"},
                        color_discrete_sequence=["#0b1736"],
                    )
                    fig_dept.update_layout(height=320, margin=dict(l=20, r=20, t=48, b=20))
                    st.plotly_chart(fig_dept, use_container_width=True, config={"displayModeBar": False})

        ch3, ch4 = st.columns(2)
        with ch3:
            with st.container(border=True):
                if cat_counts:
                    fig_cat = px.bar(
                        y=list(cat_counts.keys()),
                        x=list(cat_counts.values()),
                        orientation="h",
                        title="Complaint Categories",
                        labels={"x": "Tickets", "y": "Category"},
                        color_discrete_sequence=["#2563eb"],
                    )
                    fig_cat.update_layout(height=320, margin=dict(l=20, r=20, t=48, b=20))
                    st.plotly_chart(fig_cat, use_container_width=True, config={"displayModeBar": False})
        with ch4:
            with st.container(border=True):
                fig_prio = px.pie(
                    names=list(prio_counts.keys()),
                    values=list(prio_counts.values()),
                    hole=0.45,
                    title="Priority Distribution",
                    color=list(prio_counts.keys()),
                    color_discrete_map={"High": "#dc2626", "Medium": "#d97706", "Low": "#16a34a"},
                )
                fig_prio.update_layout(height=320, margin=dict(l=20, r=20, t=48, b=20))
                st.plotly_chart(fig_prio, use_container_width=True, config={"displayModeBar": False})
        return

    # Asymmetric 2-Column Command Body
    main_col, rail_col = st.columns([2.15, 1.0], gap="large")

    with main_col:
        # Top-accented Department Workload Cards (top 4 departments from live DB)
        st.markdown("### Active Department Workloads")
        depts = db.query(Department).order_by(Department.name.asc()).all()
        dept_perf = []
        for d in depts:
            dc = [c for c in complaints if c.department_id == d.id]
            if dc:
                dept_perf.append((d, dc))
        dept_perf.sort(key=lambda pair: len(pair[1]), reverse=True)
        accents = ["#2563eb", "#7c3aed", "#10b981", "#f59e0b"]
        top_depts = dept_perf[:4]
        for r_idx in range(0, len(top_depts), 2):
            pair = top_depts[r_idx : r_idx + 2]
            cols = st.columns(2)
            for idx, (col, (d_obj, dc)) in enumerate(zip(cols, pair)):
                d_done = sum(1 for c in dc if c.status in ("Resolved", "Closed"))
                d_pct = round(100 * d_done / len(dc)) if dc else 0
                d_esc = sum(1 for c in dc if c.status == "Escalated" or c.priority == "High")
                with col:
                    render_accent_category_card(
                        title=d_obj.name,
                        subtitle=f"Group: {d_obj.assignment_group} • SLA {d_obj.default_sla_hours}h",
                        badge_text=f"{len(dc)} Tickets",
                        accent_color=accents[(r_idx + idx) % len(accents)],
                        progress_pct=d_pct,
                        footer_left=f"{d_esc} High/Escalated",
                        footer_right=f"{d_pct}% Resolved",
                    )

        # Charts 2x2
        ch1, ch2 = st.columns(2)
        with ch1:
            with st.container(border=True):
                fig_week = go.Figure()
                fig_week.add_trace(go.Scatter(x=labels, y=submitted_counts, mode="lines+markers", name="Submitted", line=dict(color="#2563eb", width=3)))
                fig_week.add_trace(go.Scatter(x=labels, y=resolved_counts, mode="lines+markers", name="Resolved", line=dict(color="#16a34a", width=3)))
                fig_week.update_layout(title="Weekly Request Trends", height=290, margin=dict(l=16, r=16, t=46, b=16))
                st.plotly_chart(fig_week, use_container_width=True, config={"displayModeBar": False})
        with ch2:
            with st.container(border=True):
                fig_prio = px.pie(
                    names=list(prio_counts.keys()),
                    values=list(prio_counts.values()),
                    hole=0.45,
                    title="Priority Distribution",
                    color=list(prio_counts.keys()),
                    color_discrete_map={"High": "#dc2626", "Medium": "#d97706", "Low": "#16a34a"},
                )
                fig_prio.update_layout(height=290, margin=dict(l=16, r=16, t=46, b=16))
                st.plotly_chart(fig_prio, use_container_width=True, config={"displayModeBar": False})

        ch3, ch4 = st.columns(2)
        with ch3:
            with st.container(border=True):
                if dept_counts:
                    fig_dept = px.bar(
                        x=list(dept_counts.keys()),
                        y=list(dept_counts.values()),
                        title="Department-wise Complaints",
                        labels={"x": "Department", "y": "Tickets"},
                        color_discrete_sequence=["#0b1736"],
                    )
                    fig_dept.update_layout(height=290, margin=dict(l=16, r=16, t=46, b=16))
                    st.plotly_chart(fig_dept, use_container_width=True, config={"displayModeBar": False})
        with ch4:
            with st.container(border=True):
                if cat_counts:
                    fig_cat = px.bar(
                        y=list(cat_counts.keys()),
                        x=list(cat_counts.values()),
                        orientation="h",
                        title="Complaint Categories",
                        labels={"x": "Tickets", "y": "Category"},
                        color_discrete_sequence=["#2563eb"],
                    )
                    fig_cat.update_layout(height=290, margin=dict(l=16, r=16, t=46, b=16))
                    st.plotly_chart(fig_cat, use_container_width=True, config={"displayModeBar": False})

        st.markdown("### All Campus Complaints")
        if complaints:
            render_tickets_html_table(complaints[:12], show_department=True, show_reporter=True, show_duplicate_flag=True)
            sel = st.selectbox("Inspect / Update Any Ticket", [c.ticket_id for c in complaints], key="admin_dash_ticket_sel")
            if sel:
                render_ticket_detail_panel(db, user, sel, key_prefix="adash")

    with rail_col:
        st.markdown("### Escalation & Human Review Watch")
        flagged = [
            c for c in complaints
            if c.status == "Escalated" or c.is_flagged_human_review or (c.priority == "High" and c.status not in ("Resolved", "Closed"))
        ][:3]
        if flagged:
            for fc in flagged:
                render_rail_item_card(
                    title=f"{fc.ticket_id}: {(fc.title or '')[:38]}",
                    meta=f"{fc.status} • {fc.department.name if fc.department else 'Unassigned'}",
                    badge_bg="#ffe4e6",
                    badge_fg="#be123c",
                    icon="🚨",
                )
        else:
            render_rail_item_card(
                title="No Critical Escalations",
                meta="All campus SLA rules are currently healthy.",
                badge_bg="#ecfdf5",
                badge_fg="#15803d",
                icon="✅",
            )

        if st.button("Open Escalations Monitor", use_container_width=True, key="adm_rail_esc"):
            st.session_state["nav_page"] = "escalations"
            st.rerun()

        ai_cnt = db.query(AIClassificationRecord).count()
        render_dark_highlight_card(
            eyebrow="AI Auto-Routing Success Rate",
            big_value=f"{routing_rate}%",
            subtext=f"{routed_cnt}/{total_req} complaints routed cleanly • {ai_cnt} recorded AI triage run(s).",
        )

        st.markdown("### Governance & Exports")
        _render_raw_html(
            """
            <div class="edu-kb-card">
                <div style="display:flex;align-items:center;gap:8px;margin-bottom:8px;">
                    <span style="background:#eff6ff;color:#1d4ed8;padding:4px 8px;border-radius:8px;">⚙️</span>
                    <strong style="color:#0b1736;font-size:0.98rem;">Admin Quick Controls</strong>
                </div>
                <div class="edu-kb-row"><span>Provision Student/Staff/Admin</span><span style="color:#94a3b8;">&rsaquo;</span></div>
                <div class="edu-kb-row"><span>Campus Navigation Manager</span><span style="color:#94a3b8;">&rsaquo;</span></div>
                <div class="edu-kb-row"><span>SLA Policies &amp; CSV Export</span><span style="color:#94a3b8;">&rsaquo;</span></div>
            </div>
            """
        )
        c_rep, c_set = st.columns(2)
        if c_rep.button("Export Reports", key="adm_bot_rep", use_container_width=True):
            st.session_state["nav_page"] = "reports"
            st.rerun()
        if c_set.button("SLA & Settings", key="adm_bot_set", use_container_width=True):
            st.session_state["nav_page"] = "settings"
            st.rerun()
        if st.button("Open AI Triage Dashboard", type="primary", key="adm_bot_ai", use_container_width=True):
            st.session_state["nav_page"] = "ai_triage"
            st.rerun()


def render_admin_users(db: Session, user: User) -> None:
    """Admin-only user provisioning (Students, Staff, and authorized Admin accounts) + account status control."""
    st.markdown(f"## {t('users', 'User Provisioning & Directory')}")
    st.caption("Public self-registration is disabled. Only Administrators can create Student, Staff, and Admin accounts.")

    depts = db.query(Department).order_by(Department.name.asc()).all()
    dept_ids = [d.id for d in depts]
    dept_names = {d.id: d.name for d in depts}

    with st.expander("Provision New Account (Student / Staff / Authorized Admin)", expanded=True):
        with st.form("admin_create_user_form"):
            u1, u2, u3 = st.columns(3)
            full_name = u1.text_input("Full Name *")
            email = u2.text_input("College Email ID *")
            role = u3.selectbox("Account Role *", ["student", "staff", "admin"])

            p1, p2, p3 = st.columns(3)
            password = p1.text_input("Initial Password *", type="password", help="Minimum 8 chars, include uppercase, lowercase, and digit.")
            pref_lang = p2.selectbox("Preferred Language", LANG_CODES, format_func=lambda c: LANG_LABELS.get(c, c))
            extra_id = p3.text_input("Roll Number / Employee ID (Optional)")

            sel_dept_id = None
            admin_auth_secret = ""
            if role == "staff" and dept_ids:
                sel_dept_id = st.selectbox("Assign Department (for Staff)", dept_ids, format_func=lambda did: dept_names.get(did, str(did)))
            if role == "admin":
                admin_auth_secret = st.text_input(
                    "Authorizing Existing Admin Password or Provisioning Secret *",
                    type="password",
                    help="Required when creating another Admin account.",
                )

            if st.form_submit_button("Create User Account", type="primary"):
                clean_email = (email or "").strip().lower()
                clean_name = (full_name or "").strip()
                ok_pw, pw_msg = validate_password_strength(password or "")
                if len(clean_name) < 2 or "@" not in clean_email:
                    st.error("Enter a valid full name and college email address.")
                elif not ok_pw:
                    st.error(pw_msg)
                elif db.query(User).filter(User.email == clean_email).first():
                    st.error("An account with this email already exists.")
                elif role == "admin" and not (
                    verify_password(admin_auth_secret or "", user.password_hash)
                    or (admin_auth_secret or "").strip() == settings.ADMIN_PROVISION_SECRET
                ):
                    st.error("Creating an Admin account requires your current Admin password or the configured EDUMATE_ADMIN_PROVISION_SECRET.")
                else:
                    new_u = User(
                        full_name=clean_name,
                        email=clean_email,
                        password_hash=hash_password(password),
                        role=role,
                        preferred_language=pref_lang,
                        auth_provider="admin_provisioned",
                        is_active=True,
                    )
                    db.add(new_u)
                    db.flush()
                    if role == "student":
                        db.add(StudentProfile(user_id=new_u.id, roll_number=extra_id.strip() or None))
                    elif role == "staff":
                        db.add(
                            StaffProfile(
                                user_id=new_u.id,
                                employee_id=extra_id.strip() or None,
                                department_id=sel_dept_id,
                            )
                        )
                    db.commit()
                    st.success(f"Provisioned `{role}` account for `{clean_email}`.")
                    st.rerun()

    st.markdown("### All Registered Accounts")
    all_users = db.query(User).order_by(User.created_at.desc()).all()
    rows = []
    for u in all_users:
        dname = "-"
        if u.role == "staff" and u.staff_profile and u.staff_profile.department_id:
            dname = dept_names.get(u.staff_profile.department_id, "-")
        rows.append({
            "ID": u.id,
            "Name": u.full_name,
            "Email": u.email,
            "Role": u.role.title(),
            "Department": dname,
            "Language": u.preferred_language.upper(),
            "Active": "Yes" if u.is_active else "Disabled",
            "Last Login": format_dt(u.last_login),
        })
    st.dataframe(rows, use_container_width=True, hide_index=True)

    st.markdown("### Manage Account Status")
    m1, m2 = st.columns(2)
    other_users = [u for u in all_users if u.id != user.id]
    if other_users:
        target_id = m1.selectbox(
            "Select User",
            [u.id for u in other_users],
            format_func=lambda uid: next((f"{x.full_name} ({x.email} — {x.role})" for x in other_users if x.id == uid), str(uid)),
            key="admin_toggle_user_sel",
        )
        target_u = db.query(User).filter(User.id == target_id).first()
        if target_u:
            btn_lbl = "Deactivate Account" if target_u.is_active else "Activate Account"
            if m2.button(btn_lbl, use_container_width=True):
                target_u.is_active = not target_u.is_active
                db.commit()
                st.success(f"Updated `{target_u.email}` active status to {target_u.is_active}.")
                st.rerun()


def render_admin_departments(db: Session, user: User) -> None:
    """Admin department directory & creation."""
    st.markdown(f"## {t('departments', 'Departments & Assignment Groups')}")
    depts = db.query(Department).order_by(Department.name.asc()).all()

    with st.expander("Create New Department", expanded=False):
        with st.form("admin_add_dept_form"):
            d1, d2, d3 = st.columns(3)
            name = d1.text_input("Department Name *")
            code = d2.text_input("Code *", placeholder="e.g. SPORTS")
            grp = d3.text_input("ServiceNow Assignment Group *", placeholder="e.g. Campus Sports Support")
            d4, d5 = st.columns([2, 1])
            email = d4.text_input("Department Email")
            sla = d5.number_input("Default SLA Hours", min_value=1, max_value=720, value=48)
            desc = st.text_area("Description")
            if st.form_submit_button("Create Department", type="primary"):
                if len(name.strip()) < 2 or len(code.strip()) < 2:
                    st.error("Provide valid department name and code.")
                elif db.query(Department).filter((Department.name == name.strip()) | (Department.code == code.strip().upper())).first():
                    st.error("Department name or code already exists.")
                else:
                    db.add(
                        Department(
                            name=name.strip(),
                            code=code.strip().upper(),
                            assignment_group=grp.strip() or f"{name.strip()} Support",
                            email=email.strip() or None,
                            default_sla_hours=int(sla),
                            description=desc.strip() or None,
                        )
                    )
                    db.commit()
                    st.success(f"Department `{name.strip()}` created.")
                    st.rerun()

    rows = [
        {
            "Code": d.code,
            "Department": d.name,
            "Assignment Group": d.assignment_group,
            "Default SLA (hrs)": d.default_sla_hours,
            "Email": d.email or "-",
            "Staff Count": len(d.staff_members or []),
            "Open/Total Complaints": len(d.complaints or []),
        }
        for d in depts
    ]
    st.dataframe(rows, use_container_width=True, hide_index=True)


def render_admin_feedback(db: Session, user: User) -> None:
    """Admin & Staff Student Feedback Analytics."""
    st.markdown(f"## {t('feedback', 'Feedback & Satisfaction Analytics')}")
    reviews = db.query(Feedback).order_by(Feedback.created_at.desc()).all()
    total = len(reviews)
    avg_rating = round(sum(r.rating for r in reviews) / total, 2) if total else 0.0
    pos = sum(1 for r in reviews if r.rating >= 4)
    neg = sum(1 for r in reviews if r.rating <= 2)

    k1, k2, k3, k4 = st.columns(4)
    with k1:
        render_stat_card("Total Reviews", total, "#0b1736")
    with k2:
        render_stat_card("Average Rating", f"{avg_rating} / 5", "#2563eb")
    with k3:
        render_stat_card("Positive (4-5★)", pos, "#16a34a")
    with k4:
        render_stat_card("Negative (1-2★)", neg, "#dc2626")

    if reviews:
        dept_scores: dict[str, list[int]] = {}
        for r in reviews:
            dname = r.department.name if r.department else "N/A"
            dept_scores.setdefault(dname, []).append(r.department_rating)
        dept_avg = {k: round(sum(v) / len(v), 2) for k, v in dept_scores.items()}
        fig = px.bar(
            x=list(dept_avg.keys()),
            y=list(dept_avg.values()),
            title="Department Satisfaction Ratings (1-5)",
            labels={"x": "Department", "y": "Avg Rating"},
            color_discrete_sequence=["#2563eb"],
        )
        fig.update_yaxes(range=[0, 5.2])
        st.plotly_chart(fig, use_container_width=True, config={"displayModeBar": False})

        rows = [
            {
                "Ticket ID": r.complaint.ticket_id if r.complaint else "-",
                "Student": "Anonymous" if (r.complaint and r.complaint.is_anonymous) else (r.student.full_name if r.student else "-"),
                "Department": r.department.name if r.department else "N/A",
                "Rating": f"{r.rating}★",
                "Dept Rating": f"{r.department_rating}★",
                "Satisfied": "Yes" if r.resolution_satisfied else "No",
                "Comment": r.comment or "-",
                "Submitted": format_dt(r.created_at),
            }
            for r in reviews
        ]
        st.dataframe(rows, use_container_width=True, hide_index=True)
    else:
        st.info("No feedback reviews submitted yet.")


def render_admin_reports(db: Session, user: User) -> None:
    """Admin full platform CSV export."""
    st.markdown(f"## {t('reports', 'Reports & Data Export')}")
    complaints = db.query(Complaint).order_by(Complaint.created_at.desc()).all()
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow([
        "Ticket ID", "Title", "Category", "Priority", "Status", "Department",
        "Reporter", "Language", "Sentiment", "Channel", "SLA Deadline", "Created At", "Resolved At",
    ])
    for c in complaints:
        reporter = "Anonymous" if c.is_anonymous else (c.student.email if c.student else "")
        writer.writerow([
            c.ticket_id,
            c.title,
            c.category,
            c.priority,
            c.status,
            c.department.name if c.department else "Unassigned",
            reporter,
            c.original_language,
            c.sentiment,
            c.submission_channel,
            format_dt(c.sla_deadline_at),
            format_dt(c.created_at),
            format_dt(c.resolved_at),
        ])

    st.write(f"Total database complaints ready for export: **{len(complaints)}**")
    st.download_button(
        "Export Full Complaints Report (CSV)",
        data=buf.getvalue().encode("utf-8"),
        file_name="edumate_full_complaints_report.csv",
        mime="text/csv",
        type="primary",
    )


def render_admin_settings(db: Session, user: User) -> None:
    """Admin SLA policies, SystemSettings, and honest Integration Status."""
    st.markdown(f"## {t('settings', 'System Settings & SLA Configuration')}")

    slas = db.query(ServiceLevelAgreement).order_by(ServiceLevelAgreement.id.asc()).all()
    st.markdown("### Service Level Agreements (SLA Deadlines)")
    for s in slas:
        with st.form(f"sla_form_{s.id}"):
            c1, c2, c3, c4 = st.columns([2, 1, 1, 1])
            c1.write(f"**{s.name}** (`{s.priority}` Priority)")
            res_hrs = c2.number_input("Resolution Hours", min_value=1, max_value=720, value=int(s.resolution_hours), key=f"sla_res_{s.id}")
            esc_hrs = c3.number_input("Escalate After (hrs)", min_value=1, max_value=720, value=int(s.escalation_after_hours), key=f"sla_esc_{s.id}")
            if c4.form_submit_button("Save SLA"):
                s.resolution_hours = int(res_hrs)
                s.escalation_after_hours = int(esc_hrs)
                db.commit()
                st.success(f"Updated SLA `{s.name}`.")
                st.rerun()

    st.markdown("### Integration & Cloud Readiness Status (Live Environment Check)")
    st.json({
        "environment": settings.ENV,
        "database_backend": "PostgreSQL" if settings.DATABASE_URL.startswith("postgres") else "SQLite",
        "persistent_db_attachment_blobs": True,
        "openai_ai_configured": bool(settings.OPENAI_API_KEY),
        "gemini_configured": bool(settings.GEMINI_API_KEY),
        "translation_api_configured": bool(settings.TRANSLATE_API_KEY or settings.GEMINI_API_KEY or settings.OPENAI_API_KEY),
        "google_oauth_configured": bool(settings.GOOGLE_CLIENT_ID and settings.GOOGLE_CLIENT_SECRET),
        "smtp_reset_email_configured": bool(settings.SMTP_HOST and settings.SMTP_USER and settings.SMTP_PASSWORD),
        "servicenow_rest_configured": settings.servicenow_configured,
    })

    st.markdown("### Application System Settings")
    sys_rows = db.query(SystemSetting).order_by(SystemSetting.key.asc()).all()
    clean_rows = [
        {"Key": r.key, "Value": "(image base64 stored)" if r.key == "campus_map_image_b64" else r.value, "Description": r.description or "-"}
        for r in sys_rows
    ]
    st.dataframe(clean_rows, use_container_width=True, hide_index=True)
