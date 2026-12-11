"""EduMate Streamlit theme, localization helpers, SaaS UI components, and cached DB initialization."""

from __future__ import annotations

import html
from datetime import datetime
from typing import Any
from urllib.parse import quote

import streamlit as st

from app.database import SessionLocal, init_db
from app.multilingual import LANGUAGE_META, get_i18n_bundle
from app.seed import seed_database

LANG_CODES = [m["code"] for m in LANGUAGE_META]
LANG_LABELS = {m["code"]: f"{m['native_name']} ({m['name']})" for m in LANGUAGE_META}


@st.cache_resource
def ensure_db_ready() -> bool:
    """Initialize database schema, run safe migrations, and seed demo records once."""
    init_db()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    return True


@st.cache_data(ttl=3600)
def get_i18n_cached() -> dict[str, dict[str, str]]:
    return get_i18n_bundle()


def current_lang() -> str:
    lang = st.session_state.get("lang", "en")
    return lang if lang in LANG_LABELS else "en"


def t(key: str, fallback: str = "") -> str:
    bundle = get_i18n_cached()
    lang = current_lang()
    return bundle.get(lang, {}).get(key) or bundle.get("en", {}).get(key) or fallback or key


def status_label(status: str) -> str:
    key = "status_" + str(status or "").lower().replace(" ", "_")
    return t(key, status)


def priority_label(priority: str) -> str:
    key = "priority_" + str(priority or "").lower()
    return t(key, priority)


def format_dt(dt: datetime | None) -> str:
    if not dt:
        return "—"
    return dt.strftime("%b %d, %Y")


def greeting_phrase() -> str:
    hr = datetime.now().hour
    if hr < 12:
        return "Good morning"
    if hr < 17:
        return "Good afternoon"
    return "Good evening"


def initials_for(name: str) -> str:
    parts = [p for p in (name or "U").strip().split() if p]
    if len(parts) >= 2:
        return (parts[0][0] + parts[-1][0]).upper()
    return (parts[0][:2]).upper()


def _priority_badge_html(priority: str) -> str:
    p = str(priority or "Medium")
    styles = {
        "High": "background:#fee2e2;color:#b91c1c;border:1px solid #fecaca;",
        "Medium": "background:#fef3c7;color:#b45309;border:1px solid #fde68a;",
        "Low": "background:#e0f2fe;color:#0369a1;border:1px solid #bae6fd;",
    }
    st_css = styles.get(p, "background:#f1f5f9;color:#334155;border:1px solid #e2e8f0;")
    return f'<span class="edu-pill" style="{st_css}">{html.escape(priority_label(p))}</span>'


def _status_badge_html(status: str) -> str:
    s = str(status or "Submitted")
    styles = {
        "Submitted": "background:#f1f5f9;color:#334155;border:1px solid #e2e8f0;",
        "Assigned": "background:#e0e7ff;color:#3730a3;border:1px solid #c7d2fe;",
        "In Progress": "background:#ede9fe;color:#6d28d9;border:1px solid #ddd6fe;",
        "Escalated": "background:#ffe4e6;color:#be123c;border:1px solid #fecdd3;",
        "Resolved": "background:#dcfce7;color:#15803d;border:1px solid #bbf7d0;",
        "Closed": "background:#e2e8f0;color:#475569;border:1px solid #cbd5e1;",
    }
    st_css = styles.get(s, "background:#eff6ff;color:#1d4ed8;border:1px solid #bfdbfe;")
    return f'<span class="edu-pill" style="{st_css}">{html.escape(status_label(s))}</span>'


