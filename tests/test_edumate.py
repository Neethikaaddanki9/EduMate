"""Comprehensive end-to-end integration tests for EduMate workflows, RBAC, and all 7 languages."""

from __future__ import annotations

import os
import socket
import sys
import tempfile
import threading
import time
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest
import requests
import uvicorn

# Isolate test database and uploads before importing app modules
TEST_DB_DIR = tempfile.mkdtemp(prefix="edumate_test_")
TEST_DB_PATH = Path(TEST_DB_DIR) / "test_edumate.db"
os.environ["EDUMATE_DATABASE_URL"] = f"sqlite:///{TEST_DB_PATH.as_posix()}"
os.environ["EDUMATE_UPLOAD_DIR"] = (Path(TEST_DB_DIR) / "uploads").as_posix()
os.environ["EDUMATE_ENV"] = "development"

ROOT_DIR = Path(__file__).resolve().parent.parent
if str(ROOT_DIR) not in sys.path:
    sys.path.insert(0, str(ROOT_DIR))

from app.database import SessionLocal  # noqa: E402
from app.main import app  # noqa: E402
from app.models import Complaint  # noqa: E402


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.fixture(scope="module")
def base_url():
    port = _free_port()
    config = uvicorn.Config(app, host="127.0.0.1", port=port, log_level="warning")
    server = uvicorn.Server(config)
    thread = threading.Thread(target=server.run, daemon=True)
    thread.start()

    url = f"http://127.0.0.1:{port}"
    for _ in range(60):
        try:
            r = requests.get(f"{url}/api/config", timeout=1)
            if r.status_code == 200:
                break
        except Exception:
            time.sleep(0.1)
    yield url
    server.should_exit = True
    thread.join(timeout=3)


def test_public_pages_config_and_i18n(base_url):
    html_res = requests.get(f"{base_url}/", timeout=5)
    assert html_res.status_code == 200
    assert "EduMate" in html_res.text
    assert "signup-form" not in html_res.text
    assert "tab-signup" not in html_res.text

    js_res = requests.get(f"{base_url}/static/js/app.js", timeout=5)
    assert js_res.status_code == 200
    assert "cmp-mic-btn" not in js_res.text
    assert "cmp-voice-stop-btn" not in js_res.text
    assert "cmp-voice-cancel-btn" not in js_res.text
    assert "cmp-desc" in js_res.text
    assert "cmp-file-list" in js_res.text
    assert "renderVoiceComplaintView" not in js_res.text
    assert '{ id: "voice"' not in js_res.text

    health_res = requests.get(f"{base_url}/health", timeout=5)
    assert health_res.status_code == 200
    assert health_res.json()["status"] == "ok"
    assert health_res.json()["database"] == "connected"
    assert requests.get(f"{base_url}/api/health", timeout=5).status_code == 200

    cfg = requests.get(f"{base_url}/api/config", timeout=5)
    assert cfg.status_code == 200
    assert cfg.json()["app_name"] == "EduMate"
    assert cfg.json()["languages"] == ["en", "te", "hi", "ta", "kn", "ml", "mr"]
    assert "SECRET_KEY" not in cfg.text and "GEMINI_API_KEY" not in cfg.text

    i18n = requests.get(f"{base_url}/api/i18n", timeout=5)
    assert i18n.status_code == 200
    bundle = i18n.json()
    assert set(["en", "te", "hi", "ta", "kn", "ml", "mr"]).issubset(bundle.keys())


