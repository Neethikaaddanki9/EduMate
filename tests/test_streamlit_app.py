"""End-to-end automated tests for the EduMate Streamlit application using AppTest."""

from __future__ import annotations

import os
import sys
import tempfile
from datetime import datetime, timedelta, timezone
from pathlib import Path

# Isolate test DB and uploads if not already isolated by an earlier test module
TEST_DB_DIR = tempfile.mkdtemp(prefix="edumate_st_test_")
os.environ.setdefault("EDUMATE_DATABASE_URL", f"sqlite:///{(Path(TEST_DB_DIR) / 'test_st.db').as_posix()}")
os.environ.setdefault("EDUMATE_UPLOAD_DIR", (Path(TEST_DB_DIR) / "uploads").as_posix())
os.environ.setdefault("EDUMATE_ENV", "development")

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from streamlit.testing.v1 import AppTest

from app.database import SessionLocal, init_db
from app.models import Attachment, Complaint, Feedback, KnowledgeBaseArticle, Notification, User
from app.seed import seed_database
from app.voice_stt import transcribe_audio_bytes

APP_PATH = str(ROOT_DIR / "streamlit_app.py")


def _init_seed():
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
        db.commit()
    finally:
        db.close()


def _login_via_ui(at: AppTest, email: str, password: str) -> AppTest:
    at.run(timeout=20)
    assert not at.exception
    # Sign In form inputs inside auth_views.py
    at.text_input(key="login_email").set_value(email)
    at.text_input(key="login_password").set_value(password)
    submit_btns = [b for b in at.button if "st_signin_form" in (b.key or "")]
    if not submit_btns:
        submit_btns = [b for b in at.button if "Sign In" in (b.label or "")]
    submit_btns[0].click()
    at.run(timeout=20)
    assert not at.exception
    return at


def test_streamlit_signin_and_7_languages():
    _init_seed()
    at = AppTest.from_file(APP_PATH)
    at.run(timeout=20)
    assert not at.exception
    # No public Sign Up
    all_md = "\n".join(m.value for m in at.markdown)
    assert "EduMate" in all_md
    assert "Sign Up" not in all_md

    # Switch language across 7 languages without crashing
    lang_sb = at.selectbox(key="auth_lang_picker")
    assert len(lang_sb.options) == 7
    for code in ("te", "hi", "ta", "kn", "ml", "mr", "en"):
        lang_sb.select(code).run(timeout=20)
        assert not at.exception


def test_streamlit_student_workflow_submit_kb_ai_nav_and_feedback():
    _init_seed()
    at = AppTest.from_file(APP_PATH)
    at = _login_via_ui(at, "student@edumate.edu", "Student@123")
    assert at.session_state["user_role"] == "student"

    # Navigate to Submit Complaint page
    at.sidebar.button(key="nav_btn_submit_complaint").click().run(timeout=20)
    assert not at.exception

    # Submit typed complaint through UI
    at.text_input(key="submit_title").set_value("Exam hall ticket portal error in Streamlit test")
    at.text_area(key="submit_desc").set_value("I paid my semester exam fee yesterday but my hall ticket download still fails.")
    submit_btn = [b for b in at.button if "Submit Complaint" in (b.label or "")][0]
    submit_btn.click().run(timeout=20)
    assert not at.exception

    created_tid = at.session_state["last_created_ticket"]
    assert created_tid.startswith("EDU-")

    db = SessionLocal()
    try:
        comp = db.query(Complaint).filter(Complaint.ticket_id == created_tid).first()
        assert comp is not None
        assert comp.priority in ("High", "Medium", "Low")
        assert comp.department_id is not None
    finally:
        db.close()

    # Browse Knowledge Base
    at.sidebar.button(key="nav_btn_knowledge_base").click().run(timeout=20)
    assert not at.exception
    assert len(at.expander) >= 1

    # Ask AI Assistant
    at.sidebar.button(key="nav_btn_ask_ai").click().run(timeout=20)
    assert not at.exception
    at.button[0].click().run(timeout=20)
    assert not at.exception
    assert len(at.session_state["ai_chat_history"]) >= 1

    # Campus Navigation + Route Finder
    at.sidebar.button(key="nav_btn_campus_nav").click().run(timeout=20)
    assert not at.exception
    find_btn = [b for b in at.button if "Find Route" in (b.label or "")][0]
    find_btn.click().run(timeout=20)
    assert not at.exception
    assert any("Route Found" in (s.value or "") for s in at.success)

    # Notifications page
    at.sidebar.button(key="nav_btn_notifications").click().run(timeout=20)
    assert not at.exception

    # Feedback & Profile pages
    at.sidebar.button(key="nav_btn_feedback").click().run(timeout=20)
    assert not at.exception
    at.sidebar.button(key="nav_btn_profile").click().run(timeout=20)
    assert not at.exception


