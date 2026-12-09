"""Building blocks shared by the pages, and the message editor used by Compose and Templates."""

from __future__ import annotations

import html
from collections.abc import Callable
from pathlib import Path

from PySide6.QtCore import QObject, QRunnable, Qt, QThreadPool, Signal
from PySide6.QtGui import QFont, QTextCharFormat, QTextCursor, QTextListFormat, QTextOption
from PySide6.QtWidgets import (
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QInputDialog,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QMessageBox,
    QPushButton,
    QTextEdit,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from ..compose import MAX_ATTACHMENTS_BYTES
from .i18n import t


def label(text: str, name: str = "", wrap: bool = False, rich: bool = False) -> QLabel:
    """Plain text unless rich=True, so names from files can never be read as HTML."""
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.RichText if rich else Qt.TextFormat.PlainText)
    if name:
        widget.setObjectName(name)
    widget.setWordWrap(wrap)
    return widget


def plain_tip(text: str) -> str:
    """A tooltip that shows the text as it is, even if it looks like HTML."""
    return "<p style='white-space:pre-wrap'>" + html.escape(text) + "</p>"


def button(text: str, kind: str = "", on_click: Callable | None = None) -> QPushButton:
    widget = QPushButton(text)
    widget.setCursor(Qt.CursorShape.PointingHandCursor)
    if kind:
        widget.setObjectName(kind)
    if on_click:
        widget.clicked.connect(on_click)
    return widget


def card(*children: QWidget | QHBoxLayout | QVBoxLayout, spacing: int = 10) -> QFrame:
    frame = QFrame()
    frame.setObjectName("card")
    layout = QVBoxLayout(frame)
    layout.setContentsMargins(18, 16, 18, 16)
    layout.setSpacing(spacing)
    for child in children:
        if isinstance(child, QWidget):
            layout.addWidget(child)
        else:
            layout.addLayout(child)
    return frame


def row(*children: QWidget | int | None, spacing: int = 8) -> QHBoxLayout:
    """A horizontal row; None adds stretch, an int adds fixed space."""
    layout = QHBoxLayout()
    layout.setSpacing(spacing)
    for child in children:
        if child is None:
            layout.addStretch(1)
        elif isinstance(child, int):
            layout.addSpacing(child)
        else:
            layout.addWidget(child, 0, Qt.AlignmentFlag.AlignVCenter)
    return layout


def page_header(title: str, subtitle: str) -> QVBoxLayout:
    layout = QVBoxLayout()
    layout.setSpacing(2)
    layout.addWidget(label(title, "title"))
    layout.addWidget(label(subtitle, "subtitle", wrap=True))
    return layout


def _box(parent: QWidget, kind: QMessageBox.Icon, title: str, text: str) -> QMessageBox:
    box = QMessageBox(kind, title, text, parent=parent)
    box.setTextFormat(Qt.TextFormat.PlainText)
    return box


def info(parent: QWidget, title: str, text: str) -> None:
    _box(parent, QMessageBox.Icon.Information, title, text).exec()


def warn(parent: QWidget, title: str, text: str) -> None:
    _box(parent, QMessageBox.Icon.Warning, title, text).exec()


def ask(parent: QWidget, title: str, text: str, yes: str) -> bool:
    box = _box(parent, QMessageBox.Icon.Question, title, text)
    yes_button = box.addButton(yes, QMessageBox.ButtonRole.AcceptRole)
    box.addButton(t("Cancel"), QMessageBox.ButtonRole.RejectRole)
    box.exec()
    return box.clickedButton() is yes_button


def human_size(n: int) -> str:
    if n < 1024:
        return f"{n} B"
    if n < 1024 * 1024:
        return f"{n / 1024:.0f} KB"
    return f"{n / (1024 * 1024):.1f} MB"


class _TaskSignals(QObject):
    done = Signal(object)
    failed = Signal(object)


class _Task(QRunnable):
    def __init__(self, fn: Callable):
        super().__init__()
        self.fn = fn
        self.signals = _TaskSignals()

    def run(self) -> None:
        try:
            value = self.fn()
        except Exception as exc:  # handed to the UI thread, shown to the user
            self.signals.failed.emit(exc)
        else:
            self.signals.done.emit(value)


def run_later(fn: Callable, on_done: Callable[[object], None], on_error: Callable[[Exception], None]) -> _Task:
    """Run slow work (like logging in to the mail server) off the UI thread."""
    task = _Task(fn)
    task.signals.done.connect(on_done)
    task.signals.failed.connect(on_error)
    QThreadPool.globalInstance().start(task)
    return task


