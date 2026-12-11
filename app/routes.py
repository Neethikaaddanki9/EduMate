"""Complete REST API routes for EduMate Student, Staff, and Admin workflows."""

from __future__ import annotations

import csv
import io
import smtplib
import uuid
from datetime import datetime, timedelta, timezone
from email.message import EmailMessage
from pathlib import Path
from typing import Any, Optional
from urllib.parse import urlencode

import requests as http_requests
from sqlalchemy import func, text
from sqlalchemy.orm import Session
from starlette.requests import Request
from starlette.responses import FileResponse, JSONResponse, RedirectResponse, Response

from app.ai_triage import CATEGORY_TO_DEPARTMENT, sync_benchmark_to_db, triage_engine
from app.assistant import answer_student_query
from app.auth import (
    create_password_reset_token,
    create_session_token,
    get_current_user,
    hash_password,
    require_auth,
    validate_password_strength,
    verify_password,
    verify_password_reset_token,
)
from app.campus_nav import CAMPUS_CATEGORIES, find_campus_route, get_campus_config
from app.config import settings
from app.database import SessionLocal
from app.models import (
    AIClassificationRecord,
    Assignment,
    Attachment,
    CampusLocation,
    CampusPath,
    Complaint,
    ComplaintStatusHistory,
    Department,
    EscalationRecord,
    Feedback,
    KnowledgeBaseArticle,
    Notification,
    ServiceLevelAgreement,
    StaffProfile,
    StudentProfile,
    SystemSetting,
    TriageBenchmarkRun,
    User,
)
from app.multilingual import LANGUAGE_META, SUPPORTED_LANGUAGES, get_i18n_bundle, translate_text
from app.workflows import (
    create_notification,
    review_duplicate_complaint,
    run_auto_escalation_check,
    submit_complaint_workflow,
)


def _get_db() -> Session:
    return SessionLocal()


def _serialize_user(user: User, db: Session) -> dict[str, Any]:
    data: dict[str, Any] = {
        "id": user.id,
        "full_name": user.full_name,
        "email": user.email,
        "role": user.role,
        "preferred_language": user.preferred_language,
        "is_active": user.is_active,
        "created_at": user.created_at.isoformat() if user.created_at else None,
    }
    if user.role == "student" and user.student_profile:
        data["student_profile"] = {
            "roll_number": user.student_profile.roll_number,
            "program": user.student_profile.program,
            "semester": user.student_profile.semester,
            "hostel_resident": user.student_profile.hostel_resident,
            "phone": user.student_profile.phone,
        }
    if user.role == "staff" and user.staff_profile:
        dept = db.query(Department).filter(Department.id == user.staff_profile.department_id).first()
        data["staff_profile"] = {
            "employee_id": user.staff_profile.employee_id,
            "department_id": user.staff_profile.department_id,
            "department_name": dept.name if dept else None,
            "designation": user.staff_profile.designation,
            "specialization": user.staff_profile.specialization,
            "is_available": user.staff_profile.is_available,
        }
    return data


def _serialize_complaint(c: Complaint, viewer: User, db: Session, include_details: bool = False) -> dict[str, Any]:
    dept = db.query(Department).filter(Department.id == c.department_id).first() if c.department_id else None
    latest_assign = (
        db.query(Assignment)
        .filter(Assignment.complaint_id == c.id)
        .order_by(Assignment.assigned_at.desc())
        .first()
    )
    staff_user = db.query(User).filter(User.id == latest_assign.staff_id).first() if (latest_assign and latest_assign.staff_id) else None

    # Protect student identity on anonymous complaints from non-owners
    hide_identity = c.is_anonymous and viewer.id != c.student_id
    student_name = "Anonymous Student" if hide_identity else (c.student.full_name if c.student else "Unknown")
    student_email = "Confidential" if hide_identity else (c.student.email if c.student else "")

    now = datetime.now(timezone.utc)
    sla = c.sla_deadline_at.replace(tzinfo=timezone.utc) if (c.sla_deadline_at and c.sla_deadline_at.tzinfo is None) else c.sla_deadline_at
    is_overdue = bool(sla and now > sla and c.status not in ("Resolved", "Closed"))
    hours_overdue = round((now - sla).total_seconds() / 3600.0, 1) if is_overdue and sla else 0.0

    item: dict[str, Any] = {
        "id": c.id,
        "ticket_id": c.ticket_id,
        "title": c.title,
        "description": c.description,
        "original_language": c.original_language,
        "translated_description_en": c.translated_description_en,
        "category": c.category,
        "priority": c.priority,
        "status": c.status,
        "department_id": c.department_id,
        "department_name": dept.name if dept else "Unassigned",
        "assignment_group": dept.assignment_group if dept else "SN-General-Queue",
        "assigned_staff_id": staff_user.id if staff_user else None,
        "assigned_staff_name": staff_user.full_name if staff_user else "Unassigned",
        "accepted_by_staff": latest_assign.accepted_by_staff if latest_assign else False,
        "student_name": student_name,
        "student_email": student_email,
        "is_anonymous": c.is_anonymous,
        "submission_channel": c.submission_channel,
        "sentiment": c.sentiment,
        "urgency_score": c.urgency_score,
        "is_flagged_human_review": c.is_flagged_human_review,
        "potential_duplicate_of": c.potential_duplicate_of,
        "similarity_score": c.similarity_score,
        "is_overdue": is_overdue,
        "hours_overdue": hours_overdue,
        "expected_resolution_at": c.expected_resolution_at.isoformat() if c.expected_resolution_at else None,
        "sla_deadline_at": c.sla_deadline_at.isoformat() if c.sla_deadline_at else None,
        "resolved_at": c.resolved_at.isoformat() if c.resolved_at else None,
        "created_at": c.created_at.isoformat() if c.created_at else None,
        "updated_at": c.updated_at.isoformat() if c.updated_at else None,
        "has_feedback": c.feedback is not None,
    }

    if include_details:
        history = (
            db.query(ComplaintStatusHistory)
            .filter(ComplaintStatusHistory.complaint_id == c.id)
            .order_by(ComplaintStatusHistory.created_at.asc())
            .all()
        )
        ai_rec = (
            db.query(AIClassificationRecord)
            .filter(AIClassificationRecord.complaint_id == c.id)
            .order_by(AIClassificationRecord.created_at.desc())
            .first()
        )
        attachments = db.query(Attachment).filter(Attachment.complaint_id == c.id).all()
        item["status_history"] = [
            {
                "old_status": h.old_status,
                "new_status": h.new_status,
                "note": h.note,
                "changed_by": "Confidential" if (c.is_anonymous and h.changed_by_user_id == c.student_id and viewer.id != c.student_id) else (h.changed_by.full_name if h.changed_by else "EduMate System"),
                "created_at": h.created_at.isoformat() if h.created_at else None,
            }
            for h in history
            if (h.is_public or viewer.role in ("staff", "admin"))
        ]
        item["ai_classification"] = (
            {
                "model_used": ai_rec.model_used,
                "predicted_category": ai_rec.predicted_category,
                "predicted_priority": ai_rec.predicted_priority,
                "predicted_department": ai_rec.predicted_department,
                "confidence_score": ai_rec.confidence_score,
                "sentiment": ai_rec.sentiment,
                "urgency_level": ai_rec.urgency_level,
                "urgency_score": ai_rec.urgency_score,
                "classification_time_ms": ai_rec.classification_time_ms,
                "duplicate_ticket_id": ai_rec.duplicate_ticket_id,
                "duplicate_score": ai_rec.duplicate_score,
                "verified_accurate": ai_rec.verified_accurate,
                "explanation": ai_rec.explanation,
            }
            if ai_rec
            else None
        )
        dup_ref_obj = (
            db.query(Complaint).filter(Complaint.ticket_id == c.potential_duplicate_of).first()
            if c.potential_duplicate_of
            else None
        )
        if dup_ref_obj and (viewer.role in ("staff", "admin") or dup_ref_obj.student_id == viewer.id):
            dup_dept = db.query(Department).filter(Department.id == dup_ref_obj.department_id).first() if dup_ref_obj.department_id else None
            item["duplicate_reference"] = {
                "ticket_id": dup_ref_obj.ticket_id,
                "title": dup_ref_obj.title,
                "description": (dup_ref_obj.description or "")[:240],
                "category": dup_ref_obj.category,
                "department": dup_dept.name if dup_dept else "Unassigned",
                "status": dup_ref_obj.status,
                "priority": dup_ref_obj.priority,
                "similarity_score": c.similarity_score,
            }
        else:
            item["duplicate_reference"] = None
        item["attachments"] = [
            {
                "id": a.id,
                "original_filename": a.original_filename,
                "file_size": a.file_size,
                "content_type": a.content_type,
                "is_image": bool((a.content_type or "").startswith("image/") or Path(a.original_filename).suffix.lower() in {".png", ".jpg", ".jpeg"}),
                "view_url": f"/api/attachments/{a.id}/download?inline=1",
                "download_url": f"/api/attachments/{a.id}/download",
            }
            for a in attachments
        ]
        if c.feedback:
            item["feedback"] = {
                "rating": c.feedback.rating,
                "department_rating": c.feedback.department_rating,
                "resolution_satisfied": c.feedback.resolution_satisfied,
                "comment": c.feedback.comment,
                "created_at": c.feedback.created_at.isoformat() if c.feedback.created_at else None,
            }
    return item


