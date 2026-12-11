"""EduMate – AI-Powered Smart Student Support System (Streamlit Community Cloud Entrypoint)."""

from __future__ import annotations

import html

import streamlit as st

st.set_page_config(
    page_title="EduMate – AI-Powered Smart Student Support System",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

from app.database import SessionLocal
from app.models import Department, Notification, User
from app.st_ui.admin_views import (
    render_admin_dashboard,
    render_admin_departments,
    render_admin_feedback,
    render_admin_reports,
    render_admin_settings,
    render_admin_users,
)
from app.st_ui.auth_views import render_signin_page
from app.st_ui.shared_views import (
    render_ai_triage_view,
    render_campus_nav_view,
    render_escalations_view,
    render_notifications_view,
    render_profile_view,
)
from app.st_ui.staff_views import (
    render_staff_dashboard,
    render_staff_reports,
    render_staff_tickets,
)
from app.st_ui.student_views import (
    render_ask_ai,
    render_knowledge_base,
    render_student_dashboard,
    render_student_feedback,
    render_student_requests,
    render_submit_complaint,
)
from app.st_ui.theme import (
    LANG_CODES,
    LANG_LABELS,
    _render_raw_html,
    current_lang,
    ensure_db_ready,
    initials_for,
    inject_edumate_css,
    render_top_utility_bar,
    t,
)


def _nav_sections_for_role(role: str, unread_count: int) -> list[tuple[str, list[tuple[str, str, str]]]]:
    notif_lbl = t("notifications", "Notifications") + (f" ({unread_count})" if unread_count else "")
    if role == "student":
        return [
            ("MAIN", [
                ("dashboard", t("dashboard", "Dashboard"), t("dashboard", "Dashboard")),
                ("my_requests", t("my_requests", "My Requests"), t("my_requests", "My Requests")),
                ("submit_complaint", t("submit_complaint", "Submit Complaint"), t("submit_complaint", "Submit Complaint")),
            ]),
            ("EXPLORE", [
                ("ai_triage", t("ai_triage", "AI Smart Triage"), t("ai_triage", "AI Smart Triage")),
                ("knowledge_base", t("knowledge_base", "Knowledge Base"), t("knowledge_base", "Knowledge Base")),
                ("campus_nav", t("campus_nav", "Campus Navigation"), t("campus_nav", "Campus Navigation")),
            ]),
            ("ASSISTANCE", [
                ("ask_ai", t("ask_ai", "Ask AI"), t("ask_ai", "Ask AI Assistant")),
                ("notifications", notif_lbl, t("notifications", "Notifications")),
                ("feedback", t("feedback", "Feedback"), t("feedback", "Feedback")),
                ("profile", t("profile", "Profile"), t("profile", "Profile")),
            ]),
        ]
    if role == "staff":
        return [
            ("MAIN", [
                ("dashboard", t("dashboard", "Dashboard"), t("dashboard", "Dashboard")),
                ("my_tickets", t("my_tickets", "My Tickets"), t("my_tickets", "My Tickets")),
                ("assigned", t("assigned_complaints", "Assigned Complaints"), t("assigned_complaints", "Assigned Complaints")),
                ("priority", t("priority_management", "Priority Management"), t("priority_management", "Priority Management")),
            ]),
            ("OPERATIONS", [
                ("ai_triage", t("ai_triage", "AI Triage Insights"), t("ai_triage", "AI Triage Insights")),
                ("escalations", t("escalations", "Escalations"), t("escalations", "Escalations")),
                ("campus_nav", t("campus_nav", "Campus Navigation"), t("campus_nav", "Campus Navigation")),
                ("reports", t("reports", "Reports"), t("reports", "Reports")),
            ]),
            ("ASSISTANCE", [
                ("feedback", t("feedback", "Feedback"), t("feedback", "Feedback")),
                ("notifications", notif_lbl, t("notifications", "Notifications")),
                ("profile", t("profile", "Profile"), t("profile", "Profile")),
            ]),
        ]
    return [
        ("MAIN", [
            ("dashboard", t("dashboard", "Dashboard"), t("dashboard", "Dashboard")),
            ("analytics", t("analytics", "Analytics"), t("analytics", "Analytics")),
            ("ai_triage", t("ai_triage", "AI Triage"), t("ai_triage", "AI Triage")),
            ("escalations", t("escalations", "Escalations"), t("escalations", "Escalations")),
        ]),
        ("MANAGEMENT", [
            ("users", t("users", "Users"), t("users", "Users")),
            ("departments", t("departments", "Departments"), t("departments", "Departments")),
            ("campus_nav", t("campus_nav", "Campus Navigation"), t("campus_nav", "Campus Navigation")),
            ("reports", t("reports", "Reports"), t("reports", "Reports")),
            ("settings", t("settings", "Settings"), t("settings", "Settings")),
        ]),
        ("ASSISTANCE", [
            ("feedback", t("feedback", "Feedback"), t("feedback", "Feedback")),
            ("notifications", notif_lbl, t("notifications", "Notifications")),
            ("profile", t("profile", "Profile"), t("profile", "Profile")),
        ]),
    ]


def _role_portal_subtitle(db, user: User) -> tuple[str, str]:
    if user.role == "student":
        prog = user.student_profile.program if user.student_profile and user.student_profile.program else "Student"
        return "Student Portal", prog
    if user.role == "staff":
        dept_name = "Department Staff"
        if user.staff_profile and user.staff_profile.department_id:
            dept = db.query(Department).filter(Department.id == user.staff_profile.department_id).first()
            if dept:
                dept_name = dept.name
        return "Staff Portal", dept_name
    return "Admin Command Center", "System Administrator"


def main() -> None:
    inject_edumate_css()
    ensure_db_ready()

    db = SessionLocal()
    try:
        user_id = st.session_state.get("user_id")
        user: User | None = None
        if user_id is not None:
            user = db.query(User).filter(User.id == user_id, User.is_active.is_(True)).first()
            if not user:
                st.session_state.pop("user_id", None)
                st.session_state.pop("user_role", None)

        if user is None:
            render_signin_page(db)
            return

        unread_count = (
            db.query(Notification)
            .filter(Notification.user_id == user.id, Notification.is_read.is_(False))
            .count()
        )
        sections = _nav_sections_for_role(user.role, unread_count)
        flat_items = [item for _, items in sections for item in items]
        valid_keys = [k for k, _, _ in flat_items]
        page_titles = {k: title for k, _, title in flat_items}

        active_page = st.session_state.get("nav_page", "dashboard")
        if active_page not in valid_keys:
            active_page = "dashboard"
            st.session_state["nav_page"] = active_page

        portal_subtitle, role_badge_sub = _role_portal_subtitle(db, user)
        inits = html.escape(initials_for(user.full_name))

        with st.sidebar:
            _render_raw_html(
                f"""
                <div style='display:flex;align-items:center;gap:10px;padding:0.25rem 0 0.75rem 0;border-bottom:1px solid rgba(255,255,255,0.12);'>
                    <div style='width:38px;height:38px;border-radius:11px;background:linear-gradient(135deg,#2563eb,#1d4ed8);display:flex;align-items:center;justify-content:center;flex-shrink:0;box-shadow:0 4px 12px rgba(37,99,235,0.35);'>
                        <svg width="21" height="21" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                            <path d="M22 10v6M2 10l10-5 10 5-10 5z"/>
                            <path d="M6 12v5c3 3 9 3 12 0v-5"/>
                        </svg>
                    </div>
                    <div>
                        <div style='font-size:1.15rem;font-weight:800;color:#ffffff;line-height:1.15;'>EduMate</div>
                        <div style='font-size:0.74rem;color:#93c5fd;'>{html.escape(portal_subtitle)}</div>
                    </div>
                </div>
                """
            )

            # 7-language switcher
            sel_lang = st.selectbox(
                "Language",
                LANG_CODES,
                index=LANG_CODES.index(current_lang()) if current_lang() in LANG_CODES else 0,
                format_func=lambda c: LANG_LABELS.get(c, c),
                key="sidebar_lang_select",
            )
            if sel_lang != st.session_state.get("lang"):
                st.session_state["lang"] = sel_lang
                user.preferred_language = sel_lang
                db.commit()
                st.rerun()

            for sec_title, items in sections:
                st.markdown(f"<div class='edu-nav-section'>{sec_title}</div>", unsafe_allow_html=True)
                for key, label, _ in items:
                    is_active = key == active_page
                    if st.button(
                        label,
                        key=f"nav_btn_{key}",
                        type="primary" if is_active else "secondary",
                        use_container_width=True,
                    ):
                        st.session_state["nav_page"] = key
                        st.rerun()

            # StudyPortal-inspired "Need Help?" Sidebar Card adapted to EduMate role
            if user.role == "student":
                help_title, help_sub, help_btn, help_target = (
                    "Need Help?",
                    "Ask EduMate AI Assistant in 7 languages anytime.",
                    "Ask EduMate AI",
                    "ask_ai",
                )
            elif user.role == "staff":
                help_title, help_sub, help_btn, help_target = (
                    "SLA Watch",
                    "Check overdue tickets & SLA business rule escalations.",
                    "Open Escalations",
                    "escalations",
                )
            else:
                help_title, help_sub, help_btn, help_target = (
                    "Triage Engine",
                    "Inspect verified AI routing accuracy & metrics.",
                    "AI Triage Monitor",
                    "ai_triage",
                )

            _render_raw_html(
                f"""
                <div class='edu-sidebar-help'>
                    <div class='edu-sidebar-help-title'>{html.escape(help_title)}</div>
                    <div class='edu-sidebar-help-sub'>{html.escape(help_sub)}</div>
                </div>
                """
            )
            if st.button(help_btn, key="sidebar_help_cta", use_container_width=True):
                st.session_state["nav_page"] = help_target
                st.rerun()

            st.markdown("---")
            _render_raw_html(
                f"""
                <div style='display:flex;align-items:center;gap:10px;padding:2px 2px 6px 2px;'>
                    <div style='width:34px;height:34px;border-radius:999px;background:#2563eb;color:#fff;font-size:0.76rem;font-weight:700;display:flex;align-items:center;justify-content:center;flex-shrink:0;'>{inits}</div>
                    <div style='min-width:0;line-height:1.25;'>
                        <div style='font-size:0.84rem;font-weight:700;color:#ffffff;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>{html.escape(user.full_name)}</div>
                        <div style='font-size:0.72rem;color:#93c5fd;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;'>{html.escape(role_badge_sub)}</div>
                    </div>
                </div>
                """
            )
            if st.button(t("logout", "Logout"), key="sidebar_logout_btn", use_container_width=True):
                for k in ("user_id", "user_role", "nav_page", "last_created_ticket", "ai_chat_history"):
                    st.session_state.pop(k, None)
                st.rerun()

        # Official Top Utility Breadcrumb Bar
        render_top_utility_bar(
            user_name=user.full_name,
            user_role_label=role_badge_sub,
            page_label=page_titles.get(active_page, "Dashboard"),
            unread_count=unread_count,
        )

        # Page Router by Role & Active Navigation Key
        if active_page == "notifications":
            render_notifications_view(db, user)
        elif active_page == "campus_nav":
            render_campus_nav_view(db, user)
        elif active_page == "profile":
            render_profile_view(db, user)
        elif active_page == "ai_triage":
            render_ai_triage_view(db, user)
        elif user.role == "student":
            if active_page == "dashboard":
                render_student_dashboard(db, user)
            elif active_page == "my_requests":
                render_student_requests(db, user)
            elif active_page == "submit_complaint":
                render_submit_complaint(db, user)
            elif active_page == "ask_ai":
                render_ask_ai(db, user)
            elif active_page == "knowledge_base":
                render_knowledge_base(db, user)
            elif active_page == "feedback":
                render_student_feedback(db, user)
        elif user.role == "staff":
            if active_page == "dashboard":
                render_staff_dashboard(db, user)
            elif active_page in ("my_tickets", "assigned", "priority"):
                render_staff_tickets(db, user, mode=active_page)
            elif active_page == "escalations":
                render_escalations_view(db, user)
            elif active_page == "reports":
                render_staff_reports(db, user)
            elif active_page == "feedback":
                render_admin_feedback(db, user)
        elif user.role == "admin":
            if active_page == "dashboard":
                render_admin_dashboard(db, user, analytics_only=False)
            elif active_page == "analytics":
                render_admin_dashboard(db, user, analytics_only=True)
            elif active_page == "users":
                render_admin_users(db, user)
            elif active_page == "departments":
                render_admin_departments(db, user)
            elif active_page == "escalations":
                render_escalations_view(db, user)
            elif active_page == "feedback":
                render_admin_feedback(db, user)
            elif active_page == "reports":
                render_admin_reports(db, user)
            elif active_page == "settings":
                render_admin_settings(db, user)
    finally:
        db.close()


if __name__ == "__main__":
    main()
