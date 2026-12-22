"""Saved e-mail templates: a name, a subject, a body and attachments to reuse."""

from __future__ import annotations

import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

from .store import read_json, write_json

MAX_NAME = 80
MAX_SUBJECT = 250


class TemplateError(ValueError):
    """A template that can't be saved as it is."""


@dataclass
class Template:
    name: str
    subject: str = ""
    body_html: str = ""
    attachments: list[str] = field(default_factory=list)
    id: str = ""
    updated: str = ""


class TemplateStore:
    def __init__(self, path: Path):
        self.path = path
        raw = read_json(path, [])
        self._items: dict[str, Template] = {}
        for item in raw if isinstance(raw, list) else []:
            try:
                template = Template(**{k: item[k] for k in item if k in Template.__dataclass_fields__})
            except TypeError:
                continue
            if template.id:
                self._items[template.id] = template

    def all(self) -> list[Template]:
        return sorted(self._items.values(), key=lambda t: t.name.casefold())

    def get(self, template_id: str) -> Template | None:
        return self._items.get(template_id)

    def save(self, template: Template) -> Template:
        name = template.name.strip()
        if not name:
            raise TemplateError("Give the template a name.")
        if len(name) > MAX_NAME:
            raise TemplateError(f"The name is too long (at most {MAX_NAME} characters).")
        if len(template.subject) > MAX_SUBJECT:
            raise TemplateError(f"The subject is too long (at most {MAX_SUBJECT} characters).")
        for other in self._items.values():
            if other.id != template.id and other.name.casefold() == name.casefold():
                raise TemplateError(f'There is already a template called "{name}".')
        template.name = name
        template.id = template.id or uuid.uuid4().hex
        template.updated = datetime.now().isoformat(timespec="seconds")
        self._items[template.id] = template
        self._write()
        return template

    def delete(self, template_id: str) -> None:
        if self._items.pop(template_id, None) is not None:
            self._write()

    def duplicate(self, template_id: str) -> Template:
        original = self._items[template_id]
        names = {t.name.casefold() for t in self._items.values()}
        number, base = 2, original.name[:MAX_NAME - 8]
        while f"{base} ({number})".casefold() in names:
            number += 1
        copy = Template(
            name=f"{base} ({number})",
            subject=original.subject,
            body_html=original.body_html,
            attachments=list(original.attachments),
        )
        return self.save(copy)

    def _write(self) -> None:
        write_json(self.path, [asdict(t) for t in self.all()])
