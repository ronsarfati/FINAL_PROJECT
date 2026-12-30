"""Read a class list (Excel, CSV or pasted text) and keep only names and e-mails. Other columns are ignored."""
from __future__ import annotations

import csv
import io
import re
import zipfile

from openpyxl import load_workbook

from app.errors import UserError

MAX_ROWS, MAX_COLUMNS, MAX_UNPACKED = 2000, 40, 50 * 1024 * 1024
EMAIL = re.compile(r"[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+")
FULL = {"name", "full name", "student", "student name", "שם", "שם מלא"}
FIRST, LAST = {"first name", "given name", "שם פרטי"}, {"last name", "surname", "family name", "שם משפחה"}


def _excel(data: bytes) -> list[list[str]]:
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if sum(item.file_size for item in archive.infolist()) > MAX_UNPACKED:
                raise UserError("This file is too big.")
        sheet = load_workbook(io.BytesIO(data), read_only=True, data_only=True).worksheets[0]
        return [["" if cell is None else str(cell) for cell in row]
                for row in sheet.iter_rows(max_row=MAX_ROWS, max_col=MAX_COLUMNS, values_only=True)]
    except UserError:
        raise
    except Exception as problem:  # a damaged file can fail anywhere inside the library
        raise UserError("This Excel file cannot be read. Save it again as .xlsx or .csv.") from problem


def _text(data: bytes) -> list[list[str]]:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1255", errors="replace")  # Hebrew Excel on Windows
    separator = max("\t;,", key=text[:5000].count)
    try:
        return [row[:MAX_COLUMNS] for row in csv.reader(io.StringIO(text), delimiter=separator)][:MAX_ROWS]
    except csv.Error as problem:
        raise UserError("This list cannot be read.") from problem


def _clean(text: str) -> str:
    return " ".join("".join(c if c.isprintable() else " " for c in text).split()).strip("<>\"',; ")


def read_class_list(data: bytes, domain: str) -> tuple[dict[str, str], list[int]]:
    """({e-mail: name}, numbers of the lines that were skipped)."""
    rows = _excel(data) if data.startswith(b"PK") else _text(data)
    found: dict[str, str] = {}
    skipped: list[int] = []
    columns: list[int] = []  # where the name is, when the first line has known titles
    for number, row in enumerate(rows, 1):
        cells = [_clean(cell) for cell in row]
        if not any(cells):
            continue
        if number == 1 and not any(EMAIL.search(cell) for cell in cells):
            titles = [cell.casefold() for cell in cells]
            columns = [i for group in (FIRST, LAST) for i, title in enumerate(titles) if title in group]
            columns = columns or [i for i, title in enumerate(titles) if title in FULL][:1]
            continue
        email = next((m.group().lower() for cell in cells if (m := EMAIL.search(cell)) and m.group().lower().endswith("@" + domain)), None)
        if email is None:
            skipped.append(number)
            continue
        if columns:
            names = [cells[i] for i in columns if i < len(cells)]
        else:  # no titles: the first two cells made of letters
            names = [_clean(EMAIL.sub("", cell)) for cell in cells]
            names = [name for name in names if any(c.isalpha() for c in name) and not any(c.isdigit() for c in name)][:2]
        found[email] = _clean(" ".join(names))[:80] or email.split("@")[0]
    return found, skipped