_LUCIDE_NAV_SVGS: dict[str, str] = {
    "nav_btn_dashboard": '<rect width="7" height="9" x="3" y="3" rx="1"/><rect width="7" height="5" x="14" y="3" rx="1"/><rect width="7" height="9" x="14" y="12" rx="1"/><rect width="7" height="5" x="3" y="16" rx="1"/>',
    "nav_btn_my_requests": '<rect width="8" height="4" x="8" y="2" rx="1" ry="1"/><path d="M16 4h2a2 2 0 0 1 2 2v14a2 2 0 0 1-2 2H6a2 2 0 0 1-2-2V6a2 2 0 0 1 2-2h2"/><path d="M12 11h4"/><path d="M12 16h4"/><path d="M8 11h.01"/><path d="M8 16h.01"/>',
    "nav_btn_submit_complaint": '<path d="M4 22h14a2 2 0 0 0 2-2V7l-5-5H6a2 2 0 0 0-2 2v4"/><path d="M14 2v4a2 2 0 0 0 2 2h4"/><path d="M3 15h6"/><path d="M6 12v6"/>',
    "nav_btn_ai_triage": '<rect width="16" height="16" x="4" y="4" rx="2"/><rect width="6" height="6" x="9" y="9" rx="1"/><path d="M15 2v2"/><path d="M15 20v2"/><path d="M2 15h2"/><path d="M2 9h2"/><path d="M20 15h2"/><path d="M20 9h2"/><path d="M9 2v2"/><path d="M9 20v2"/>',
    "nav_btn_knowledge_base": '<path d="M2 3h6a4 4 0 0 1 4 4v14a3 3 0 0 0-3-3H2z"/><path d="M22 3h-6a4 4 0 0 0-4 4v14a3 3 0 0 1 3-3h7z"/>',
    "nav_btn_campus_nav": '<polygon points="3 6 9 3 15 6 21 3 21 18 15 21 9 18 3 21"/><line x1="9" x2="9" y1="3" y2="18"/><line x1="15" x2="15" y1="6" y2="21"/>',
    "nav_btn_ask_ai": '<path d="M21 15a2 2 0 0 1-2 2H7l-4 4V5a2 2 0 0 1 2-2h14a2 2 0 0 1 2 2z"/>',
    "nav_btn_notifications": '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/>',
    "nav_btn_feedback": '<polygon points="12 2 15.09 8.26 22 9.27 17 14.14 18.18 21.02 12 17.77 5.82 21.02 7 14.14 2 9.27 8.91 8.26 12 2"/>',
    "nav_btn_profile": '<path d="M19 21v-2a4 4 0 0 0-4-4H9a4 4 0 0 0-4 4v2"/><circle cx="12" cy="7" r="4"/>',
    "nav_btn_my_tickets": '<path d="M2 9a3 3 0 0 1 0 6v2a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-2a3 3 0 0 1 0-6V7a2 2 0 0 0-2-2H4a2 2 0 0 0-2 2Z"/><path d="M13 5v2"/><path d="M13 17v2"/><path d="M13 11v2"/>',
    "nav_btn_assigned": '<polyline points="22 12 16 12 14 15 10 15 8 12 2 12"/><path d="M5.45 5.11 2 12v6a2 2 0 0 0 2 2h16a2 2 0 0 0 2-2v-6l-3.45-6.89A2 2 0 0 0 16.76 4H7.24a2 2 0 0 0-1.79 1.11z"/>',
    "nav_btn_priority": '<polygon points="13 2 3 14 12 14 11 22 21 10 12 10 13 2"/>',
    "nav_btn_escalations": '<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z"/><path d="M12 9v4"/><path d="M12 17h.01"/>',
    "nav_btn_reports": '<line x1="18" x2="18" y1="20" y2="10"/><line x1="12" x2="12" y1="20" y2="4"/><line x1="6" x2="6" y1="20" y2="14"/>',
    "nav_btn_users": '<path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2"/><circle cx="9" cy="7" r="4"/><path d="M22 21v-2a4 4 0 0 0-3-3.87"/><path d="M16 3.13a4 4 0 0 1 0 7.75"/>',
    "nav_btn_departments": '<path d="M6 22V4a2 2 0 0 1 2-2h8a2 2 0 0 1 2 2v18Z"/><path d="M6 12H4a2 2 0 0 0-2 2v6a2 2 0 0 0 2 2h2"/><path d="M18 9h2a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2h-2"/><path d="M10 6h4"/><path d="M10 10h4"/><path d="M10 14h4"/><path d="M10 18h4"/>',
    "nav_btn_analytics": '<polyline points="22 7 13.5 15.5 8.5 10.5 2 17"/><polyline points="16 7 22 7 22 13"/>',
    "nav_btn_settings": '<path d="M12.22 2h-.44a2 2 0 0 0-2 2v.18a2 2 0 0 1-1 1.73l-.43.25a2 2 0 0 1-2 0l-.15-.08a2 2 0 0 0-2.73.73l-.22.38a2 2 0 0 0 .73 2.73l.15.1a2 2 0 0 1 1 1.72v.51a2 2 0 0 1-1 1.74l-.15.09a2 2 0 0 0-.73 2.73l.22.38a2 2 0 0 0 2.73.73l.15-.08a2 2 0 0 1 2 0l.43.25a2 2 0 0 1 1 1.73V20a2 2 0 0 0 2 2h.44a2 2 0 0 0 2-2v-.18a2 2 0 0 1 1-1.73l.43-.25a2 2 0 0 1 2 0l.15.08a2 2 0 0 0 2.73-.73l.22-.39a2 2 0 0 0-.73-2.73l-.15-.08a2 2 0 0 1-1-1.74v-.5a2 2 0 0 1 1-1.74l.15-.09a2 2 0 0 0 .73-2.73l-.22-.38a2 2 0 0 0-2.73-.73l-.15.08a2 2 0 0 1-2 0l-.43-.25a2 2 0 0 1-1-1.73V4a2 2 0 0 0-2-2z"/><circle cx="12" cy="12" r="3"/>',
    "sidebar_help_cta": '<path d="m12 3-1.912 5.813a2 2 0 0 1-1.275 1.275L3 12l5.813 1.912a2 2 0 0 1 1.275 1.275L12 21l1.912-5.813a2 2 0 0 1 1.275-1.275L21 12l-5.813-1.912a2 2 0 0 1-1.275-1.275L12 3Z"/>',
    "sidebar_logout_btn": '<path d="M9 21H5a2 2 0 0 1-2-2V5a2 2 0 0 1 2-2h4"/><polyline points="16 17 21 12 16 7"/><line x1="21" x2="9" y1="12" y2="12"/>',
}


def _build_lucide_sidebar_css() -> str:
    base = """
        section[data-testid="stSidebar"] .stButton button::before {
            content: "";
            display: inline-block;
            width: 17px;
            height: 17px;
            margin-right: 10px;
            flex-shrink: 0;
            background-color: #93c5fd;
            -webkit-mask-repeat: no-repeat;
            mask-repeat: no-repeat;
            -webkit-mask-position: center;
            mask-position: center;
            -webkit-mask-size: 17px 17px;
            mask-size: 17px 17px;
            transition: background-color 0.15s ease;
        }
        section[data-testid="stSidebar"] .stButton button > div {
            flex: 0 1 auto !important;
            text-align: left !important;
            width: auto !important;
        }
        section[data-testid="stSidebar"] .stButton button p {
            margin: 0 !important;
            text-align: left !important;
        }
        section[data-testid="stSidebar"] .stButton button:hover::before,
        section[data-testid="stSidebar"] .stButton button[kind="primary"]::before {
            background-color: #ffffff;
        }
        section[data-testid="stSidebar"] .st-key-sidebar_logout_btn button::before {
            background-color: #cbd5e1;
        }
    """
    rules = [base]
    for key_id, inner in _LUCIDE_NAV_SVGS.items():
        svg = (
            "<svg xmlns='http://www.w3.org/2000/svg' width='24' height='24' viewBox='0 0 24 24' "
            "fill='none' stroke='black' stroke-width='2' stroke-linecap='round' stroke-linejoin='round'>"
            f"{inner}</svg>"
        )
        uri = "data:image/svg+xml," + quote(svg)
        rules.append(
            f'section[data-testid="stSidebar"] .st-key-{key_id} button::before {{ '
            f'-webkit-mask-image: url("{uri}"); mask-image: url("{uri}"); }}'
        )
    return "\n".join(rules)


