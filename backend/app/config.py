"""Configurações do backend, lidas do ambiente (backend/.env)."""

import os
from pathlib import Path
from zoneinfo import ZoneInfo

from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(BACKEND_DIR / ".env")

API_TITLE = "Share Finance API"
API_VERSION = "0.1.0"
TIMEZONE = ZoneInfo("America/Sao_Paulo")


def _env(name: str, default: str = "") -> str:
    return os.getenv(name, default).strip()


DATABASE_URL = _env("DATABASE_URL", f"sqlite:///{(BACKEND_DIR / 'share_finance.db').as_posix()}")

GOOGLE_CLIENT_ID = _env("GOOGLE_CLIENT_ID")
GOOGLE_CLIENT_SECRET = _env("GOOGLE_CLIENT_SECRET")
OAUTH_REDIRECT_URI = _env("OAUTH_REDIRECT_URI", "http://localhost:5173/api/auth/google/callback")
FRONTEND_URL = _env("FRONTEND_URL", "http://localhost:5173").rstrip("/")
ALLOWED_EMAILS = {e.strip().lower() for e in _env("ALLOWED_EMAILS").split(",") if e.strip()}
DEV_LOGIN = _env("DEV_LOGIN", "0") in ("1", "true", "yes")

SESSION_COOKIE = "sf_session"
SESSION_DAYS = int(_env("SESSION_DAYS", "60"))
# Cookie "Secure" só quando o front está em HTTPS (produção).
COOKIE_SECURE = FRONTEND_URL.startswith("https://")
