"""Sessões (cookie HttpOnly) e dependência de usuário logado."""

import hashlib
import secrets
from datetime import datetime, timedelta, timezone

from fastapi import Depends, HTTPException, Request, Response
from sqlalchemy import delete, select
from sqlalchemy.orm import Session

from . import config
from .db import get_db
from .models import User, UserSession


def _hash(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def _as_utc(dt: datetime) -> datetime:
    # SQLite devolve datetimes sem fuso; tudo é gravado em UTC.
    return dt if dt.tzinfo else dt.replace(tzinfo=timezone.utc)


def create_session(db: Session, user: User, response: Response) -> None:
    token = secrets.token_urlsafe(32)
    now = datetime.now(timezone.utc)
    db.execute(delete(UserSession).where(UserSession.expires_at < now))
    db.add(UserSession(token_hash=_hash(token), user_id=user.id, expires_at=now + timedelta(days=config.SESSION_DAYS)))
    db.commit()
    response.set_cookie(
        config.SESSION_COOKIE,
        token,
        max_age=config.SESSION_DAYS * 86400,
        httponly=True,
        secure=config.COOKIE_SECURE,
        samesite="lax",
        path="/",
    )


def destroy_session(db: Session, request: Request, response: Response) -> None:
    token = request.cookies.get(config.SESSION_COOKIE)
    if token:
        db.execute(delete(UserSession).where(UserSession.token_hash == _hash(token)))
        db.commit()
    response.delete_cookie(config.SESSION_COOKIE, path="/")


def current_user(request: Request, db: Session = Depends(get_db)) -> User:
    token = request.cookies.get(config.SESSION_COOKIE)
    if not token:
        raise HTTPException(status_code=401, detail="Faça login para continuar.")
    sess = db.scalar(select(UserSession).where(UserSession.token_hash == _hash(token)))
    if not sess or _as_utc(sess.expires_at) < datetime.now(timezone.utc):
        raise HTTPException(status_code=401, detail="Sessão expirada. Faça login novamente.")
    return sess.user


def email_allowed(email: str) -> bool:
    return email.strip().lower() in config.ALLOWED_EMAILS


def upsert_user(db: Session, *, email: str, name: str = "", picture: str = "", google_sub: str | None = None) -> User:
    email = email.strip().lower()
    user = None
    if google_sub:
        user = db.scalar(select(User).where(User.google_sub == google_sub))
    if user is None:
        user = db.scalar(select(User).where(User.email == email))
    if user is None:
        user = User(email=email)
        db.add(user)
    user.email = email
    user.name = name or user.name or email.split("@")[0]
    user.picture = picture or user.picture or ""
    if google_sub:
        user.google_sub = google_sub
    db.commit()
    db.refresh(user)
    return user
