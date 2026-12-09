"""Login com Google (OAuth 2.0 authorization code) restrito a ALLOWED_EMAILS."""

import secrets
from urllib.parse import quote, urlencode

import httpx
from fastapi import APIRouter, Depends, HTTPException, Request, Response
from fastapi.responses import RedirectResponse
from pydantic import BaseModel
from sqlalchemy.orm import Session

from .. import config
from ..auth import create_session, current_user, destroy_session, email_allowed, upsert_user
from ..db import get_db
from ..models import User
from ..schemas import UserOut

router = APIRouter(prefix="/api/auth", tags=["auth"])

GOOGLE_AUTH_URL = "https://accounts.google.com/o/oauth2/v2/auth"
GOOGLE_TOKEN_URL = "https://oauth2.googleapis.com/token"
GOOGLE_USERINFO_URL = "https://openidconnect.googleapis.com/v1/userinfo"
STATE_COOKIE = "sf_oauth_state"


def _error_redirect(message: str) -> RedirectResponse:
    return RedirectResponse(f"{config.FRONTEND_URL}/login?error={quote(message[:200])}", status_code=302)


@router.get("/google/login")
def google_login() -> RedirectResponse:
    if not (config.GOOGLE_CLIENT_ID and config.GOOGLE_CLIENT_SECRET):
        return _error_redirect("Login Google não configurado no servidor (GOOGLE_CLIENT_ID/SECRET).")
    state = secrets.token_urlsafe(24)
    params = {
        "client_id": config.GOOGLE_CLIENT_ID,
        "redirect_uri": config.OAUTH_REDIRECT_URI,
        "response_type": "code",
        "scope": "openid email profile",
        "state": state,
        "prompt": "select_account",
    }
    resp = RedirectResponse(f"{GOOGLE_AUTH_URL}?{urlencode(params)}", status_code=302)
    resp.set_cookie(STATE_COOKIE, state, max_age=600, httponly=True, secure=config.COOKIE_SECURE, samesite="lax", path="/")
    return resp


@router.get("/google/callback")
def google_callback(request: Request, code: str = "", state: str = "", error: str = "", db: Session = Depends(get_db)):
    if error:
        return _error_redirect("Login cancelado.")
    expected_state = request.cookies.get(STATE_COOKIE)
    if not code or not state or not expected_state or not secrets.compare_digest(state, expected_state):
        return _error_redirect("Sessão de login inválida ou expirada. Tente novamente.")

    try:
        with httpx.Client(timeout=15) as client:
            tok = client.post(
                GOOGLE_TOKEN_URL,
                data={
                    "code": code,
                    "client_id": config.GOOGLE_CLIENT_ID,
                    "client_secret": config.GOOGLE_CLIENT_SECRET,
                    "redirect_uri": config.OAUTH_REDIRECT_URI,
                    "grant_type": "authorization_code",
                },
            )
            tok.raise_for_status()
            info = client.get(
                GOOGLE_USERINFO_URL, headers={"Authorization": f"Bearer {tok.json()['access_token']}"}
            )
            info.raise_for_status()
            profile = info.json()
    except (httpx.HTTPError, KeyError):
        return _error_redirect("Não foi possível falar com o Google. Tente novamente.")

    email = (profile.get("email") or "").lower()
    if not email or not profile.get("email_verified"):
        return _error_redirect("Conta Google sem e-mail verificado.")
    if not email_allowed(email):
        return _error_redirect(f"O e-mail {email} não tem acesso a este app.")

    user = upsert_user(
        db,
        email=email,
        name=profile.get("name") or "",
        picture=profile.get("picture") or "",
        google_sub=profile.get("sub"),
    )
    resp = RedirectResponse(f"{config.FRONTEND_URL}/", status_code=302)
    resp.delete_cookie(STATE_COOKIE, path="/")
    create_session(db, user, resp)
    return resp


class DevLoginIn(BaseModel):
    email: str
    name: str = ""


@router.post("/dev-login", response_model=UserOut)
def dev_login(body: DevLoginIn, response: Response, db: Session = Depends(get_db)):
    """Login sem Google, só para desenvolvimento local (DEV_LOGIN=1)."""
    if not config.DEV_LOGIN:
        raise HTTPException(status_code=404)
    user = upsert_user(db, email=body.email, name=body.name)
    create_session(db, user, response)
    return user


@router.get("/config")
def auth_config():
    return {"dev_login": config.DEV_LOGIN, "google": bool(config.GOOGLE_CLIENT_ID)}


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user


@router.post("/logout", status_code=204)
def logout(request: Request, db: Session = Depends(get_db)) -> Response:
    response = Response(status_code=204)
    destroy_session(db, request, response)
    return response
