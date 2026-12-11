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
    # Single-row Demo Presentation Accounts (One-Click Fill) buttons exist in development mode
    all_btn_labels = [b.label for b in at.button]
    assert "Student" in all_btn_labels
    assert "Staff (Exam Cell)" in all_btn_labels
    assert "Staff (Academics)" in all_btn_labels
    assert "Admin" in all_btn_labels

    # Switch language across 7 languages without crashing
    lang_sb = at.selectbox(key="auth_lang_picker")
    assert len(lang_sb.options) == 7
    for code in ("te", "hi", "ta", "kn", "ml", "mr", "en"):
        lang_sb.select(code).run(timeout=20)
        assert not at.exception


def test_streamlit_demo_accounts_fill_only_and_production_guard(monkeypatch):
    _init_seed()
    # 1. Selecting a Demo Account fills email/password WITHOUT auto-login
    at = AppTest.from_file(APP_PATH)
    at.run(timeout=20)
    assert "user_id" not in at.session_state

    at.button(key="fill_demo_student@edumate.edu").click().run(timeout=20)
    assert not at.exception
    assert "user_id" not in at.session_state  # must NOT auto-login
    assert at.text_input(key="login_email").value == "student@edumate.edu"
    assert at.text_input(key="login_password").value == "Student@123"

    # Wrong password rejected even if email is filled
    at.text_input(key="login_password").set_value("WrongPass!99")
    sign_in_btn = [b for b in at.button if "st_signin_form" in (b.key or "")][0]
    sign_in_btn.click().run(timeout=20)
    assert not at.exception
    assert "user_id" not in at.session_state
    assert len(at.error) >= 1

    # Valid credentials + manual Sign In click logs user in
    at.button(key="fill_demo_admin@edumate.edu").click().run(timeout=20)
    assert "user_id" not in at.session_state
    sign_in_btn = [b for b in at.button if "st_signin_form" in (b.key or "")][0]
    sign_in_btn.click().run(timeout=20)
    assert not at.exception
    assert at.session_state["user_role"] == "admin"

    # 2. Production mode hides Demo Accounts unless EDUMATE_ENABLE_DEMO_ACCOUNTS=true
    monkeypatch.setenv("EDUMATE_ENV", "production")
    monkeypatch.delenv("EDUMATE_ENABLE_DEMO_ACCOUNTS", raising=False)
    at_prod = AppTest.from_file(APP_PATH)
    at_prod.run(timeout=20)
    assert not at_prod.exception
    assert not any((b.key or "").startswith("fill_demo_") for b in at_prod.button)

    # Production mode intentionally enabled exposes single-row fill buttons again (fill-only)
    monkeypatch.setenv("EDUMATE_ENABLE_DEMO_ACCOUNTS", "true")
    at_prod_demo = AppTest.from_file(APP_PATH)
    at_prod_demo.run(timeout=20)
    assert not at_prod_demo.exception
    assert any((b.key or "").startswith("fill_demo_") for b in at_prod_demo.button)


def test_streamlit_student_workflow_submit_kb_ai_nav_and_feedback():
    _init_seed()
    at = AppTest.from_file(APP_PATH)
    at = _login_via_ui(at, "student@edumate.edu", "Student@123")
    assert at.session_state["user_role"] == "student"

    # Navigate to Submit Complaint page and confirm no audio recording/voice UI remains
    at.sidebar.button(key="nav_btn_submit_complaint").click().run(timeout=20)
    assert not at.exception
    assert not any("Voice Complaint" in (exp.label or "") for exp in at.expander)
    assert not (ROOT_DIR / "app" / "voice_stt.py").exists()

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
        assert comp.submission_channel == "web"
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


def test_streamlit_duplicate_warning_and_staff_review():
    at = AppTest.from_file(APP_PATH)
    at = _login_via_ui(at, "student@edumate.edu", "Student@123")
    at.sidebar.button(key="nav_btn_submit_complaint").click().run(timeout=20)

    # First complaint
    at.text_input(key="submit_title").input("Hostel Wi-Fi keeps disconnecting in Block C").run(timeout=15)
    at.text_area(key="submit_desc").input(
        "The campus wifi network keeps dropping every few minutes inside my hostel room in Block C."
    ).run(timeout=15)
    at.selectbox(key="submit_cat").select("Technical Support").run(timeout=15)
    for b in at.button:
        if b.label == "Submit Complaint":
            b.click().run(timeout=25)
            break
    first_tid = at.session_state["last_created_ticket"]
    assert first_tid

    # Enter semantically similar second complaint -> warning must appear BEFORE final submission
    at.text_input(key="submit_title").input("Internet outage in hostel room").run(timeout=15)
    at.text_area(key="submit_desc").input(
        "My hostel room wifi broadband keeps disconnecting continuously every few minutes."
    ).run(timeout=15)
    assert any("Possible Duplicate Complaint Detected" in w.value for w in at.warning)

    # Student clicks "View Existing Complaint"
    view_btn = next((b for b in at.button if b.key == f"view_dup_{first_tid}"), None)
    assert view_btn is not None
    view_btn.click().run(timeout=20)
    assert any(f"Existing Complaint Preview: `{first_tid}`" in md.value for md in at.markdown)

    # Student continues and submits separate complaint despite warning
    for b in at.button:
        if b.label == "Submit Complaint":
            b.click().run(timeout=25)
            break
    second_tid = at.session_state["last_created_ticket"]
    assert second_tid != first_tid

    # Admin inspects suspected duplicate and dismisses as separate issue without merging
    at_admin = AppTest.from_file(APP_PATH)
    at_admin = _login_via_ui(at_admin, "admin@edumate.edu", "Admin@123")
    at_admin.selectbox(key="admin_dash_ticket_sel").select(second_tid).run(timeout=20)
    assert any("Suspected Duplicate Review" in md.value for md in at_admin.markdown)

    dismiss_btn = next((b for b in at_admin.button if b.key == f"adash_dup_dismiss_{second_tid}"), None)
    assert dismiss_btn is not None
    dismiss_btn.click().run(timeout=20)

    db = SessionLocal()
    try:
        c1 = db.query(Complaint).filter(Complaint.ticket_id == first_tid).first()
        c2 = db.query(Complaint).filter(Complaint.ticket_id == second_tid).first()
        assert c1 is not None and c2 is not None
        assert c2.potential_duplicate_of is None
    finally:
        db.close()