def test_admin_only_provisioning_no_public_signup_and_login_roles(base_url):
    # 1. Public Sign Up page and registration API MUST NOT exist
    assert requests.get(f"{base_url}/signup", timeout=5).status_code == 404
    assert requests.post(
        f"{base_url}/api/auth/register",
        json={"full_name": "Self Signup", "email": "self@edumate.edu", "password": "Password1"},
        timeout=5,
    ).status_code == 404

    # 2. Unauthenticated or Student user CANNOT create accounts
    assert requests.post(
        f"{base_url}/api/admin/users",
        json={"full_name": "Anon", "email": "a@edumate.edu", "password": "Password1", "role": "student"},
        timeout=5,
    ).status_code == 401

    s_stu = requests.Session()
    assert s_stu.post(f"{base_url}/api/auth/login", json={"email": "student@edumate.edu", "password": "Student@123"}, timeout=5).status_code == 200
    assert s_stu.post(
        f"{base_url}/api/admin/users",
        json={"full_name": "Fake", "email": "fake@edumate.edu", "password": "Password1", "role": "student"},
        timeout=5,
    ).status_code == 403

    # 3. Existing Admin creates Student and Staff accounts
    s_adm = requests.Session()
    assert s_adm.post(f"{base_url}/api/auth/login", json={"email": "admin@edumate.edu", "password": "Admin@123"}, timeout=5).status_code == 200

    create_stu = s_adm.post(
        f"{base_url}/api/admin/users",
        json={
            "full_name": "Kiran Kumar",
            "email": "kiran.test@edumate.edu",
            "password": "Password1",
            "role": "student",
            "roll_number": "26CS9001",
            "preferred_language": "ta",
        },
        timeout=5,
    )
    assert create_stu.status_code == 201
    assert create_stu.json()["user"]["preferred_language"] == "ta"

    create_staff = s_adm.post(
        f"{base_url}/api/admin/users",
        json={
            "full_name": "Suresh Rao",
            "email": "suresh.staff@edumate.edu",
            "password": "Password1",
            "role": "staff",
        },
        timeout=5,
    )
    assert create_staff.status_code == 201
    assert create_staff.json()["user"]["role"] == "staff"

    # 4. Creating an additional Admin WITHOUT authorization password/secret is blocked (403)
    unauth_admin = s_adm.post(
        f"{base_url}/api/admin/users",
        json={"full_name": "Unauth Admin", "email": "bad.admin@edumate.edu", "password": "Password1", "role": "admin"},
        timeout=5,
    )
    assert unauth_admin.status_code == 403

    # 5. Authorized Admin (verified with existing admin password) CAN create additional Admin
    auth_admin = s_adm.post(
        f"{base_url}/api/admin/users",
        json={
            "full_name": "Co Admin",
            "email": "coadmin@edumate.edu",
            "password": "Password1",
            "role": "admin",
            "admin_auth": "Admin@123",
        },
        timeout=5,
    )
    assert auth_admin.status_code == 201
    assert auth_admin.json()["user"]["role"] == "admin"

    # 6. Newly provisioned Student logs in and tests Forgot Password -> Reset Password
    s_new = requests.Session()
    login_new = s_new.post(
        f"{base_url}/api/auth/login",
        json={"email": "kiran.test@edumate.edu", "password": "Password1"},
        timeout=5,
    )
    assert login_new.status_code == 200
    assert login_new.json()["user"]["role"] == "student"
    assert s_new.get(f"{base_url}/api/admin/users", timeout=5).status_code == 403

    fp = requests.post(f"{base_url}/api/auth/forgot-password", json={"email": "kiran.test@edumate.edu"}, timeout=5)
    assert fp.status_code == 200
    token = fp.json()["dev_reset_token"]
    rp = requests.post(
        f"{base_url}/api/auth/reset-password",
        json={"token": token, "new_password": "NewPassword2"},
        timeout=5,
    )
    assert rp.status_code == 200
    assert s_new.post(f"{base_url}/api/auth/login", json={"email": "kiran.test@edumate.edu", "password": "NewPassword2"}, timeout=5).status_code == 200