def inject_edumate_css() -> None:
    """Apply EduMate's Navy Blue, Royal Blue, Indigo & Clean Light SaaS theme across all dashboards."""
    st.markdown(
        """
        <style>
        :root {
            color-scheme: light;
            --edu-navy: #0e1a38;
            --edu-navy-deep: #09132b;
            --edu-royal: #2563eb;
            --edu-royal-dark: #1d4ed8;
            --edu-coral: #ff6b4a;
            --edu-border: #e2e8f0;
            --edu-text: #0f172a;
            --edu-muted: #64748b;
        }

        html, body, .stApp, [data-testid="stAppViewContainer"] {
            background: #f6f8fc !important;
            color: #0f172a !important;
        }

        [data-testid="stHeader"] {
            background: rgba(246, 248, 252, 0.88) !important;
            backdrop-filter: blur(8px);
            border-bottom: 1px solid rgba(226, 232, 240, 0.7);
        }
        [data-testid="stToolbar"] svg,
        [data-testid="collapsedControl"] svg {
            color: #0e1a38 !important;
            fill: #0e1a38 !important;
        }

        [data-testid="stMain"] .block-container,
        .main .block-container {
            padding-top: 3.9rem !important;
            padding-bottom: 2.5rem !important;
            max-width: 1260px;
        }

        /* Top Utility Breadcrumb Bar (aligned with reference design) */
        .edu-topbar {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 14px;
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 14px;
            padding: 10px 18px;
            margin-bottom: 16px;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.03);
            flex-wrap: wrap;
        }
        .edu-breadcrumb {
            display: flex;
            align-items: center;
            gap: 8px;
            font-size: 0.9rem;
            color: #64748b;
            font-weight: 500;
        }
        .edu-breadcrumb strong {
            color: #0f172a;
            font-weight: 700;
        }
        .edu-top-right {
            display: flex;
            align-items: center;
            gap: 10px;
            flex-wrap: wrap;
        }
        .edu-top-chip {
            display: inline-flex;
            align-items: center;
            gap: 6px;
            background: #f8fafc;
            border: 1px solid #e2e8f0;
            border-radius: 999px;
            padding: 5px 11px;
            font-size: 0.8rem;
            color: #334155;
            font-weight: 600;
        }
        .edu-top-chip-alert {
            background: #fef2f2;
            border-color: #fecaca;
            color: #b91c1c;
        }
        .edu-avatar-chip {
            display: inline-flex;
            align-items: center;
            gap: 9px;
        }
        .edu-avatar-circle {
            width: 34px;
            height: 34px;
            border-radius: 999px;
            background: linear-gradient(135deg, #2563eb, #4f46e5);
            color: #ffffff;
            font-size: 0.78rem;
            font-weight: 700;
            display: inline-flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
        }

        /* Official Navy-to-Royal & Subtle Purple Hero Banner */
        .edu-hero-banner {
            background: linear-gradient(125deg, #071126 0%, #0e214f 45%, #1d4ed8 78%, #4f46e5 100%);
            border-radius: 20px;
            padding: 26px 28px;
            color: #ffffff !important;
            box-shadow: 0 16px 36px rgba(11, 23, 54, 0.22);
            margin-bottom: 18px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 24px;
            border: 1px solid rgba(129, 140, 248, 0.28);
        }
        .edu-hero-eyebrow {
            display: inline-block;
            background: rgba(255, 255, 255, 0.14);
            border: 1px solid rgba(191, 219, 254, 0.3);
            border-radius: 999px;
            padding: 3px 12px;
            font-size: 0.74rem;
            font-weight: 600;
            color: #e0e7ff !important;
            letter-spacing: 0.02em;
            margin-bottom: 10px;
        }
        .edu-hero-title {
            font-size: 1.78rem;
            font-weight: 800;
            color: #ffffff !important;
            line-height: 1.2;
            margin: 0 0 8px 0;
        }
        .edu-hero-sub {
            font-size: 0.92rem;
            color: #e0ecff !important;
            line-height: 1.5;
            margin: 0;
            max-width: 640px;
        }
        .edu-hero-art {
            flex-shrink: 0;
            width: 196px;
            height: 122px;
            border-radius: 16px;
            background: rgba(9, 19, 43, 0.36);
            border: 1px solid rgba(191, 219, 254, 0.22);
            display: flex;
            align-items: center;
            justify-content: center;
            box-shadow: inset 0 0 24px rgba(59, 130, 246, 0.22);
        }

        /* Brand Header (Sign In & standalone) */
        .edu-brand-row {
            display: flex;
            align-items: center;
            gap: 12px;
            margin-bottom: 14px;
            padding-top: 2px;
        }
        .edu-brand-icon {
            width: 44px;
            height: 44px;
            border-radius: 12px;
            background: linear-gradient(135deg, #2563eb, #0b1736);
            display: flex;
            align-items: center;
            justify-content: center;
            flex-shrink: 0;
            box-shadow: 0 6px 16px rgba(37, 99, 235, 0.24);
        }
        .edu-brand-title {
            font-size: 1.35rem !important;
            font-weight: 800 !important;
            line-height: 1.15 !important;
            color: #0b1736 !important;
            margin: 0 !important;
        }
        .edu-brand-sub {
            font-size: 0.8rem !important;
            color: #475569 !important;
            font-weight: 500 !important;
            margin-top: 2px !important;
        }

        /* Promotional Login Card */
        .edu-promo-card {
            background: linear-gradient(160deg, #071126 0%, #0b1736 48%, #1d4ed8 100%) !important;
            color: #ffffff !important;
            padding: 34px 28px !important;
            border-radius: 20px !important;
            box-shadow: 0 18px 40px rgba(11, 23, 54, 0.2) !important;
            border: 1px solid rgba(147, 197, 253, 0.22);
        }
        [data-testid="stMain"] .edu-promo-card h2,
        .edu-promo-card h2 {
            color: #ffffff !important;
            margin-top: 0 !important;
            margin-bottom: 12px !important;
            font-size: 1.65rem !important;
            line-height: 1.25 !important;
            font-weight: 800 !important;
        }
        [data-testid="stMain"] .edu-promo-card p,
        .edu-promo-card p {
            color: #e0ecff !important;
            font-size: 0.96rem !important;
            margin-bottom: 22px !important;
            line-height: 1.55 !important;
        }
        [data-testid="stMain"] .edu-promo-pill,
        .edu-promo-pill {
            background: rgba(255, 255, 255, 0.12) !important;
            border: 1px solid rgba(255, 255, 255, 0.22) !important;
            color: #ffffff !important;
            padding: 12px 15px !important;
            border-radius: 12px !important;
            margin-bottom: 10px !important;
            font-weight: 500 !important;
            font-size: 0.92rem !important;
        }

        /* Main area headings, markdown, labels */
        [data-testid="stMain"] h1,
        [data-testid="stMain"] h2,
        [data-testid="stMain"] h3,
        [data-testid="stMain"] h4,
        [data-testid="stMain"] label,
        [data-testid="stMain"] [data-testid="stWidgetLabel"] p {
            color: #0b1736 !important;
        }
        [data-testid="stMain"] [data-testid="stMarkdownContainer"] p,
        [data-testid="stMain"] [data-testid="stMarkdownContainer"] li {
            color: #0f172a;
        }
        [data-testid="stMain"] [data-testid="stCaptionContainer"],
        [data-testid="stMain"] [data-testid="stCaptionContainer"] p {
            color: #64748b !important;
        }
        [data-testid="stMain"] code {
            background-color: #eff6ff !important;
            color: #1d4ed8 !important;
            border: 1px solid #bfdbfe !important;
            border-radius: 6px !important;
            padding: 0.14em 0.45em !important;
            font-weight: 600 !important;
        }

        /* Pastel KPI Activity Cards (Official Reference Design) */
        .edu-kpi-pastel {
            border-radius: 16px;
            padding: 16px 18px;
            min-height: 98px;
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 10px;
            margin-bottom: 14px;
            box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
        }
        .edu-kpi-sky { background: #eff6ff; border: 1px solid #dbeafe; }
        .edu-kpi-lavender { background: #f5f3ff; border: 1px solid #e9d5ff; }
        .edu-kpi-mint { background: #ecfdf5; border: 1px solid #bbf7d0; }
        .edu-kpi-amber { background: #fffbeb; border: 1px solid #fde68a; }
        .edu-kpi-rose { background: #fff1f2; border: 1px solid #fecdd3; }
        .edu-kpi-lbl {
            font-size: 0.82rem;
            font-weight: 600;
            color: #475569;
            margin-bottom: 5px;
            line-height: 1.25;
            white-space: nowrap;
            overflow: hidden;
            text-overflow: ellipsis;
        }
        .edu-kpi-num {
            font-size: 1.85rem;
            font-weight: 800;
            line-height: 1.1;
            color: #0b1736;
        }
        .edu-kpi-sub {
            font-size: 0.74rem;
            color: #64748b;
            margin-top: 5px;
        }
        .edu-kpi-icon-box {
            width: 40px;
            height: 40px;
            border-radius: 11px;
            background: #ffffff;
            border: 1px solid rgba(15, 23, 42, 0.06);
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.2rem;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.05);
            flex-shrink: 0;
        }

        /* Category / Service Cards */
        .edu-service-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 16px;
            padding: 16px 18px;
            box-shadow: 0 2px 8px rgba(15, 23, 42, 0.03);
            min-height: 124px;
            margin-bottom: 8px;
        }
        .edu-service-top {
            display: flex;
            align-items: center;
            justify-content: space-between;
            margin-bottom: 10px;
        }
        .edu-service-icon {
            width: 38px;
            height: 38px;
            border-radius: 10px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 1.1rem;
        }
        .edu-service-title {
            font-size: 0.98rem;
            font-weight: 700;
            color: #0b1736;
            margin-bottom: 4px;
        }
        .edu-service-desc {
            font-size: 0.81rem;
            color: #64748b;
            line-height: 1.42;
        }

        /* Styled SaaS Table (Matches Official Reference Screenshot) */
        .edu-table-wrap {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 16px;
            overflow-x: auto;
            box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
            margin-bottom: 14px;
        }
        .edu-table {
            width: 100%;
            border-collapse: collapse;
            font-size: 0.82rem;
        }
        .edu-table th {
            text-align: left;
            padding: 10px 11px;
            color: #64748b;
            font-weight: 600;
            font-size: 0.76rem;
            background: #f8fafc;
            border-bottom: 1px solid #e2e8f0;
            white-space: nowrap;
        }
        .edu-table td {
            padding: 11px 11px;
            border-bottom: 1px solid #f1f5f9;
            color: #0f172a;
            vertical-align: middle;
        }
        .edu-table tr:last-child td {
            border-bottom: none;
        }
        .edu-table tr:hover td {
            background: #f8fbff;
        }
        .edu-ticket-link {
            color: #2563eb;
            font-weight: 700;
            font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
            font-size: 0.82rem;
            white-space: nowrap;
        }
        .edu-pill {
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 0.74rem;
            font-weight: 700;
            white-space: nowrap;
        }

        /* Guidance / Assistant Bottom Cards */
        .edu-assist-card {
            background: linear-gradient(135deg, #f3f0ff 0%, #ede9fe 100%);
            border: 1px solid #ddd6fe;
            border-radius: 18px;
            padding: 20px 22px;
            margin-bottom: 10px;
        }
        .edu-assist-pill {
            display: inline-block;
            background: #ffffff;
            color: #5b21b6;
            border: 1px solid #ddd6fe;
            border-radius: 999px;
            padding: 3px 10px;
            font-size: 0.74rem;
            font-weight: 700;
            margin-bottom: 10px;
        }
        .edu-kb-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 18px;
            padding: 20px 22px;
            box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
            margin-bottom: 10px;
        }
        .edu-kb-row {
            padding: 10px 0;
            border-bottom: 1px solid #f1f5f9;
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-size: 0.86rem;
            color: #1e293b;
            font-weight: 500;
        }
        .edu-kb-row:last-child { border-bottom: none; }

        /* Inputs, TextAreas, NumberInputs, Selectboxes */
        [data-testid="stMain"] [data-testid="stTextInputRootElement"],
        [data-testid="stMain"] [data-testid="stTextAreaRootElement"],
        [data-testid="stMain"] [data-testid="stNumberInputContainer"],
        [data-testid="stMain"] [data-baseweb="textarea"] {
            background-color: #f8fafc !important;
            border: 1.5px solid #94a3b8 !important;
            border-radius: 10px !important;
            color: #0f172a !important;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.05) !important;
        }
        [data-testid="stMain"] [data-baseweb="base-input"] {
            background-color: #f8fafc !important;
            color: #0f172a !important;
            border: none !important;
        }
        [data-testid="stMain"] [data-testid="stTextInputRootElement"]:focus-within,
        [data-testid="stMain"] [data-testid="stTextAreaRootElement"]:focus-within,
        [data-testid="stMain"] [data-testid="stNumberInputContainer"]:focus-within,
        [data-testid="stMain"] [data-baseweb="textarea"]:focus-within {
            background-color: #ffffff !important;
            border-color: #2563eb !important;
            box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.2) !important;
        }
        [data-testid="stMain"] [data-testid="stTextInputRootElement"]:focus-within [data-baseweb="base-input"],
        [data-testid="stMain"] [data-testid="stTextAreaRootElement"]:focus-within [data-baseweb="base-input"],
        [data-testid="stMain"] [data-testid="stNumberInputContainer"]:focus-within [data-baseweb="base-input"] {
            background-color: #ffffff !important;
        }
        [data-testid="stMain"] [data-testid="stTextInputRootElement"] input,
        [data-testid="stMain"] [data-testid="stTextAreaRootElement"] textarea,
        [data-testid="stMain"] [data-baseweb="base-input"] input,
        [data-testid="stMain"] [data-baseweb="textarea"] textarea {
            background-color: transparent !important;
            color: #0f172a !important;
            -webkit-text-fill-color: #0f172a !important;
            caret-color: #0b1736 !important;
        }
        [data-testid="stMain"] [data-testid="stTextInputRootElement"] input::placeholder,
        [data-testid="stMain"] [data-testid="stTextAreaRootElement"] textarea::placeholder,
        [data-testid="stMain"] [data-baseweb="base-input"] input::placeholder,
        [data-testid="stMain"] [data-baseweb="textarea"] textarea::placeholder {
            color: #64748b !important;
            -webkit-text-fill-color: #64748b !important;
            opacity: 1 !important;
        }
        [data-testid="stMain"] [data-testid="stTextInputRootElement"] button,
        [data-testid="stMain"] [data-baseweb="base-input"] button {
            background-color: transparent !important;
            border: none !important;
            color: #475569 !important;
        }
        [data-testid="stMain"] [data-testid="stTextInputRootElement"] svg,
        [data-testid="stMain"] [data-baseweb="base-input"] svg {
            color: #475569 !important;
            fill: #475569 !important;
        }
        [data-testid="stMain"] [data-baseweb="select"] > div {
            background-color: #ffffff !important;
            border: 1.5px solid #94a3b8 !important;
            border-radius: 10px !important;
            color: #0f172a !important;
            min-height: 42px;
        }
        [data-testid="stMain"] [data-baseweb="select"] > div:focus-within {
            border-color: #2563eb !important;
            box-shadow: 0 0 0 3px rgba(37, 99, 235, 0.18) !important;
        }
        [data-testid="stMain"] [data-baseweb="select"] span,
        [data-testid="stMain"] [data-baseweb="select"] div,
        [data-testid="stMain"] [data-baseweb="select"] input {
            color: #0f172a !important;
            -webkit-text-fill-color: #0f172a !important;
        }
        [data-testid="stMain"] [data-baseweb="select"] svg {
            color: #475569 !important;
            fill: #475569 !important;
        }

        /* Dropdown popover menus */
        [data-baseweb="popover"],
        [data-baseweb="popover"] > div,
        ul[data-baseweb="menu"],
        ul[role="listbox"] {
            background-color: #ffffff !important;
            color: #0f172a !important;
            border: 1px solid #cbd5e1 !important;
            border-radius: 10px !important;
            box-shadow: 0 12px 28px rgba(11, 23, 54, 0.14) !important;
        }
        ul[data-baseweb="menu"] li,
        ul[role="listbox"] li,
        [data-baseweb="menu"] [role="option"] {
            background-color: #ffffff !important;
            color: #0f172a !important;
        }
        ul[data-baseweb="menu"] li:hover,
        ul[role="listbox"] li:hover,
        [data-baseweb="menu"] [role="option"]:hover {
            background-color: #eff6ff !important;
            color: #1d4ed8 !important;
        }
        [data-baseweb="menu"] [aria-selected="true"] {
            background-color: #dbeafe !important;
            color: #0b1736 !important;
            font-weight: 600 !important;
        }

        /* SaaS Cards, Forms, Expanders & File Uploader */
        [data-testid="stMain"] [data-testid="stForm"],
        [data-testid="stMain"] [data-testid="stVerticalBlockBorderWrapper"] {
            background: #ffffff !important;
            border: 1px solid #e2e8f0 !important;
            border-radius: 16px !important;
            box-shadow: 0 4px 16px rgba(15, 23, 42, 0.04);
        }
        [data-testid="stMain"] [data-testid="stExpander"] {
            background: #ffffff !important;
            border: 1px solid #e2e8f0 !important;
            border-radius: 14px !important;
            box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
        }
        [data-testid="stMain"] [data-testid="stExpander"] summary,
        [data-testid="stMain"] [data-testid="stExpander"] summary p {
            color: #0b1736 !important;
            font-weight: 600;
        }
        [data-testid="stMain"] [data-testid="stCode"],
        [data-testid="stMain"] [data-testid="stCode"] pre {
            background-color: #f8fafc !important;
            border: 1px solid #cbd5e1 !important;
            border-radius: 8px !important;
            color: #0f172a !important;
        }
        [data-testid="stMain"] [data-testid="stCode"] button,
        [data-testid="stMain"] [data-testid="stCode"] svg {
            color: #334155 !important;
            fill: #334155 !important;
            opacity: 1 !important;
            visibility: visible !important;
        }
        [data-testid="stMain"] [data-testid="stFileUploaderDropzone"] {
            background: #f8fbff !important;
            border: 1.5px dashed #93c5fd !important;
            border-radius: 12px !important;
            color: #0f172a !important;
        }

        /* Main Area Buttons */
        [data-testid="stMain"] button[kind="primary"],
        [data-testid="stMain"] [data-testid="stFormSubmitButton"] button {
            background: linear-gradient(135deg, #2563eb, #1d4ed8) !important;
            color: #ffffff !important;
            border: none !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
            min-height: 42px;
            box-shadow: 0 4px 12px rgba(37, 99, 235, 0.25);
        }
        [data-testid="stMain"] button[kind="primary"] *,
        [data-testid="stMain"] [data-testid="stFormSubmitButton"] button * {
            color: #ffffff !important;
        }
        [data-testid="stMain"] button[kind="primary"]:hover,
        [data-testid="stMain"] [data-testid="stFormSubmitButton"] button:hover {
            background: linear-gradient(135deg, #1d4ed8, #1e40af) !important;
            box-shadow: 0 6px 16px rgba(37, 99, 235, 0.34);
        }
        [data-testid="stMain"] button[kind="secondary"],
        [data-testid="stMain"] [data-testid="stDownloadButton"] button,
        [data-testid="stMain"] [data-testid="stLinkButton"] a {
            background-color: #ffffff !important;
            color: #0b1736 !important;
            border: 1.5px solid #cbd5e1 !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
            min-height: 40px;
        }
        [data-testid="stMain"] button[kind="secondary"]:hover,
        [data-testid="stMain"] [data-testid="stDownloadButton"] button:hover,
        [data-testid="stMain"] [data-testid="stLinkButton"] a:hover {
            background-color: #eff6ff !important;
            border-color: #2563eb !important;
            color: #1d4ed8 !important;
        }
        [data-testid="stMain"] [class*="st-key-fill_demo_"] button {
            min-height: 36px !important;
            padding: 0.28rem 0.45rem !important;
            font-size: 0.81rem !important;
            white-space: nowrap !important;
            border-radius: 9px !important;
            border-color: #cbd5e1 !important;
            color: #0b1736 !important;
        }
        [data-testid="stMain"] [class*="st-key-fill_demo_"] button:hover {
            background-color: #eff6ff !important;
            border-color: #2563eb !important;
            color: #1d4ed8 !important;
        }

        /* Dark Navy Sidebar (Official Reference Design) */
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #0b1736 0%, #0e1e47 100%) !important;
            color: #e2e8f0 !important;
        }
        section[data-testid="stSidebar"] .block-container {
            padding-top: 1rem !important;
            padding-bottom: 1rem !important;
        }
        section[data-testid="stSidebar"] p,
        section[data-testid="stSidebar"] span,
        section[data-testid="stSidebar"] label,
        section[data-testid="stSidebar"] div {
            color: #e2e8f0;
        }
        .edu-nav-section {
            font-size: 0.68rem !important;
            font-weight: 700 !important;
            letter-spacing: 0.08em !important;
            color: #7c93c3 !important;
            text-transform: uppercase;
            margin: 10px 0 4px 4px;
        }
        section[data-testid="stSidebar"] [data-baseweb="select"] > div {
            background-color: #ffffff !important;
            border: 1.5px solid #3b82f6 !important;
            border-radius: 10px !important;
            color: #0f172a !important;
            min-height: 36px !important;
        }
        section[data-testid="stSidebar"] [data-baseweb="select"] span,
        section[data-testid="stSidebar"] [data-baseweb="select"] div,
        section[data-testid="stSidebar"] [data-baseweb="select"] input {
            color: #0f172a !important;
            -webkit-text-fill-color: #0f172a !important;
        }
        section[data-testid="stSidebar"] [data-baseweb="select"] svg {
            color: #475569 !important;
            fill: #475569 !important;
        }
        section[data-testid="stSidebar"] .stButton > button {
            min-height: 35px !important;
            padding: 0.3rem 0.75rem !important;
            font-size: 0.86rem !important;
        }
        section[data-testid="stSidebar"] button[kind="primary"] {
            background: linear-gradient(135deg, #2563eb, #3b82f6) !important;
            color: #ffffff !important;
            border: none !important;
            border-radius: 10px !important;
            font-weight: 600 !important;
            justify-content: flex-start !important;
            box-shadow: 0 4px 14px rgba(37, 99, 235, 0.38);
        }
        section[data-testid="stSidebar"] button[kind="secondary"] {
            background: transparent !important;
            color: #cbd5e1 !important;
            border: 1px solid transparent !important;
            border-radius: 10px !important;
            justify-content: flex-start !important;
        }
        section[data-testid="stSidebar"] button[kind="secondary"]:hover {
            background: rgba(59, 130, 246, 0.16) !important;
            color: #ffffff !important;
            border-color: rgba(96, 165, 250, 0.25) !important;
        }
        section[data-testid="stSidebar"] .st-key-sidebar_help_cta button {
            justify-content: center !important;
            background: rgba(37, 99, 235, 0.22) !important;
            border: 1px solid rgba(96, 165, 250, 0.38) !important;
            color: #ffffff !important;
        }
        section[data-testid="stSidebar"] .st-key-sidebar_help_cta button:hover {
            background: #2563eb !important;
        }
        section[data-testid="stSidebar"] hr {
            margin: 0.45rem 0 !important;
            border-color: rgba(255, 255, 255, 0.12) !important;
        }
        __LUCIDE_SIDEBAR_CSS__

        /* Legacy & Meta Cards */
        .edu-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 16px;
            padding: 15px 18px;
            box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
            margin-bottom: 12px;
        }
        .edu-stat-label {
            font-size: 0.8rem;
            font-weight: 600;
            color: #475569;
            margin-bottom: 5px;
        }
        .edu-stat-val {
            font-size: 1.65rem;
            font-weight: 800;
            color: #0b1736;
            line-height: 1.2;
            word-break: break-word;
        }
        .edu-meta-card {
            background: #f8fbff;
            border: 1px solid #dbeafe;
            border-radius: 12px;
            padding: 11px 14px;
            margin-bottom: 10px;
        }
        .edu-meta-label {
            font-size: 0.74rem;
            font-weight: 600;
            color: #475569;
            text-transform: uppercase;
            letter-spacing: 0.03em;
        }
        .edu-meta-val {
            font-size: 0.94rem;
            font-weight: 700;
            color: #0b1736;
            margin-top: 3px;
            line-height: 1.3;
        }

        /* Top-Border Accent Cards (StudyPortal card inspiration tailored to EduMate Support) */
        .edu-top-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 14px;
            padding: 15px 17px;
            box-shadow: 0 2px 10px rgba(15, 23, 42, 0.03);
            margin-bottom: 8px;
        }
        .edu-top-card-head {
            display: flex;
            align-items: center;
            justify-content: space-between;
            gap: 8px;
            margin-bottom: 4px;
        }
        .edu-top-card-title {
            font-size: 0.96rem;
            font-weight: 700;
            color: #0b1736;
        }
        .edu-top-card-badge {
            font-size: 0.74rem;
            font-weight: 700;
            padding: 2px 9px;
            border-radius: 999px;
            background: #f1f5f9;
            color: #1e293b;
            white-space: nowrap;
        }
        .edu-top-card-sub {
            font-size: 0.8rem;
            color: #64748b;
            margin-bottom: 10px;
            line-height: 1.38;
        }
        .edu-prog-track {
            width: 100%;
            height: 6px;
            background: #e2e8f0;
            border-radius: 999px;
            overflow: hidden;
            margin-bottom: 8px;
        }
        .edu-prog-fill {
            height: 100%;
            border-radius: 999px;
        }
        .edu-top-card-foot {
            display: flex;
            align-items: center;
            justify-content: space-between;
            font-size: 0.75rem;
            color: #64748b;
            font-weight: 500;
        }

        /* Right-Rail SLA / Notification List Item Cards */
        .edu-rail-item {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 13px;
            padding: 12px 14px;
            margin-bottom: 9px;
            display: flex;
            align-items: flex-start;
            gap: 10px;
            box-shadow: 0 2px 6px rgba(15, 23, 42, 0.02);
        }
        .edu-rail-dot {
            width: 26px;
            height: 26px;
            border-radius: 999px;
            display: flex;
            align-items: center;
            justify-content: center;
            font-size: 0.78rem;
            flex-shrink: 0;
            margin-top: 1px;
        }
        .edu-rail-title {
            font-size: 0.86rem;
            font-weight: 700;
            color: #0b1736;
            line-height: 1.25;
            margin-bottom: 3px;
        }
        .edu-rail-meta {
            font-size: 0.75rem;
            color: #64748b;
            line-height: 1.3;
        }

        /* Dark Navy Highlight Card (bottom-right rail card) */
        .edu-dark-highlight {
            background: linear-gradient(145deg, #071126 0%, #0f1f48 65%, #312e81 100%);
            border: 1px solid rgba(129, 140, 248, 0.3);
            border-radius: 18px;
            padding: 20px 22px;
            color: #ffffff;
            box-shadow: 0 12px 26px rgba(11, 23, 54, 0.22);
            margin-top: 8px;
        }
        .edu-dark-hl-eyebrow {
            font-size: 0.78rem;
            font-weight: 600;
            color: #c7d2fe;
            margin-bottom: 8px;
        }
        .edu-dark-hl-num {
            font-size: 2.2rem;
            font-weight: 800;
            color: #ffffff;
            line-height: 1.1;
            margin-bottom: 6px;
        }
        .edu-dark-hl-sub {
            font-size: 0.8rem;
            color: #dbeafe;
            line-height: 1.4;
        }

        /* Sidebar Help Card */
        .edu-sidebar-help {
            background: rgba(255, 255, 255, 0.07);
            border: 1px solid rgba(129, 140, 248, 0.28);
            border-radius: 12px;
            padding: 10px 12px;
            margin: 8px 0 6px 0;
        }
        .edu-sidebar-help-title {
            font-size: 0.82rem;
            font-weight: 700;
            color: #ffffff !important;
            margin-bottom: 2px;
        }
        .edu-sidebar-help-sub {
            font-size: 0.72rem;
            color: #cbd5e1 !important;
            line-height: 1.35;
        }

        /* Responsive Mobile & Tablet Adjustments */
        @media (max-width: 900px) {
            .edu-hero-banner {
                flex-direction: column;
                align-items: flex-start;
                padding: 20px;
            }
            .edu-hero-art {
                display: none;
            }
            .edu-hero-title {
                font-size: 1.42rem;
            }
        }
        @media (max-width: 768px) {
            [data-testid="stMain"] .block-container,
            .main .block-container {
                padding: 3.9rem 0.85rem 2rem 0.85rem !important;
            }
            .edu-kpi-pastel {
                padding: 14px 16px;
            }
            .edu-kpi-num {
                font-size: 1.55rem;
            }
        }
        </style>
        """.replace("__LUCIDE_SIDEBAR_CSS__", _build_lucide_sidebar_css()),
        unsafe_allow_html=True,
    )


