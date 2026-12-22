"""History: every send, who got it, who didn't, and a one-click retry."""

from __future__ import annotations

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QFileDialog,
    QHeaderView,
    QSplitter,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from ..library import Library
from .dialogs import STATUS_TEXT, _error
from .i18n import t
from .theme import status_colour
from .widgets import ask, button, card, info, label, page_header, plain_tip, row, warn


def _table(headers: list[str]) -> QTableWidget:
    table = QTableWidget(0, len(headers))
    table.setHorizontalHeaderLabels(headers)
    table.verticalHeader().hide()
    table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
    table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
    table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
    table.setAlternatingRowColors(True)
    table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.ResizeToContents)
    table.horizontalHeader().setStretchLastSection(True)
    return table


class HistoryPage(QWidget):
    resend = Signal(str, str, list, list)  # subject, body, attachments, people

    def __init__(self, lib: Library):
        super().__init__()
        self.setObjectName("page")
        self.lib = lib
        self.sends = _table([t("Date"), t("Subject"), t("List"), t("Sent"), t("Failed"), t("Not sent")])
        self.sends.itemSelectionChanged.connect(self._show_deliveries)
        self.sends.horizontalHeader().setStretchLastSection(False)
        self.sends.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Stretch)
        self.deliveries = _table([t("E-mail"), t("Name"), t("Status"), t("Problem")])
        self.empty = label(t("Nothing sent yet. Your sends will appear here."), "muted")
        self.retry_button = button(t("Send again to those who didn't get it"), "primary", self._retry)
        self.export_one = button(t("Export this send"), on_click=lambda: self._export(self._selected()))
        self.export_all = button(t("Export all to Excel"), on_click=lambda: self._export(None))
        self.delete_button = button(t("Delete"), "danger", self._delete)

        split = QSplitter(Qt.Orientation.Vertical)
        split.addWidget(self.sends)
        split.addWidget(self.deliveries)
        split.setSizes([260, 320])
        self.box = card(row(self.delete_button, None, self.export_all, self.export_one, self.retry_button), split)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)
        layout.addLayout(page_header(t("History"), t("Who got each message, and why any failed.")))
        layout.addWidget(self.empty)
        layout.addWidget(self.box, 1)
        self.refresh()

    def _selected(self) -> int | None:
        rows = self.sends.selectionModel().selectedRows()
        return self.sends.item(rows[0].row(), 0).data(Qt.ItemDataRole.UserRole) if rows else None

    def refresh(self) -> None:
        keep = self._selected()
        sends = self.lib.history.sends()
        self.empty.setVisible(not sends)
        self.box.setVisible(bool(sends))
        self.sends.setRowCount(len(sends))
        theme = self.lib.settings.theme
        for r, s in enumerate(sends):
            values = [s.started.replace("T", " ")[:16], s.subject, s.list_name, str(s.sent), str(s.failed), str(s.skipped)]
            for col, value in enumerate(values):
                item = QTableWidgetItem(value)
                item.setData(Qt.ItemDataRole.UserRole, s.id)
                item.setToolTip(plain_tip(value))
                if col == 4 and s.failed:
                    item.setForeground(QColor(status_colour(theme, "failed")))
                self.sends.setItem(r, col, item)
            if s.id == keep:
                self.sends.selectRow(r)
        if sends and keep is None:
            self.sends.selectRow(0)
        self._show_deliveries()

    def _show_deliveries(self) -> None:
        send_id = self._selected()
        rows = self.lib.history.deliveries(send_id) if send_id is not None else []
        self.deliveries.setRowCount(len(rows))
        theme = self.lib.settings.theme
        for r, d in enumerate(rows):
            status = QTableWidgetItem(t(STATUS_TEXT.get(d.status, d.status)))
            status.setForeground(QColor(status_colour(theme, d.status)))
            cells = (QTableWidgetItem(d.email), QTableWidgetItem(d.name), status, QTableWidgetItem(_error(d.error)))
            for col, item in enumerate(cells):
                item.setToolTip(plain_tip(item.text()))
                self.deliveries.setItem(r, col, item)
        undelivered = sum(1 for d in rows if d.status != "sent")
        self.retry_button.setEnabled(undelivered > 0)
        self.retry_button.setText(t("Send again to {n} who didn't get it").format(n=undelivered) if undelivered
                                  else t("Everyone got it"))
        self.export_one.setEnabled(send_id is not None)
        self.delete_button.setEnabled(send_id is not None)

    def _retry(self) -> None:
        send_id = self._selected()
        if send_id is None:
            return
        subject, body, attachments = self.lib.history.message(send_id)
        self.resend.emit(subject, body, attachments, self.lib.history.not_delivered(send_id))

    def _export(self, send_id: int | None) -> None:
        path, _ = QFileDialog.getSaveFileName(self, t("Export to Excel"), "maildesk-history.xlsx", "Excel (*.xlsx)")
        if not path:
            return
        try:
            with open(path, "wb") as f:
                f.write(self.lib.history.to_excel(send_id))
        except OSError:
            warn(self, t("History"), t("The file could not be saved. If it is open in Excel, close it and try again."))
            return
        info(self, t("History"), t("Saved to {path}").format(path=path))

    def _delete(self) -> None:
        send_id = self._selected()
        if send_id is not None and ask(self, t("Delete"), t("Delete this send from the history?"), t("Delete")):
            self.lib.history.delete(send_id)
            self.sends.clearSelection()
            self.refresh()