def test_complaint_ai_triage_duplicate_voice_multilingual_and_privacy(base_url):
    s_stu1 = requests.Session()
    assert s_stu1.post(f"{base_url}/api/auth/login", json={"email": "student@edumate.edu", "password": "Student@123"}).status_code == 200

    res = s_stu1.post(
        f"{base_url}/api/complaints",
        json={
            "title": "Exam Fee Payment Missing",
            "description": "I paid my examination fee, but the payment is not showing.",
            "preferred_language": "en",
            "submission_channel": "web",
        },
        timeout=5,
    )
    assert res.status_code == 201
    c = res.json()["complaint"]
    assert c["ticket_id"].startswith("EDU-")
    assert c["category"] == "Examination and Results"
    assert c["priority"] == "High"
    assert c["department_name"] == "Examination Cell"
    assert c["status"] == "Assigned"

    # Unified multipart/form-data typed submission (matches Submit Complaint UI)
    res_typed_form = s_stu1.post(
        f"{base_url}/api/complaints",
        data={
            "title": "Hostel water outage",
            "description": "There is no water supply in Boys Hostel Block C since morning!",
            "category": "Auto",
            "priority": "Auto",
            "preferred_language": "en",
            "is_anonymous": "false",
            "submission_channel": "web",
        },
        timeout=5,
    )
    assert res_typed_form.status_code == 201
    ct_web = res_typed_form.json()["complaint"]
    assert ct_web["submission_channel"] == "web"
    assert ct_web["category"] == "Hostel"
    assert ct_web["department_name"] == "Hostel & Mess Administration"

    # Typed multipart/form-data submission with optional attachment
    before_count = s_stu1.get(f"{base_url}/api/complaints", timeout=5).json()["total"]
    res_attach_form = s_stu1.post(
        f"{base_url}/api/complaints",
        data={
            "title": "Wi-Fi dropping in Lab",
            "description": "Campus Wi-Fi disconnects every five minutes in engineering block.",
            "category": "Auto",
            "priority": "Auto",
            "preferred_language": "en",
            "is_anonymous": "false",
            "submission_channel": "web",
        },
        files={"attachment": ("wifi-log.txt", b"WiFi disconnected 4 times", "text/plain")},
        timeout=5,
    )
    assert res_attach_form.status_code == 201
    ct_attach = res_attach_form.json()["complaint"]
    assert ct_attach["submission_channel"] == "web"
    assert ct_attach["category"] == "Technical Support"
    assert ct_attach["department_name"] == "IT Helpdesk"
    after_count = s_stu1.get(f"{base_url}/api/complaints", timeout=5).json()["total"]
    assert after_count == before_count + 1

    # Telugu typed complaint
    res_te = s_stu1.post(
        f"{base_url}/api/complaints",
        json={
            "title": "నా అటెండెన్స్ అప్డేట్ కాలేదు",
            "description": "నా అటెండెన్స్ అప్డేట్ కాలేదు.",
            "preferred_language": "te",
            "submission_channel": "web",
        },
        timeout=5,
    )
    assert res_te.status_code == 201
    c_te = res_te.json()["complaint"]
    assert c_te["original_language"] == "te"
    assert "attendance" in c_te["translated_description_en"].lower()
    assert c_te["category"] == "Attendance"

    # Hindi typed complaint
    res_hi = s_stu1.post(
        f"{base_url}/api/complaints",
        json={
            "title": "उपस्थिति समस्या",
            "description": "मेरी उपस्थिति अपडेट नहीं हुई है।",
            "preferred_language": "hi",
            "submission_channel": "web",
        },
        timeout=5,
    )
    assert res_hi.status_code == 201
    assert res_hi.json()["complaint"]["original_language"] == "hi"

    # Duplicate detection
    res_dup = s_stu1.post(
        f"{base_url}/api/complaints",
        json={
            "title": "Exam Fee Payment Missing Again",
            "description": "I paid my examination fee, but the payment is not showing on portal.",
        },
        timeout=5,
    )
    assert res_dup.status_code == 201
    assert res_dup.json()["complaint"]["potential_duplicate_of"] is not None

    # Anonymous complaint & privacy isolation
    res_anon = s_stu1.post(
        f"{base_url}/api/complaints",
        json={
            "title": "Harassment concern in block",
            "description": "Facing bullying and harassment near evening gate, urgent help needed.",
            "is_anonymous": True,
        },
        timeout=5,
    )
    assert res_anon.status_code == 201
    anon_tid = res_anon.json()["complaint"]["ticket_id"]
    assert res_anon.json()["complaint"]["is_flagged_human_review"] is True

    s_stu2 = requests.Session()
    assert s_stu2.post(f"{base_url}/api/auth/login", json={"email": "divya@edumate.edu", "password": "Student@123"}).status_code == 200
    assert s_stu2.get(f"{base_url}/api/complaints/{c['ticket_id']}", timeout=5).status_code == 403

    s_adm = requests.Session()
    assert s_adm.post(f"{base_url}/api/auth/login", json={"email": "admin@edumate.edu", "password": "Admin@123"}).status_code == 200
    adm_anon = s_adm.get(f"{base_url}/api/complaints/{anon_tid}", timeout=5)
    assert adm_anon.status_code == 200
    assert adm_anon.json()["complaint"]["student_name"] == "Anonymous Student"


def test_staff_workflow_auto_escalation_and_feedback_guard(base_url):
    s_staff = requests.Session()
    assert s_staff.post(f"{base_url}/api/auth/login", json={"email": "staff.exam@edumate.edu", "password": "Staff@123"}).status_code == 200
    assert s_staff.get(f"{base_url}/api/complaints/EDU-2026-0002", timeout=5).status_code == 403

    assert s_staff.post(f"{base_url}/api/complaints/EDU-2026-0001/accept", timeout=5).status_code == 200
    upd = s_staff.post(
        f"{base_url}/api/complaints/EDU-2026-0001/status",
        json={"status": "Resolved", "priority": "High", "note": "Gateway payment reconciled."},
        timeout=5,
    )
    assert upd.status_code == 200
    assert upd.json()["complaint"]["status"] == "Resolved"

    sn = s_staff.get(f"{base_url}/api/servicenow/preview/EDU-2026-0001", timeout=5)
    assert sn.status_code == 200
    assert sn.json()["incident_payload"]["assignment_group"] == "SN-Exam-Cell"

    s_stu = requests.Session()
    assert s_stu.post(f"{base_url}/api/auth/login", json={"email": "student@edumate.edu", "password": "Student@123"}).status_code == 200
    assert s_stu.post(
        f"{base_url}/api/feedback",
        json={"ticket_id": "EDU-2026-0001", "rating": 5, "department_rating": 5, "resolution_satisfied": True, "comment": "Fast!"},
        timeout=5,
    ).status_code == 201
    assert s_stu.post(
        f"{base_url}/api/feedback",
        json={"ticket_id": "EDU-2026-0001", "rating": 4, "department_rating": 4, "resolution_satisfied": True, "comment": "Dup"},
        timeout=5,
    ).status_code == 409

    db = SessionLocal()
    try:
        t = db.query(Complaint).filter(Complaint.ticket_id == "EDU-2026-0002").first()
        t.sla_deadline_at = datetime.now(timezone.utc) - timedelta(hours=3)
        db.commit()
    finally:
        db.close()

    s_adm = requests.Session()
    assert s_adm.post(f"{base_url}/api/auth/login", json={"email": "admin@edumate.edu", "password": "Admin@123"}).status_code == 200
    esc = s_adm.get(f"{base_url}/api/escalations", timeout=5)
    assert esc.status_code == 200
    assert "EDU-2026-0002" in [x["ticket_id"] for x in esc.json()["overdue_tickets"]]


