"""Build the e-mail each person gets: HTML with a plain-text copy, and the attachments."""

from __future__ import annotations

import html
import mimetypes
import re
from collections import Counter
from dataclasses import dataclass
from email import policy
from email.message import EmailMessage
from email.utils import formataddr, formatdate, make_msgid
from html.parser import HTMLParser
from pathlib import Path

from .contacts import Contact
from .render import FIELD, fill, fill_subject

MAX_ATTACHMENTS_BYTES = 20 * 1024 * 1024  # Gmail's 25 MB limit counts the encoded size


_BRACES = re.compile(r"\{[^{}\n]*\w[^{}\n]*\}")


class ComposeError(ValueError):
    """A message that can't be built as it is."""


@dataclass
class Attachment:
    name: str
    data: bytes


def load_attachments(paths: list[str]) -> list[Attachment]:
    files = []
    total = 0
    for raw in paths:
        path = Path(raw)
        if not path.is_file():
            raise ComposeError(f'The attachment "{path.name}" is missing. Remove it or add it again.')
        size = path.stat().st_size
        total += size
        if total > MAX_ATTACHMENTS_BYTES:
            raise ComposeError(f"Attachments are too big together (at most {MAX_ATTACHMENTS_BYTES // (1024 * 1024)} MB).")
        files.append(Attachment(path.name, path.read_bytes()))
    return files


class _TextMaker(HTMLParser):
    """Plain-text copy of the HTML body, for mail apps that don't show HTML."""

    BREAKS = {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4", "h5", "h6", "blockquote"}

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.skip = 0
        self.links: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in {"style", "script", "head", "title"}:
            self.skip += 1
        elif tag in self.BREAKS:
            self.parts.append("\n")
            if tag == "li":
                self.parts.append("- ")
        elif tag == "a":
            self.links.append(dict(attrs).get("href") or "")

    def handle_endtag(self, tag):
        if tag in {"style", "script", "head", "title"}:
            self.skip = max(0, self.skip - 1)
        elif tag == "a" and self.links:
            href = self.links.pop()
            if href.startswith(("http://", "https://", "mailto:")):
                self.parts.append(f" ({href.removeprefix('mailto:')})")
        elif tag in {"p", "div", "h1", "h2", "h3", "ul", "ol", "table"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if not self.skip:
            self.parts.append(data)


def html_to_text(body_html: str) -> str:
    maker = _TextMaker()
    maker.feed(body_html or "")
    text = "".join(maker.parts).replace("\xa0", " ")
    text = re.sub(r"[ \t]+\n", "\n", text)
    text = re.sub(r"\n{3,}", "\n\n", text)
    return text.strip() + "\n"


def broken_fields(subject: str, body_html: str) -> list[str]:
    """Things in braces that would be sent as they are written: {first-name}, or {na**me**} with bold half-way."""
    whole = Counter(match.group(0) for match in FIELD.finditer(html.unescape(body_html or "")))
    seen = Counter(_BRACES.findall(html_to_text(body_html)))
    found = [part for part, times in seen.items() if times > whole[part]]
    found += [part for part in _BRACES.findall(subject or "") if not FIELD.fullmatch(part)]
    return list(dict.fromkeys(found))


def _one_line(text: str) -> str:
    return " ".join((text or "").split())


def build_message(*, from_name: str, from_email: str, to: Contact, subject: str, body_html: str,
                  attachments: list[Attachment]) -> EmailMessage:
    """The personal copy for one person. Their values are filled in and escaped."""
    values = to.values()
    msg = EmailMessage(policy=policy.SMTP)
    msg["From"] = formataddr((_one_line(from_name), from_email))
    msg["To"] = formataddr((_one_line(to.name), to.email))
    msg["Subject"] = fill_subject(subject, values)
    msg["Date"] = formatdate(localtime=True)
    msg["Message-ID"] = make_msgid(domain=from_email.rpartition("@")[2] or None)
    filled = fill(body_html, values, as_html=True)
    msg.set_content(html_to_text(filled))
    msg.add_alternative(filled, subtype="html")
    for item in attachments:
        kind, packed = mimetypes.guess_type(item.name)
        maintype, _, subtype = (kind or "application/octet-stream").partition("/")
        if packed or maintype in ("message", "multipart"):  # .tar.gz and saved e-mails go as plain files
            maintype, subtype = "application", "octet-stream"
        msg.add_attachment(item.data, maintype=maintype, subtype=subtype, filename=item.name)
    return msg