def _render_raw_html(markup: str) -> None:
    """Render HTML cleanly via st.markdown without triggering indented-code-block parsing."""
    cleaned = "\n".join(line.strip() for line in markup.splitlines() if line.strip())
    st.markdown(cleaned, unsafe_allow_html=True)


def render_brand_header(subtitle: str = "") -> None:
    _render_raw_html(
        f"""
        <div class="edu-brand-row">
            <div class="edu-brand-icon">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M22 10v6M2 10l10-5 10 5-10 5z"/>
                    <path d="M6 12v5c3 3 9 3 12 0v-5"/>
                </svg>
            </div>
            <div>
                <div class="edu-brand-title">EduMate</div>
                <div class="edu-brand-sub">{html.escape(subtitle or t('tagline', 'AI-Powered Smart Student Support System'))}</div>
            </div>
        </div>
        """
    )


def render_top_utility_bar(user_name: str, user_role_label: str, page_label: str, unread_count: int) -> None:
    """Render top breadcrumb + language + notifications + profile bar matching EduMate SaaS branding."""
    lang_name = LANG_LABELS.get(current_lang(), current_lang().upper()).split("(")[0].strip()
    inits = html.escape(initials_for(user_name))
    alert_cls = "edu-top-chip edu-top-chip-alert" if unread_count > 0 else "edu-top-chip"
    cap_svg = (
        '<svg width="15" height="15" viewBox="0 0 24 24" fill="none" stroke="#2563eb" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style="vertical-align:-2px;">'
        '<path d="M22 10v6M2 10l10-5 10 5-10 5z"/><path d="M6 12v5c3 3 9 3 12 0v-5"/></svg>'
    )
    globe_svg = (
        '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<circle cx="12" cy="12" r="10"/><path d="M2 12h20"/><path d="M12 2a15.3 15.3 0 0 1 4 10 15.3 15.3 0 0 1-4 10 15.3 15.3 0 0 1-4-10 15.3 15.3 0 0 1 4-10z"/></svg>'
    )
    bell_svg = (
        '<svg width="13" height="13" viewBox="0 0 24 24" fill="none" stroke="currentColor" '
        'stroke-width="2" stroke-linecap="round" stroke-linejoin="round">'
        '<path d="M6 8a6 6 0 0 1 12 0c0 7 3 9 3 9H3s3-2 3-9"/><path d="M10.3 21a1.94 1.94 0 0 0 3.4 0"/></svg>'
    )
    _render_raw_html(
        f"""
        <div class="edu-topbar">
            <div class="edu-breadcrumb">
                <span>{cap_svg} EduMate</span>
                <span>&rsaquo;</span>
                <strong>{html.escape(page_label)}</strong>
            </div>
            <div class="edu-top-right">
                <span class="edu-top-chip">{globe_svg} {html.escape(lang_name)}</span>
                <span class="{alert_cls}">{bell_svg} {unread_count} Unread</span>
                <div class="edu-avatar-chip">
                    <span class="edu-avatar-circle">{inits}</span>
                    <div style="line-height:1.15;">
                        <div style="font-size:0.82rem;font-weight:700;color:#0f172a;">{html.escape(user_name)}</div>
                        <div style="font-size:0.72rem;color:#64748b;">{html.escape(user_role_label)}</div>
                    </div>
                </div>
            </div>
        </div>
        """
    )