def test_ai_assistant_kb_triage_analytics_and_csv_export(base_url):
    s_stu = requests.Session()
    assert s_stu.post(f"{base_url}/api/auth/login", json={"email": "student@edumate.edu", "password": "Student@123"}).status_code == 200

    ask1 = s_stu.post(f"{base_url}/api/assistant/ask", json={"query": "How can I report an attendance issue?", "language": "en"}, timeout=5)
    assert ask1.status_code == 200
    assert "Academic Department" in ask1.json()["reply"]

    ask_tid = s_stu.post(f"{base_url}/api/assistant/ask", json={"query": "Check status of EDU-2026-0001", "language": "en"}, timeout=5)
    assert ask_tid.status_code == 200
    assert "EDU-2026-0001" in ask_tid.json()["reply"]

    triage_stats = s_stu.get(f"{base_url}/api/triage/analytics", timeout=5)
    assert triage_stats.status_code == 200
    assert triage_stats.json()["benchmark"]["total_test_samples"] > 0

    s_adm = requests.Session()
    assert s_adm.post(f"{base_url}/api/auth/login", json={"email": "admin@edumate.edu", "password": "Admin@123"}).status_code == 200
    assert s_adm.get(f"{base_url}/api/admin/overview", timeout=5).json()["total_requests"] >= 6
    csv_resp = s_adm.get(f"{base_url}/api/admin/reports/export", timeout=5)
    assert csv_resp.status_code == 200
    assert "Ticket ID,Title,Category" in csv_resp.text


def test_seven_languages_across_student_staff_admin(base_url):
    samples = [
        ("ta", "வருகைப்பதிவு புகார்", "எனது வருகைப்பதிவு புதுப்பிக்கப்படவில்லை.", "Attendance", "Academic Department"),
        ("kn", "ಹಾಜರಾತಿ ಸಮಸ್ಯೆ", "ನನ್ನ ಹಾಜರಾತಿ ಇನ್ನೂ ನವೀಕರಿಸಲಾಗಿಲ್ಲ.", "Attendance", "Academic Department"),
        ("ml", "ഹാജർ പരാതി", "എന്റെ ഹാജർ ഇതുവരെ അപ്‌ഡേറ്റ് ചെയ്തിട്ടില്ല.", "Attendance", "Academic Department"),
        ("mr", "परीक्षा शुल्क तक्रार", "मी परीक्षा शुल्क भरले आहे पण पोर्टलवर दिसत नाही.", "Examination and Results", "Examination Cell"),
    ]
    s_stu = requests.Session()
    assert s_stu.post(f"{base_url}/api/auth/login", json={"email": "student@edumate.edu", "password": "Student@123"}).status_code == 200

    created_tickets = []
    for lang_code, title, desc, exp_cat, exp_dept in samples:
        prof = s_stu.put(f"{base_url}/api/auth/profile", json={"preferred_language": lang_code}, timeout=5)
        assert prof.status_code == 200
        assert prof.json()["user"]["preferred_language"] == lang_code

        res = s_stu.post(
            f"{base_url}/api/complaints",
            json={"title": title, "description": desc, "preferred_language": lang_code, "submission_channel": "voice"},
            timeout=5,
        )
        assert res.status_code == 201
        c = res.json()["complaint"]
        assert c["original_language"] == lang_code
        assert c["description"] == desc
        assert c["category"] == exp_cat
        assert c["department_name"] == exp_dept
        created_tickets.append((lang_code, c["ticket_id"]))

        kb = s_stu.get(f"{base_url}/api/kb?lang={lang_code}", timeout=5)
        assert kb.status_code == 200
        assert len(kb.json()["articles"]) >= 7

        ask = s_stu.post(f"{base_url}/api/assistant/ask", json={"query": desc, "language": lang_code}, timeout=5)
        assert ask.status_code == 200
        assert ask.json()["language"] == lang_code

    # Staff translates Tamil, Kannada, Malayalam complaints to English and saves language pref
    s_staff = requests.Session()
    assert s_staff.post(f"{base_url}/api/auth/login", json={"email": "staff.academics@edumate.edu", "password": "Staff@123"}).status_code == 200
    assert s_staff.put(f"{base_url}/api/auth/profile", json={"preferred_language": "ta"}, timeout=5).status_code == 200
    for lang_code, tid in created_tickets[:3]:
        tr = s_staff.post(f"{base_url}/api/complaints/{tid}/translate", json={"target_lang": "en"}, timeout=5)
        assert tr.status_code == 200
        assert tr.json()["original_language"] == lang_code
        assert "attendance" in tr.json()["translated_description"].lower()

    # Admin checks honest translation_available flag for arbitrary uncached free text
    s_adm = requests.Session()
    assert s_adm.post(f"{base_url}/api/auth/login", json={"email": "admin@edumate.edu", "password": "Admin@123"}).status_code == 200
    assert s_adm.put(f"{base_url}/api/auth/profile", json={"preferred_language": "mr"}, timeout=5).status_code == 200
    honest = s_adm.post(f"{base_url}/api/translate", json={"text": "வளாகத்தில் புதிய நாற்காலிகள் தேவை", "target_lang": "en"}, timeout=5)
    assert honest.status_code == 200
    assert honest.json()["translation_available"] is False
    assert "TRANSLATE_API_KEY" in honest.json()["notice"]


