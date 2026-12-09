"""Templates: the messages you send again and again."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QHBoxLayout, QLineEdit, QListWidget, QListWidgetItem, QVBoxLayout, QWidget

from ..library import Library
from ..templates import Template, TemplateError
from .i18n import t
from .widgets import MessageEditor, ask, button, card, label, page_header, plain_tip, row, warn


class TemplatesPage(QWidget):
    use = Signal(str)
    changed = Signal()

    def __init__(self, lib: Library):
        super().__init__()
        self.setObjectName("page")
        self.lib = lib
        self.current: Template | None = None
        self.dirty = False

        self.list = QListWidget()
        self.list.setMinimumWidth(240)
        self.list.setMaximumWidth(300)
        self.list.currentItemChanged.connect(self._select)
        self.name = QLineEdit()
        self.name.setPlaceholderText(t("Template name"))
        self.name.setMaxLength(80)
        self.name.textChanged.connect(self._mark)
        self.editor = MessageEditor()
        self.editor.changed.connect(self._mark)
        self.empty = label(t("No templates yet. Click New template, or write a message and use Save as template."),
                           "muted", wrap=True)
        self.save_button = button(t("Save"), "primary", self._save)
        self.use_button = button(t("Use in a new message"), on_click=self._use)
        self.delete_button = button(t("Delete"), "danger", self._delete)
        self.copy_button = button(t("Duplicate"), on_click=self._duplicate)

        self.form = card(row(label(t("Name"), "sectionTitle"), self.name), self.editor,
                         row(self.delete_button, self.copy_button, None, self.use_button, self.save_button))

        left = QVBoxLayout()
        left.addWidget(button(t("New template"), "primary", self._new))
        left.addWidget(self.list, 1)
        body = QHBoxLayout()
        body.setSpacing(16)
        body.addLayout(left)
        right = QVBoxLayout()
        right.addWidget(self.empty)
        right.addWidget(self.form, 1)
        body.addLayout(right, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)
        layout.addLayout(page_header(t("Templates"), t("Save the messages you send often, then load them in one click.")))
        layout.addLayout(body, 1)
        self.refresh()

    def refresh(self, select: str | None = None) -> None:
        select = select or (self.current.id if self.current else None)
        self.list.blockSignals(True)
        self.list.clear()
        for template in self.lib.templates.all():
            item = QListWidgetItem(template.name)
            item.setData(Qt.ItemDataRole.UserRole, template.id)
            item.setToolTip(plain_tip(template.subject))
            self.list.addItem(item)
            if template.id == select:
                self.list.setCurrentItem(item)
        self.list.blockSignals(False)
        if self.list.currentItem() is None and self.list.count():
            self.list.setCurrentRow(0)
        self._select(self.list.currentItem(), None)

    def _select(self, item, _previous) -> None:
        if self.dirty and self.current and not self._keep_or_drop():
            return
        self.current = self.lib.templates.get(item.data(Qt.ItemDataRole.UserRole)) if item else None
        self._show(self.current)

    def _show(self, template: Template | None) -> None:
        self.form.setVisible(template is not None)
        self.empty.setVisible(template is None)
        if template:
            self.name.setText(template.name)
            self.editor.set_content(template.subject, template.body_html, template.attachments)
            self.use_button.setEnabled(bool(template.id))
        self.dirty = False

    def _keep_or_drop(self) -> bool:
        """Unsaved changes: save them, or drop them. Returns True to carry on."""
        if ask(self, t("Unsaved changes"), t('Save the changes to "{name}"?').format(name=self.current.name), t("Save")):
            return self._save()
        self.dirty = False
        return True

    def _mark(self) -> None:
        self.dirty = True

    def _new(self) -> None:
        if self.dirty and self.current and not self._keep_or_drop():
            return
        self.list.clearSelection()
        self.current = Template(name="")
        self._show(self.current)
        self.name.setFocus()

    def _save(self) -> bool:
        if self.current is None:
            return False
        template = Template(name=self.name.text(), subject=self.editor.subject.text(), body_html=self.editor.body_html(),
                            attachments=self.editor.attachments(), id=self.current.id)
        try:
            self.current = self.lib.templates.save(template)
        except TemplateError as exc:
            warn(self, t("Templates"), t(str(exc)))
            return False
        self.dirty = False
        self.refresh(self.current.id)
        self.changed.emit()
        return True

    def _use(self) -> None:
        if self.dirty and not self._save():
            return
        if self.current and self.current.id:
            self.use.emit(self.current.id)

    def _duplicate(self) -> None:
        if self.current and self.current.id:
            copy = self.lib.templates.duplicate(self.current.id)
            self.refresh(copy.id)
            self.changed.emit()

    def _delete(self) -> None:
        if not self.current:
            return
        if self.current.id and ask(self, t("Delete"), t('Delete the template "{name}"?').format(name=self.current.name),
                                   t("Delete")):
            self.lib.templates.delete(self.current.id)
        elif self.current.id:
            return
        self.current = None
        self.dirty = False
        self.refresh()
        self.changed.emit()
