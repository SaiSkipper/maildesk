"""Preview each person's copy, and the live sending window."""

from __future__ import annotations

from collections.abc import Callable

from PySide6.QtCore import QObject, Qt, QThread, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QComboBox,
    QDialog,
    QHeaderView,
    QPlainTextEdit,
    QProgressBar,
    QTableWidget,
    QTableWidgetItem,
    QTextBrowser,
    QVBoxLayout,
)

from ..contacts import Contact
from ..render import blank_fields, fill, fill_subject
from ..sender import FAILED, SENT, Job, Result, SendError, send_all
from .i18n import t
from .theme import status_colour
from .widgets import button, label, plain_tip, row

STATUS_TEXT = {SENT: "Sent", FAILED: "Failed", "skipped": "Not sent"}


class PreviewDialog(QDialog):
    """Shows exactly what each person will get."""

    def __init__(self, parent, *, from_line: str, people: list[Contact], subject: str, body_html: str,
                 attachments: list[str]):
        super().__init__(parent)
        self.setWindowTitle(t("Preview"))
        self.resize(760, 640)
        self.people = people[:500]
        self.subject = subject
        self.body_html = body_html

        self.choose = QComboBox()
        for person in self.people:
            self.choose.addItem(f"{person.name}  <{person.email}>" if person.name else person.email)
        self.choose.currentIndexChanged.connect(self._show)
        self.head = label("", wrap=True, rich=True)
        self.head.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.note = label("", "warnNote", wrap=True)
        self.view = QTextBrowser()
        self.view.setOpenExternalLinks(False)
        files = ", ".join(a.replace("\\", "/").rsplit("/", 1)[-1] for a in attachments) or t("None")

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        layout.addLayout(row(label(t("Show the copy for:"), "sectionTitle"), self.choose, None))
        layout.addWidget(label(t("From: ") + from_line, "muted"))
        layout.addWidget(self.head)
        layout.addWidget(self.note)
        layout.addWidget(self.view, 1)
        layout.addWidget(label(t("Attachments: ") + files, "muted", wrap=True))
        layout.addLayout(row(None, button(t("Close"), "primary", self.accept)))
        self._show(0)

    def _show(self, index: int) -> None:
        if not self.people:
            return
        person = self.people[index]
        values = person.values()
        to = f"{person.name} <{person.email}>" if person.name else person.email
        self.head.setText(f"<b>{t('To: ')}</b>{_esc(to)}<br><b>{t('Subject: ')}</b>{_esc(fill_subject(self.subject, values))}")
        missing = blank_fields([self.subject, self.body_html], values)
        self.note.setVisible(bool(missing))
        self.note.setText(t("This person has no value for: {fields}. It will be left blank.").format(
            fields=", ".join("{" + m + "}" for m in missing)))
        self.view.setHtml(fill(self.body_html, values, as_html=True))


def _error(text: str) -> str:
    """Translate the sender's fixed messages; server replies stay as the server wrote them."""
    if text.startswith("The server refused this address:"):
        return t("The server refused this address.") + text.removeprefix("The server refused this address.")
    return t(text)


def _esc(text: str) -> str:
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


class _Worker(QObject):
    result = Signal(int, object)
    failed = Signal(str)
    finished = Signal()

    def __init__(self, job: Job):
        super().__init__()
        self.job = job
        self.stopping = False

    @Slot()
    def run(self) -> None:
        try:
            send_all(self.job, on_result=lambda i, r: self.result.emit(i, r), should_stop=lambda: self.stopping)
        except SendError as exc:
            self.failed.emit(str(exc))
        except Exception as exc:  # shown to the user rather than crashing the app
            self.failed.emit(t("Unexpected problem: ") + str(exc))
        finally:
            self.finished.emit()


