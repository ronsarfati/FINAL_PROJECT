"""Animated QR rule: a phone must read several recent codes, in order. Pure logic, no web, no camera."""
from __future__ import annotations

import base64
import hashlib
import hmac
from dataclasses import dataclass


@dataclass(frozen=True)
class Verdict:
    accepted: bool
    reason: str  # ok | malformed | forged | not_enough | wrong_order | too_spread | too_old | future
    age_ms: int = 0  # age of the newest code when it reached the server


class AnimatedCode:
    """Codes are derived from the time slot with an HMAC: nothing to store, nothing to guess."""

    REQUIRED = 3  # different codes to read: a photo holds only one
    MAX_SPREAD = 8  # slots between the first and the last code (the camera may miss a few)
    MAX_AGE_MS = 2500  # the newest code must be this recent, so a forwarded video arrives too late

    def __init__(self, secret: str, period_ms: int = 500) -> None:
        self._key = secret.encode()
        self.period_ms = period_ms

    def slot_at(self, now_ms: float) -> int:
        return int(now_ms // self.period_ms)

    def code(self, slot: int) -> str:
        digest = hmac.new(self._key, f"{self.period_ms}|{slot}".encode(), hashlib.sha256).digest()[:6]
        return f"{slot}.{base64.urlsafe_b64encode(digest).decode()}"

    def verify(self, codes: list[str], now_ms: float) -> Verdict:
        slots = []
        for code in codes:
            number, dot, _ = code.partition(".")
            if not dot or not (number.isascii() and number.isdigit()) or len(code) > 40:
                return Verdict(False, "malformed")
            if not hmac.compare_digest(code.encode(), self.code(int(number)).encode()):
                return Verdict(False, "forged")
            slots.append(int(number))
        if len(set(slots)) < self.REQUIRED:
            return Verdict(False, "not_enough")
        if any(later <= earlier for earlier, later in zip(slots, slots[1:])):
            return Verdict(False, "wrong_order")
        if slots[-1] - slots[0] > self.MAX_SPREAD:
            return Verdict(False, "too_spread")
        age = int(now_ms - slots[-1] * self.period_ms)
        if age < 0:
            return Verdict(False, "future", age)
        if age > self.MAX_AGE_MS:
            return Verdict(False, "too_old", age)
        return Verdict(True, "ok", age)