def render_hero_banner(title: str, subtitle: str, eyebrow: str = "Your Campus. Your Support. One Smart Platform.") -> None:
    """Render the deep Navy-to-Royal & Subtle Purple Hero Welcome Banner."""
    _render_raw_html(
        f"""
        <div class="edu-hero-banner">
            <div style="flex:1;min-width:0;">
                <div class="edu-hero-eyebrow">{html.escape(eyebrow)}</div>
                <div class="edu-hero-title">{html.escape(title)}</div>
                <p class="edu-hero-sub">{html.escape(subtitle)}</p>
            </div>
            <div class="edu-hero-art" aria-hidden="true">
                <svg width="154" height="96" viewBox="0 0 154 96" fill="none" xmlns="http://www.w3.org/2000/svg">
                    <rect x="6" y="10" width="142" height="76" rx="14" fill="rgba(255,255,255,0.08)" stroke="rgba(165,180,252,0.45)" stroke-width="1.2"/>
                    <circle cx="24" cy="24" r="4" fill="#60a5fa"/>
                    <circle cx="36" cy="24" r="4" fill="#a78bfa"/>
                    <circle cx="48" cy="24" r="4" fill="#dbeafe"/>
                    <rect x="18" y="36" width="60" height="8" rx="4" fill="rgba(255,255,255,0.82)"/>
                    <rect x="18" y="50" width="44" height="6" rx="3" fill="rgba(191,219,254,0.6)"/>
                    <rect x="18" y="62" width="54" height="10" rx="5" fill="#4f46e5" opacity="0.85"/>
                    <rect x="92" y="30" width="42" height="38" rx="10" fill="linear-gradient(#2563eb,#4f46e5)" stroke="#93c5fd" stroke-width="1.4"/>
                    <rect x="92" y="30" width="42" height="38" rx="10" fill="#2563eb" fill-opacity="0.72" stroke="#c7d2fe" stroke-width="1.2"/>
                    <path d="M113 42v10M104 47l9-5 9 5-9 5z" stroke="#ffffff" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>
            </div>
        </div>
        """
    )