def test_multiple_optional_attachments_and_permissions(base_url):
    s_stu = requests.Session()
    assert s_stu.post(f"{base_url}/api/auth/login", json={"email": "student@edumate.edu", "password": "Student@123"}, timeout=5).status_code == 200

    # 1. Submitting with NO attachment works without blocking (multipart empty file)
    no_att = s_stu.post(
        f"{base_url}/api/complaints",
        data={"title": "No attachment test", "description": "Attendance is missing for Wednesday lab."},
        files={"attachments": ("", b"", "application/octet-stream")},
        timeout=5,
    )
    assert no_att.status_code == 201
    assert no_att.json()["complaint"]["attachments"] == []

    # 2. Reject invalid file extension (.exe) without creating complaint
    bad_ext = s_stu.post(
        f"{base_url}/api/complaints",
        data={"title": "Bad attachment", "description": "Testing disallowed file extension."},
        files={"attachments": ("malware.exe", b"MZ...", "application/octet-stream")},
        timeout=5,
    )
    assert bad_ext.status_code == 400

    # 3. Multiple attachments (.pdf, .png, .docx) stored, linked to ticket ID, and logged in timeline
    multi = s_stu.post(
        f"{base_url}/api/complaints",
        data={
            "title": "Hall ticket & exam fee receipt",
            "description": "Attached receipt PDF, screenshot PNG, and letter DOCX for Examination Cell.",
            "preferred_language": "en",
        },
        files=[
            ("attachments", ("receipt.pdf", b"%PDF-1.4 sample receipt", "application/pdf")),
            ("attachments", ("screenshot.png", b"\x89PNG\r\n\x1a\nfake", "image/png")),
            ("attachments", ("letter.docx", b"PK\x03\x04sample", "application/vnd.openxmlformats-officedocument.wordprocessingml.document")),
        ],
        timeout=5,
    )
    assert multi.status_code == 201
    comp = multi.json()["complaint"]
    atts = comp["attachments"]
    assert len(atts) == 3
    assert [a["original_filename"] for a in atts] == ["receipt.pdf", "screenshot.png", "letter.docx"]
    assert atts[1]["is_image"] is True
    assert any("Attached 3 supporting file(s)" in (h.get("note") or "") for h in comp["status_history"])

    # 4. Authorized student owner, Exam Cell staff, and Admin can view (?inline=1) & download; other student/staff blocked (403)
    att_url = atts[0]["download_url"]
    view_url = atts[1]["view_url"]
    assert s_stu.get(f"{base_url}{att_url}", timeout=5).status_code == 200
    assert s_stu.get(f"{base_url}{view_url}", timeout=5).status_code == 200

    s_exam = requests.Session()
    assert s_exam.post(f"{base_url}/api/auth/login", json={"email": "staff.exam@edumate.edu", "password": "Staff@123"}, timeout=5).status_code == 200
    assert s_exam.get(f"{base_url}{att_url}", timeout=5).status_code == 200
    assert s_exam.get(f"{base_url}{view_url}", timeout=5).status_code == 200

    s_adm = requests.Session()
    assert s_adm.post(f"{base_url}/api/auth/login", json={"email": "admin@edumate.edu", "password": "Admin@123"}, timeout=5).status_code == 200
    assert s_adm.get(f"{base_url}{att_url}", timeout=5).status_code == 200

    s_other_stu = requests.Session()
    assert s_other_stu.post(f"{base_url}/api/auth/login", json={"email": "divya@edumate.edu", "password": "Student@123"}, timeout=5).status_code == 200
    assert s_other_stu.get(f"{base_url}{att_url}", timeout=5).status_code == 403

    s_other_staff = requests.Session()
    assert s_other_staff.post(f"{base_url}/api/auth/login", json={"email": "staff.academics@edumate.edu", "password": "Staff@123"}, timeout=5).status_code == 200
    assert s_other_staff.get(f"{base_url}{att_url}", timeout=5).status_code == 403


