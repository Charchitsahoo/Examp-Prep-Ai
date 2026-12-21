import time
from collections import defaultdict, deque

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..models import User
from ..ratelimit import for_everyone
from ..schemas import LoginIn, RegisterIn, UserOut
from ..security import (
    COOKIE_NAME,
    current_user,
    hash_password,
    set_session_cookie,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])

MAX_FAILURES, WINDOW_SECONDS = 10, 300
# In memory: per process, reset on restart.
_failures: dict[str, deque[float]] = defaultdict(deque)


def _check_throttle(key: str) -> None:
    attempts = _failures[key]
    while attempts and time.monotonic() - attempts[0] > WINDOW_SECONDS:
        attempts.popleft()
    if len(attempts) >= MAX_FAILURES:
        raise HTTPException(429, "Too many failed attempts. Try again in a few minutes.")


@router.post(
    "/register",
    response_model=UserOut,
    status_code=201,
    dependencies=[for_everyone("register", 20, 3600)],
)
def register(body: RegisterIn, response: Response, db: Session = Depends(get_db)):
    if not get_settings().registration_open:
        raise HTTPException(403, "Registration is closed")
    user = User(
        email=body.email.lower(), name=body.name, password_hash=hash_password(body.password)
    )
    db.add(user)
    try:
        db.commit()
    except IntegrityError as exc:
        raise HTTPException(409, "An account with this email already exists") from exc
    set_session_cookie(response, user.id)
    return user


@router.post("/login", response_model=UserOut, dependencies=[for_everyone("login", 100, 300)])
def login(body: LoginIn, response: Response, db: Session = Depends(get_db)):
    email = body.email.lower()
    _check_throttle(email)
    user = db.scalar(select(User).where(User.email == email))
    if not verify_password(body.password, user.password_hash if user else None):
        _failures[email].append(time.monotonic())
        raise HTTPException(401, "Incorrect email or password")
    _failures.pop(email, None)
    set_session_cookie(response, user.id)
    return user


@router.post("/logout", status_code=204)
def logout(response: Response):
    response.delete_cookie(COOKIE_NAME)


@router.get("/me", response_model=UserOut)
def me(user: User = Depends(current_user)):
    return user