def render_accent_category_card(
    title: str,
    subtitle: str,
    badge_text: str,
    accent_color: str,
    progress_pct: int,
    footer_left: str,
    footer_right: str,
) -> None:
    """Render top-border color-accented SaaS card with real DB progress bar."""
    pct = max(0, min(100, int(progress_pct)))
    _render_raw_html(
        f"""
        <div class="edu-top-card" style="border-top:4px solid {accent_color};">
            <div class="edu-top-card-head">
                <div class="edu-top-card-title">{html.escape(title)}</div>
                <span class="edu-top-card-badge">{html.escape(badge_text)}</span>
            </div>
            <div class="edu-top-card-sub">{html.escape(subtitle)}</div>
            <div class="edu-prog-track">
                <div class="edu-prog-fill" style="width:{pct}%;background:{accent_color};"></div>
            </div>
            <div class="edu-top-card-foot">
                <span>{html.escape(footer_left)}</span>
                <span style="color:{accent_color};font-weight:700;">{html.escape(footer_right)}</span>
            </div>
        </div>
        """
    )


def render_rail_item_card(title: str, meta: str, badge_bg: str = "#eff6ff", badge_fg: str = "#1d4ed8", icon: str = "🕒") -> None:
    """Render clean right-rail item card for SLA deadlines, notifications, or escalations."""
    _render_raw_html(
        f"""
        <div class="edu-rail-item">
            <div class="edu-rail-dot" style="background:{badge_bg};color:{badge_fg};">{icon}</div>
            <div style="min-width:0;flex:1;">
                <div class="edu-rail-title">{html.escape(title)}</div>
                <div class="edu-rail-meta">{html.escape(meta)}</div>
            </div>
        </div>
        """
    )


