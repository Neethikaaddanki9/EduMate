"""Normalized SQLAlchemy ORM models for EduMate."""

from __future__ import annotations

from datetime import datetime, timezone
from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import relationship

from app.database import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    full_name = Column(String(120), nullable=False)
    email = Column(String(180), unique=True, nullable=False, index=True)
    password_hash = Column(String(255), nullable=False)
    role = Column(String(20), nullable=False, default="student", index=True)  # student, staff, admin
    preferred_language = Column(String(10), nullable=False, default="en")  # en, te, hi
    auth_provider = Column(String(30), nullable=False, default="local")
    is_active = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)
    last_login = Column(DateTime(timezone=True), nullable=True)

    student_profile = relationship("StudentProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    staff_profile = relationship("StaffProfile", back_populates="user", uselist=False, cascade="all, delete-orphan")
    complaints = relationship("Complaint", back_populates="student", foreign_keys="Complaint.student_id")
    notifications = relationship("Notification", back_populates="user", cascade="all, delete-orphan")


class StudentProfile(Base):
    __tablename__ = "student_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    roll_number = Column(String(50), unique=True, nullable=True)
    program = Column(String(120), nullable=True, default="B.Tech Computer Science")
    semester = Column(Integer, nullable=True, default=6)
    hostel_resident = Column(Boolean, nullable=False, default=False)
    phone = Column(String(30), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    user = relationship("User", back_populates="student_profile")


class Department(Base):
    __tablename__ = "departments"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), unique=True, nullable=False)
    code = Column(String(30), unique=True, nullable=False)
    assignment_group = Column(String(120), nullable=False)  # ServiceNow Assignment Group equivalent
    email = Column(String(180), nullable=True)
    description = Column(Text, nullable=True)
    default_sla_hours = Column(Integer, nullable=False, default=48)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    staff_members = relationship("StaffProfile", back_populates="department")
    complaints = relationship("Complaint", back_populates="department")


class StaffProfile(Base):
    __tablename__ = "staff_profiles"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), unique=True, nullable=False)
    employee_id = Column(String(50), unique=True, nullable=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    designation = Column(String(120), nullable=True, default="Support Officer")
    specialization = Column(String(150), nullable=True)
    is_available = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    user = relationship("User", back_populates="staff_profile")
    department = relationship("Department", back_populates="staff_members")


class ComplaintCategory(Base):
    __tablename__ = "complaint_categories"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(100), unique=True, nullable=False)
    slug = Column(String(100), unique=True, nullable=False)
    default_department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    default_priority = Column(String(20), nullable=False, default="Medium")
    sla_hours = Column(Integer, nullable=False, default=48)
    description = Column(Text, nullable=True)


class ServiceLevelAgreement(Base):
    __tablename__ = "service_level_agreements"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(120), nullable=False)
    category_name = Column(String(100), nullable=True)
    priority = Column(String(20), nullable=False, index=True)  # High, Medium, Low
    response_hours = Column(Integer, nullable=False, default=4)
    resolution_hours = Column(Integer, nullable=False, default=48)
    escalation_after_hours = Column(Integer, nullable=False, default=24)
    is_active = Column(Boolean, nullable=False, default=True)