def test_smart_campus_navigation_and_admin_crud(base_url):
    # Verify all 7 languages have Campus Navigation UI strings
    i18n = requests.get(f"{base_url}/api/i18n", timeout=5).json()
    for lang in ("en", "te", "hi", "ta", "kn", "ml", "mr"):
        assert "campus_navigation" in i18n[lang]
        assert "sample_map_notice" in i18n[lang]

    s_stu = requests.Session()
    assert s_stu.post(f"{base_url}/api/auth/login", json={"email": "student@edumate.edu", "password": "Student@123"}, timeout=5).status_code == 200

    # Student views campus map, sees sample notice flag, and all 12 categories
    cmap = s_stu.get(f"{base_url}/api/campus/map", timeout=5)
    assert cmap.status_code == 200
    cdata = cmap.json()
    assert cdata["config"]["is_sample_data"] is True
    assert len(cdata["categories"]) == 12
    locs = cdata["locations"]
    assert len(locs) >= 12
    by_code = {l["code"]: l for l in locs if l.get("code")}

    # Shortest vs Accessible route between LAB-CS1 and DEPT-EX (stairs shortcut = 80m vs accessible ramp = 160m)
    lab_id = by_code["LAB-CS1"]["id"]
    dept_id = by_code["DEPT-EX"]["id"]
    r_short = s_stu.get(f"{base_url}/api/campus/route?from_id={lab_id}&to_id={dept_id}&accessible_only=false", timeout=5)
    assert r_short.status_code == 200
    assert r_short.json()["total_distance_meters"] == 80.0
    assert r_short.json()["is_fully_accessible"] is False
    assert r_short.json()["is_sample_data"] is True
    assert r_short.json()["external_map_url"] is None  # No fake GPS URL when unconfigured

    r_acc = s_stu.get(f"{base_url}/api/campus/route?from_id={lab_id}&to_id={dept_id}&accessible_only=true", timeout=5)
    assert r_acc.status_code == 200
    assert r_acc.json()["is_fully_accessible"] is True
    assert r_acc.json()["total_distance_meters"] > 80.0

    # Student cannot mutate campus locations (403)
    assert s_stu.post(f"{base_url}/api/campus/locations", json={"name": "Rogue", "category": "Library"}, timeout=5).status_code == 403

    # Admin creates location with GPS coordinates, adds path, configures OpenStreetMap & map image
    s_adm = requests.Session()
    assert s_adm.post(f"{base_url}/api/auth/login", json={"email": "admin@edumate.edu", "password": "Admin@123"}, timeout=5).status_code == 200

    new_loc = s_adm.post(
        f"{base_url}/api/campus/locations",
        json={
            "name": "Sports Arena",
            "code": "SPRT-1",
            "category": "Auditorium",
            "building_floor": "West Ground",
            "x_pct": 15.0,
            "y_pct": 20.0,
            "latitude": 17.4455,
            "longitude": 78.3489,
            "is_accessible": True,
            "is_sample": False,
        },
        timeout=5,
    )
    assert new_loc.status_code == 201
    new_loc_id = new_loc.json()["location"]["id"]

    # Edit location
    upd_loc = s_adm.put(
        f"{base_url}/api/campus/locations/{new_loc_id}",
        json={"building_floor": "West Ground - Gate 2", "latitude": 17.4460, "longitude": 78.3490},
        timeout=5,
    )
    assert upd_loc.status_code == 200
    assert upd_loc.json()["location"]["building_floor"] == "West Ground - Gate 2"

    # Update GPS on start node & configure OpenStreetMap + upload custom SVG map image
    assert s_adm.put(
        f"{base_url}/api/campus/locations/{lab_id}",
        json={"latitude": 17.4440, "longitude": 78.3470},
        timeout=5,
    ).status_code == 200

    new_path = s_adm.post(
        f"{base_url}/api/campus/paths",
        json={"from_location_id": lab_id, "to_location_id": new_loc_id, "distance_meters": 140, "is_accessible": True, "path_note": "West track walkway"},
        timeout=5,
    )
    assert new_path.status_code == 201
    path_id = new_path.json()["id"]

    cfg_up = s_adm.post(
        f"{base_url}/api/campus/map-config",
        data={"campus_map_title": "Real Campus Map", "campus_map_mode": "verified", "external_map_provider": "openstreetmap"},
        files={"map_image": ("campus.svg", b"<svg xmlns='http://www.w3.org/2000/svg' width='100' height='100'></svg>", "image/svg+xml")},
        timeout=5,
    )
    assert cfg_up.status_code == 200
    assert cfg_up.json()["config"]["is_sample_data"] is False
    assert cfg_up.json()["config"]["has_custom_image"] is True
    assert s_stu.get(f"{base_url}/api/campus/map-image", timeout=5).status_code == 200

    # Route now includes external OpenStreetMap URL because real GPS coords & provider are configured
    r_ext = s_stu.get(f"{base_url}/api/campus/route?from_id={lab_id}&to_id={new_loc_id}&accessible_only=true", timeout=5)
    assert r_ext.status_code == 200
    assert "openstreetmap.org/directions" in (r_ext.json()["external_map_url"] or "")

    # Cleanup test path and location
    assert s_adm.delete(f"{base_url}/api/campus/paths/{path_id}", timeout=5).status_code == 200
    assert s_adm.delete(f"{base_url}/api/campus/locations/{new_loc_id}", timeout=5).status_code == 200