def render_dark_highlight_card(eyebrow: str, big_value: str, subtext: str) -> None:
    """Render bottom-right dark navy SaaS metric card powered by live database data."""
    _render_raw_html(
        f"""
        <div class="edu-dark-highlight">
            <div class="edu-dark-hl-eyebrow">{html.escape(eyebrow)}</div>
            <div class="edu-dark-hl-num">{html.escape(big_value)}</div>
            <div class="edu-dark-hl-sub">{html.escape(subtext)}</div>
        </div>
        """
    )


def render_pastel_kpi_card(label: str, value: Any, variant: str = "sky", icon: str = "📋", subtext: str = "") -> None:
    """Render pastel tinted KPI Activity card matching the official Student Dashboard design."""
    sub_html = f'<div class="edu-kpi-sub">{html.escape(subtext)}</div>' if subtext else ""
    val_str = f"{value:02d}" if isinstance(value, int) and 0 <= value < 10 else str(value)
    _render_raw_html(
        f"""
        <div class="edu-kpi-pastel edu-kpi-{variant}">
            <div style="min-width:0;flex:1;">
                <div class="edu-kpi-lbl">{html.escape(label)}</div>
                <div class="edu-kpi-num">{html.escape(val_str)}</div>
                {sub_html}
            </div>
            <div class="edu-kpi-icon-box">{icon}</div>
        </div>
        """
    )


