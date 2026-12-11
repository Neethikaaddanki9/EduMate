"""Main Starlette ASGI application entrypoint for EduMate."""

from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path
from starlette.applications import Starlette
from starlette.middleware import Middleware
from starlette.middleware.sessions import SessionMiddleware
from starlette.requests import Request
from starlette.responses import HTMLResponse
from starlette.routing import Mount, Route
from starlette.staticfiles import StaticFiles
from starlette.templating import Jinja2Templates

from app.config import settings
from app.database import SessionLocal, init_db
from app.routes import (
    api_accept_assignment,
    api_admin_departments,
    api_admin_overview,
    api_admin_settings,
    api_admin_slas,
    api_admin_update_user,
    api_admin_users,
    api_assistant_ask,
    api_campus_location_detail,
    api_campus_locations_create,
    api_campus_map,
    api_campus_map_config,
    api_campus_map_image,
    api_campus_path_delete,
    api_campus_paths_create,
    api_campus_route,
    api_config,
    api_create_complaint,
    api_download_attachment,
    api_escalations,
    api_export_reports_csv,
    api_feedback_overview,
    api_forgot_password,
    api_get_complaint,
    api_google_callback,
    api_google_login,
    api_health,
    api_i18n,
    api_kb_helpful,
    api_kb_list,
    api_list_complaints,
    api_login,
    api_logout,
    api_manual_escalate,
    api_mark_all_notifications_read,
    api_mark_notification_read,
    api_me,
    api_notifications,
    api_preview_triage,
    api_reset_password,
    api_review_duplicate,
    api_servicenow_preview,
    api_submit_feedback,
    api_translate,
    api_translate_complaint,
    api_triage_analytics,
    api_update_complaint_status,
    api_update_profile,
)
from app.seed import seed_database

APP_DIR = Path(__file__).resolve().parent
templates = Jinja2Templates(directory=str(APP_DIR / "templates"))


async def index_page(request: Request) -> HTMLResponse:
    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "app_name": settings.APP_NAME,
            "tagline": settings.APP_TAGLINE,
            "slogan": settings.APP_SLOGAN,
        },
    )


def on_startup() -> None:
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()


@asynccontextmanager
async def lifespan(app_instance: Starlette):
    on_startup()
    yield


routes = [
    Route("/", index_page, methods=["GET"]),
    Route("/signin", index_page, methods=["GET"]),
    Route("/dashboard", index_page, methods=["GET"]),
    Route("/health", api_health, methods=["GET"]),
    Route("/api/health", api_health, methods=["GET"]),
    Route("/api/config", api_config, methods=["GET"]),
    Route("/api/i18n", api_i18n, methods=["GET"]),
    Route("/api/translate", api_translate, methods=["POST"]),
    # Auth (Sign In & Password Reset only — accounts provisioned by Admin)
    Route("/api/auth/login", api_login, methods=["POST"]),
    Route("/api/auth/logout", api_logout, methods=["POST"]),
    Route("/api/auth/forgot-password", api_forgot_password, methods=["POST"]),
    Route("/api/auth/reset-password", api_reset_password, methods=["POST"]),
    Route("/api/auth/google/login", api_google_login, methods=["GET"]),
    Route("/api/auth/google/callback", api_google_callback, methods=["GET"], name="api_google_callback"),
    Route("/api/auth/me", api_me, methods=["GET"]),
    Route("/api/auth/profile", api_update_profile, methods=["PUT"]),
    # Complaints & AI Triage
    Route("/api/complaints/preview-triage", api_preview_triage, methods=["POST"]),
    Route("/api/complaints", api_list_complaints, methods=["GET"]),
    Route("/api/complaints", api_create_complaint, methods=["POST"]),
    Route("/api/complaints/{ticket_id}", api_get_complaint, methods=["GET"]),
    Route("/api/complaints/{ticket_id}/accept", api_accept_assignment, methods=["POST"]),
    Route("/api/complaints/{ticket_id}/status", api_update_complaint_status, methods=["POST"]),
    Route("/api/complaints/{ticket_id}/review-duplicate", api_review_duplicate, methods=["POST"]),
    Route("/api/complaints/{ticket_id}/translate", api_translate_complaint, methods=["POST"]),
    Route("/api/attachments/{attachment_id}/download", api_download_attachment, methods=["GET"]),
    Route("/api/triage/analytics", api_triage_analytics, methods=["GET"]),
    # Assistant & KB
    Route("/api/assistant/ask", api_assistant_ask, methods=["POST"]),
    Route("/api/kb", api_kb_list, methods=["GET"]),
    Route("/api/kb/{article_id:int}/helpful", api_kb_helpful, methods=["POST"]),
    # Notifications
    Route("/api/notifications", api_notifications, methods=["GET"]),
    Route("/api/notifications/read-all", api_mark_all_notifications_read, methods=["POST"]),
    Route("/api/notifications/{notification_id:int}/read", api_mark_notification_read, methods=["POST"]),
    # Escalations
    Route("/api/escalations", api_escalations, methods=["GET"]),
    Route("/api/escalations/{ticket_id}", api_manual_escalate, methods=["POST"]),
    # Feedback
    Route("/api/feedback", api_feedback_overview, methods=["GET"]),
    Route("/api/feedback", api_submit_feedback, methods=["POST"]),
    # Admin & Reports
    Route("/api/admin/overview", api_admin_overview, methods=["GET"]),
    Route("/api/admin/users", api_admin_users, methods=["GET", "POST"]),
    Route("/api/admin/users/{user_id:int}", api_admin_update_user, methods=["PATCH"]),
    Route("/api/admin/departments", api_admin_departments, methods=["GET", "POST"]),
    Route("/api/admin/slas", api_admin_slas, methods=["GET", "PUT"]),
    Route("/api/admin/settings", api_admin_settings, methods=["GET", "PUT"]),
    Route("/api/admin/reports/export", api_export_reports_csv, methods=["GET"]),
    Route("/api/servicenow/preview/{ticket_id}", api_servicenow_preview, methods=["GET"]),
    # Smart Campus Navigation
    Route("/api/campus/map", api_campus_map, methods=["GET"]),
    Route("/api/campus/route", api_campus_route, methods=["GET"]),
    Route("/api/campus/map-image", api_campus_map_image, methods=["GET"]),
    Route("/api/campus/locations", api_campus_locations_create, methods=["POST"]),
    Route("/api/campus/locations/{location_id:int}", api_campus_location_detail, methods=["PUT", "DELETE"]),
    Route("/api/campus/paths", api_campus_paths_create, methods=["POST"]),
    Route("/api/campus/paths/{path_id:int}", api_campus_path_delete, methods=["DELETE"]),
    Route("/api/campus/map-config", api_campus_map_config, methods=["POST"]),
    Mount("/static", StaticFiles(directory=str(APP_DIR / "static")), name="static"),
]

middleware = [
    Middleware(SessionMiddleware, secret_key=settings.SECRET_KEY, same_site="lax", https_only=False)
]

app = Starlette(
    debug=(settings.ENV == "development"),
    routes=routes,
    middleware=middleware,
    lifespan=lifespan,
)