class MessageEditor(QWidget):
    """Subject, formatted body with fields, and attachments."""

    changed = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._fields: list[str] = ["name", "first_name", "email"]

        self.subject = QLineEdit()
        self.subject.setPlaceholderText(t("Subject, e.g. Your offer for this month, {first_name}"))
        self.subject.setMaxLength(250)
        self.subject.textChanged.connect(self.changed)

        self.body = QTextEdit()
        self.body.setAcceptRichText(True)
        self.body.setPlaceholderText(t("Write your message. Use Insert field to add each person's name."))
        self.body.setMinimumHeight(220)
        self.body.setWordWrapMode(QTextOption.WrapMode.WrapAtWordBoundaryOrAnywhere)
        self.body.textChanged.connect(self.changed)

        bar = QFrame()
        bar.setObjectName("editorBar")
        tools = QHBoxLayout(bar)
        tools.setContentsMargins(6, 4, 6, 4)
        tools.setSpacing(2)
        self.bold = self._tool("B", t("Bold"), self._toggle_bold, checkable=True)
        self.bold.setFont(QFont("Segoe UI", 10, QFont.Weight.Bold))
        self.italic = self._tool("I", t("Italic"), lambda: self._toggle(italic=True), checkable=True)
        italic_font = QFont("Segoe UI", 10)
        italic_font.setItalic(True)
        self.italic.setFont(italic_font)
        self.underline = self._tool("U", t("Underline"), lambda: self._toggle(underline=True), checkable=True)
        underline_font = QFont("Segoe UI", 10)
        underline_font.setUnderline(True)
        self.underline.setFont(underline_font)
        for w in (self.bold, self.italic, self.underline,
                  self._tool(t("• List"), t("Bulleted list"), self._bullets),
                  self._tool(t("Link"), t("Add a link"), self._link),
                  self._tool(t("Right to left"), t("Arabic paragraph direction"), lambda: self._direction(True)),
                  self._tool(t("Left to right"), t("English paragraph direction"), lambda: self._direction(False)),
                  self._tool(t("Clear format"), t("Remove bold, colours and links from the selection"), self._clear)):
            tools.addWidget(w)
        tools.addStretch(1)
        self.insert = QToolButton()
        self.insert.setText(t("Insert field") + "  +")
        self.insert.setToolTip(t("Add a value from the contact list, filled in for each person"))
        self.insert.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.insert.setCursor(Qt.CursorShape.PointingHandCursor)
        self._menu = QMenu(self.insert)
        self.insert.setMenu(self._menu)
        tools.addWidget(self.insert)
        self.body.cursorPositionChanged.connect(self._sync_tools)

        self.files = QListWidget()
        self.files.setMaximumHeight(92)
        self.files.setAlternatingRowColors(True)
        self.size_label = label("", "muted")
        attach = button(t("Attach files"), on_click=self._attach)
        remove = button(t("Remove"), on_click=self._remove_file)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        layout.addWidget(self.subject)
        layout.addWidget(bar)
        layout.addWidget(self.body, 1)
        layout.addLayout(row(label(t("Attachments"), "sectionTitle"), self.size_label, None, attach, remove))
        layout.addWidget(self.files)
        self.set_fields(self._fields)
        self._update_size()

    # ----- content -----
    def body_html(self) -> str:
        return self.body.toHtml() if self.body.toPlainText().strip() else ""

    def attachments(self) -> list[str]:
        return [self.files.item(i).data(Qt.ItemDataRole.UserRole) for i in range(self.files.count())]

    def set_content(self, subject: str, body_html: str, attachments: list[str]) -> None:
        self.subject.setText(subject)
        if body_html:
            self.body.setHtml(body_html)
        else:
            self.body.clear()
        self.files.clear()
        for path in attachments:
            self._add_file(path)
        self._update_size()

    def set_fields(self, fields: list[str]) -> None:
        self._fields = fields
        self._menu.clear()
        for name in fields:
            action = self._menu.addAction("{" + name + "}")
            action.triggered.connect(lambda _=False, n=name: self._insert_field(n))
        self._menu.addSeparator()
        fallback = self._menu.addAction(t("{name|there}  (with a fallback)"))
        fallback.triggered.connect(lambda: self._insert_text("{name|there}"))

    # ----- toolbar -----
    def _tool(self, text: str, tip: str, slot: Callable, checkable: bool = False) -> QToolButton:
        tool = QToolButton()
        tool.setText(text)
        tool.setToolTip(tip)
        tool.setCheckable(checkable)
        tool.setCursor(Qt.CursorShape.PointingHandCursor)
        tool.clicked.connect(slot)
        return tool

    def _toggle_bold(self) -> None:
        fmt = QTextCharFormat()
        fmt.setFontWeight(QFont.Weight.Bold if self.bold.isChecked() else QFont.Weight.Normal)
        self.body.mergeCurrentCharFormat(fmt)
        self.body.setFocus()

    def _toggle(self, italic: bool = False, underline: bool = False) -> None:
        fmt = QTextCharFormat()
        if italic:
            fmt.setFontItalic(self.italic.isChecked())
        if underline:
            fmt.setFontUnderline(self.underline.isChecked())
        self.body.mergeCurrentCharFormat(fmt)
        self.body.setFocus()

    def _sync_tools(self) -> None:
        fmt = self.body.currentCharFormat()
        self.bold.setChecked(fmt.fontWeight() >= QFont.Weight.DemiBold)
        self.italic.setChecked(fmt.fontItalic())
        self.underline.setChecked(fmt.fontUnderline())

    def _bullets(self) -> None:
        cursor = self.body.textCursor()
        if cursor.currentList():
            block = cursor.blockFormat()
            block.setObjectIndex(-1)
            cursor.currentList().remove(cursor.block())
            block.setIndent(0)
            cursor.setBlockFormat(block)
        else:
            cursor.createList(QTextListFormat.Style.ListDisc)
        self.body.setFocus()

    def _link(self) -> None:
        url, ok = QInputDialog.getText(self, t("Add a link"), t("Web address (https://...) or e-mail address:"))
        url = url.strip()
        if not ok or not url:
            return
        if "@" in url and not url.startswith(("http://", "https://", "mailto:")):
            url = "mailto:" + url
        if not url.startswith(("http://", "https://", "mailto:")):
            url = "https://" + url
        cursor = self.body.textCursor()
        text = cursor.selectedText() or url.removeprefix("mailto:")
        cursor.insertHtml(f'<a href="{html.escape(url, quote=True)}">{html.escape(text)}</a>&nbsp;')
        self.body.setFocus()

    def _direction(self, rtl: bool) -> None:
        cursor = self.body.textCursor()
        block = cursor.blockFormat()
        block.setLayoutDirection(Qt.LayoutDirection.RightToLeft if rtl else Qt.LayoutDirection.LeftToRight)
        block.setAlignment(Qt.AlignmentFlag.AlignRight if rtl else Qt.AlignmentFlag.AlignLeft)
        cursor.setBlockFormat(block)
        self.body.setFocus()

    def _clear(self) -> None:
        cursor = self.body.textCursor()
        cursor.setCharFormat(QTextCharFormat())
        self.body.setCurrentCharFormat(QTextCharFormat())
        self._sync_tools()

    def _insert_field(self, name: str) -> None:
        self._insert_text("{" + name + "}")

    def _insert_text(self, text: str) -> None:
        widget = self.subject if self.subject.hasFocus() else self.body
        if widget is self.subject:
            self.subject.insert(text)
        else:
            self.body.textCursor().insertText(text)
        widget.setFocus()

    # ----- attachments -----
    def _attach(self) -> None:
        paths, _ = QFileDialog.getOpenFileNames(self, t("Attach files"))
        for path in paths:
            if path not in self.attachments():
                self._add_file(path)
        self._update_size()
        self.changed.emit()

    def _add_file(self, path: str) -> None:
        file = Path(path)
        size = file.stat().st_size if file.is_file() else -1
        text = f"{file.name}  ·  {human_size(size)}" if size >= 0 else f"{file.name}  ·  {t('missing')}"
        item = QListWidgetItem(text)
        item.setData(Qt.ItemDataRole.UserRole, str(file))
        item.setToolTip(plain_tip(str(file)))
        self.files.addItem(item)

    def _remove_file(self) -> None:
        for item in self.files.selectedItems():
            self.files.takeItem(self.files.row(item))
        self._update_size()
        self.changed.emit()

    def _update_size(self) -> None:
        total = sum(Path(p).stat().st_size for p in self.attachments() if Path(p).is_file())
        limit = MAX_ATTACHMENTS_BYTES
        self.size_label.setText(f"{human_size(total)} / {human_size(limit)}" if total else t("None"))
        self.files.setVisible(self.files.count() > 0)

    def move_cursor_to_end(self) -> None:
        self.body.moveCursor(QTextCursor.MoveOperation.End)