class Complaint(Base):
    __tablename__ = "complaints"

    id = Column(Integer, primary_key=True, index=True)
    ticket_id = Column(String(40), unique=True, nullable=False, index=True)
    servicenow_sys_id = Column(String(80), nullable=True)  # Integration-ready ServiceNow ref
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    title = Column(String(220), nullable=False)
    description = Column(Text, nullable=False)
    original_language = Column(String(10), nullable=False, default="en")
    translated_description_en = Column(Text, nullable=True)
    category = Column(String(100), nullable=False, index=True)
    priority = Column(String(20), nullable=False, default="Medium", index=True)  # High, Medium, Low
    status = Column(String(30), nullable=False, default="Submitted", index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True, index=True)
    is_anonymous = Column(Boolean, nullable=False, default=False)
    submission_channel = Column(String(20), nullable=False, default="web")  # web, voice, ai_chat
    sentiment = Column(String(30), nullable=False, default="Neutral")
    urgency_score = Column(Float, nullable=False, default=0.5)
    is_flagged_human_review = Column(Boolean, nullable=False, default=False)
    potential_duplicate_of = Column(String(40), nullable=True)
    similarity_score = Column(Float, nullable=True)
    expected_resolution_at = Column(DateTime(timezone=True), nullable=True)
    sla_deadline_at = Column(DateTime(timezone=True), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, index=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)

    student = relationship("User", back_populates="complaints", foreign_keys=[student_id])
    department = relationship("Department", back_populates="complaints")
    assignments = relationship("Assignment", back_populates="complaint", cascade="all, delete-orphan")
    status_history = relationship("ComplaintStatusHistory", back_populates="complaint", cascade="all, delete-orphan")
    ai_classifications = relationship("AIClassificationRecord", back_populates="complaint", cascade="all, delete-orphan")
    escalations = relationship("EscalationRecord", back_populates="complaint", cascade="all, delete-orphan")
    attachments = relationship("Attachment", back_populates="complaint", cascade="all, delete-orphan")
    feedback = relationship("Feedback", back_populates="complaint", uselist=False, cascade="all, delete-orphan")


class Assignment(Base):
    __tablename__ = "assignments"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    staff_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    assignment_group = Column(String(120), nullable=False)
    assigned_by = Column(String(40), nullable=False, default="AI_TRIAGE")
    accepted_by_staff = Column(Boolean, nullable=False, default=False)
    notes = Column(Text, nullable=True)
    assigned_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="assignments")
    department = relationship("Department")
    staff_user = relationship("User", foreign_keys=[staff_id])


class ComplaintStatusHistory(Base):
    __tablename__ = "complaint_status_history"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    old_status = Column(String(30), nullable=True)
    new_status = Column(String(30), nullable=False)
    changed_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    note = Column(Text, nullable=True)
    is_public = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="status_history")
    changed_by = relationship("User", foreign_keys=[changed_by_user_id])


class AIClassificationRecord(Base):
    __tablename__ = "ai_classification_records"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    model_used = Column(String(80), nullable=False)
    predicted_category = Column(String(100), nullable=False)
    predicted_priority = Column(String(20), nullable=False)
    predicted_department = Column(String(120), nullable=False)
    confidence_score = Column(Float, nullable=False)
    sentiment = Column(String(30), nullable=False)
    urgency_level = Column(String(20), nullable=False)
    urgency_score = Column(Float, nullable=False)
    classification_time_ms = Column(Float, nullable=False)
    duplicate_ticket_id = Column(String(40), nullable=True)
    duplicate_score = Column(Float, nullable=True)
    explanation = Column(Text, nullable=True)
    was_overridden = Column(Boolean, nullable=False, default=False)
    verified_accurate = Column(Boolean, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="ai_classifications")


class Notification(Base):
    __tablename__ = "notifications"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=True)
    title = Column(String(180), nullable=False)
    message = Column(Text, nullable=False)
    notification_type = Column(String(40), nullable=False, default="info")
    is_read = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    user = relationship("User", back_populates="notifications")


class KnowledgeBaseArticle(Base):
    __tablename__ = "knowledge_base_articles"

    id = Column(Integer, primary_key=True, index=True)
    slug = Column(String(120), unique=True, nullable=False)
    category = Column(String(100), nullable=False, index=True)
    title_en = Column(String(220), nullable=False)
    title_te = Column(String(220), nullable=False)
    title_hi = Column(String(220), nullable=False)
    title_ta = Column(String(220), nullable=True)
    title_kn = Column(String(220), nullable=True)
    title_ml = Column(String(220), nullable=True)
    title_mr = Column(String(220), nullable=True)
    content_en = Column(Text, nullable=False)
    content_te = Column(Text, nullable=False)
    content_hi = Column(Text, nullable=False)
    content_ta = Column(Text, nullable=True)
    content_kn = Column(Text, nullable=True)
    content_ml = Column(Text, nullable=True)
    content_mr = Column(Text, nullable=True)
    department_name = Column(String(120), nullable=False)
    tags = Column(String(255), nullable=True)
    views_count = Column(Integer, nullable=False, default=0)
    helpful_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class Feedback(Base):
    __tablename__ = "feedback"
    __table_args__ = (UniqueConstraint("complaint_id", name="uq_feedback_complaint_id"),)

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False)
    student_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)
    department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    rating = Column(Integer, nullable=False)  # 1-5
    department_rating = Column(Integer, nullable=False, default=5)  # 1-5
    resolution_satisfied = Column(Boolean, nullable=False, default=True)
    comment = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="feedback")
    student = relationship("User")
    department = relationship("Department")