def test_streamlit_staff_and_admin_workflows_and_db_attachments():
    _init_seed()
    # Verify Attachment file_data BLOB persistence
    db = SessionLocal()
    try:
        comp = db.query(Complaint).first()
        assert comp is not None
        sample_blob = b"%PDF-1.4\n%EduMate persistent test blob\n"
        att = Attachment(
            complaint_id=comp.id,
            original_filename="receipt_cloud_test.pdf",
            stored_filename="nonexistent_on_ephemeral_disk.pdf",
            content_type="application/pdf",
            file_size=len(sample_blob),
            file_data=sample_blob,
        )
        db.add(att)
        # Create an overdue complaint to verify auto-escalation
        student = db.query(User).filter(User.email == "student@edumate.edu").first()
        overdue_comp = Complaint(
            ticket_id="EDU-2026-9991",
            student_id=student.id,
            title="Overdue SLA test complaint",
            description="Testing automatic escalation trigger in Streamlit escalation monitor.",
            original_language="en",
            category="Examination and Results",
            priority="Medium",
            status="Assigned",
            department_id=comp.department_id,
            sla_deadline_at=datetime.now(timezone.utc) - timedelta(hours=3),
        )
        db.add(overdue_comp)
        db.commit()
    finally:
        db.close()

    # Staff login & queue navigation
    at_staff = AppTest.from_file(APP_PATH)
    at_staff = _login_via_ui(at_staff, "staff.exam@edumate.edu", "Staff@123")
    assert at_staff.session_state["user_role"] == "staff"
    for nav_key in ("nav_btn_my_tickets", "nav_btn_assigned", "nav_btn_priority", "nav_btn_reports"):
        at_staff.sidebar.button(key=nav_key).click().run(timeout=20)
        assert not at_staff.exception

    # Admin login & all admin tabs
    at_admin = AppTest.from_file(APP_PATH)
    at_admin = _login_via_ui(at_admin, "admin@edumate.edu", "Admin@123")
    assert at_admin.session_state["user_role"] == "admin"
    for nav_key in (
        "nav_btn_users",
        "nav_btn_departments",
        "nav_btn_analytics",
        "nav_btn_ai_triage",
        "nav_btn_escalations",
        "nav_btn_feedback",
        "nav_btn_campus_nav",
        "nav_btn_reports",
        "nav_btn_settings",
    ):
        at_admin.sidebar.button(key=nav_key).click().run(timeout=20)
        assert not at_admin.exception

    # Confirm overdue ticket was auto-escalated when admin visited Escalations
    db = SessionLocal()
    try:
        esc_comp = db.query(Complaint).filter(Complaint.ticket_id == "EDU-2026-9991").first()
        assert esc_comp is not None
        assert esc_comp.status == "Escalated"
        assert esc_comp.priority == "High"
    finally:
        db.close()


def test_voice_stt_honest_fallback_without_keys(monkeypatch):
    monkeypatch.delenv("OPENAI_API_KEY", raising=False)
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    res = transcribe_audio_bytes(b"RIFF....WAVEfmt ", language_code="te")
    assert res["transcribed"] is False
    assert res["provider"] == "unconfigured"
    msg = res.get("notice") or res.get("error") or ""
    assert "OPENAI_API_KEY" in msg or "not configured" in msg.lower()