def render_tickets_html_table(
    tickets: list[Any],
    show_department: bool = True,
    show_reporter: bool = False,
    show_duplicate_flag: bool = False,
) -> None:
    """Render clean styled Requests Table matching the reference screenshot with color-coded Priority & Status pills."""
    headers = ["Ticket ID", "Request Title", "Category"]
    if show_department:
        headers.append("Department")
    if show_reporter:
        headers.append("Reporter")
    headers.extend(["Priority", "Status", "Updated"])

    th_html = "".join(f"<th>{html.escape(h)}</th>" for h in headers)
    rows_html: list[str] = []
    title_cap = 46 if (show_department and show_reporter) else 64
    for c in tickets:
        dept_name = c.department.name if getattr(c, "department", None) else "Unassigned"
        if getattr(c, "is_anonymous", False):
            rep_name = "Anonymous"
        else:
            st_u = getattr(c, "student", None)
            rep_name = st_u.full_name if st_u else "Student"

        dup_ref = getattr(c, "potential_duplicate_of", None)
        dup_badge = (
            f'<br><span style="display:inline-block;margin-top:3px;padding:1px 7px;border-radius:999px;'
            f'background:#fef3c7;color:#92400e;font-size:0.68rem;font-weight:700;">'
            f'Possible Dup: {html.escape(str(dup_ref))}</span>'
            if (show_duplicate_flag and dup_ref)
            else ""
        )

        cells = [
            f'<td><span class="edu-ticket-link">{html.escape(c.ticket_id)}</span>{dup_badge}</td>',
            f'<td style="font-weight:500;max-width:230px;">{html.escape((c.title or "")[:title_cap])}</td>',
            f'<td>{html.escape(c.category)}</td>',
        ]
        if show_department:
            cells.append(f'<td>{html.escape(dept_name)}</td>')
        if show_reporter:
            cells.append(f'<td>{html.escape(rep_name)}</td>')
        cells.extend([
            f'<td>{_priority_badge_html(c.priority)}</td>',
            f'<td>{_status_badge_html(c.status)}</td>',
            f'<td style="color:#64748b;white-space:nowrap;">{html.escape(format_dt(c.updated_at or c.created_at))}</td>',
        ])
        rows_html.append(f"<tr>{''.join(cells)}</tr>")

    _render_raw_html(
        f"""
        <div class="edu-table-wrap">
            <table class="edu-table">
                <thead><tr>{th_html}</tr></thead>
                <tbody>{''.join(rows_html)}</tbody>
            </table>
        </div>
        """
    )


def render_stat_card(label: str, value: Any, accent: str = "#0b1736", subtext: str = "") -> None:
    sub_html = f'<div style="font-size:0.76rem;color:#64748b;margin-top:6px;">{html.escape(subtext)}</div>' if subtext else ""
    _render_raw_html(
        f"""
        <div class="edu-card">
            <div class="edu-stat-label">{html.escape(label)}</div>
            <div class="edu-stat-val" style="color:{accent};">{html.escape(str(value))}</div>
            {sub_html}
        </div>
        """
    )


def render_meta_card(label: str, value: str) -> None:
    """Compact non-truncating metadata card for ticket SLA, dates, and assignment groups."""
    _render_raw_html(
        f"""
        <div class="edu-meta-card">
            <div class="edu-meta-label">{html.escape(label)}</div>
            <div class="edu-meta-val">{html.escape(value)}</div>
        </div>
        """
    )
