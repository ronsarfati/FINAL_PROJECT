"""What a poll may contain."""
from __future__ import annotations

from app.errors import UserError

MAX_OPTIONS = 6
DEFAULT = ["Yes", "No"]


def read_poll(question: str, options: list[str]) -> tuple[str, list[str]]:
    question = " ".join(question.split())[:300]
    options = [text for text in (" ".join(option.split())[:120] for option in options[:MAX_OPTIONS]) if text] or DEFAULT
    if not question:
        raise UserError("Write a question.")
    if len(options) < 2:
        raise UserError("Write at least two answers, or none for Yes / No.")
    if len({option.casefold() for option in options}) < len(options):
        raise UserError("Two answers are the same.")
    return question, options