def test_ai_duplicate_detection_semantic_privacy_and_staff_review(base_url):
    s_adm = requests.Session()
    assert s_adm.post(f"{base_url}/api/auth/login", json={"email": "admin@edumate.edu", "password": "Admin@123"}, timeout=5).status_code == 200

    # Provision two isolated students via admin API
    for email, name, roll in [
        ("dup.a@edumate.edu", "Dup Student A", "CS26A1"),
        ("dup.b@edumate.edu", "Dup Student B", "CS26B1"),
    ]:
        cu = s_adm.post(
            f"{base_url}/api/admin/users",
            json={"full_name": name, "email": email, "password": "User@1234", "role": "student", "roll_number": roll},
            timeout=5,
        )
        assert cu.status_code in (200, 201, 409)

    s_a = requests.Session()
    assert s_a.post(f"{base_url}/api/auth/login", json={"email": "dup.a@edumate.edu", "password": "User@1234"}, timeout=5).status_code == 200
    s_b = requests.Session()
    assert s_b.post(f"{base_url}/api/auth/login", json={"email": "dup.b@edumate.edu", "password": "User@1234"}, timeout=5).status_code == 200
    s_exam = requests.Session()
    assert s_exam.post(f"{base_url}/api/auth/login", json={"email": "staff.exam@edumate.edu", "password": "Staff@123"}, timeout=5).status_code == 200
    s_acad = requests.Session()
    assert s_acad.post(f"{base_url}/api/auth/login", json={"email": "staff.academics@edumate.edu", "password": "Staff@123"}, timeout=5).status_code == 200

    # 1. Student A creates initial open Exam complaint
    r1 = s_a.post(
        f"{base_url}/api/complaints",
        data={
            "title": "Exam fee payment missing on portal",
            "description": "I paid my examination fee online via UPI yesterday, but the receipt is still not reflected on my portal and my hall ticket is blocked.",
            "category": "Examination and Results",
            "priority": "High",
            "preferred_language": "en",
        },
        timeout=5,
    )
    assert r1.status_code == 201
    t1 = r1.json()["complaint"]["ticket_id"]

    # 2. Exact duplicate pre-check
    p_exact = s_a.post(
        f"{base_url}/api/complaints/preview-triage",
        json={
            "title": "Exam fee payment missing on portal",
            "description": "I paid my examination fee online via UPI yesterday, but the receipt is still not reflected on my portal and my hall ticket is blocked.",
            "category": "Examination and Results",
        },
        timeout=5,
    )
    assert p_exact.status_code == 200
    cands_exact = p_exact.json()["duplicate_candidates"]
    assert any(c["ticket_id"] == t1 and c["status"] == "Assigned" for c in cands_exact)

    # 3. Semantically similar complaint pre-check (paraphrased without identical keywords)
    p_sem = s_a.post(
        f"{base_url}/api/complaints/preview-triage",
        json={
            "title": "Exam payment uncredited",
            "description": "Online examination payment completed yet the student website fails to show updated admit card status.",
            "category": "Examination and Results",
        },
        timeout=5,
    )
    assert p_sem.status_code == 200
    assert p_sem.json()["duplicate_ticket_id"] == t1
    assert p_sem.json()["duplicate_candidates"][0]["category"] == "Examination and Results"

    # 4. Cross-user privacy: Student B must NEVER see Student A's complaint in duplicate checks
    p_priv = s_b.post(
        f"{base_url}/api/complaints/preview-triage",
        json={
            "title": "Exam fee payment missing on portal",
            "description": "I paid my examination fee online via UPI yesterday, but the receipt is still not reflected on my portal and my hall ticket is blocked.",
            "category": "Examination and Results",
        },
        timeout=5,
    )
    assert p_priv.status_code == 200
    assert p_priv.json()["duplicate_ticket_id"] is None
    assert p_priv.json()["duplicate_candidates"] == []

    # 5. Unrelated complaint must not false-trigger
    p_unrel = s_a.post(
        f"{base_url}/api/complaints/preview-triage",
        json={
            "title": "Hostel water cooler leaking",
            "description": "The drinking water cooler on the third floor of Hostel Block C is dripping water on the corridor floor.",
            "category": "Hostel",
        },
        timeout=5,
    )
    assert p_unrel.status_code == 200
    assert p_unrel.json()["duplicate_ticket_id"] is None

    # 6. Different categories sharing generic wording ("portal not updated") must NOT false-trigger across categories
    r_lib = s_a.post(
        f"{base_url}/api/complaints",
        data={
            "title": "Portal not updated yet",
            "description": "Returned record is still not updated on the student portal dashboard.",
            "category": "Library",
            "priority": "Low",
            "preferred_language": "en",
        },
        timeout=5,
    )
    assert r_lib.status_code == 201
    t_lib = r_lib.json()["complaint"]["ticket_id"]

    p_diff_cat = s_a.post(
        f"{base_url}/api/complaints/preview-triage",
        json={
            "title": "Portal not updated yet",
            "description": "Lab attendance record is still not updated on the student portal dashboard.",
            "category": "Attendance",
        },
        timeout=5,
    )
    assert p_diff_cat.status_code == 200
    assert all(c["ticket_id"] != t_lib for c in p_diff_cat.json()["duplicate_candidates"])

    # 7. Student can STILL submit a legitimate separate complaint even when duplicate warning exists
    r2 = s_a.post(
        f"{base_url}/api/complaints",
        data={
            "title": "Second attempt payment missing on portal",
            "description": "I paid my examination fee online via UPI again for supplementary subject, receipt not reflected and hall ticket blocked.",
            "category": "Examination and Results",
            "priority": "High",
            "preferred_language": "en",
        },
        timeout=5,
    )
    assert r2.status_code == 201
    t2 = r2.json()["complaint"]["ticket_id"]
    assert t2 != t1
    assert r2.json()["complaint"]["potential_duplicate_of"] == t1

    detail_t2 = s_a.get(f"{base_url}/api/complaints/{t2}", timeout=5)
    assert detail_t2.status_code == 200
    assert detail_t2.json()["complaint"]["duplicate_reference"]["ticket_id"] == t1

    # 8. RBAC & non-destructive Staff/Admin duplicate review
    assert s_a.post(f"{base_url}/api/complaints/{t2}/review-duplicate", json={"decision": "confirm"}, timeout=5).status_code == 403
    assert s_acad.post(f"{base_url}/api/complaints/{t2}/review-duplicate", json={"decision": "confirm"}, timeout=5).status_code == 403

    rev_confirm = s_exam.post(
        f"{base_url}/api/complaints/{t2}/review-duplicate",
        json={"decision": "confirm", "note": "Linked receipt review"},
        timeout=5,
    )
    assert rev_confirm.status_code == 200
    assert rev_confirm.json()["complaint"]["ai_classification"]["verified_accurate"] is True
    assert rev_confirm.json()["complaint"]["potential_duplicate_of"] == t1
    # Both original records and histories preserved (no auto-merge/deletion)
    assert s_a.get(f"{base_url}/api/complaints/{t1}", timeout=5).status_code == 200
    assert s_a.get(f"{base_url}/api/complaints/{t2}", timeout=5).status_code == 200

    rev_dismiss = s_adm.post(
        f"{base_url}/api/complaints/{t2}/review-duplicate",
        json={"decision": "dismiss", "note": "Separate supplementary exam fee transaction"},
        timeout=5,
    )
    assert rev_dismiss.status_code == 200
    assert rev_dismiss.json()["complaint"]["potential_duplicate_of"] is None
    assert rev_dismiss.json()["complaint"]["ai_classification"]["verified_accurate"] is False
    assert s_a.get(f"{base_url}/api/complaints/{t1}", timeout=5).status_code == 200
    assert len(rev_dismiss.json()["complaint"]["status_history"]) >= 2

