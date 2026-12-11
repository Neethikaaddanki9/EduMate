"""Sign In and Forgot/Reset Password views for EduMate Streamlit app."""

from __future__ import annotations

import smtplib
from datetime import datetime, timezone
from email.message import EmailMessage

import streamlit as st
from sqlalchemy.orm import Session

from app.auth import (
    create_password_reset_token,
    hash_password,
    validate_password_strength,
    verify_password,
    verify_password_reset_token,
)
from app.config import settings
from app.models import User
from app.st_ui.theme import LANG_CODES, LANG_LABELS, render_brand_header, t


def _perform_login(db: Session, email: str, password: str) -> tuple[bool, str]:
    user = db.query(User).filter(User.email == email.strip().lower()).first()
    if not user or not verify_password(password, user.password_hash):
        return False, "Invalid college email address or password."
    if not user.is_active:
        return False, "Your account has been deactivated. Contact an administrator."

    user.last_login = datetime.now(timezone.utc)
    db.commit()
    st.session_state["user_id"] = user.id
    st.session_state["user_role"] = user.role
    st.session_state["lang"] = user.preferred_language or st.session_state.get("lang", "en")
    st.session_state["nav_page"] = "dashboard"
    return True, ""


def render_signin_page(db: Session) -> None:
    top_l, top_r = st.columns([3, 1.2])
    with top_l:
        render_brand_header(t("tagline"))
    with top_r:
        selected_lang = st.selectbox(
            t("language", "Language"),
            options=LANG_CODES,
            index=LANG_CODES.index(st.session_state.get("lang", "en")),
            format_func=lambda c: LANG_LABELS[c],
            key="auth_lang_picker",
        )
        if selected_lang != st.session_state.get("lang"):
            st.session_state["lang"] = selected_lang
            st.rerun()

    left_col, right_col = st.columns([1.05, 1.15], gap="large")

    with left_col:
        st.markdown(
            f"""
            <div class="edu-promo-card">
                <h2>{t('slogan')}</h2>
                <p>
                    Intelligent student triage, automated department routing, 7-language support, real-time SLA tracking, and Smart Campus Navigation.
                </p>
                <div class="edu-promo-pill">
                    🎓 AI Smart Triage &amp; Automated Department Routing
                </div>
                <div class="edu-promo-pill">
                    🌐 7 Languages: English, Telugu, Hindi, Tamil, Kannada, Malayalam, Marathi
                </div>
                <div class="edu-promo-pill" style="margin-bottom:0 !important;">
                    🗺️ Smart Campus Navigation &amp; SLA Escalation Monitor
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with right_col:
        mode = st.session_state.get("auth_mode", "signin")
        if mode == "signin":
            st.markdown(f"### {t('welcome_back', 'Welcome Back')}")
            st.caption(t("signin_sub", "Sign in with your registered college email ID and password"))

            if "_pending_login_email" in st.session_state:
                st.session_state["login_email"] = st.session_state.pop("_pending_login_email")
            if "_pending_login_password" in st.session_state:
                st.session_state["login_password"] = st.session_state.pop("_pending_login_password")
            st.session_state.setdefault("login_email", "")
            st.session_state.setdefault("login_password", "")

            if st.session_state.get("demo_selected_role"):
                st.info(
                    f"Credentials filled for **{st.session_state['demo_selected_role']}**. "
                    "Review them below and click **Sign In** manually to continue."
                )

            with st.form("st_signin_form"):
                email_in = st.text_input(
                    t("email", "College Email Address"),
                    placeholder="student@edumate.edu",
                    key="login_email",
                )
                pw_in = st.text_input(
                    t("password", "Password"),
                    type="password",
                    key="login_password",
                )
                submitted = st.form_submit_button(t("sign_in", "Sign In"), type="primary", use_container_width=True)

            if submitted:
                ok, err = _perform_login(db, email_in, pw_in)
                if ok:
                    st.session_state.pop("demo_selected_role", None)
                    st.session_state["_pending_login_email"] = ""
                    st.session_state["_pending_login_password"] = ""
                    st.rerun()
                else:
                    st.error(err)

            c_forgot, c_info = st.columns([1, 1.8])
            with c_forgot:
                if st.button(t("forgot_password", "Forgot password?"), use_container_width=True):
                    st.session_state["auth_mode"] = "forgot"
                    st.rerun()
            with c_info:
                st.caption("Accounts are provisioned by your Campus Administrator.")

            if settings.demo_access_enabled:
                st.markdown("**Demo Presentation Accounts (One-Click Fill)**")
                demo_accounts = [
                    ("Student", "student@edumate.edu", "Student@123"),
                    ("Staff (Exam Cell)", "staff.exam@edumate.edu", "Staff@123"),
                    ("Staff (Academics)", "staff.academics@edumate.edu", "Staff@123"),
                    ("Admin", "admin@edumate.edu", "Admin@123"),
                ]
                d_cols = st.columns([0.85, 1.35, 1.38, 0.82], gap="small")
                for col, (lbl, dem, dpw) in zip(d_cols, demo_accounts):
                    with col:
                        if st.button(lbl, key=f"fill_demo_{dem}", use_container_width=True):
                            st.session_state["_pending_login_email"] = dem
                            st.session_state["_pending_login_password"] = dpw
                            st.session_state["demo_selected_role"] = lbl
                            st.rerun()
            elif settings.is_production:
                st.caption("Demo accounts are disabled in production. Use your Campus Administrator-provisioned credentials.")
        else:
            st.markdown("### Reset Password")
            st.caption("Enter your registered college email to generate a password reset token.")
            with st.form("st_forgot_req"):
                f_email = st.text_input(t("email", "College Email Address"))
                req_btn = st.form_submit_button("Request Reset Token", type="primary", use_container_width=True)
            if req_btn:
                u = db.query(User).filter(User.email == f_email.strip().lower()).first()
                if u:
                    tok = create_password_reset_token(u.email)
                    if settings.smtp_configured:
                        try:
                            msg = EmailMessage()
                            msg["Subject"] = "EduMate Password Reset Token"
                            msg["From"] = settings.SMTP_FROM
                            msg["To"] = u.email
                            msg.set_content(f"Use this token within 60 minutes:\n\n{tok}")
                            with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
                                smtp.starttls()
                                smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                                smtp.send_message(msg)
                            st.success("Reset token sent to your email address.")
                        except Exception as exc:
                            st.error(f"Could not send email: {exc}")
                    elif not settings.is_production:
                        st.session_state["dev_reset_token"] = tok
                        st.info("Development mode: reset token pre-filled below.")
                    else:
                        st.warning("SMTP email is not configured in production; please contact your Campus Administrator.")
                else:
                    st.info("If an account exists for that email, reset instructions have been processed.")

            with st.form("st_reset_confirm"):
                tok_in = st.text_input("Reset Token", value=st.session_state.get("dev_reset_token", ""))
                new_pw = st.text_input("New Password (Min 8 chars + number)", type="password")
                upd_btn = st.form_submit_button("Update Password", use_container_width=True)
            if upd_btn:
                ok_pw, pw_msg = validate_password_strength(new_pw)
                target_email = verify_password_reset_token(tok_in.strip())
                if not ok_pw:
                    st.error(pw_msg)
                elif not target_email:
                    st.error("Invalid or expired reset token.")
                else:
                    u = db.query(User).filter(User.email == target_email).first()
                    if u:
                        u.password_hash = hash_password(new_pw)
                        db.commit()
                        st.session_state.pop("dev_reset_token", None)
                        st.session_state["auth_mode"] = "signin"
                        st.success("Password updated! Please sign in.")
                        st.rerun()

            if st.button("← Back to Sign In"):
                st.session_state["auth_mode"] = "signin"
                st.rerun()
