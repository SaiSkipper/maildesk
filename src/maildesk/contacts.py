"""Contact lists: import from Excel, CSV or pasted text; check addresses; drop duplicates."""

from __future__ import annotations

import csv
import io
import re
import uuid
from dataclasses import asdict, dataclass, field
from pathlib import Path

from email_validator import EmailNotValidError, validate_email

from .render import field_key
from .store import read_json, write_json

MAX_IMPORT_BYTES = 5 * 1024 * 1024
MAX_ROWS = 10_000
MAX_LIST_NAME = 80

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


def _read_csv(data: bytes) -> list[list[str]]:
    for encoding in ("utf-8-sig", "cp1256", "latin-1"):
        try:
            text = data.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    try:
        dialect = csv.Sniffer().sniff(text[:4096], delimiters=",;\t")
    except csv.Error:
        dialect = csv.excel
    rows = []
    for row in csv.reader(io.StringIO(text), dialect):
        rows.append([cell.strip() for cell in row])
        if len(rows) > MAX_ROWS + 1:
            raise ContactImportError(f"The file has more than {MAX_ROWS:,} rows.")
    return rows


def _read_xlsx(data: bytes) -> list[list[str]]:
    from openpyxl import load_workbook

    try:
        book = load_workbook(io.BytesIO(data), read_only=True, data_only=True)
    except Exception as exc:  # openpyxl raises many kinds for a bad file
        raise ContactImportError("This Excel file could not be opened.") from exc
    try:
        sheet = book.active
        rows = []
        for row in sheet.iter_rows(values_only=True):
            rows.append(["" if v is None else str(v).strip() for v in row])
            if len(rows) > MAX_ROWS + 1:
                raise ContactImportError(f"The file has more than {MAX_ROWS:,} rows.")
        return rows
    finally:
        book.close()


def contacts_from_rows(rows: list[list[str]]) -> ImportResult:
    """Find the e-mail and name columns and turn every other column into a field."""
    rows = [r for r in rows if any(cell for cell in r)]
    if not rows:
        raise ContactImportError("The file is empty.")
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]

    first = rows[0]
    has_header = not any(check_email(cell) for cell in first)
    headers = [field_key(h) if h else f"column_{i + 1}" for i, h in enumerate(first)] if has_header else \
        [f"column_{i + 1}" for i in range(width)]
    body = rows[1:] if has_header else rows
    start_row = 2 if has_header else 1

    email_col = next((i for i, h in enumerate(headers) if h in _EMAIL_HEADERS), None)
    if email_col is None:
        counts = [sum(1 for r in body if "@" in r[i]) for i in range(width)]
        email_col = max(range(width), key=lambda i: counts[i])
        if counts[email_col] == 0:
            raise ContactImportError("No column with e-mail addresses was found.")
    name_col = next((i for i, h in enumerate(headers) if h in _NAME_HEADERS and i != email_col), None)

    result = ImportResult(columns=["name", "email"] + [h for i, h in enumerate(headers) if i not in (email_col, name_col)])
    seen: set[str] = set()
    for offset, row in enumerate(body):
        raw = row[email_col]
        email = check_email(raw)
        if not email:
            if raw or any(row):
                result.invalid.append((start_row + offset, raw))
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