# ---------- Health, Config & Localization ----------

async def api_health(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        db.execute(text("SELECT 1"))
        upload_ok = settings.UPLOAD_DIR.exists() and settings.UPLOAD_DIR.is_dir()
        return JSONResponse({
            "status": "ok",
            "app": settings.APP_NAME,
            "environment": settings.ENV,
            "database": "connected",
            "upload_storage": "ready" if upload_ok else "unavailable",
        })
    except Exception:
        return JSONResponse({"status": "error", "database": "unavailable"}, status_code=503)
    finally:
        db.close()


async def api_config(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        depts = db.query(Department).order_by(Department.name.asc()).all()
        return JSONResponse({
            "app_name": settings.APP_NAME,
            "tagline": settings.APP_TAGLINE,
            "slogan": settings.APP_SLOGAN,
            "environment": settings.ENV,
            "languages": list(SUPPORTED_LANGUAGES),
            "language_meta": LANGUAGE_META,
            "categories": list(CATEGORY_TO_DEPARTMENT.keys()),
            "departments": [{"id": d.id, "name": d.name, "code": d.code, "assignment_group": d.assignment_group} for d in depts],
            "integrations": {
                "google_oauth_configured": settings.google_oauth_configured,
                "external_ai_configured": settings.external_ai_configured,
                "translate_api_configured": bool(settings.TRANSLATE_API_KEY or settings.GEMINI_API_KEY),
                "servicenow_configured": settings.servicenow_configured,
                "smtp_configured": settings.smtp_configured,
            },
        })
    finally:
        db.close()


async def api_i18n(request: Request) -> JSONResponse:
    return JSONResponse(get_i18n_bundle())


async def api_translate(request: Request) -> JSONResponse:
    body = await request.json()
    text = body.get("text", "")
    target_lang = body.get("target_lang", "en")
    source_lang = body.get("source_lang")
    db = _get_db()
    try:
        res = translate_text(text, target_lang, source_lang=source_lang, db=db)
        db.commit()
        return JSONResponse(res)
    finally:
        db.close()


# ---------- Authentication (Sign In & Admin-Only Provisioning) ----------


async def api_login(request: Request) -> JSONResponse:
    body = await request.json()
    email = (body.get("email") or "").strip().lower()
    password = body.get("password") or ""
    remember_me = bool(body.get("remember_me", False))

    db = _get_db()
    try:
        user = db.query(User).filter(User.email == email).first()
        if not user or not verify_password(password, user.password_hash):
            return JSONResponse({"error": "Invalid email address or password."}, status_code=401)
        if not user.is_active:
            return JSONResponse({"error": "Your account has been deactivated. Contact an administrator."}, status_code=403)

        user.last_login = datetime.now(timezone.utc)
        db.commit()

        token = create_session_token(user.id, user.role, remember_me=remember_me)
        request.session["user_id"] = user.id
        unread = db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).count()

        resp = JSONResponse({
            "message": "Signed in successfully.",
            "user": _serialize_user(user, db),
            "unread_notifications": unread,
        })
        max_age = 86400 * 14 if remember_me else 43200
        is_https = (request.url.scheme == "https") or (request.headers.get("x-forwarded-proto") == "https")
        resp.set_cookie(
            key="edumate_session",
            value=token,
            max_age=max_age,
            httponly=True,
            secure=(settings.is_production and is_https),
            samesite="lax",
            path="/",
        )
        return resp
    finally:
        db.close()


async def api_logout(request: Request) -> JSONResponse:
    request.session.clear()
    resp = JSONResponse({"message": "Logged out successfully."})
    resp.delete_cookie("edumate_session", path="/")
    return resp


async def api_forgot_password(request: Request) -> JSONResponse:
    body = await request.json()
    email = (body.get("email") or "").strip().lower()
    db = _get_db()
    try:
        user = db.query(User).filter(User.email == email).first()
        payload: dict[str, Any] = {
            "message": "If an account exists for that email, password reset instructions have been processed."
        }
        if user:
            reset_token = create_password_reset_token(user.email)
            if settings.smtp_configured:
                try:
                    msg = EmailMessage()
                    msg["Subject"] = "EduMate Password Reset Token"
                    msg["From"] = settings.SMTP_FROM
                    msg["To"] = user.email
                    msg.set_content(f"Use this token within 60 minutes to reset your EduMate password:\n\n{reset_token}")
                    with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as smtp:
                        smtp.starttls()
                        smtp.login(settings.SMTP_USER, settings.SMTP_PASSWORD)
                        smtp.send_message(msg)
                except Exception:
                    pass
            elif settings.ENV == "development":
                payload["dev_reset_token"] = reset_token
            else:
                payload["message"] = "Password reset requires SMTP configuration or Administrator assistance in production."
        return JSONResponse(payload)
    finally:
        db.close()


async def api_reset_password(request: Request) -> JSONResponse:
    body = await request.json()
    token = body.get("token") or ""
    new_password = body.get("new_password") or ""
    ok_pw, pw_msg = validate_password_strength(new_password)
    if not ok_pw:
        return JSONResponse({"error": pw_msg}, status_code=400)
    email = verify_password_reset_token(token)
    if not email:
        return JSONResponse({"error": "Invalid or expired password reset token."}, status_code=400)
    db = _get_db()
    try:
        user = db.query(User).filter(User.email == email).first()
        if not user:
            return JSONResponse({"error": "Account not found."}, status_code=404)
        user.password_hash = hash_password(new_password)
        db.commit()
        return JSONResponse({"message": "Password updated successfully. Please sign in."})
    finally:
        db.close()


async def api_google_login(request: Request) -> JSONResponse:
    if not settings.google_oauth_configured:
        return JSONResponse(
            {
                "error": "Google Sign-In is not configured. Set GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET in environment variables to enable OAuth."
            },
            status_code=501,
        )
    redirect_uri = str(request.url_for("api_google_callback"))
    params = urlencode({
        "client_id": settings.GOOGLE_CLIENT_ID,
        "response_type": "code",
        "scope": "openid email profile",
        "redirect_uri": redirect_uri,
        "access_type": "online",
    })
    return JSONResponse({"auth_url": f"https://accounts.google.com/o/oauth2/v2/auth?{params}"})


async def api_google_callback(request: Request):
    if not settings.google_oauth_configured:
        return JSONResponse({"error": "Google OAuth not configured."}, status_code=501)
    code = request.query_params.get("code")
    if not code:
        return RedirectResponse(url="/?auth_error=missing_code")

    redirect_uri = str(request.url_for("api_google_callback"))
    try:
        token_resp = http_requests.post(
            "https://oauth2.googleapis.com/token",
            data={
                "code": code,
                "client_id": settings.GOOGLE_CLIENT_ID,
                "client_secret": settings.GOOGLE_CLIENT_SECRET,
                "redirect_uri": redirect_uri,
                "grant_type": "authorization_code",
            },
            timeout=10,
        )
        if token_resp.status_code != 200:
            return RedirectResponse(url="/?auth_error=oauth_token_failed")
        access_token = token_resp.json().get("access_token")
        info_resp = http_requests.get(
            "https://www.googleapis.com/oauth2/v2/userinfo",
            headers={"Authorization": f"Bearer {access_token}"},
            timeout=10,
        )
        email = (info_resp.json().get("email") or "").strip().lower()
    except Exception:
        return RedirectResponse(url="/?auth_error=oauth_network_error")

    db = _get_db()
    try:
        user = db.query(User).filter(User.email == email, User.is_active.is_(True)).first()
        if not user:
            return RedirectResponse(url="/?auth_error=account_not_provisioned")
        user.last_login = datetime.now(timezone.utc)
        db.commit()
        token = create_session_token(user.id, user.role, remember_me=True)
        request.session["user_id"] = user.id
        is_https = (request.url.scheme == "https") or (request.headers.get("x-forwarded-proto") == "https")
        resp = RedirectResponse(url="/")
        resp.set_cookie(
            key="edumate_session",
            value=token,
            max_age=86400 * 14,
            httponly=True,
            secure=(settings.is_production and is_https),
            samesite="lax",
            path="/",
        )
        return resp
    finally:
        db.close()


async def api_me(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user = get_current_user(request, db)
        if not user:
            return JSONResponse({"authenticated": False, "user": None}, status_code=200)
        unread = db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).count()
        return JSONResponse({
            "authenticated": True,
            "user": _serialize_user(user, db),
            "unread_notifications": unread,
        })
    finally:
        db.close()


async def api_update_profile(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err
        body = await request.json()
        if body.get("full_name"):
            user.full_name = body["full_name"].strip()
        if body.get("preferred_language") in SUPPORTED_LANGUAGES:
            user.preferred_language = body["preferred_language"]
        if user.role == "student" and user.student_profile:
            if "program" in body:
                user.student_profile.program = (body["program"] or "").strip()
            if "phone" in body:
                user.student_profile.phone = (body["phone"] or "").strip()
            if "hostel_resident" in body:
                user.student_profile.hostel_resident = bool(body["hostel_resident"])
        db.commit()
        return JSONResponse({"message": "Profile updated.", "user": _serialize_user(user, db)})
    finally:
        db.close()


# ---------- Complaints & AI Triage ----------

async def api_preview_triage(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err
        body = await request.json()
        title = (body.get("title") or "").strip()
        description = (body.get("description") or "").strip()
        requested_category = (body.get("category") or "").strip() or None
        requested_priority = (body.get("priority") or "").strip() or None
        raw_dept_id = body.get("department_id")
        try:
            requested_department_id = int(raw_dept_id) if raw_dept_id else None
        except (TypeError, ValueError):
            requested_department_id = None
        if not title and not description:
            return JSONResponse({"error": "Provide complaint text to analyze."}, status_code=400)
        tr = translate_text(f"{title}. {description}".strip(), "en", db=db)
        text_en = tr["translated_text"] if tr["provider"] != "untranslated_no_api" else description
        res = triage_engine.triage(
            title or "Student Complaint",
            text_en,
            db,
            requested_category=requested_category,
            requested_priority=requested_priority,
            student_id=user.id,
            viewer_role=user.role,
            requested_department_id=requested_department_id,
        )
        res["expected_resolution_at"] = res["expected_resolution_at"].isoformat()
        res["sla_deadline_at"] = res["sla_deadline_at"].isoformat()
        return JSONResponse(res)
    finally:
        db.close()


async def api_create_complaint(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["student", "admin"])
        if err:
            return err

        content_type = request.headers.get("content-type", "")
        upload_files = []
        if "multipart/form-data" in content_type or "application/x-www-form-urlencoded" in content_type:
            form = await request.form()
            title = (form.get("title") or "").strip()
            description = (form.get("description") or "").strip()
            category = form.get("category") or None
            priority = form.get("priority") or None
            dept_id_raw = form.get("department_id")
            department_id = int(dept_id_raw) if dept_id_raw and str(dept_id_raw).isdigit() else None
            preferred_language = form.get("preferred_language") or user.preferred_language
            is_anonymous = str(form.get("is_anonymous") or "false").lower() in ("true", "1", "yes", "on")
            submission_channel = form.get("submission_channel") or "web"
            raw_files = list(form.getlist("attachments")) + list(form.getlist("attachment"))
            upload_files = [f for f in raw_files if f and hasattr(f, "filename") and (f.filename or "").strip()]
        else:
            body = await request.json()
            title = (body.get("title") or "").strip()
            description = (body.get("description") or "").strip()
            category = body.get("category") or None
            priority = body.get("priority") or None
            dept_id_raw = body.get("department_id")
            department_id = int(dept_id_raw) if dept_id_raw else None
            preferred_language = body.get("preferred_language") or user.preferred_language
            is_anonymous = bool(body.get("is_anonymous", False))
            submission_channel = body.get("submission_channel") or "web"

        if len(title) < 3 or len(description) < 5:
            return JSONResponse(
                {"error": "Please provide a descriptive complaint title (3+ chars) and description (5+ chars)."},
                status_code=400,
            )

        # Validate all optional attachments securely before persisting complaint or writing to disk
        if len(upload_files) > 5:
            return JSONResponse({"error": "You can attach up to 5 files per complaint."}, status_code=400)

        staged_files: list[dict[str, Any]] = []
        for uf in upload_files:
            orig_name = Path(uf.filename).name.replace('"', "").strip()
            ext = Path(orig_name).suffix.lower()
            if not orig_name or ext not in settings.ALLOWED_EXTENSIONS:
                return JSONResponse(
                    {"error": f"Unsupported file type '{ext or 'unknown'}'. Allowed: {', '.join(sorted(settings.ALLOWED_EXTENSIONS))}"},
                    status_code=400,
                )
            file_bytes = await uf.read()
            if len(file_bytes) == 0:
                return JSONResponse({"error": f"Attachment '{orig_name}' is empty."}, status_code=400)
            if len(file_bytes) > settings.MAX_UPLOAD_BYTES:
                return JSONResponse({"error": f"Attachment '{orig_name}' exceeds maximum size of 5 MB."}, status_code=400)
            staged_files.append({
                "original_filename": orig_name,
                "stored_filename": f"{uuid.uuid4().hex}{ext}",
                "content_type": getattr(uf, "content_type", "application/octet-stream") or "application/octet-stream",
                "file_size": len(file_bytes),
                "bytes": file_bytes,
            })

        for sf in staged_files:
            (settings.UPLOAD_DIR / sf["stored_filename"]).write_bytes(sf["bytes"])

        res = submit_complaint_workflow(
            db=db,
            student=user,
            title=title,
            description=description,
            requested_category=category,
            requested_priority=priority,
            requested_department_id=department_id,
            preferred_language=preferred_language,
            is_anonymous=is_anonymous,
            submission_channel=submission_channel,
        )
        complaint: Complaint = res["complaint"]

        if staged_files:
            for sf in staged_files:
                db.add(
                    Attachment(
                        complaint_id=complaint.id,
                        uploaded_by=user.id,
                        original_filename=sf["original_filename"],
                        stored_filename=sf["stored_filename"],
                        content_type=sf["content_type"],
                        file_size=sf["file_size"],
                        file_data=sf["bytes"],
                    )
                )
            names = ", ".join(sf["original_filename"] for sf in staged_files)
            db.add(
                ComplaintStatusHistory(
                    complaint_id=complaint.id,
                    old_status="Submitted",
                    new_status="Submitted",
                    changed_by_user_id=user.id,
                    note=f"Attached {len(staged_files)} supporting file(s): {names}",
                    is_public=True,
                )
            )
        db.commit()

        return JSONResponse(
            {
                "message": f"Complaint submitted successfully as {complaint.ticket_id}.",
                "complaint": _serialize_complaint(complaint, user, db, include_details=True),
                "triage_result": {
                    **res["triage"],
                    "expected_resolution_at": res["triage"]["expected_resolution_at"].isoformat(),
                    "sla_deadline_at": res["triage"]["sla_deadline_at"].isoformat(),
                },
            },
            status_code=201,
        )
    finally:
        db.close()


async def api_list_complaints(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err

        # Run automatic SLA escalation check dynamically when loading queues
        run_auto_escalation_check(db)
        db.commit()

        q = db.query(Complaint)
        if user.role == "student":
            q = q.filter(Complaint.student_id == user.id)
        elif user.role == "staff":
            dept_id = user.staff_profile.department_id if user.staff_profile else None
            if dept_id:
                q = q.filter(Complaint.department_id == dept_id)
            else:
                # Fallback to explicit assignments for staff
                assigned_ids = [
                    a.complaint_id
                    for a in db.query(Assignment).filter(Assignment.staff_id == user.id).all()
                ]
                q = q.filter(Complaint.id.in_(assigned_ids or [-1]))

        params = request.query_params
        if params.get("category") and params["category"] != "All":
            q = q.filter(Complaint.category == params["category"])
        if params.get("priority") and params["priority"] != "All":
            q = q.filter(Complaint.priority == params["priority"])
        if params.get("status") and params["status"] != "All":
            q = q.filter(Complaint.status == params["status"])
        if params.get("search"):
            s = f"%{params['search'].strip()}%"
            q = q.filter((Complaint.ticket_id.ilike(s)) | (Complaint.title.ilike(s)) | (Complaint.description.ilike(s)))

        complaints = q.order_by(Complaint.created_at.desc()).all()
        serialized = [_serialize_complaint(c, user, db) for c in complaints]
        if params.get("overdue_only") == "true":
            serialized = [c for c in serialized if c["is_overdue"]]

        return JSONResponse({"complaints": serialized, "total": len(serialized)})
    finally:
        db.close()


async def api_get_complaint(request: Request) -> JSONResponse:
    ticket_id = request.path_params["ticket_id"]
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err
        c = db.query(Complaint).filter(Complaint.ticket_id == ticket_id).first()
        if not c:
            return JSONResponse({"error": "Complaint ticket not found."}, status_code=404)

        if user.role == "student" and c.student_id != user.id:
            return JSONResponse({"error": "You are not authorized to view another student's complaint."}, status_code=403)
        if user.role == "staff":
            staff_dept = user.staff_profile.department_id if user.staff_profile else None
            if c.department_id != staff_dept:
                return JSONResponse({"error": "This complaint belongs to another department."}, status_code=403)

        return JSONResponse({"complaint": _serialize_complaint(c, user, db, include_details=True)})
    finally:
        db.close()


async def api_download_attachment(request: Request):
    att_id = int(request.path_params["attachment_id"])
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err
        att = db.query(Attachment).filter(Attachment.id == att_id).first()
        if not att:
            return JSONResponse({"error": "Attachment not found."}, status_code=404)
        c = att.complaint
        if user.role == "student" and c.student_id != user.id:
            return JSONResponse({"error": "Access denied."}, status_code=403)
        if user.role == "staff":
            staff_dept = user.staff_profile.department_id if user.staff_profile else None
            if c.department_id != staff_dept:
                return JSONResponse({"error": "Access denied."}, status_code=403)

        file_path = settings.UPLOAD_DIR / att.stored_filename
        inline = request.query_params.get("inline") == "1"
        if file_path.exists():
            if inline:
                return FileResponse(
                    path=str(file_path),
                    media_type=att.content_type or "application/octet-stream",
                    headers={"Content-Disposition": f'inline; filename="{att.original_filename}"'},
                )
            return FileResponse(path=str(file_path), filename=att.original_filename)
        if att.file_data is not None:
            disp = "inline" if inline else "attachment"
            return Response(
                content=att.file_data,
                media_type=att.content_type or "application/octet-stream",
                headers={"Content-Disposition": f'{disp}; filename="{att.original_filename}"'},
            )
        return JSONResponse({"error": "Stored file missing."}, status_code=404)
    finally:
        db.close()


async def api_accept_assignment(request: Request) -> JSONResponse:
    ticket_id = request.path_params["ticket_id"]
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["staff", "admin"])
        if err:
            return err
        c = db.query(Complaint).filter(Complaint.ticket_id == ticket_id).first()
        if not c:
            return JSONResponse({"error": "Ticket not found."}, status_code=404)
        if user.role == "staff":
            staff_dept = user.staff_profile.department_id if user.staff_profile else None
            if c.department_id != staff_dept:
                return JSONResponse({"error": "Unauthorized department."}, status_code=403)

        assign = (
            db.query(Assignment)
            .filter(Assignment.complaint_id == c.id)
            .order_by(Assignment.assigned_at.desc())
            .first()
        )
        if assign:
            assign.accepted_by_staff = True
            assign.staff_id = user.id
        if c.status in ("Submitted", "Assigned"):
            old = c.status
            c.status = "In Progress"
            db.add(
                ComplaintStatusHistory(
                    complaint_id=c.id,
                    old_status=old,
                    new_status="In Progress",
                    changed_by_user_id=user.id,
                    note=f"Assignment accepted by {user.full_name}.",
                    is_public=True,
                )
            )
            create_notification(
                db,
                user_id=c.student_id,
                complaint_id=c.id,
                title=f"Ticket In Progress: {c.ticket_id}",
                message=f"{user.full_name} has accepted your ticket and begun working on it.",
                notification_type="info",
            )
        db.commit()
        return JSONResponse({"message": "Assignment accepted.", "complaint": _serialize_complaint(c, user, db, include_details=True)})
    finally:
        db.close()


async def api_update_complaint_status(request: Request) -> JSONResponse:
    ticket_id = request.path_params["ticket_id"]
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["staff", "admin"])
        if err:
            return err
        c = db.query(Complaint).filter(Complaint.ticket_id == ticket_id).first()
        if not c:
            return JSONResponse({"error": "Ticket not found."}, status_code=404)
        if user.role == "staff":
            staff_dept = user.staff_profile.department_id if user.staff_profile else None
            if c.department_id != staff_dept:
                return JSONResponse({"error": "You can only update complaints assigned to your department."}, status_code=403)

        body = await request.json()
        new_status = body.get("status") or c.status
        new_priority = body.get("priority") or c.priority
        note = (body.get("note") or "").strip()

        valid_statuses = {"Submitted", "Assigned", "In Progress", "Escalated", "Resolved", "Closed"}
        if new_status not in valid_statuses:
            return JSONResponse({"error": "Invalid ticket status."}, status_code=400)
        if new_priority not in ("High", "Medium", "Low"):
            return JSONResponse({"error": "Invalid priority."}, status_code=400)

        old_status = c.status
        c.status = new_status
        c.priority = new_priority
        c.updated_at = datetime.now(timezone.utc)
        if new_status == "Resolved" and not c.resolved_at:
            c.resolved_at = datetime.now(timezone.utc)
            # Mark any open escalation as resolved after escalation
            for esc in c.escalations:
                esc.resolved_after_escalation = True

        db.add(
            ComplaintStatusHistory(
                complaint_id=c.id,
                old_status=old_status,
                new_status=new_status,
                changed_by_user_id=user.id,
                note=note or f"Status changed from {old_status} to {new_status}.",
                is_public=True,
            )
        )

        notif_title = f"Ticket {new_status}: {c.ticket_id}"
        notif_msg = f"Status updated to '{new_status}'." + (f" Staff note: {note}" if note else "")
        ntype = "success" if new_status in ("Resolved", "Closed") else ("warning" if new_status == "Escalated" else "info")
        create_notification(db, user_id=c.student_id, complaint_id=c.id, title=notif_title, message=notif_msg, notification_type=ntype)

        db.commit()
        return JSONResponse({"message": "Complaint updated.", "complaint": _serialize_complaint(c, user, db, include_details=True)})
    finally:
        db.close()


async def api_review_duplicate(request: Request) -> JSONResponse:
    ticket_id = request.path_params["ticket_id"]
    body = await request.json()
    decision = (body.get("decision") or "").strip()
    note = (body.get("note") or "").strip() or None
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["staff", "admin"])
        if err:
            return err
        res = review_duplicate_complaint(db, ticket_id=ticket_id, reviewer=user, decision=decision, note=note)
        if not res["ok"]:
            return JSONResponse({"error": res["error"]}, status_code=res["status_code"])
        db.commit()
        return JSONResponse({
            "message": res["message"],
            "complaint": _serialize_complaint(res["complaint"], user, db, include_details=True),
        })
    finally:
        db.close()


async def api_translate_complaint(request: Request) -> JSONResponse:
    ticket_id = request.path_params["ticket_id"]
    body = await request.json()
    target_lang = body.get("target_lang", "en")
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err
        c = db.query(Complaint).filter(Complaint.ticket_id == ticket_id).first()
        if not c:
            return JSONResponse({"error": "Ticket not found."}, status_code=404)
        if user.role == "student" and c.student_id != user.id:
            return JSONResponse({"error": "Access denied."}, status_code=403)
        if user.role == "staff" and c.department_id != (user.staff_profile.department_id if user.staff_profile else None):
            return JSONResponse({"error": "Access denied."}, status_code=403)

        tr_title = translate_text(c.title, target_lang, source_lang=c.original_language, db=db)
        tr_desc = translate_text(c.description, target_lang, source_lang=c.original_language, db=db)
        db.commit()
        return JSONResponse({
            "ticket_id": c.ticket_id,
            "original_language": c.original_language,
            "target_lang": target_lang,
            "original_title": c.title,
            "original_description": c.description,
            "translated_title": tr_title["translated_text"],
            "translated_description": tr_desc["translated_text"],
            "provider": tr_desc["provider"],
            "translation_available": tr_desc["translation_available"],
            "notice": tr_desc.get("notice", ""),
        })
    finally:
        db.close()


# ---------- AI Triage Dashboard ----------

async def api_triage_analytics(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err

        benchmark = sync_benchmark_to_db(db)
        db.commit()

        records = db.query(AIClassificationRecord).order_by(AIClassificationRecord.created_at.desc()).all()
        total_analyzed = len(records)
        avg_time_ms = round(sum(r.classification_time_ms for r in records) / total_analyzed, 2) if total_analyzed else 0.0

        verified_records = [r for r in records if r.verified_accurate is not None]
        live_accuracy = (
            round(100.0 * sum(1 for r in verified_records if r.verified_accurate) / len(verified_records), 1)
            if verified_records
            else None
        )

        # Routing success rate: complaints successfully routed to a department without override
        routed_count = db.query(Complaint).filter(Complaint.department_id.isnot(None)).count()
        total_complaints = db.query(Complaint).count()
        routing_success_rate = round(100.0 * routed_count / total_complaints, 1) if total_complaints else 0.0

        cat_rows = db.query(Complaint.category, func.count(Complaint.id)).group_by(Complaint.category).all()
        prio_rows = db.query(Complaint.priority, func.count(Complaint.id)).group_by(Complaint.priority).all()
        sent_rows = db.query(Complaint.sentiment, func.count(Complaint.id)).group_by(Complaint.sentiment).all()

        recent_records = []
        for r in records[:12]:
            comp = r.complaint
            recent_records.append({
                "ticket_id": comp.ticket_id if comp else f"#{r.complaint_id}",
                "title": comp.title if comp else "",
                "predicted_category": r.predicted_category,
                "predicted_priority": r.predicted_priority,
                "predicted_department": r.predicted_department,
                "confidence_score": r.confidence_score,
                "sentiment": r.sentiment,
                "urgency_score": r.urgency_score,
                "classification_time_ms": r.classification_time_ms,
                "duplicate_ticket_id": r.duplicate_ticket_id,
                "model_used": r.model_used,
                "created_at": r.created_at.isoformat() if r.created_at else None,
            })

        return JSONResponse({
            "total_analyzed": total_analyzed,
            "benchmark": {
                "model_name": benchmark.model_name,
                "total_test_samples": benchmark.total_test_samples,
                "correct_predictions": benchmark.correct_predictions,
                "accuracy_pct": benchmark.accuracy_pct,
                "macro_f1": benchmark.macro_f1,
                "avg_latency_ms": benchmark.avg_latency_ms,
                "evaluated_at": benchmark.evaluated_at.isoformat() if benchmark.evaluated_at else None,
            },
            "live_agreement_pct": live_accuracy,
            "avg_classification_time_ms": avg_time_ms,
            "routing_success_rate_pct": routing_success_rate,
            "categories": {cat: cnt for cat, cnt in cat_rows},
            "priorities": {p: cnt for p, cnt in prio_rows},
            "sentiments": {s: cnt for s, cnt in sent_rows},
            "recent_classifications": recent_records,
        })
    finally:
        db.close()


# ---------- AI Student Assistant & Knowledge Base ----------

async def api_assistant_ask(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err
        body = await request.json()
        query = (body.get("query") or "").strip()
        language = body.get("language") or user.preferred_language or "en"
        if not query:
            return JSONResponse({"error": "Please enter a question."}, status_code=400)
        res = answer_student_query(query=query, user_id=user.id, language=language, db=db)
        db.commit()
        return JSONResponse(res)
    finally:
        db.close()


async def api_kb_list(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        lang = request.query_params.get("lang", "en")
        if lang not in SUPPORTED_LANGUAGES:
            lang = "en"
        cat = request.query_params.get("category")
        search = (request.query_params.get("q") or "").strip().lower()

        q = db.query(KnowledgeBaseArticle)
        if cat and cat != "All":
            q = q.filter(KnowledgeBaseArticle.category == cat)
        articles = q.order_by(KnowledgeBaseArticle.views_count.desc()).all()

        results = []
        for a in articles:
            title = getattr(a, f"title_{lang}", None) or a.title_en
            content = getattr(a, f"content_{lang}", None) or a.content_en
            if search:
                all_text = " ".join(
                    (getattr(a, f"title_{l}", "") or "") + " " + (getattr(a, f"content_{l}", "") or "")
                    for l in SUPPORTED_LANGUAGES
                )
                hay = f"{all_text} {a.tags or ''} {a.category}".lower()
                if search not in hay:
                    continue
            results.append({
                "id": a.id,
                "slug": a.slug,
                "category": a.category,
                "title": title,
                "content": content,
                "title_en": a.title_en,
                "department_name": a.department_name,
                "tags": a.tags,
                "views_count": a.views_count,
                "helpful_count": a.helpful_count,
            })
        return JSONResponse({"articles": results, "language": lang})
    finally:
        db.close()


async def api_kb_helpful(request: Request) -> JSONResponse:
    art_id = int(request.path_params["article_id"])
    db = _get_db()
    try:
        art = db.query(KnowledgeBaseArticle).filter(KnowledgeBaseArticle.id == art_id).first()
        if not art:
            return JSONResponse({"error": "Article not found."}, status_code=404)
        art.helpful_count += 1
        db.commit()
        return JSONResponse({"helpful_count": art.helpful_count})
    finally:
        db.close()


# ---------- Notifications ----------

async def api_notifications(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err
        items = (
            db.query(Notification)
            .filter(Notification.user_id == user.id)
            .order_by(Notification.created_at.desc())
            .limit(50)
            .all()
        )
        unread = sum(1 for n in items if not n.is_read)
        return JSONResponse({
            "unread_count": unread,
            "notifications": [
                {
                    "id": n.id,
                    "complaint_id": n.complaint_id,
                    "title": n.title,
                    "message": n.message,
                    "notification_type": n.notification_type,
                    "is_read": n.is_read,
                    "created_at": n.created_at.isoformat() if n.created_at else None,
                }
                for n in items
            ],
        })
    finally:
        db.close()


async def api_mark_notification_read(request: Request) -> JSONResponse:
    notif_id = int(request.path_params["notification_id"])
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err
        n = db.query(Notification).filter(Notification.id == notif_id, Notification.user_id == user.id).first()
        if not n:
            return JSONResponse({"error": "Notification not found."}, status_code=404)
        n.is_read = True
        db.commit()
        return JSONResponse({"message": "Marked as read."})
    finally:
        db.close()


async def api_mark_all_notifications_read(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err
        db.query(Notification).filter(Notification.user_id == user.id, Notification.is_read.is_(False)).update({"is_read": True})
        db.commit()
        return JSONResponse({"message": "All notifications marked as read."})
    finally:
        db.close()


# ---------- Escalations ----------

async def api_escalations(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["staff", "admin"])
        if err:
            return err

        run_auto_escalation_check(db)
        db.commit()

        q = db.query(Complaint)
        if user.role == "staff":
            dept_id = user.staff_profile.department_id if user.staff_profile else None
            q = q.filter(Complaint.department_id == dept_id)

        all_tickets = q.order_by(Complaint.created_at.desc()).all()
        now = datetime.now(timezone.utc)
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        overdue_tickets = []
        high_priority_tickets = []
        for t in all_tickets:
            s = _serialize_complaint(t, user, db)
            if s["is_overdue"] or t.status == "Escalated":
                overdue_tickets.append(s)
            if t.priority == "High" and t.status not in ("Resolved", "Closed"):
                high_priority_tickets.append(s)

        esc_q = db.query(EscalationRecord)
        if user.role == "staff":
            dept_id = user.staff_profile.department_id if user.staff_profile else None
            esc_q = esc_q.filter(EscalationRecord.from_department_id == dept_id)
        history = esc_q.order_by(EscalationRecord.escalated_at.desc()).limit(30).all()

        escalated_today = sum(
            1 for h in history
            if h.escalated_at and (h.escalated_at.replace(tzinfo=timezone.utc) if h.escalated_at.tzinfo is None else h.escalated_at) >= today_start
        )

        return JSONResponse({
            "overdue_count": len(overdue_tickets),
            "high_priority_count": len(high_priority_tickets),
            "escalated_today": escalated_today,
            "overdue_tickets": overdue_tickets,
            "high_priority_tickets": high_priority_tickets,
            "escalation_history": [
                {
                    "id": h.id,
                    "ticket_id": h.complaint.ticket_id if h.complaint else "",
                    "title": h.complaint.title if h.complaint else "",
                    "department_name": h.complaint.department.name if (h.complaint and h.complaint.department) else "Unassigned",
                    "escalated_by": h.escalated_by,
                    "reason": h.reason,
                    "escalation_level": h.escalation_level,
                    "is_auto_escalated": h.is_auto_escalated,
                    "resolved_after_escalation": h.resolved_after_escalation,
                    "escalated_at": h.escalated_at.isoformat() if h.escalated_at else None,
                }
                for h in history
            ],
        })
    finally:
        db.close()


async def api_manual_escalate(request: Request) -> JSONResponse:
    ticket_id = request.path_params["ticket_id"]
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["staff", "admin"])
        if err:
            return err
        c = db.query(Complaint).filter(Complaint.ticket_id == ticket_id).first()
        if not c:
            return JSONResponse({"error": "Ticket not found."}, status_code=404)
        if user.role == "staff" and c.department_id != (user.staff_profile.department_id if user.staff_profile else None):
            return JSONResponse({"error": "Access denied."}, status_code=403)

        body = await request.json()
        reason = (body.get("reason") or "Manually escalated for priority management review.").strip()
        old_status = c.status
        c.status = "Escalated"
        c.priority = "High"
        c.updated_at = datetime.now(timezone.utc)

        level = db.query(EscalationRecord).filter(EscalationRecord.complaint_id == c.id).count() + 1
        db.add(
            EscalationRecord(
                complaint_id=c.id,
                from_department_id=c.department_id,
                escalated_by=user.full_name,
                reason=reason,
                escalation_level=level,
                is_auto_escalated=False,
            )
        )
        db.add(
            ComplaintStatusHistory(
                complaint_id=c.id,
                old_status=old_status,
                new_status="Escalated",
                changed_by_user_id=user.id,
                note=f"Escalated (Level {level}): {reason}",
                is_public=True,
            )
        )
        create_notification(
            db,
            user_id=c.student_id,
            complaint_id=c.id,
            title=f"Ticket Escalated: {c.ticket_id}",
            message=f"Your ticket was escalated by {user.full_name} for priority attention.",
            notification_type="warning",
        )
        db.commit()
        return JSONResponse({"message": f"Ticket {c.ticket_id} escalated.", "complaint": _serialize_complaint(c, user, db)})
    finally:
        db.close()


# ---------- Student Feedback ----------

async def api_submit_feedback(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["student"])
        if err:
            return err
        body = await request.json()
        ticket_id = (body.get("ticket_id") or "").strip()
        rating = int(body.get("rating") or 0)
        dept_rating = int(body.get("department_rating") or rating)
        satisfied = bool(body.get("resolution_satisfied", True))
        comment = (body.get("comment") or "").strip()

        if rating < 1 or rating > 5 or dept_rating < 1 or dept_rating > 5:
            return JSONResponse({"error": "Ratings must be between 1 and 5."}, status_code=400)

        c = db.query(Complaint).filter(Complaint.ticket_id == ticket_id, Complaint.student_id == user.id).first()
        if not c:
            return JSONResponse({"error": "Ticket not found under your account."}, status_code=404)
        if c.status not in ("Resolved", "Closed"):
            return JSONResponse({"error": "Feedback can only be submitted after the complaint is Resolved or Closed."}, status_code=400)
        if c.feedback is not None:
            return JSONResponse({"error": "Feedback has already been submitted for this ticket."}, status_code=409)

        fb = Feedback(
            complaint_id=c.id,
            student_id=user.id,
            department_id=c.department_id,
            rating=rating,
            department_rating=dept_rating,
            resolution_satisfied=satisfied,
            comment=comment,
        )
        db.add(fb)
        db.commit()
        return JSONResponse({"message": "Thank you! Your feedback has been recorded."}, status_code=201)
    finally:
        db.close()


async def api_feedback_overview(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err

        if user.role == "student":
            resolved_tickets = (
                db.query(Complaint)
                .filter(Complaint.student_id == user.id, Complaint.status.in_(["Resolved", "Closed"]))
                .order_by(Complaint.updated_at.desc())
                .all()
            )
            my_reviews = db.query(Feedback).filter(Feedback.student_id == user.id).order_by(Feedback.created_at.desc()).all()
            return JSONResponse({
                "eligible_tickets": [_serialize_complaint(c, user, db) for c in resolved_tickets if c.feedback is None],
                "submitted_reviews": [
                    {
                        "ticket_id": r.complaint.ticket_id if r.complaint else "",
                        "title": r.complaint.title if r.complaint else "",
                        "department_name": r.department.name if r.department else "N/A",
                        "rating": r.rating,
                        "department_rating": r.department_rating,
                        "resolution_satisfied": r.resolution_satisfied,
                        "comment": r.comment,
                        "created_at": r.created_at.isoformat() if r.created_at else None,
                    }
                    for r in my_reviews
                ],
            })

        # Staff & Admin analytics
        q = db.query(Feedback)
        if user.role == "staff" and user.staff_profile and user.staff_profile.department_id:
            q = q.filter(Feedback.department_id == user.staff_profile.department_id)
        reviews = q.order_by(Feedback.created_at.desc()).all()
        total = len(reviews)
        avg_rating = round(sum(r.rating for r in reviews) / total, 2) if total else 0.0
        positive = sum(1 for r in reviews if r.rating >= 4)
        negative = sum(1 for r in reviews if r.rating <= 2)
        neutral = total - positive - negative

        dept_scores: dict[str, list[int]] = {}
        for r in reviews:
            dname = r.department.name if r.department else "Unassigned"
            dept_scores.setdefault(dname, []).append(r.department_rating)
        dept_avg = {k: round(sum(v) / len(v), 2) for k, v in dept_scores.items()}

        return JSONResponse({
            "total_reviews": total,
            "average_rating": avg_rating,
            "positive_count": positive,
            "neutral_count": neutral,
            "negative_count": negative,
            "department_ratings": dept_avg,
            "reviews": [
                {
                    "id": r.id,
                    "ticket_id": r.complaint.ticket_id if r.complaint else "",
                    "student_name": "Anonymous" if (r.complaint and r.complaint.is_anonymous) else (r.student.full_name if r.student else "Student"),
                    "department_name": r.department.name if r.department else "N/A",
                    "rating": r.rating,
                    "department_rating": r.department_rating,
                    "resolution_satisfied": r.resolution_satisfied,
                    "comment": r.comment,
                    "created_at": r.created_at.isoformat() if r.created_at else None,
                }
                for r in reviews
            ],
        })
    finally:
        db.close()


# ---------- Admin Dashboard, Management & Exports ----------

async def api_admin_overview(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["admin", "staff"])
        if err:
            return err

        run_auto_escalation_check(db)
        db.commit()

        q = db.query(Complaint)
        if user.role == "staff" and user.staff_profile and user.staff_profile.department_id:
            q = q.filter(Complaint.department_id == user.staff_profile.department_id)
        complaints = q.all()

        total_requests = len(complaints)
        resolved_requests = sum(1 for c in complaints if c.status in ("Resolved", "Closed"))
        pending_requests = total_requests - resolved_requests

        fb_q = db.query(Feedback)
        if user.role == "staff" and user.staff_profile and user.staff_profile.department_id:
            fb_q = fb_q.filter(Feedback.department_id == user.staff_profile.department_id)
        feedbacks = fb_q.all()
        avg_satisfaction = round(sum(f.rating for f in feedbacks) / len(feedbacks), 2) if feedbacks else 0.0

        # Weekly request trends (last 7 days)
        today = datetime.now(timezone.utc).date()
        weekly_labels = []
        weekly_submitted = []
        weekly_resolved = []
        for offset in range(6, -1, -1):
            day = today - timedelta(days=offset)
            weekly_labels.append(day.strftime("%b %d"))
            sub_cnt = sum(1 for c in complaints if c.created_at and c.created_at.date() == day)
            res_cnt = sum(1 for c in complaints if c.resolved_at and c.resolved_at.date() == day)
            weekly_submitted.append(sub_cnt)
            weekly_resolved.append(res_cnt)

        dept_counts: dict[str, int] = {}
        cat_counts: dict[str, int] = {}
        prio_counts = {"High": 0, "Medium": 0, "Low": 0}
        for c in complaints:
            dname = c.department.name if c.department else "Unassigned"
            dept_counts[dname] = dept_counts.get(dname, 0) + 1
            cat_counts[c.category] = cat_counts.get(c.category, 0) + 1
            prio_counts[c.priority] = prio_counts.get(c.priority, 0) + 1

        return JSONResponse({
            "total_requests": total_requests,
            "resolved_requests": resolved_requests,
            "pending_requests": pending_requests,
            "avg_satisfaction_rating": avg_satisfaction,
            "weekly_trends": {
                "labels": weekly_labels,
                "submitted": weekly_submitted,
                "resolved": weekly_resolved,
            },
            "department_wise": dept_counts,
            "category_wise": cat_counts,
            "priority_distribution": prio_counts,
        })
    finally:
        db.close()


async def api_admin_users(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["admin"])
        if err:
            return err
        if request.method == "GET":
            users = db.query(User).order_by(User.created_at.desc()).all()
            return JSONResponse({"users": [_serialize_user(u, db) for u in users]})

        body = await request.json()
        full_name = (body.get("full_name") or "").strip()
        email = (body.get("email") or "").strip().lower()
        password = body.get("password") or ""
        role = (body.get("role") or "student").strip().lower()
        department_id = body.get("department_id")
        preferred_language = body.get("preferred_language") or "en"
        admin_auth = (body.get("admin_auth") or body.get("admin_secret") or "").strip()

        if len(full_name) < 2:
            return JSONResponse({"error": "Full name must be at least 2 characters."}, status_code=400)
        if "@" not in email or "." not in email.split("@")[-1]:
            return JSONResponse({"error": "Please enter a valid college email address."}, status_code=400)
        if role not in ("student", "staff", "admin"):
            return JSONResponse({"error": "Invalid role."}, status_code=400)

        # Creating an additional admin requires explicit authorization from an existing admin
        if role == "admin":
            secret_ok = bool(admin_auth and admin_auth == settings.ADMIN_PROVISION_SECRET)
            pw_ok = bool(admin_auth and verify_password(admin_auth, user.password_hash))
            if not (secret_ok or pw_ok):
                return JSONResponse(
                    {"error": "Creating an additional Admin account requires your Admin password or administrative authorization key."},
                    status_code=403,
                )

        ok_pw, pw_msg = validate_password_strength(password)
        if not ok_pw:
            return JSONResponse({"error": pw_msg}, status_code=400)
        if db.query(User).filter(User.email == email).first():
            return JSONResponse({"error": "Email already exists."}, status_code=409)

        new_u = User(
            full_name=full_name,
            email=email,
            password_hash=hash_password(password),
            role=role,
            preferred_language=preferred_language if preferred_language in SUPPORTED_LANGUAGES else "en",
        )
        db.add(new_u)
        db.flush()
        if role == "staff":
            if not department_id:
                first_dept = db.query(Department).first()
                department_id = first_dept.id if first_dept else None
            db.add(
                StaffProfile(
                    user_id=new_u.id,
                    employee_id=f"EMP-{new_u.id:04d}",
                    department_id=int(department_id) if department_id else None,
                    designation=(body.get("designation") or "Department Staff").strip(),
                )
            )
        elif role == "student":
            roll = (body.get("roll_number") or f"26EDU{new_u.id:04d}").strip()
            db.add(
                StudentProfile(
                    user_id=new_u.id,
                    roll_number=roll,
                    program=(body.get("program") or "B.Tech").strip(),
                )
            )
        db.commit()
        return JSONResponse({"message": f"Created {role} user.", "user": _serialize_user(new_u, db)}, status_code=201)
    finally:
        db.close()


async def api_admin_update_user(request: Request) -> JSONResponse:
    target_id = int(request.path_params["user_id"])
    db = _get_db()
    try:
        admin_user, err = require_auth(request, db, roles=["admin"])
        if err:
            return err
        target = db.query(User).filter(User.id == target_id).first()
        if not target:
            return JSONResponse({"error": "User not found."}, status_code=404)
        body = await request.json()
        if "is_active" in body and target.id != admin_user.id:
            target.is_active = bool(body["is_active"])
        if "department_id" in body and target.role == "staff":
            if not target.staff_profile:
                db.add(StaffProfile(user_id=target.id, department_id=int(body["department_id"])))
            else:
                target.staff_profile.department_id = int(body["department_id"]) if body["department_id"] else None
        db.commit()
        return JSONResponse({"message": "User updated.", "user": _serialize_user(target, db)})
    finally:
        db.close()


async def api_admin_departments(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["admin", "staff"])
        if err:
            return err
        if request.method == "GET":
            depts = db.query(Department).order_by(Department.name.asc()).all()
            return JSONResponse({
                "departments": [
                    {
                        "id": d.id,
                        "name": d.name,
                        "code": d.code,
                        "assignment_group": d.assignment_group,
                        "email": d.email,
                        "description": d.description,
                        "default_sla_hours": d.default_sla_hours,
                        "staff_count": len(d.staff_members),
                        "ticket_count": len(d.complaints),
                    }
                    for d in depts
                ]
            })
        if user.role != "admin":
            return JSONResponse({"error": "Only Admin can create departments."}, status_code=403)
        body = await request.json()
        name = (body.get("name") or "").strip()
        code = (body.get("code") or "").strip().upper()
        if not name or not code:
            return JSONResponse({"error": "Department name and code are required."}, status_code=400)
        if db.query(Department).filter((Department.name == name) | (Department.code == code)).first():
            return JSONResponse({"error": "Department name or code already exists."}, status_code=409)
        dept = Department(
            name=name,
            code=code,
            assignment_group=(body.get("assignment_group") or f"SN-{code}-Ops").strip(),
            email=(body.get("email") or f"{code.lower()}@edumate.edu").strip(),
            description=(body.get("description") or "").strip(),
            default_sla_hours=int(body.get("default_sla_hours") or 48),
        )
        db.add(dept)
        db.commit()
        return JSONResponse({"message": "Department created.", "id": dept.id}, status_code=201)
    finally:
        db.close()


async def api_admin_slas(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["admin"])
        if err:
            return err
        if request.method == "GET":
            slas = db.query(ServiceLevelAgreement).all()
            return JSONResponse({
                "slas": [
                    {
                        "id": s.id,
                        "name": s.name,
                        "priority": s.priority,
                        "response_hours": s.response_hours,
                        "resolution_hours": s.resolution_hours,
                        "escalation_after_hours": s.escalation_after_hours,
                        "is_active": s.is_active,
                    }
                    for s in slas
                ]
            })
        body = await request.json()
        sla_id = int(body.get("id") or 0)
        sla = db.query(ServiceLevelAgreement).filter(ServiceLevelAgreement.id == sla_id).first()
        if not sla:
            return JSONResponse({"error": "SLA rule not found."}, status_code=404)
        sla.resolution_hours = int(body.get("resolution_hours") or sla.resolution_hours)
        sla.escalation_after_hours = int(body.get("escalation_after_hours") or sla.escalation_after_hours)
        db.commit()
        return JSONResponse({"message": "SLA deadline updated."})
    finally:
        db.close()


async def api_admin_settings(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["admin"])
        if err:
            return err
        if request.method == "GET":
            rows = db.query(SystemSetting).all()
            return JSONResponse({
                "settings": [{"key": r.key, "value": r.value, "description": r.description} for r in rows]
            })
        body = await request.json()
        for k, v in (body.get("settings") or {}).items():
            row = db.query(SystemSetting).filter(SystemSetting.key == k).first()
            if row:
                row.value = str(v)
        db.commit()
        return JSONResponse({"message": "Application settings saved."})
    finally:
        db.close()


async def api_export_reports_csv(request: Request):
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["admin", "staff"])
        if err:
            return err
        q = db.query(Complaint)
        if user.role == "staff" and user.staff_profile and user.staff_profile.department_id:
            q = q.filter(Complaint.department_id == user.staff_profile.department_id)
        rows = q.order_by(Complaint.created_at.desc()).all()

        buf = io.StringIO()
        writer = csv.writer(buf)
        writer.writerow(["Ticket ID", "Title", "Category", "Priority", "Status", "Department", "Sentiment", "Channel", "Language", "Created At", "SLA Deadline", "Resolved At"])
        for c in rows:
            writer.writerow([
                c.ticket_id,
                c.title,
                c.category,
                c.priority,
                c.status,
                c.department.name if c.department else "Unassigned",
                c.sentiment,
                c.submission_channel,
                c.original_language,
                c.created_at.isoformat() if c.created_at else "",
                c.sla_deadline_at.isoformat() if c.sla_deadline_at else "",
                c.resolved_at.isoformat() if c.resolved_at else "",
            ])
        return Response(
            content=buf.getvalue(),
            media_type="text/csv",
            headers={"Content-Disposition": 'attachment; filename="edumate-complaints-report.csv"'},
        )
    finally:
        db.close()


async def api_servicenow_preview(request: Request) -> JSONResponse:
    ticket_id = request.path_params["ticket_id"]
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["staff", "admin"])
        if err:
            return err
        c = db.query(Complaint).filter(Complaint.ticket_id == ticket_id).first()
        if not c:
            return JSONResponse({"error": "Ticket not found."}, status_code=404)
        urgency_map = {"High": "1 - High", "Medium": "2 - Medium", "Low": "3 - Low"}
        return JSONResponse({
            "servicenow_connected": settings.servicenow_configured,
            "note": "Live ServiceNow instance connected." if settings.servicenow_configured else "Integration-ready schema payload (SERVICENOW_INSTANCE not configured).",
            "incident_payload": {
                "correlation_id": c.ticket_id,
                "short_description": c.title,
                "description": c.translated_description_en or c.description,
                "category": c.category,
                "assignment_group": c.department.assignment_group if c.department else "SN-Student-Welfare",
                "urgency": urgency_map.get(c.priority, "2 - Medium"),
                "state": c.status,
                "u_source_channel": c.submission_channel,
                "u_sentiment": c.sentiment,
            },
        })
    finally:
        db.close()


# ---------- Smart Campus Navigation ----------

def _serialize_campus_loc(loc: CampusLocation) -> dict[str, Any]:
    return {
        "id": loc.id,
        "name": loc.name,
        "code": loc.code,
        "category": loc.category,
        "building_floor": loc.building_floor,
        "x_pct": loc.x_pct,
        "y_pct": loc.y_pct,
        "latitude": loc.latitude,
        "longitude": loc.longitude,
        "is_accessible": loc.is_accessible,
        "has_elevator": loc.has_elevator,
        "has_ramp": loc.has_ramp,
        "description": loc.description,
        "contact_info": loc.contact_info,
        "is_sample": loc.is_sample,
    }


async def api_campus_map(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err

        cat = request.query_params.get("category")
        search = (request.query_params.get("q") or "").strip().lower()
        accessible_only = request.query_params.get("accessible_only") == "true"

        q = db.query(CampusLocation)
        if cat and cat != "All":
            q = q.filter(CampusLocation.category == cat)
        if accessible_only:
            q = q.filter(CampusLocation.is_accessible.is_(True))

        locs = q.order_by(CampusLocation.name.asc()).all()
        if search:
            locs = [
                l for l in locs
                if search in f"{l.name} {l.code or ''} {l.category} {l.building_floor or ''} {l.description or ''}".lower()
            ]

        all_paths = db.query(CampusPath).all()
        cfg = get_campus_config(db)

        return JSONResponse({
            "config": cfg,
            "categories": CAMPUS_CATEGORIES,
            "locations": [_serialize_campus_loc(l) for l in locs],
            "paths": [
                {
                    "id": p.id,
                    "from_location_id": p.from_location_id,
                    "to_location_id": p.to_location_id,
                    "from_name": p.from_location.name if p.from_location else "",
                    "to_name": p.to_location.name if p.to_location else "",
                    "distance_meters": p.distance_meters,
                    "is_accessible": p.is_accessible,
                    "path_note": p.path_note,
                    "is_sample": p.is_sample,
                }
                for p in all_paths
            ],
        })
    finally:
        db.close()


async def api_campus_route(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err
        try:
            from_id = int(request.query_params.get("from_id") or 0)
            to_id = int(request.query_params.get("to_id") or 0)
        except ValueError:
            return JSONResponse({"error": "Invalid location IDs."}, status_code=400)
        accessible_only = request.query_params.get("accessible_only") == "true"
        res = find_campus_route(db, from_id, to_id, accessible_only=accessible_only)
        return JSONResponse(res, status_code=200 if res.get("found") else 404)
    finally:
        db.close()


async def api_campus_map_image(request: Request):
    db = _get_db()
    try:
        user, err = require_auth(request, db)
        if err:
            return err
        row = db.query(SystemSetting).filter(SystemSetting.key == "campus_map_image").first()
        if not row or not row.value:
            return JSONResponse({"error": "No custom campus map image uploaded."}, status_code=404)
        img_path = settings.UPLOAD_DIR / Path(row.value).name
        if not img_path.exists():
            return JSONResponse({"error": "Map image file not found."}, status_code=404)
        return FileResponse(path=str(img_path))
    finally:
        db.close()


async def api_campus_locations_create(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["admin"])
        if err:
            return err
        body = await request.json()
        name = (body.get("name") or "").strip()
        category = (body.get("category") or "").strip()
        if len(name) < 2 or category not in CAMPUS_CATEGORIES:
            return JSONResponse({"error": "Valid location name and category are required."}, status_code=400)

        loc = CampusLocation(
            name=name,
            code=(body.get("code") or "").strip() or None,
            category=category,
            building_floor=(body.get("building_floor") or "").strip() or None,
            x_pct=max(2.0, min(98.0, float(body.get("x_pct") or 50.0))),
            y_pct=max(2.0, min(98.0, float(body.get("y_pct") or 50.0))),
            latitude=float(body["latitude"]) if body.get("latitude") not in (None, "") else None,
            longitude=float(body["longitude"]) if body.get("longitude") not in (None, "") else None,
            is_accessible=bool(body.get("is_accessible", True)),
            has_elevator=bool(body.get("has_elevator", False)),
            has_ramp=bool(body.get("has_ramp", True)),
            description=(body.get("description") or "").strip() or None,
            contact_info=(body.get("contact_info") or "").strip() or None,
            is_sample=bool(body.get("is_sample", False)),
        )
        db.add(loc)
        db.commit()
        return JSONResponse({"message": "Campus location added.", "location": _serialize_campus_loc(loc)}, status_code=201)
    finally:
        db.close()


async def api_campus_location_detail(request: Request) -> JSONResponse:
    loc_id = int(request.path_params["location_id"])
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["admin"])
        if err:
            return err
        loc = db.query(CampusLocation).filter(CampusLocation.id == loc_id).first()
        if not loc:
            return JSONResponse({"error": "Campus location not found."}, status_code=404)

        if request.method == "DELETE":
            db.delete(loc)
            db.commit()
            return JSONResponse({"message": "Campus location removed."})

        body = await request.json()
        if body.get("name"):
            loc.name = body["name"].strip()
        if body.get("category") in CAMPUS_CATEGORIES:
            loc.category = body["category"]
        if "code" in body:
            loc.code = (body["code"] or "").strip() or None
        if "building_floor" in body:
            loc.building_floor = (body["building_floor"] or "").strip() or None
        if "x_pct" in body:
            loc.x_pct = max(2.0, min(98.0, float(body["x_pct"])))
        if "y_pct" in body:
            loc.y_pct = max(2.0, min(98.0, float(body["y_pct"])))
        if "latitude" in body:
            loc.latitude = float(body["latitude"]) if body["latitude"] not in (None, "") else None
        if "longitude" in body:
            loc.longitude = float(body["longitude"]) if body["longitude"] not in (None, "") else None
        if "is_accessible" in body:
            loc.is_accessible = bool(body["is_accessible"])
        if "has_elevator" in body:
            loc.has_elevator = bool(body["has_elevator"])
        if "has_ramp" in body:
            loc.has_ramp = bool(body["has_ramp"])
        if "description" in body:
            loc.description = (body["description"] or "").strip() or None
        if "contact_info" in body:
            loc.contact_info = (body["contact_info"] or "").strip() or None
        if "is_sample" in body:
            loc.is_sample = bool(body["is_sample"])
        db.commit()
        return JSONResponse({"message": "Campus location updated.", "location": _serialize_campus_loc(loc)})
    finally:
        db.close()


async def api_campus_paths_create(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["admin"])
        if err:
            return err
        body = await request.json()
        from_id = int(body.get("from_location_id") or 0)
        to_id = int(body.get("to_location_id") or 0)
        dist = float(body.get("distance_meters") or 0)
        if from_id <= 0 or to_id <= 0 or from_id == to_id or dist <= 0:
            return JSONResponse({"error": "Select two distinct locations and a positive distance in meters."}, status_code=400)
        if not db.query(CampusLocation).filter(CampusLocation.id == from_id).first() or not db.query(CampusLocation).filter(CampusLocation.id == to_id).first():
            return JSONResponse({"error": "Referenced location does not exist."}, status_code=404)

        p = CampusPath(
            from_location_id=from_id,
            to_location_id=to_id,
            distance_meters=dist,
            is_accessible=bool(body.get("is_accessible", True)),
            path_note=(body.get("path_note") or "").strip() or None,
            is_sample=bool(body.get("is_sample", False)),
        )
        db.add(p)
        db.commit()
        return JSONResponse({"message": "Campus route path added.", "id": p.id}, status_code=201)
    finally:
        db.close()


async def api_campus_path_delete(request: Request) -> JSONResponse:
    path_id = int(request.path_params["path_id"])
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["admin"])
        if err:
            return err
        p = db.query(CampusPath).filter(CampusPath.id == path_id).first()
        if not p:
            return JSONResponse({"error": "Campus path not found."}, status_code=404)
        db.delete(p)
        db.commit()
        return JSONResponse({"message": "Campus path deleted."})
    finally:
        db.close()


async def api_campus_map_config(request: Request) -> JSONResponse:
    db = _get_db()
    try:
        user, err = require_auth(request, db, roles=["admin"])
        if err:
            return err

        def _set_setting(k: str, v: str) -> None:
            row = db.query(SystemSetting).filter(SystemSetting.key == k).first()
            if row:
                row.value = v
            else:
                db.add(SystemSetting(key=k, value=v))

        ct = request.headers.get("content-type", "")
        if "multipart/form-data" in ct or "application/x-www-form-urlencoded" in ct:
            form = await request.form()
            if form.get("campus_map_mode") in ("sample", "verified"):
                _set_setting("campus_map_mode", str(form.get("campus_map_mode")))
            if form.get("campus_map_title"):
                _set_setting("campus_map_title", str(form.get("campus_map_title")).strip())
            if form.get("external_map_provider") is not None:
                prov = str(form.get("external_map_provider")).strip()
                if prov in ("", "openstreetmap", "google_maps"):
                    _set_setting("external_map_provider", prov)
            if str(form.get("clear_sample_data") or "").lower() in ("true", "1", "yes"):
                db.query(CampusPath).filter(CampusPath.is_sample.is_(True)).delete()
                db.query(CampusLocation).filter(CampusLocation.is_sample.is_(True)).delete()
                _set_setting("campus_map_mode", "verified")
            if str(form.get("remove_custom_image") or "").lower() in ("true", "1", "yes"):
                _set_setting("campus_map_image", "")
            map_img = form.get("map_image")
            if map_img and hasattr(map_img, "filename") and (map_img.filename or "").strip():
                orig = Path(map_img.filename).name
                ext = Path(orig).suffix.lower()
                if ext not in {".png", ".jpg", ".jpeg", ".svg"}:
                    return JSONResponse({"error": "Map image must be PNG, JPG, JPEG, or SVG."}, status_code=400)
                raw = await map_img.read()
                if len(raw) == 0 or len(raw) > settings.MAX_UPLOAD_BYTES:
                    return JSONResponse({"error": "Map image must be non-empty and under 5 MB."}, status_code=400)
                stored = f"campus_map_{uuid.uuid4().hex}{ext}"
                (settings.UPLOAD_DIR / stored).write_bytes(raw)
                _set_setting("campus_map_image", stored)
        else:
            body = await request.json()
            if body.get("campus_map_mode") in ("sample", "verified"):
                _set_setting("campus_map_mode", body["campus_map_mode"])
            if body.get("campus_map_title"):
                _set_setting("campus_map_title", body["campus_map_title"].strip())
            if "external_map_provider" in body and body["external_map_provider"] in ("", "openstreetmap", "google_maps"):
                _set_setting("external_map_provider", body["external_map_provider"])
            if body.get("clear_sample_data"):
                db.query(CampusPath).filter(CampusPath.is_sample.is_(True)).delete()
                db.query(CampusLocation).filter(CampusLocation.is_sample.is_(True)).delete()
                _set_setting("campus_map_mode", "verified")

        db.commit()
        return JSONResponse({"message": "Campus map configuration saved.", "config": get_campus_config(db)})
    finally:
        db.close()
