"""EduMate Streamlit theme, localization helpers, and cached DB initialization."""

from __future__ import annotations

from datetime import datetime
from typing import Any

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
    return dt.strftime("%b %d, %Y %H:%M UTC")


def inject_edumate_css() -> None:
    """Apply EduMate's Navy Blue, Royal Blue, Light Blue & White SaaS theme."""
    st.markdown(
        """
        <style>
        .stApp {
            background: linear-gradient(145deg, #f3f7ff 0%, #eaf1ff 100%);
            color: #0f172a;
        }
        section[data-testid="stSidebar"] {
            background: linear-gradient(180deg, #071126 0%, #0b1736 100%);
            color: #e2e8f0;
        }
        section[data-testid="stSidebar"] * {
            color: #e2e8f0;
        }
        section[data-testid="stSidebar"] .stSelectbox label,
        section[data-testid="stSidebar"] .stRadio label {
            color: #cbd5e1 !important;
        }
        section[data-testid="stSidebar"] [data-baseweb="select"] > div {
            background-color: #132554 !important;
            border-color: #2563eb !important;
            color: #ffffff !important;
        }
        section[data-testid="stSidebar"] button[kind="primary"] {
            background: linear-gradient(135deg, #2563eb, #1d4ed8) !important;
            color: #ffffff !important;
            border: none !important;
            box-shadow: 0 4px 14px rgba(37, 99, 235, 0.38);
        }
        section[data-testid="stSidebar"] button[kind="secondary"] {
            background: rgba(255, 255, 255, 0.06) !important;
            color: #e2e8f0 !important;
            border: 1px solid rgba(147, 197, 253, 0.18) !important;
        }
        section[data-testid="stSidebar"] button[kind="secondary"]:hover {
            background: rgba(59, 130, 246, 0.18) !important;
            color: #ffffff !important;
        }
        .edu-hero {
            background: linear-gradient(135deg, #0b1736 0%, #1d4ed8 100%);
            color: #ffffff;
            padding: 22px 26px;
            border-radius: 18px;
            box-shadow: 0 10px 28px rgba(11, 23, 54, 0.16);
            margin-bottom: 18px;
        }
        .edu-hero h2 {
            color: #ffffff !important;
            margin: 0 0 6px 0;
            font-weight: 800;
        }
        .edu-hero p {
            color: #dbeafe !important;
            margin: 0;
        }
        .edu-card {
            background: #ffffff;
            border: 1px solid #e2e8f0;
            border-radius: 14px;
            padding: 18px 20px;
            box-shadow: 0 4px 14px rgba(15, 23, 42, 0.05);
            margin-bottom: 14px;
        }
        .edu-stat-label {
            font-size: 0.82rem;
            font-weight: 600;
            color: #64748b;
            margin-bottom: 4px;
        }
        .edu-stat-val {
            font-size: 1.75rem;
            font-weight: 800;
            color: #0b1736;
            line-height: 1.1;
        }
        .edu-badge {
            display: inline-block;
            padding: 3px 10px;
            border-radius: 999px;
            font-size: 0.76rem;
            font-weight: 700;
            margin-right: 6px;
        }
        .edu-badge-high { background: #fef2f2; color: #b91c1c; }
        .edu-badge-medium { background: #fffbeb; color: #b45309; }
        .edu-badge-low { background: #eff6ff; color: #1d4ed8; }
        .edu-badge-ok { background: #ecfdf5; color: #047857; }
        .stButton > button[kind="primary"] {
            background: linear-gradient(135deg, #2563eb, #1d4ed8);
            color: #ffffff;
            border: none;
            border-radius: 10px;
            font-weight: 600;
        }
        </style>
        """,
        unsafe_allow_html=True,
    )


def render_brand_header(subtitle: str = "") -> None:
    st.markdown(
        f"""
        <div style="display:flex;align-items:center;gap:12px;margin-bottom:10px;">
            <div style="width:42px;height:42px;border-radius:12px;background:linear-gradient(135deg,#3b82f6,#1d4ed8);display:flex;align-items:center;justify-content:center;flex-shrink:0;">
                <svg width="24" height="24" viewBox="0 0 24 24" fill="none" stroke="white" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                    <path d="M22 10v6M2 10l10-5 10 5-10 5z"/>
                    <path d="M6 12v5c3 3 9 3 12 0v-5"/>
                </svg>
            </div>
            <div>
                <div style="font-size:1.25rem;font-weight:800;line-height:1.1;">EduMate</div>
                <div style="font-size:0.75rem;opacity:0.85;">{subtitle or t('tagline', 'AI-Powered Smart Student Support System')}</div>
            </div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_stat_card(label: str, value: Any, accent: str = "#0b1736", subtext: str = "") -> None:
    sub_html = f'<div style="font-size:0.75rem;color:#64748b;margin-top:4px;">{subtext}</div>' if subtext else ""
    st.markdown(
        f"""
        <div class="edu-card">
            <div class="edu-stat-label">{label}</div>
            <div class="edu-stat-val" style="color:{accent};">{value}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )
