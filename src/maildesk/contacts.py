"""Contact lists: import from Excel, CSV or pasted text; check addresses; drop duplicates."""

from __future__ import annotations

import csv
import io
import re
import uuid
from dataclasses import asdict, dataclass, field
from datetime import date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from email_validator import EmailNotValidError, validate_email

from .render import field_key
from .store import read_json, write_json

MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10_000
MAX_LIST_NAME = 80
HEADER_SEARCH = 20  # a title may stand above the row with the column names
# What Excel shows when a formula fails; it must never reach a customer.
EXCEL_ERRORS = {"#N/A", "#REF!", "#VALUE!", "#NAME?", "#DIV/0!", "#NUM!", "#NULL!", "#SPILL!", "#CALC!"}

_EMAIL_HEADERS = {"email", "e-mail", "e_mail", "mail", "email_address", "البريد", "البريد_الالكتروني",
                  "البريد_الإلكتروني", "الايميل", "الإيميل", "ايميل", "إيميل"}
_NAME_HEADERS = {"name", "full_name", "fullname", "contact", "الاسم", "اسم", "الاسم_الكامل"}


# one address, possibly "Name <address>"; commas inside quotes don't split
_PIECE = re.compile(r'(?:"[^"]*"|<[^<>]*>|[^,;\n"<])+')
_NAMED = re.compile(r"^(.*?)<([^<>]+)>$", re.S)


class ContactImportError(ValueError):
    """A file that can't be read as a contact list."""


def check_email(address: str) -> str | None:
    """The address in its clean form, or None if it isn't a valid e-mail address."""
    address = (address or "").strip().strip("<>").strip()
    if not address or len(address) > 254:
        return None
    try:
        return validate_email(address, check_deliverability=False).normalized
    except EmailNotValidError:
        return None


@dataclass
class Contact:
    email: str
    name: str = ""
    fields: dict[str, str] = field(default_factory=dict)

    def values(self) -> dict[str, str]:
        """Everything a template can use for this person."""
        out = {field_key(k): v for k, v in self.fields.items()}
        out["email"] = self.email
        out["name"] = self.name
        if self.name and "first_name" not in out:
            out["first_name"] = self.name.split()[0]
        return out


@dataclass
class ImportResult:
    contacts: list[Contact] = field(default_factory=list)
    duplicates: int = 0
    invalid: list[tuple[int, str]] = field(default_factory=list)  # (row number, what was there)
    columns: list[str] = field(default_factory=list)


@dataclass
class ContactList:
    name: str
    contacts: list[Contact] = field(default_factory=list)
    id: str = ""

    def columns(self) -> list[str]:
        """Field names this list can fill, in the order they first appear."""
        seen: dict[str, None] = {"name": None, "first_name": None, "email": None}
        for contact in self.contacts:
            for key in contact.fields:
                seen.setdefault(field_key(key), None)
        return list(seen)

    def add(self, new: list[Contact]) -> tuple[int, int]:
        """Add contacts, skipping addresses already on the list. Returns (added, duplicates)."""
        have = {c.email.casefold() for c in self.contacts}
        added = 0
        for contact in new:
            if contact.email.casefold() in have:
                continue
            have.add(contact.email.casefold())
            self.contacts.append(contact)
            added += 1
        return added, len(new) - added


# ---------- reading files ----------

def read_table(filename: str, data: bytes) -> list[list[str]]:
    """Rows of text from a .csv, .txt or .xlsx file."""
    if len(data) > MAX_IMPORT_BYTES:
        raise ContactImportError(f"The file is too big (at most {MAX_IMPORT_BYTES // (1024 * 1024)} MB).")
    suffix = Path(filename).suffix.lower()
    if suffix in {".xlsx", ".xlsm"} or data[:2] == b"PK":
        return _read_xlsx(data)
    if suffix in {".csv", ".txt", ""}:
        return _read_csv(data)
    raise ContactImportError("Use an Excel (.xlsx) or CSV file.")


def _address_rows(rows: list[list[str]]) -> int:
    return sum(any(check_email(cell) for cell in row if "@" in cell) for row in rows[:200])


def _read_csv(data: bytes) -> list[list[str]]:
    utf16 = data[:2] in (b"\xff\xfe", b"\xfe\xff")  # Excel's "Unicode Text"
    text = ""
    for encoding in ("utf-16",) if utf16 else ("utf-8-sig", "cp1256"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    # The right separator is the one that leaves whole addresses in the cells, then the one with more columns.
    try:
        found = [[[cell.strip() for cell in row] for row in csv.reader(io.StringIO(text, newline=""), delimiter=mark)]
                 for mark in ",;\t"]
    except csv.Error as exc:
        raise ContactImportError("This CSV file could not be read.") from exc
    rows = max(found, key=lambda rows: (_address_rows(rows), max((len(row) for row in rows[:200]), default=0)))
    if len(rows) > MAX_ROWS + 1:
        raise ContactImportError(f"The file has more than {MAX_ROWS:,} rows.")
    return rows


def _cell_text(value: Any) -> str:
    """An Excel value the way a person would write it in a letter."""
    if value is None:
        return ""
    if isinstance(value, datetime):
        return f"{value:%Y-%m-%d}" if (value.hour, value.minute) == (0, 0) else f"{value:%Y-%m-%d %H:%M}"
    if isinstance(value, date):
        return f"{value:%Y-%m-%d}"
    if isinstance(value, float) and abs(value) < 1e15:  # 39.989999999999995 is 39.99, and 5.0 is 5
        text = f"{Decimal(repr(value)).quantize(Decimal('1E-10')):f}".rstrip("0").rstrip(".")
        return "0" if text in ("", "-0") else text
    text = str(value).strip()
    return "" if text in EXCEL_ERRORS else text


def _read_xlsx(data: bytes) -> list[list[str]]:
    from openpyxl import load_workbook

    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises many kinds for a bad file
        raise ContactImportError("This Excel file could not be opened.") from exc
    try:
        first: list[list[str]] | None = None
        for sheet in book.worksheets:
            sheet.reset_dimensions()  # some programs write a wrong size, which would hide rows
            rows = []
            for row in sheet.iter_rows(values_only=True):
                rows.append([_cell_text(v) for v in row])
                if len(rows) > MAX_ROWS + 1:
                    raise ContactImportError(f"The file has more than {MAX_ROWS:,} rows.")
            if any("@" in cell for row in rows for cell in row):
                return rows  # the first sheet with addresses; a cover page may come before it
            first = first or rows
        return first or []
    finally:
        book.close()


def _header_row(rows: list[list[str]]) -> int | None:
    """Where the column names are, or None for a file that starts with people right away."""
    for i, row in enumerate(rows[:HEADER_SEARCH]):
        if any(field_key(cell) in _EMAIL_HEADERS for cell in row):
            return i
        if any(check_email(cell) for cell in row):
            return i - 1 if i else None
    return 0


def _headers(row: list[str]) -> list[str]:
    """A field name for each column. A name used twice gets a number, so no column is lost."""
    names: list[str] = []
    for i, cell in enumerate(row):
        name = base = field_key(cell) or f"column_{i + 1}"
        number = 2
        while name in names:
            name, number = f"{base[:36]}_{number}", number + 1
        names.append(name)
    return names


def contacts_from_rows(rows: list[list[str]]) -> ImportResult:
    """Find the e-mail and name columns and turn every other column into a field."""
    filled = [(number, row) for number, row in enumerate(rows, start=1) if any(row)]
    if not filled:
        raise ContactImportError("The file is empty.")
    width = max(len(row) for _, row in filled)
    filled = [(number, row + [""] * (width - len(row))) for number, row in filled]

    at = _header_row([row for _, row in filled])
    headers = _headers(filled[at][1] if at is not None else [""] * width)
    body = filled[at + 1:] if at is not None else filled

    email_col = next((i for i, h in enumerate(headers) if h in _EMAIL_HEADERS), None)
    if email_col is None:
        counts = [sum(1 for _, r in body if "@" in r[i]) for i in range(width)]
        email_col = max(range(width), key=lambda i: counts[i])
        if counts[email_col] == 0:
            raise ContactImportError("No column with e-mail addresses was found.")
    name_col = next((i for i, h in enumerate(headers) if h in _NAME_HEADERS and i != email_col), None)

    result = ImportResult(columns=["name", "email"] + [h for i, h in enumerate(headers) if i not in (email_col, name_col)])
    seen: set[str] = set()
    for number, row in body:
        raw = row[email_col]
        email = check_email(raw)
        if not email:
            if raw or any(row):
                result.invalid.append((number, raw))
            continue
        if email.casefold() in seen:
            result.duplicates += 1
            continue
        seen.add(email.casefold())
        extra = {headers[i]: row[i] for i in range(width) if i not in (email_col, name_col) and row[i]}
        result.contacts.append(Contact(email=email, name=row[name_col] if name_col is not None else "", fields=extra))
    return result


def contacts_from_text(text: str) -> ImportResult:
    """Addresses typed or pasted: split by commas, semicolons or new lines; "Name <a@b.com>" works too."""
    result = ImportResult(columns=["name", "email"])
    seen: set[str] = set()
    for piece in _PIECE.findall(text or ""):
        piece = piece.strip()
        if not piece:
            continue
        named = _NAMED.match(piece)
        name, address = (named.group(1).strip().strip('"').strip(), named.group(2)) if named else ("", piece)
        email = check_email(address)
        if not email:
            if address or name:
                result.invalid.append((0, address or name))
            continue
        if email.casefold() in seen:
            result.duplicates += 1
            continue
        seen.add(email.casefold())
        result.contacts.append(Contact(email=email, name=name.strip()))
    return result


# ---------- saved lists ----------

class ContactStore:
    def __init__(self, path: Path):
        self.path = path
        raw = read_json(path, [])
        self._lists: dict[str, ContactList] = {}
        for item in raw if isinstance(raw, list) else []:
            try:
                people = [Contact(email=c["email"], name=c.get("name", ""), fields=dict(c.get("fields", {})))
                          for c in item.get("contacts", [])]
                lst = ContactList(name=item["name"], contacts=people, id=item["id"])
            except (KeyError, TypeError, AttributeError):
                continue
            self._lists[lst.id] = lst

    def all(self) -> list[ContactList]:
        return sorted(self._lists.values(), key=lambda c: c.name.casefold())

    def get(self, list_id: str) -> ContactList | None:
        return self._lists.get(list_id)

    def save(self, lst: ContactList) -> ContactList:
        name = lst.name.strip()
        if not name:
            raise ValueError("Give the list a name.")
        if len(name) > MAX_LIST_NAME:
            raise ValueError(f"The name is too long (at most {MAX_LIST_NAME} characters).")
        for other in self._lists.values():
            if other.id != lst.id and other.name.casefold() == name.casefold():
                raise ValueError(f'There is already a list called "{name}".')
        lst.name = name
        lst.id = lst.id or uuid.uuid4().hex
        self._lists[lst.id] = lst
        self._write()
        return lst

    def delete(self, list_id: str) -> None:
        if self._lists.pop(list_id, None) is not None:
            self._write()

    def _write(self) -> None:
        write_json(self.path, [asdict(lst) for lst in self.all()])
