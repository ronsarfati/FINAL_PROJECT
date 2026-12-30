"""Sign up and log in. Students use their university e-mail."""
from __future__ import annotations

import re
import sqlite3

from werkzeug.security import check_password_hash, generate_password_hash

from app.errors import UserError
from app.repositories.accounts import AccountRepository

MAX_FAILURES = 5
BLOCK_S = 300
MIN_PASSWORD = 8
EMAIL = re.compile(r"[a-z0-9._%+-]{1,64}@[a-z0-9-]+(\.[a-z0-9-]+)+")
_NO_ACCOUNT = generate_password_hash("no such account")  # same work for unknown logins: timing reveals nothing


class AccountService:
    def __init__(self, accounts: AccountRepository, now: float, student_domain: str) -> None:
        self._accounts = accounts
        self._student_domain = student_domain
        self._now = now

    def sign_up(self, role: str, name: str, login: str, password: str) -> int:
        name, login = " ".join(name.split()), login.strip().lower()
        if not 2 <= len(name) <= 80 or not name.isprintable():
            raise UserError("Enter your full name.")
        if len(login) > 120 or not EMAIL.fullmatch(login):
            raise UserError("Enter a valid e-mail address.")
        if role == "student" and not login.endswith("@" + self._student_domain):
            raise UserError(f"Use your university e-mail, ending in @{self._student_domain}.")
        if not MIN_PASSWORD <= len(password) <= 200:
            raise UserError(f"The password needs at least {MIN_PASSWORD} characters.")
        account_id = self._accounts.add(role, name, login, generate_password_hash(password))
        if account_id is None:
            raise UserError("This account already exists. Log in instead.")
        return account_id

    def log_in(self, role: str, login: str, password: str, address: str) -> int:
        login = login.strip().lower()[:120]
        who = f"{role}|{login}|{address}"
        if self._accounts.failures_since(who, self._now - BLOCK_S) >= MAX_FAILURES:
            raise UserError("Too many attempts. Wait 5 minutes and try again.")
        account = self._accounts.by_login(role, login)
        good = check_password_hash(account["password_hash"] if account else _NO_ACCOUNT, password[:200])
        if not account or not good:
            self._accounts.add_failure(who, self._now, self._now - BLOCK_S)
            raise UserError("Wrong login or password.")
        self._accounts.clear_failures(who)
        return account["id"]

    def free_student(self, email: str) -> bool:
        """Delete an account opened by the wrong person, so that its owner can sign up. Attendance is kept."""
        return self._accounts.delete("student", email)

    def get(self, role: str, account_id: int) -> sqlite3.Row | None:
        return self._accounts.by_id(role, account_id)
