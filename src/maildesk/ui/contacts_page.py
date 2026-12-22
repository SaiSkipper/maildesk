"""Contacts: saved lists of people, imported from Excel or CSV or typed in."""

from __future__ import annotations

from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHBoxLayout,
    QHeaderView,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..contacts import ContactImportError, ContactList, ImportResult, contacts_from_rows, contacts_from_text, read_table
from ..library import Library
from .dialogs import PasteDialog
from .i18n import t
from .widgets import ask, button, card, info, label, page_header, row, warn


class ContactsPage(QWidget):
    changed = Signal()

    def __init__(self, lib: Library):
        super().__init__()
        self.setObjectName("page")
        self.lib = lib
        self.current: ContactList | None = None

        self.lists = QListWidget()
        self.lists.setMinimumWidth(240)
        self.lists.setMaximumWidth(300)
        self.lists.currentItemChanged.connect(self._select)

        self.title = label("", "sectionTitle")
        self.count = label("", "badge")
        self.search = QLineEdit()
        self.search.setPlaceholderText(t("Search by name or e-mail"))
        self.search.textChanged.connect(self._filter)
        self.table = QTableWidget(0, 0)
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        self.table.setSortingEnabled(True)
        self.empty = label(t("No lists yet. Import an Excel or CSV file with an e-mail column, or make a new list "
                             "and paste addresses into it."), "muted", wrap=True)

        self.detail = card(
            row(self.title, self.count, None, button(t("Rename"), on_click=self._rename),
                button(t("Delete list"), "danger", self._delete_list)),
            row(self.search, button(t("Import file"), on_click=self._import_into), button(t("Add people"), on_click=self._paste),
                button(t("Remove selected"), "danger", self._remove)),
            self.table,
        )

        left = QVBoxLayout()
        left.addWidget(button(t("Import Excel or CSV"), "primary", self._import_new))
        left.addWidget(button(t("New empty list"), on_click=self._new))
        left.addWidget(self.lists, 1)
        body = QHBoxLayout()
        body.setSpacing(16)
        body.addLayout(left)
        right = QVBoxLayout()
        right.addWidget(self.empty)
        right.addWidget(self.detail, 1)
        body.addLayout(right, 1)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)
        layout.addLayout(page_header(t("Contacts"), t("Every column in your file becomes a field you can put in the "
                                                      "message, like {company} or {city}.")))
        layout.addLayout(body, 1)
        self.refresh()

    def refresh(self, select: str | None = None) -> None:
        select = select or (self.current.id if self.current else None)
        self.lists.blockSignals(True)
        self.lists.clear()
        for lst in self.lib.contacts.all():
            item = QListWidgetItem(f"{lst.name}  ·  {len(lst.contacts)}")
            item.setData(Qt.ItemDataRole.UserRole, lst.id)
            self.lists.addItem(item)
            if lst.id == select:
                self.lists.setCurrentItem(item)
        self.lists.blockSignals(False)
        if self.lists.currentItem() is None and self.lists.count():
            self.lists.setCurrentRow(0)
        self._select(self.lists.currentItem(), None)

    def _select(self, item, _previous) -> None:
        self.current = self.lib.contacts.get(item.data(Qt.ItemDataRole.UserRole)) if item else None
        self.detail.setVisible(self.current is not None)
        self.empty.setVisible(self.current is None)
        if self.current:
            self._fill_table()

    def _fill_table(self) -> None:
        lst = self.current
        extra = [c for c in lst.columns() if c not in ("name", "first_name", "email")]
        headers = [t("E-mail"), t("Name")] + extra
        self.table.setSortingEnabled(False)
        self.table.clear()
        self.table.setColumnCount(len(headers))
        self.table.setHorizontalHeaderLabels(headers)
        self.table.setRowCount(len(lst.contacts))
        for r, person in enumerate(lst.contacts):
            known = person.values()
            values = [person.email, person.name] + [known.get(k, "") for k in extra]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, person.email)
                self.table.setItem(r, col, item)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setStretchLastSection(True)
        self.table.resizeColumnsToContents()
        self.table.setSortingEnabled(True)
        self.title.setText(lst.name)
        self.count.setText(t("{n} people").format(n=len(lst.contacts)))
        self._filter(self.search.text())

    def _filter(self, text: str) -> None:
        needle = text.strip().casefold()
        for r in range(self.table.rowCount()):
            cells = [self.table.item(r, c).text().casefold() for c in range(min(2, self.table.columnCount()))]
            self.table.setRowHidden(r, bool(needle) and not any(needle in cell for cell in cells))

    # ----- lists -----
    def _new(self) -> None:
        name, ok = QInputDialog.getText(self, t("New empty list"), t("List name:"))
        if ok:
            self._save_new(ContactList(name))

    def _save_new(self, lst: ContactList) -> bool:
        try:
            saved = self.lib.contacts.save(lst)
        except ValueError as exc:
            warn(self, t("Contacts"), t(str(exc)))
            return False
        self.refresh(saved.id)
        self.changed.emit()
        return True

    def _rename(self) -> None:
        if not self.current:
            return
        name, ok = QInputDialog.getText(self, t("Rename"), t("List name:"), text=self.current.name)
        if ok and name.strip():
            old = self.current.name
            self.current.name = name
            try:
                self.lib.contacts.save(self.current)
            except ValueError as exc:
                self.current.name = old
                warn(self, t("Contacts"), t(str(exc)))
            self.refresh()
            self.changed.emit()

    def _delete_list(self) -> None:
        if self.current and ask(self, t("Delete list"), t('Delete the list "{name}" and its {n} people?').format(
                name=self.current.name, n=len(self.current.contacts)), t("Delete")):
            self.lib.contacts.delete(self.current.id)
            self.current = None
            self.refresh()
            self.changed.emit()

    # ----- people -----
    def _read_file(self) -> tuple[str, ImportResult] | None:
        path, _ = QFileDialog.getOpenFileName(self, t("Import Excel or CSV"), "",
                                              t("Contact files (*.xlsx *.csv *.txt)"))
        if not path:
            return None
        try:
            return Path(path).stem, contacts_from_rows(read_table(path, Path(path).read_bytes()))
        except ContactImportError as exc:
            warn(self, t("Import"), t(str(exc)))
        except OSError:
            warn(self, t("Import"), t("The file could not be opened."))
        return None

    def _import_new(self) -> None:
        got = self._read_file()
        if not got:
            return
        stem, result = got
        names = {lst.name.casefold() for lst in self.lib.contacts.all()}
        name, number = stem[:70], 2
        while name.casefold() in names:
            name, number = f"{stem[:66]} ({number})", number + 1
        if self._save_new(ContactList(name, result.contacts)):
            self._report(len(result.contacts), result)

    def _import_into(self) -> None:
        got = self._read_file()
        if got and self.current:
            self._add(got[1])

    def _paste(self) -> None:
        dialog = PasteDialog(self)
        if dialog.exec() and self.current:
            self._add(contacts_from_text(dialog.text.toPlainText()))

    def _add(self, result: ImportResult) -> None:
        added, already = self.current.add(result.contacts)
        result.duplicates += already
        self.lib.contacts.save(self.current)
        self.refresh(self.current.id)
        self.changed.emit()
        self._report(added, result)

    def _report(self, added: int, result: ImportResult) -> None:
        lines = [t("Added {n} people.").format(n=added)]
        if result.duplicates:
            lines.append(t("Skipped {n} repeated addresses.").format(n=result.duplicates))
        if result.invalid:
            shown = ", ".join((t("row {n}").format(n=r) + f" ({v or t('empty')})") if r else v for r, v in result.invalid[:8])
            more = t(" and {n} more").format(n=len(result.invalid) - 8) if len(result.invalid) > 8 else ""
            lines.append(t("Left out {n} without a valid address: {list}").format(n=len(result.invalid), list=shown) + more)
        info(self, t("Contacts"), "\n".join(lines))

    def _remove(self) -> None:
        if not self.current:
            return
        emails = {self.table.item(i.row(), 0).text().casefold() for i in self.table.selectionModel().selectedRows()
                  if not self.table.isRowHidden(i.row())}  # Ctrl+A also selects the rows the search hides
        if not emails:
            return
        if ask(self, t("Remove selected"), t("Remove {n} people from this list?").format(n=len(emails)), t("Remove")):
            self.current.contacts = [c for c in self.current.contacts if c.email.casefold() not in emails]
            self.lib.contacts.save(self.current)
            self.refresh(self.current.id)
            self.changed.emit()
