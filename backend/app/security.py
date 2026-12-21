from datetime import timedelta

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import Argon2Error
from fastapi import Cookie, Depends, HTTPException, Response, status
from sqlalchemy.orm import Session

from .config import get_settings
from .db import get_db
from .models import User, utcnow

COOKIE_NAME = "examprep_session"
_hasher = PasswordHasher()
# Verified when the email is unknown, so both login failures take similar time.
_DUMMY_HASH = _hasher.hash("not-a-real-password")


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        _hasher.verify(password_hash or _DUMMY_HASH, password)
    except Argon2Error:
        return False
    return password_hash is not None


def set_session_cookie(response: Response, user_id: str) -> None:
    settings = get_settings()
    ttl = timedelta(minutes=settings.token_ttl_minutes)
    token = jwt.encode(
        {"sub": user_id, "exp": utcnow() + ttl}, settings.secret_key, algorithm="HS256"
    )
    response.set_cookie(
        COOKIE_NAME,
        token,
        max_age=int(ttl.total_seconds()),
        httponly=True,
        samesite="lax",
        secure=settings.cookie_secure,
    )


def current_user(
    session_token: str | None = Cookie(default=None, alias=COOKIE_NAME),
    db: Session = Depends(get_db),
) -> User:
    unauthorized = HTTPException(status.HTTP_401_UNAUTHORIZED, "Not signed in")
    if not session_token:
        raise unauthorized
    try:
        payload = jwt.decode(
            session_token,
            get_settings().secret_key,
            algorithms=["HS256"],
            options={"require": ["sub", "exp"]},
        )
    except jwt.InvalidTokenError as exc:
        raise unauthorized from exc
    user = db.get(User, payload["sub"])
    if user is None:
        raise unauthorized
    return user
