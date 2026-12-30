"""Class summaries: what a lecturer may send, the work in the background, and the safe display of the text."""
from __future__ import annotations

import io
import logging
import threading
from typing import Callable

from markdown_it import MarkdownIt
from markupsafe import Markup
from pypdf import PdfReader

from app.adapters.summary_writer import LANGUAGES, Source, SummaryWriter
from app.db import connect
from app.errors import UserError
from app.repositories.summaries import SummaryRepository

log = logging.getLogger(__name__)
MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 100
MAX_NOTES = 100_000  # characters
MAX_TEXT = 60_000

_together = threading.Semaphore(2)  # each PDF is held in memory: a small server cannot take many at once
_markdown = MarkdownIt("js-default").disable(["image", "link", "autolink"])  # HTML inside the text is shown, never run


def render(text: str) -> Markup:
    # A table goes from left to right unless its own words are Hebrew: a truth table must not be mirrored.
    return Markup(_markdown.render(text).replace("<table>", '<table dir="auto">'))


def title(text: str) -> str:
    """The topic: first line of the summary."""
    return next((line.strip("#* \t")[:120] for line in text.splitlines() if line.strip("#* \t")), "")


def clean(text: str) -> str:
    return text.encode("utf-8", "ignore").decode().replace("\r\n", "\n").replace("\0", "").strip()


def _pages(pdf: bytes, name: str) -> int:
    if b"%PDF-" not in pdf[:1024]:
        raise UserError(f"{name} is not a PDF. Save it as PDF, then try again.")
    try:
        reader = PdfReader(io.BytesIO(pdf))
        if reader.is_encrypted:
            raise UserError(f"{name} is protected. Save a copy without a password, then try again.")
        return len(reader.pages)
    except UserError:
        raise
    except Exception:  # noqa: BLE001 - a damaged file can fail in many ways
        raise UserError(f"{name} could not be read. Save it again as PDF, then try again.") from None


def read_sources(files: list[tuple[str, bytes]], notes: str) -> list[Source]:
    sources, pages = [], 0
    for raw_name, content in files:
        name = "".join(c for c in clean(raw_name) if c.isprintable())[-120:] or "document.pdf"
        pages += _pages(content, name)
        sources.append(Source(name, content))
    if pages > MAX_PAGES:
        raise UserError(f"That is {pages} pages; the most is {MAX_PAGES}. Send only the pages of this class.")
    if len(notes := clean(notes)) > MAX_NOTES:
        raise UserError("These notes are too long. Send only those of this class.")
    if notes:
        sources.append(Source("Lecturer's notes", notes))
    if not sources:
        raise UserError("Choose a PDF or write some notes.")
    return sources


def start(database: str, writer: SummaryWriter, session_id: int, started_at: float, sources: list[Source], covered: str, language: str,
          now: Callable[[], float]) -> None:
    """Write the draft in the background: it takes a minute or more. The files are kept nowhere."""
    def work() -> None:
        text, problem = "", ""
        try:
            with _together:
                text = clean(writer.write(sources, covered, language))[:MAX_TEXT]
        except UserError as known:
            problem = str(known)
        except Exception as unknown:  # noqa: BLE001 - the page must never wait for ever
            log.error("Summary failed: %s", type(unknown).__name__)
            problem = "The summary could not be written. Try again."
        db = connect(database)
        try:
            SummaryRepository(db).finish(session_id, started_at, text, problem, now())
        finally:
            db.close()

    threading.Thread(target=work, daemon=True).start()


def known_language(code: str) -> str:
    return code if code in LANGUAGES else ""
