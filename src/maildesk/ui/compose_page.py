"""Compose: choose people, write or load a template, preview, test and send."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QComboBox, QInputDialog, QLineEdit, QScrollArea, QVBoxLayout, QWidget

from ..compose import ComposeError, broken_fields, load_attachments
from ..contacts import Contact, ContactList, contacts_from_text
from ..library import Library
from ..render import blank_fields, unknown_fields
from ..sender import Job
from ..templates import Template, TemplateError
from .dialogs import PreviewDialog, SendDialog
from .i18n import t
from .widgets import MessageEditor, ask, button, card, label, page_header, row, warn


class ComposePage(QWidget):
    sent = Signal()
    open_settings = Signal()

    def __init__(self, lib: Library):
        super().__init__()
        self.setObjectName("page")
        self.lib = lib
        self._handed: dict[str, Contact] = {}  # people sent here from the history, with their names and fields
        self._loaded = ("", "")  # the subject and body as they were loaded, to notice unsaved writing
        self._template_id: str | None = None

        self.template_box = QComboBox()
        self.template_box.setMinimumWidth(240)
        self.template_box.activated.connect(self._load_template)
        save_template = button(t("Save as template"), on_click=self._save_as_template)

        self.list_box = QComboBox()
        self.list_box.setMinimumWidth(240)
        self.list_box.currentIndexChanged.connect(self._recount)
        self.extra = QLineEdit()
        self.extra.setPlaceholderText(t("Or type addresses, separated by commas"))
        self.extra.textChanged.connect(self._recount)
        self.count = label("", "badge")
        self.problem = label("", "warnNote", wrap=True)
        self.problem.hide()

        self.editor = MessageEditor()
        self.editor.changed.connect(self._check)

        self.preview_button = button(t("Preview"), on_click=self._preview)
        self.test_button = button(t("Send a test to me"), on_click=self._send_test)
        self.send_button = button("", "primary", self._send)

        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)
        layout.addLayout(page_header(t("New message"),
                                     t("Each person gets their own copy, so nobody sees the other addresses.")))
        layout.addWidget(card(
            row(label(t("Start from a template"), "sectionTitle"), None, self.template_box, save_template),
        ))
        layout.addWidget(card(
            row(label(t("To"), "sectionTitle"), None, self.count),
            row(self.list_box, self.extra),
            self.problem,
        ))
        layout.addWidget(card(label(t("Message"), "sectionTitle"), self.editor), 1)
        layout.addLayout(row(None, self.preview_button, self.test_button, self.send_button))

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.refresh()

    # ----- data -----
    def refresh(self) -> None:
        current_list = self.list_box.currentData()
        self.list_box.blockSignals(True)
        self.list_box.clear()
        self.list_box.addItem(t("Choose a contact list…"), None)
        for lst in self.lib.contacts.all():
            self.list_box.addItem(t("{name}  ({n} people)").format(name=lst.name, n=len(lst.contacts)), lst.id)
        index = self.list_box.findData(current_list)
        self.list_box.setCurrentIndex(max(index, 0))
        self.list_box.blockSignals(False)

        self.template_box.clear()
        self.template_box.addItem(t("Blank message"), None)
        for template in self.lib.templates.all():
            self.template_box.addItem(template.name, template.id)
        self.template_box.setCurrentIndex(max(self.template_box.findData(self._template_id), 0))
        self._recount()

    def recipients(self) -> list[Contact]:
        people: list[Contact] = []
        seen: set[str] = set()
        lst = self.lib.contacts.get(self.list_box.currentData()) if self.list_box.currentData() else None
        typed = contacts_from_text(self.extra.text())
        written = [self._handed.get(p.email.casefold(), p) if not p.name else p for p in typed.contacts]
        for person in (lst.contacts if lst else []) + written:
            if person.email.casefold() not in seen:
                seen.add(person.email.casefold())
                people.append(person)
        return people

    def fields(self) -> list[str]:
        lst = self.lib.contacts.get(self.list_box.currentData()) if self.list_box.currentData() else None
        columns = lst.columns() if lst else ["name", "first_name", "email"]
        typed = {p.email.casefold() for p in contacts_from_text(self.extra.text()).contacts} if self._handed else set()
        handed = ContactList("", [p for key, p in self._handed.items() if key in typed])
        return list(dict.fromkeys(columns + handed.columns()))

    def load(self, subject: str, body_html: str, attachments: list[str], people: list[Contact] | None = None) -> None:
        self._template_id = None
        self.template_box.setCurrentIndex(0)
        self._put(subject, body_html, attachments)
        if people is not None:
            self._handed = {p.email.casefold(): p for p in people}
            self.list_box.setCurrentIndex(0)
            self.extra.setText(", ".join(p.email for p in people))
        self._check()

    def _put(self, subject: str, body_html: str, attachments: list[str]) -> None:
        self.editor.set_content(subject, body_html, attachments)
        self._loaded = (self.editor.subject.text(), self.editor.body_html())

    def _unsaved(self) -> bool:
        now = (self.editor.subject.text(), self.editor.body_html())
        return any(now) and now != self._loaded

    def use_template(self, template_id: str) -> None:
        self.refresh()
        index = self.template_box.findData(template_id)
        if index >= 0:
            self.template_box.setCurrentIndex(index)
            self._load_template(index)

    def _load_template(self, index: int) -> None:
        template = self.lib.templates.get(self.template_box.itemData(index)) if index > 0 else None
        if self._unsaved() and not ask(self, t("Start from a template"), t("Clear the message you are writing?"),
                                       t("Clear")):
            self.template_box.setCurrentIndex(max(self.template_box.findData(self._template_id), 0))
            return
        self._template_id = template.id if template else None
        if template is None:
            self._put("", "", [])
        else:
            self._put(template.subject, template.body_html, template.attachments)
        self._check()

    def _save_as_template(self) -> None:
        name, ok = QInputDialog.getText(self, t("Save as template"), t("Template name:"),
                                        text=self.template_box.currentText() if self.template_box.currentIndex() > 0 else "")
        if not ok:
            return
        existing = next((x for x in self.lib.templates.all() if x.name.casefold() == name.strip().casefold()), None)
        if existing and not ask(self, t("Save as template"),
                                t('Replace the template "{name}"?').format(name=existing.name), t("Replace")):
            return
        template = Template(name=name, subject=self.editor.subject.text(), body_html=self.editor.body_html(),
                            attachments=self.editor.attachments(), id=existing.id if existing else "")
        try:
            saved = self.lib.templates.save(template)
        except TemplateError as exc:
            warn(self, t("Save as template"), t(str(exc)))
            return
        self._template_id = saved.id
        self._loaded = (saved.subject, saved.body_html)
        self.refresh()

    # ----- checks -----
    def _recount(self) -> None:
        people = self.recipients()
        self.count.setText(t("{n} people").format(n=len(people)))
        self.send_button.setText(t("Send to {n} people").format(n=len(people)) if people else t("Send"))
        self.editor.set_fields(self.fields())
        self._check()

    def _check(self) -> list[str]:
        """Problems that block sending, shown under the recipients."""
        problems = []
        typed = contacts_from_text(self.extra.text())
        if typed.invalid:
            problems.append(t("Not valid addresses: {list}").format(list=", ".join(v for _, v in typed.invalid[:5])))
        missing = unknown_fields([self.editor.subject.text(), self.editor.body_html()], set(self.fields()))
        if missing:
            problems.append(t("These fields are not in the contact list: {list}. Remove them or give them a fallback, "
                              "like {{name|there}}.").format(list=", ".join("{" + m + "}" for m in missing)))
        notes = []
        broken = broken_fields(self.editor.subject.text(), self.editor.body_html())
        if broken:
            notes.append(t("These would be sent exactly as written, not filled in: {list}. Use Insert field to add "
                           "them again.").format(list=", ".join(broken[:5])))
        self.problem.setText("\n".join(problems + notes))
        self.problem.setVisible(bool(problems + notes))
        ready = bool(self.recipients()) and not problems
        self.send_button.setEnabled(ready)
        self.preview_button.setEnabled(bool(self.recipients()))
        return problems

    def _ready(self, people: list[Contact], test: bool = False) -> tuple | None:
        """Account, password and attachments, or None after telling the user what's missing."""
        account = self.lib.accounts.load()
        password = self.lib.accounts.password(account) if account.email else None
        if not account.email or not account.host or not password:
            if ask(self, t("Set up your account"), t("Add the e-mail account to send from first."), t("Open settings")):
                self.open_settings.emit()
            return None
        if not self.editor.subject.text().strip():
            warn(self, t("Subject"), t("Write a subject first."))
            return None
        if not self.editor.body_html():
            warn(self, t("Message"), t("Write the message first."))
            return None
        if self._check():
            return None
        if not test:
            left = self.lib.settings.daily_limit - self.lib.history.sent_today()
            if len(people) > left:
                warn(self, t("Daily limit"), t("You can send {left} more today (your limit is {limit}). Send to fewer "
                                               "people, or raise the limit in Settings.").format(
                    left=max(left, 0), limit=self.lib.settings.daily_limit))
                return None
        try:
            files = load_attachments(self.editor.attachments())
        except ComposeError as exc:
            warn(self, t("Attachments"), t(str(exc)))
            return None
        return account, password, files

    # ----- actions -----
    def _preview(self) -> None:
        account = self.lib.accounts.load()
        from_line = f"{account.from_name} <{account.email}>" if account.email else t("(account not set up yet)")
        PreviewDialog(self, from_line=from_line, people=self.recipients(), subject=self.editor.subject.text(),
                      body_html=self.editor.body_html(), attachments=self.editor.attachments()).exec()

    def _send_test(self) -> None:
        people = self.recipients()
        ready = self._ready(people[:1], test=True)
        if not ready:
            return
        account, password, files = ready
        sample = people[0] if people else Contact(account.email, account.from_name)
        me = Contact(account.email, sample.name, dict(sample.fields))
        job = Job(account, password, [me], t("[Test] ") + self.editor.subject.text(), self.editor.body_html(), files, pause=0)
        SendDialog(self, job, theme=self.lib.settings.theme, on_result=lambda r: None).exec()

    def _send(self) -> None:
        people = self.recipients()
        ready = self._ready(people)
        if not ready:
            return
        account, password, files = ready
        question = t("Send a personal copy to {n} people from {email}?").format(n=len(people), email=account.email)
        texts = [self.editor.subject.text(), self.editor.body_html()]
        blanks = [blank for person in people if (blank := blank_fields(texts, person.values()))]
        if blanks:
            question += "\n\n" + t("{n} of them have no value for {fields}, so it would be left blank. A fallback "
                                   "like {{name|there}} fills the gap.").format(
                n=len(blanks), fields=", ".join("{" + key + "}" for key in dict.fromkeys(k for b in blanks for k in b)))
        if not ask(self, t("Send"), question, t("Send now")):
            return
        lst = self.lib.contacts.get(self.list_box.currentData()) if self.list_box.currentData() else None
        send_id = self.lib.history.start(
            subject=self.editor.subject.text(), body_html=self.editor.body_html(), attachments=self.editor.attachments(),
            list_name=lst.name if lst else t("Typed addresses"),
            template_name=self.template_box.currentText() if self.template_box.currentIndex() > 0 else "",
            total=len(people), people=people)
        job = Job(account, password, people, self.editor.subject.text(), self.editor.body_html(), files,
                  pause=self.lib.settings.pause_seconds)
        SendDialog(self, job, theme=self.lib.settings.theme,
                   on_result=lambda r: self.lib.history.record(send_id, r)).exec()
        self.sent.emit()

    def focus_editor(self) -> None:
        self.editor.subject.setFocus(Qt.FocusReason.OtherFocusReason)
