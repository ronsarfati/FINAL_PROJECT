"""Objects of the current request: database, services, logged-in account."""
from __future__ import annotations

import secrets
from functools import wraps

from flask import abort, current_app, g, redirect, request, session, url_for

from app.db import connect
from app.repositories.accounts import AccountRepository
from app.repositories.check_ins import CheckInRepository
from app.repositories.comments import CommentRepository
from app.repositories.courses import CourseRepository
from app.repositories.polls import PollRepository
from app.repositories.summaries import SummaryRepository
from app.services.accounts import AccountService
from app.services.attendance import AttendanceService


def wants_json() -> bool:
    return request.is_json or request.path.endswith(("/live", "/frames", "/faces"))


def now() -> float:
    return current_app.config["NOW"]()


def db():
    if "db" not in g:
        g.db = connect(current_app.config["DATABASE"])
    return g.db


def accounts() -> AccountService:
    return AccountService(AccountRepository(db()), now(), current_app.config["STUDENT_DOMAIN"])


def courses() -> CourseRepository:
    return CourseRepository(db())


def check_ins() -> CheckInRepository:
    return CheckInRepository(db())


def comments() -> CommentRepository:
    return CommentRepository(db())


def polls() -> PollRepository:
    return PollRepository(db())


def summaries() -> SummaryRepository:
    return SummaryRepository(db())


def attendance() -> AttendanceService:
    return AttendanceService(courses(), check_ins(), now())


def remember(role: str, account_id: int) -> None:
    session.permanent = True
    session[role] = account_id


def device() -> str:
    """A random number kept by this browser, also after logging out: it shows two students sharing one phone."""
    if "device" not in session:
        session.permanent = True
        session["device"] = secrets.token_hex(8)
    return session["device"]


def login_required(role: str):
    """Give the view the logged-in account as `g.user`."""
    def decorate(view):
        @wraps(view)
        def wrapper(*args, **kwargs):
            g.user = accounts().get(role, session[role]) if role in session else None
            if g.user is None:
                if wants_json():
                    abort(401)
                return redirect(url_for("public.log_in", role=role))
            return view(*args, **kwargs)
        return wrapper
    return decorate
