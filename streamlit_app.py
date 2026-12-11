"""EduMate – AI-Powered Smart Student Support System (Streamlit Community Cloud Entrypoint)."""

from __future__ import annotations

import streamlit as st

st.set_page_config(
    page_title="EduMate – AI-Powered Smart Student Support System",
    page_icon="🎓",
    layout="wide",
    initial_sidebar_state="expanded",
)

from app.database import SessionLocal
from app.models import Notification, User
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
    current_lang,
    ensure_db_ready,
    inject_edumate_css,
    render_brand_header,
    t,
)


def _nav_items_for_role(role: str, unread_count: int) -> list[tuple[str, str]]:
    notif_lbl = f"🔔 {t('notifications', 'Notifications')}" + (f" ({unread_count})" if unread_count else "")
    if role == "student":
        return [
            ("dashboard", f"🏠 {t('dashboard', 'Dashboard')}"),
            ("my_requests", f"📋 {t('my_requests', 'My Requests')}"),
            ("submit_complaint", f"📝 {t('submit_complaint', 'Submit Complaint')}"),
            ("ask_ai", f"🤖 {t('ask_ai', 'Ask AI')}"),
            ("knowledge_base", f"📚 {t('knowledge_base', 'Knowledge Base')}"),
            ("campus_nav", f"🗺️ {t('campus_nav', 'Campus Navigation')}"),
            ("notifications", notif_lbl),
            ("feedback", f"⭐ {t('feedback', 'Feedback')}"),
            ("profile", f"👤 {t('profile', 'Profile')}"),
        ]
    if role == "staff":
        return [
            ("dashboard", f"🏠 {t('dashboard', 'Dashboard')}"),
            ("my_tickets", f"🎫 {t('my_tickets', 'My Tickets')}"),
            ("assigned", f"📥 {t('assigned_complaints', 'Assigned Complaints')}"),
            ("priority", f"⚡ {t('priority_management', 'Priority Management')}"),
            ("escalations", f"🚨 {t('escalations', 'Escalations')}"),
            ("campus_nav", f"🗺️ {t('campus_nav', 'Campus Navigation')}"),
            ("reports", f"📊 {t('reports', 'Reports')}"),
            ("feedback", f"⭐ {t('feedback', 'Feedback')}"),
            ("notifications", notif_lbl),
            ("profile", f"👤 {t('profile', 'Profile')}"),
        ]
    # Admin
    return [
        ("dashboard", f"🏠 {t('dashboard', 'Dashboard')}"),
        ("users", f"👥 {t('users', 'Users')}"),
        ("departments", f"🏛️ {t('departments', 'Departments')}"),
        ("analytics", f"📈 {t('analytics', 'Analytics')}"),
        ("ai_triage", f"🧠 {t('ai_triage', 'AI Triage')}"),
        ("escalations", f"🚨 {t('escalations', 'Escalations')}"),
        ("feedback", f"⭐ {t('feedback', 'Feedback')}"),
        ("campus_nav", f"🗺️ {t('campus_nav', 'Campus Navigation')}"),
        ("reports", f"📊 {t('reports', 'Reports')}"),
        ("settings", f"⚙️ {t('settings', 'Settings')}"),
        ("notifications", notif_lbl),
        ("profile", f"👤 {t('profile', 'Profile')}"),
    ]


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
        nav_items = _nav_items_for_role(user.role, unread_count)
        valid_keys = [k for k, _ in nav_items]
        active_page = st.session_state.get("nav_page", "dashboard")
        if active_page not in valid_keys:
            active_page = "dashboard"
            st.session_state["nav_page"] = active_page

        with st.sidebar:
            st.markdown(
                "<div style='padding:0.5rem 0 0.75rem 0;border-bottom:1px solid rgba(255,255,255,0.14);'>"
                "<div style='font-size:1.35rem;font-weight:800;color:#ffffff;'>🎓 EduMate</div>"
                "<div style='font-size:0.76rem;color:#93c5fd;'>AI-Powered Smart Student Support System</div>"
                "</div>",
                unsafe_allow_html=True,
            )
            st.markdown(
                f"<div style='margin:0.65rem 0;font-size:0.86rem;color:#dbeafe;'>"
                f"<strong>{user.full_name}</strong><br/>"
                f"<span style='color:#93c5fd;'>{user.role.title()} &bull; {user.email}</span></div>",
                unsafe_allow_html=True,
            )

            # 7-language switcher in sidebar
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

            st.markdown("---")
            for key, label in nav_items:
                is_active = key == active_page
                if st.button(
                    label,
                    key=f"nav_btn_{key}",
                    type="primary" if is_active else "secondary",
                    use_container_width=True,
                ):
                    st.session_state["nav_page"] = key
                    st.rerun()

            st.markdown("---")
            if st.button(f"🚪 {t('logout', 'Logout')}", key="sidebar_logout_btn", use_container_width=True):
                for k in ("user_id", "user_role", "nav_page", "last_created_ticket", "ai_chat_history"):
                    st.session_state.pop(k, None)
                st.rerun()

        # Brand Header
        render_brand_header("Your Campus. Your Support. One Smart Platform.")

        # Page Router by Role & Active Navigation Key
        if active_page == "notifications":
            render_notifications_view(db, user)
        elif active_page == "campus_nav":
            render_campus_nav_view(db, user)
        elif active_page == "profile":
            render_profile_view(db, user)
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
            elif active_page == "ai_triage":
                render_ai_triage_view(db, user)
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