class SendDialog(QDialog):
    """Sends in the background and shows each person's result as it happens."""

    def __init__(self, parent, job: Job, *, theme: str, on_result: Callable[[Result], None]):
        super().__init__(parent)
        self.setWindowTitle(t("Sending"))
        self.resize(720, 560)
        self.theme = theme
        self.on_result = on_result
        self.total = len(job.recipients)
        self.counts = {SENT: 0, FAILED: 0, "skipped": 0}
        self.running = True

        self.title = label(t("Sending {n} personal copies…").format(n=self.total), "sectionTitle")
        self.progress = QProgressBar()
        self.progress.setRange(0, self.total)
        self.progress.setValue(0)
        self.counter = label("", "muted")
        self.error = label("", "badNote", wrap=True)
        self.error.hide()
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels([t("E-mail"), t("Status"), t("Problem")])
        self.table.verticalHeader().hide()
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setAlternatingRowColors(True)
        header = self.table.horizontalHeader()
        header.setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        header.setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.stop_button = button(t("Stop"), "danger", self._stop)
        self.close_button = button(t("Close"), "primary", self.accept)
        self.close_button.setEnabled(False)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        layout.setSpacing(10)
        layout.addWidget(self.title)
        layout.addWidget(self.progress)
        layout.addWidget(self.counter)
        layout.addWidget(self.error)
        layout.addWidget(self.table, 1)
        layout.addLayout(row(None, self.stop_button, self.close_button))
        self._count()

        self.thread = QThread(self)
        self.worker = _Worker(job)
        self.worker.moveToThread(self.thread)
        self.thread.started.connect(self.worker.run)
        self.worker.result.connect(self._result)
        self.worker.failed.connect(self._failed)
        self.worker.finished.connect(self._finished)
        self.worker.finished.connect(self.thread.quit, Qt.ConnectionType.DirectConnection)  # quit is thread-safe
        self.thread.start()

    def _result(self, index: int, result: Result) -> None:
        self.on_result(result)
        self.counts[result.status] = self.counts.get(result.status, 0) + 1
        r = self.table.rowCount()
        self.table.insertRow(r)
        status = QTableWidgetItem(t(STATUS_TEXT.get(result.status, result.status)))
        status.setForeground(QColor(status_colour(self.theme, result.status)))
        for col, item in enumerate((QTableWidgetItem(result.contact.email), status, QTableWidgetItem(_error(result.error)))):
            item.setToolTip(plain_tip(item.text()))
            self.table.setItem(r, col, item)
        self.table.scrollToBottom()
        self.progress.setValue(index + 1)
        self._count()

    def _count(self) -> None:
        self.counter.setText(t("{sent} sent · {failed} failed · {skipped} not sent · {left} left").format(
            sent=self.counts[SENT], failed=self.counts[FAILED], skipped=self.counts["skipped"],
            left=self.total - sum(self.counts.values())))

    def _failed(self, message: str) -> None:
        self.error.setText(_error(message))
        self.error.show()

    def _stop(self) -> None:
        self.worker.stopping = True
        self.stop_button.setEnabled(False)
        self.stop_button.setText(t("Stopping…"))

    def _finished(self) -> None:
        self.running = False
        self.stop_button.hide()
        self.close_button.setEnabled(True)
        if self.error.isVisible() and not sum(self.counts.values()):
            self.title.setText(t("Nothing was sent"))
        else:
            self.title.setText(t("Done: {sent} of {total} sent").format(sent=self.counts[SENT], total=self.total))

    def wait(self) -> None:
        self.thread.wait()

    def reject(self) -> None:  # Esc or the window's X
        if self.running:
            self._stop()
            return
        super().reject()

    def closeEvent(self, event) -> None:
        if self.running:
            self._stop()
            event.ignore()
            return
        super().closeEvent(event)


class PasteDialog(QDialog):
    """Type or paste addresses: one per line, or separated by commas."""

    def __init__(self, parent):
        super().__init__(parent)
        self.setWindowTitle(t("Add people"))
        self.resize(520, 380)
        self.text = QPlainTextEdit()
        self.text.setPlaceholderText("Ali Hassan <ali@example.com>\nsara@example.com, omar@example.com")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(20, 18, 20, 18)
        hint = t('Paste addresses: one per line, or separated by commas. "Name <address>" works too.')
        layout.addWidget(label(hint, wrap=True))
        layout.addWidget(self.text, 1)
        layout.addLayout(row(None, button(t("Cancel"), on_click=self.reject), button(t("Add"), "primary", self.accept)))