class EscalationRecord(Base):
    __tablename__ = "escalation_records"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    from_department_id = Column(Integer, ForeignKey("departments.id", ondelete="SET NULL"), nullable=True)
    escalated_by = Column(String(80), nullable=False, default="AUTO_SLA_MONITOR")
    reason = Column(Text, nullable=False)
    escalation_level = Column(Integer, nullable=False, default=1)
    is_auto_escalated = Column(Boolean, nullable=False, default=True)
    resolved_after_escalation = Column(Boolean, nullable=False, default=False)
    escalated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="escalations")


class Translation(Base):
    __tablename__ = "translations"

    id = Column(Integer, primary_key=True, index=True)
    source_text_hash = Column(String(64), nullable=False, index=True)
    source_lang = Column(String(10), nullable=False)
    target_lang = Column(String(10), nullable=False)
    source_text = Column(Text, nullable=False)
    translated_text = Column(Text, nullable=False)
    provider = Column(String(60), nullable=False)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class Attachment(Base):
    __tablename__ = "attachments"

    id = Column(Integer, primary_key=True, index=True)
    complaint_id = Column(Integer, ForeignKey("complaints.id", ondelete="CASCADE"), nullable=False, index=True)
    original_filename = Column(String(255), nullable=False)
    stored_filename = Column(String(255), nullable=False)
    content_type = Column(String(120), nullable=True)
    file_size = Column(Integer, nullable=False)
    file_data = Column(LargeBinary, nullable=True)  # Persistent DB blob storage for cloud deployments
    uploaded_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)

    complaint = relationship("Complaint", back_populates="attachments")


class SystemSetting(Base):
    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, index=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(Text, nullable=False)
    description = Column(Text, nullable=True)
    updated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow)


class TriageBenchmarkRun(Base):
    __tablename__ = "triage_benchmark_runs"

    id = Column(Integer, primary_key=True, index=True)
    model_name = Column(String(80), nullable=False)
    total_test_samples = Column(Integer, nullable=False)
    correct_predictions = Column(Integer, nullable=False)
    accuracy_pct = Column(Float, nullable=False)
    macro_f1 = Column(Float, nullable=False)
    avg_latency_ms = Column(Float, nullable=False)
    evaluated_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class CampusLocation(Base):
    __tablename__ = "campus_locations"

    id = Column(Integer, primary_key=True, index=True)
    name = Column(String(150), nullable=False)
    code = Column(String(30), nullable=True)
    category = Column(String(80), nullable=False, index=True)
    building_floor = Column(String(100), nullable=True)
    x_pct = Column(Float, nullable=False, default=50.0)
    y_pct = Column(Float, nullable=False, default=50.0)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    is_accessible = Column(Boolean, nullable=False, default=True)
    has_elevator = Column(Boolean, nullable=False, default=False)
    has_ramp = Column(Boolean, nullable=False, default=True)
    description = Column(Text, nullable=True)
    contact_info = Column(String(150), nullable=True)
    is_sample = Column(Boolean, nullable=False, default=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=utcnow)


class CampusPath(Base):
    __tablename__ = "campus_paths"

    id = Column(Integer, primary_key=True, index=True)
    from_location_id = Column(Integer, ForeignKey("campus_locations.id", ondelete="CASCADE"), nullable=False, index=True)
    to_location_id = Column(Integer, ForeignKey("campus_locations.id", ondelete="CASCADE"), nullable=False, index=True)
    distance_meters = Column(Float, nullable=False, default=50.0)
    is_accessible = Column(Boolean, nullable=False, default=True)
    path_note = Column(String(200), nullable=True)
    is_sample = Column(Boolean, nullable=False, default=True)

    from_location = relationship("CampusLocation", foreign_keys=[from_location_id])
    to_location = relationship("CampusLocation", foreign_keys=[to_location_id])
