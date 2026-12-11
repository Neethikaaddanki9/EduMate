"""ServiceNow-aligned complaint lifecycle workflows, SLA escalation monitor, and notifications."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Optional

from sqlalchemy.orm import Session

from app.ai_triage import CATEGORY_TO_DEPARTMENT, triage_engine
from app.models import (
    AIClassificationRecord,
    Assignment,
    Complaint,
    ComplaintStatusHistory,
    Department,
    EscalationRecord,
    Notification,
    StaffProfile,
    User,
)
from app.multilingual import SUPPORTED_LANGUAGES, detect_script_language, translate_text


def generate_ticket_id(db: Session) -> str:
    """Generate unique sequential Ticket ID formatted as EDU-YYYY-XXXX."""
    year = datetime.now(timezone.utc).year
    prefix = f"EDU-{year}-"
    last = (
        db.query(Complaint)
        .filter(Complaint.ticket_id.like(f"{prefix}%"))
        .order_by(Complaint.id.desc())
        .first()
    )
    if last and last.ticket_id.startswith(prefix):
        try:
            seq = int(last.ticket_id.split("-")[-1]) + 1
        except ValueError:
            seq = db.query(Complaint).count() + 1
    else:
        seq = 1
    return f"{prefix}{seq:04d}"


def create_notification(
    db: Session,
    user_id: int,
    title: str,
    message: str,
    notification_type: str = "info",
    complaint_id: Optional[int] = None,
) -> Notification:
    notif = Notification(
        user_id=user_id,
        complaint_id=complaint_id,
        title=title,
        message=message,
        notification_type=notification_type,
    )
    db.add(notif)
    return notif


def pick_department_staff(db: Session, department_id: Optional[int]) -> Optional[User]:
    """Select an available staff member in the target department for auto-routing."""
    if not department_id:
        return None
    profile = (
        db.query(StaffProfile)
        .filter(StaffProfile.department_id == department_id, StaffProfile.is_available.is_(True))
        .first()
    )
    if profile:
        return db.query(User).filter(User.id == profile.user_id, User.is_active.is_(True)).first()
    return None


def submit_complaint_workflow(
    db: Session,
    student: User,
    title: str,
    description: str,
    requested_category: Optional[str] = None,
    requested_priority: Optional[str] = None,
    requested_department_id: Optional[int] = None,
    preferred_language: Optional[str] = None,
    is_anonymous: bool = False,
    submission_channel: str = "web",
) -> dict:
    """
    End-to-end ServiceNow-aligned Student Triage & Routing workflow:
    1. Detect/translate multilingual complaint to English while preserving original text.
    2. Run AI Smart Triage (category, sentiment, urgency, priority, department, duplicate check, SLA ETA).
    3. Generate unique Ticket ID and persist Complaint record.
    4. Route & create Assignment record (Assignment Group + Department Staff).
    5. Log AI Classification & Status History records.
    6. Notify student and assigned department staff.
    """
    detected_lang = detect_script_language(f"{title} {description}", hint_lang=preferred_language)
    orig_lang = preferred_language if preferred_language in SUPPORTED_LANGUAGES else detected_lang
    if detected_lang != "en":
        orig_lang = detected_lang

    tr_desc = translate_text(description, "en", source_lang=orig_lang, db=db)
    tr_title = translate_text(title, "en", source_lang=orig_lang, db=db)
    desc_en = tr_desc["translated_text"] if tr_desc["provider"] != "untranslated_no_api" else description
    title_en = tr_title["translated_text"] if tr_title["provider"] != "untranslated_no_api" else title

    triage_res = triage_engine.triage(
        title=title_en,
        description_en=desc_en,
        db=db,
        requested_category=requested_category,
        requested_priority=requested_priority,
        student_id=student.id,
        viewer_role=student.role,
        requested_department_id=requested_department_id,
    )

    department_id = triage_res["department_id"]
    if requested_department_id:
        explicit_dept = db.query(Department).filter(Department.id == requested_department_id).first()
        if explicit_dept:
            department_id = explicit_dept.id

    dept_obj = db.query(Department).filter(Department.id == department_id).first() if department_id else None
    staff_user = pick_department_staff(db, department_id)

    ticket_id = generate_ticket_id(db)
    initial_status = "Assigned" if dept_obj else "Submitted"

    complaint = Complaint(
        ticket_id=ticket_id,
        servicenow_sys_id=None,  # Populated when ServiceNow REST integration is active
        student_id=student.id,
        title=title.strip(),
        description=description.strip(),
        original_language=orig_lang,
        translated_description_en=desc_en,
        category=triage_res["final_category"],
        priority=triage_res["final_priority"],
        status=initial_status,
        department_id=department_id,
        is_anonymous=is_anonymous,
        submission_channel=submission_channel,
        sentiment=triage_res["sentiment"],
        urgency_score=triage_res["urgency_score"],
        is_flagged_human_review=triage_res["is_flagged_human_review"],
        potential_duplicate_of=triage_res["duplicate_ticket_id"],
        similarity_score=triage_res["duplicate_score"],
        expected_resolution_at=triage_res["expected_resolution_at"],
        sla_deadline_at=triage_res["sla_deadline_at"],
    )
    db.add(complaint)
    db.flush()

    ai_rec = AIClassificationRecord(
        complaint_id=complaint.id,
        model_used=triage_res["model_used"],
        predicted_category=triage_res["predicted_category"],
        predicted_priority=triage_res["predicted_priority"],
        predicted_department=triage_res["predicted_department"],
        confidence_score=triage_res["confidence_score"],
        sentiment=triage_res["sentiment"],
        urgency_level=triage_res["urgency_level"],
        urgency_score=triage_res["urgency_score"],
        classification_time_ms=triage_res["classification_time_ms"],
        duplicate_ticket_id=triage_res["duplicate_ticket_id"],
        duplicate_score=triage_res["duplicate_score"],
        explanation=triage_res["explanation"],
        was_overridden=bool(
            requested_category and requested_category != "Auto" and requested_category != triage_res["predicted_category"]
        ),
        verified_accurate=True if (not requested_category or requested_category == "Auto" or requested_category == triage_res["predicted_category"]) else False,
    )
    db.add(ai_rec)

    db.add(
        ComplaintStatusHistory(
            complaint_id=complaint.id,
            old_status=None,
            new_status="Submitted",
            changed_by_user_id=student.id,
            note=f"Ticket submitted via {submission_channel.upper()} channel.",
            is_public=True,
        )
    )

    if dept_obj:
        assignment = Assignment(
            complaint_id=complaint.id,
            department_id=dept_obj.id,
            staff_id=staff_user.id if staff_user else None,
            assignment_group=dept_obj.assignment_group,
            assigned_by="AI_TRIAGE",
            notes=f"Auto-routed to {dept_obj.name} ({dept_obj.assignment_group}). {triage_res['explanation']}",
        )
        db.add(assignment)
        db.add(
            ComplaintStatusHistory(
                complaint_id=complaint.id,
                old_status="Submitted",
                new_status="Assigned",
                changed_by_user_id=None,
                note=f"AI Triage routed ticket to {dept_obj.name} with {complaint.priority} priority.",
                is_public=True,
            )
        )

    # Notify student
    create_notification(
        db,
        user_id=student.id,
        complaint_id=complaint.id,
        title=f"Complaint Assigned: {ticket_id}",
        message=(
            f"Your complaint '{complaint.title}' was categorized as {complaint.category} "
            f"({complaint.priority} priority) and routed to {dept_obj.name if dept_obj else 'Support Queue'}."
        ),
        notification_type="success",
    )

    # Notify assigned staff
    if staff_user:
        ntype = "urgent" if complaint.priority == "High" else "info"
        create_notification(
            db,
            user_id=staff_user.id,
            complaint_id=complaint.id,
            title=f"{'HIGH PRIORITY ' if complaint.priority == 'High' else ''}New Ticket Assigned: {ticket_id}",
            message=f"Category: {complaint.category} | Sentiment: {complaint.sentiment} | SLA due: {complaint.sla_deadline_at.strftime('%Y-%m-%d %H:%M UTC')}",
            notification_type=ntype,
        )

    db.flush()
    return {
        "complaint": complaint,
        "triage": triage_res,
        "department": dept_obj,
        "assigned_staff": staff_user,
    }


def run_auto_escalation_check(db: Session) -> list[Complaint]:
    """
    ServiceNow SLA Business Rule equivalent:
    Automatically flag and escalate open complaints that have exceeded their SLA deadline.
    """
    now = datetime.now(timezone.utc)
    open_tickets = (
        db.query(Complaint)
        .filter(Complaint.status.in_(["Submitted", "Assigned", "In Progress"]))
        .all()
    )
    escalated_list: list[Complaint] = []

    admins = db.query(User).filter(User.role == "admin", User.is_active.is_(True)).all()

    for ticket in open_tickets:
        if not ticket.sla_deadline_at:
            continue
        deadline = ticket.sla_deadline_at
        if deadline.tzinfo is None:
            deadline = deadline.replace(tzinfo=timezone.utc)
        if now > deadline:
            old_status = ticket.status
            ticket.status = "Escalated"
            ticket.priority = "High"
            ticket.updated_at = now

            esc = EscalationRecord(
                complaint_id=ticket.id,
                from_department_id=ticket.department_id,
                escalated_by="AUTO_SLA_MONITOR",
                reason="SLA resolution deadline exceeded; automatically escalated by business rule.",
                escalation_level=1,
                is_auto_escalated=True,
            )
            db.add(esc)
            db.add(
                ComplaintStatusHistory(
                    complaint_id=ticket.id,
                    old_status=old_status,
                    new_status="Escalated",
                    changed_by_user_id=None,
                    note="Automatically escalated due to breached SLA resolution deadline.",
                    is_public=True,
                )
            )
            create_notification(
                db,
                user_id=ticket.student_id,
                complaint_id=ticket.id,
                title=f"Ticket Escalated: {ticket.ticket_id}",
                message=f"Your complaint '{ticket.title}' exceeded its SLA deadline and has been escalated to senior review.",
                notification_type="warning",
            )
            for adm in admins:
                create_notification(
                    db,
                    user_id=adm.id,
                    complaint_id=ticket.id,
                    title=f"SLA Breach Escalation: {ticket.ticket_id}",
                    message=f"Ticket {ticket.ticket_id} ({ticket.category}) breached SLA deadline and was auto-escalated.",
                    notification_type="urgent",
                )
            escalated_list.append(ticket)

    if escalated_list:
        db.flush()
    return escalated_list


def review_duplicate_complaint(
    db: Session,
    ticket_id: str,
    reviewer: User,
    decision: str,
    note: Optional[str] = None,
) -> dict:
    """Allow authorized Staff or Admin to confirm or dismiss a suspected duplicate without merging records."""
    if reviewer.role not in ("staff", "admin"):
        return {"ok": False, "status_code": 403, "error": "Only Staff or Admin can review suspected duplicates."}

    action = (decision or "").strip().lower()
    if action not in ("confirm", "dismiss"):
        return {"ok": False, "status_code": 400, "error": "Decision must be 'confirm' or 'dismiss'."}

    c = db.query(Complaint).filter(Complaint.ticket_id == ticket_id).first()
    if not c:
        return {"ok": False, "status_code": 404, "error": "Complaint ticket not found."}

    if reviewer.role == "staff":
        staff_dept = reviewer.staff_profile.department_id if reviewer.staff_profile else None
        if c.department_id != staff_dept:
            return {"ok": False, "status_code": 403, "error": "You can only review complaints assigned to your department."}

    ai_rec = (
        db.query(AIClassificationRecord)
        .filter(AIClassificationRecord.complaint_id == c.id)
        .order_by(AIClassificationRecord.created_at.desc())
        .first()
    )
    prev_ref = c.potential_duplicate_of or (ai_rec.duplicate_ticket_id if ai_rec else None)
    if not prev_ref:
        return {"ok": False, "status_code": 400, "error": "This complaint has no suspected duplicate reference to review."}

    extra_note = f" Note: {note.strip()}" if note and note.strip() else ""
    if action == "confirm":
        if ai_rec:
            ai_rec.verified_accurate = True
        hist_note = (
            f"Duplicate review confirmed by {reviewer.full_name} ({reviewer.role}): "
            f"related to {prev_ref}. Both original complaint records and histories are preserved.{extra_note}"
        )
        msg = f"Confirmed {c.ticket_id} as a related/duplicate reference to {prev_ref} (both records preserved)."
    else:
        c.potential_duplicate_of = None
        c.similarity_score = None
        if ai_rec:
            ai_rec.verified_accurate = False
        hist_note = (
            f"Suspected duplicate link to {prev_ref} dismissed by {reviewer.full_name} ({reviewer.role}) "
            f"as a separate issue requiring independent tracking.{extra_note}"
        )
        msg = f"Dismissed suspected duplicate flag on {c.ticket_id}; treated as a separate issue."

    db.add(
        ComplaintStatusHistory(
            complaint_id=c.id,
            old_status=c.status,
            new_status=c.status,
            changed_by_user_id=reviewer.id,
            note=hist_note,
            is_public=False,
        )
    )
    db.flush()
    return {"ok": True, "status_code": 200, "message": msg, "complaint": c}
