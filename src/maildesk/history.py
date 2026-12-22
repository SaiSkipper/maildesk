"""A record of every send: what went out, to whom, and what failed. Exports to Excel."""

from __future__ import annotations

import io
import json
import sqlite3
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date, datetime
from pathlib import Path

from .contacts import Contact
from .sender import FAILED, SENT, SKIPPED, Result

# People get this until their copy is tried, so a send that is cut short can still be finished later.
NOT_REACHED = "The send ended before this one."

_SCHEMA = """
CREATE TABLE IF NOT EXISTS sends (
    id INTEGER PRIMARY KEY,
    started TEXT NOT NULL,
    subject TEXT NOT NULL,
    body_html TEXT NOT NULL,
    attachments TEXT NOT NULL,
    list_name TEXT NOT NULL,
    template_name TEXT NOT NULL,
    total INTEGER NOT NULL
);
CREATE TABLE IF NOT EXISTS deliveries (
    id INTEGER PRIMARY KEY,
    send_id INTEGER NOT NULL REFERENCES sends(id) ON DELETE CASCADE,
    email TEXT NOT NULL,
    name TEXT NOT NULL,
    fields TEXT NOT NULL,
    status TEXT NOT NULL,
    error TEXT NOT NULL,
    at TEXT NOT NULL
);
CREATE INDEX IF NOT EXISTS deliveries_send ON deliveries(send_id);
CREATE INDEX IF NOT EXISTS deliveries_at ON deliveries(at);
"""
_INSERT = "INSERT INTO deliveries (send_id, email, name, fields, status, error, at) VALUES (?, ?, ?, ?, ?, ?, ?)"


@dataclass
class SendSummary:
    id: int
    started: str
    subject: str
    list_name: str
    template_name: str
    total: int
    sent: int
    failed: int
    skipped: int


@dataclass
class Delivery:
    email: str
    name: str
    status: str
    error: str
    at: str


class History:
    def __init__(self, path: Path):
        path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.execute("PRAGMA foreign_keys = ON")
        self.db.executescript(_SCHEMA)

    def close(self) -> None:
        self.db.close()

    def start(self, *, subject: str, body_html: str, attachments: list[str], list_name: str,
              template_name: str, total: int, people: Sequence[Contact] = ()) -> int:
        with self.db:
            cur = self.db.execute(
                "INSERT INTO sends (started, subject, body_html, attachments, list_name, template_name, total)"
                " VALUES (?, ?, ?, ?, ?, ?, ?)",
                (_now(), subject, body_html, json.dumps(attachments, ensure_ascii=False), list_name, template_name, total),
            )
            self.db.executemany(_INSERT, [(cur.lastrowid, c.email, c.name, json.dumps(c.fields, ensure_ascii=False),
                                           SKIPPED, NOT_REACHED, _now()) for c in people])
        return int(cur.lastrowid)

    def record(self, send_id: int, result: Result) -> None:
        c = result.contact
        with self.db:
            done = self.db.execute(
                "UPDATE deliveries SET status = ?, error = ?, at = ? WHERE id ="
                " (SELECT id FROM deliveries WHERE send_id = ? AND email = ? AND error = ? ORDER BY id LIMIT 1)",
                (result.status, result.error, _now(), send_id, c.email, NOT_REACHED),
            )
            if not done.rowcount:
                self.db.execute(_INSERT, (send_id, c.email, c.name, json.dumps(c.fields, ensure_ascii=False),
                                          result.status, result.error, _now()))

    def sends(self) -> list[SendSummary]:
        rows = self.db.execute(
            "SELECT s.id, s.started, s.subject, s.list_name, s.template_name, s.total,"
            " COALESCE(SUM(d.status = 'sent'), 0), COALESCE(SUM(d.status = 'failed'), 0),"
            " COALESCE(SUM(d.status = 'skipped'), 0)"
            " FROM sends s LEFT JOIN deliveries d ON d.send_id = s.id GROUP BY s.id ORDER BY s.id DESC"
        ).fetchall()
        return [SendSummary(*row) for row in rows]

    def deliveries(self, send_id: int) -> list[Delivery]:
        rows = self.db.execute(
            "SELECT email, name, status, error, at FROM deliveries WHERE send_id = ? ORDER BY id", (send_id,)
        ).fetchall()
        return [Delivery(*row) for row in rows]

    def message(self, send_id: int) -> tuple[str, str, list[str]]:
        """Subject, body and attachment paths of a past send."""
        row = self.db.execute("SELECT subject, body_html, attachments FROM sends WHERE id = ?", (send_id,)).fetchone()
        if row is None:
            raise KeyError(send_id)
        return row[0], row[1], json.loads(row[2])

    def not_delivered(self, send_id: int) -> list[Contact]:
        """People whose copy failed or was skipped, to try again."""
        rows = self.db.execute(
            "SELECT email, name, fields FROM deliveries WHERE send_id = ? AND status != ? ORDER BY id", (send_id, SENT)
        ).fetchall()
        return [Contact(email=e, name=n, fields=json.loads(f)) for e, n, f in rows]

    def sent_today(self) -> int:
        start = date.today().isoformat()
        return self.db.execute(
            "SELECT COUNT(*) FROM deliveries WHERE status = ? AND at >= ?", (SENT, start)
        ).fetchone()[0]

    def delete(self, send_id: int) -> None:
        with self.db:
            self.db.execute("DELETE FROM sends WHERE id = ?", (send_id,))

    def to_excel(self, send_id: int | None = None) -> bytes:
        """Every delivery (or one send's) as an Excel sheet. Cells are stored as text, never as formulas."""
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        query = ("SELECT s.started, s.subject, d.email, d.name, d.status, d.error, d.at"
                 " FROM deliveries d JOIN sends s ON s.id = d.send_id")
        params: tuple = ()
        if send_id is not None:
            query += " WHERE s.id = ?"
            params = (send_id,)
        rows = self.db.execute(query + " ORDER BY d.id", params).fetchall()

        book = Workbook()
        sheet = book.active
        sheet.title = "Deliveries"
        headers = ["Send started", "Subject", "E-mail", "Name", "Status", "Problem", "Time"]
        sheet.append(headers)
        for cell in sheet[1]:
            cell.font = Font(bold=True, color="FFFFFF")
            cell.fill = PatternFill("solid", fgColor="2F5BEA")
        red = PatternFill("solid", fgColor="FDE2E1")
        for row in rows:
            sheet.append(["" for _ in headers])
            r = sheet.max_row
            for col, value in enumerate(row, start=1):
                cell = sheet.cell(row=r, column=col)
                cell.value = str(value)
                cell.data_type = "s"
            if row[4] == FAILED:
                for cell in sheet[r]:
                    cell.fill = red
        for letter, width in zip("ABCDEFG", (20, 40, 32, 24, 10, 50, 20), strict=True):
            sheet.column_dimensions[letter].width = width
        sheet.freeze_panes = "A2"
        sheet.auto_filter.ref = sheet.dimensions
        out = io.BytesIO()
        book.save(out)
        return out.getvalue()


def _now() -> str:
    return datetime.now().isoformat(timespec="seconds")
