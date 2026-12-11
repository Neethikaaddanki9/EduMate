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
            <div style="background:linear-gradient(160deg,#071126 0%,#0b1736 45%,#1d4ed8 100%);
                        color:#ffffff;padding:34px 28px;border-radius:20px;box-shadow:0 16px 38px rgba(11,23,54,0.18);">
                <h2 style="color:#ffffff;margin-top:0;font-size:1.65rem;line-height:1.25;">{t('slogan')}</h2>
                <p style="color:#dbeafe;font-size:0.95rem;margin-bottom:22px;">
                    Intelligent student triage, automated department routing, 7-language support, real-time SLA tracking, and Smart Campus Navigation.
                </p>
                <div style="background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.16);padding:11px 14px;border-radius:12px;margin-bottom:10px;">
                    🎓 AI Smart Triage &amp; Automated Department Routing
                </div>
                <div style="background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.16);padding:11px 14px;border-radius:12px;margin-bottom:10px;">
                    🌐 7 Languages: English, Telugu, Hindi, Tamil, Kannada, Malayalam, Marathi
                </div>
                <div style="background:rgba(255,255,255,0.09);border:1px solid rgba(255,255,255,0.16);padding:11px 14px;border-radius:12px;">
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

            with st.form("st_signin_form"):
                email_in = st.text_input(
                    t("email", "College Email Address"),
                    value=st.session_state.get("prefill_email", ""),
                    placeholder="student@edumate.edu",
                    key="login_email",
                )
                pw_in = st.text_input(
                    t("password", "Password"),
                    value=st.session_state.get("prefill_pw", ""),
                    type="password",
                    key="login_password",
                )
                submitted = st.form_submit_button(t("sign_in", "Sign In"), type="primary", use_container_width=True)

            if submitted:
                ok, err = _perform_login(db, email_in, pw_in)
                if ok:
                    st.session_state.pop("prefill_email", None)
                    st.session_state.pop("prefill_pw", None)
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

            st.markdown("#### Demo Presentation Accounts (One-Click Sign In)")
            d1, d2, d3, d4 = st.columns(4)
            demo_btns = [
                (d1, "Student", "student@edumate.edu", "Student@123"),
                (d2, "Staff (Exam)", "staff.exam@edumate.edu", "Staff@123"),
                (d3, "Staff (Acad)", "staff.academics@edumate.edu", "Staff@123"),
                (d4, "Admin", "admin@edumate.edu", "Admin@123"),
            ]
            for col, lbl, dem, dpw in demo_btns:
                with col:
                    if st.button(lbl, key=f"demo_{dem}", use_container_width=True):
                        ok, err = _perform_login(db, dem, dpw)
                        if ok:
                            st.rerun()
                        else:
                            st.error(err)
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
