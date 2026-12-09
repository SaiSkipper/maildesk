"""The main window: a sidebar and the five pages."""

from __future__ import annotations

from PySide6.QtCore import QSize, Signal
from PySide6.QtWidgets import (
    QFrame,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QMainWindow,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from .. import __version__
from ..library import Library
from .compose_page import ComposePage
from .contacts_page import ContactsPage
from .history_page import HistoryPage
from .i18n import t
from .icons import icon
from .settings_page import SettingsPage
from .templates_page import TemplatesPage
from .widgets import label

COMPOSE, TEMPLATES, CONTACTS, HISTORY, SETTINGS = range(5)


class MainWindow(QMainWindow):
    rebuild = Signal()

    def __init__(self, lib: Library):
        super().__init__()
        self.lib = lib
        self.setWindowTitle("MailDesk")
        self.setWindowIcon(icon("mail", "#2F5BEA", 64))
        self.resize(1240, 820)
        self.setMinimumSize(980, 640)

        self.compose = ComposePage(lib)
        self.templates = TemplatesPage(lib)
        self.contacts = ContactsPage(lib)
        self.history = HistoryPage(lib)
        self.settings = SettingsPage(lib)

        self.stack = QStackedWidget()
        for page in (self.compose, self.templates, self.contacts, self.history, self.settings):
            self.stack.addWidget(page)

        self.nav = QListWidget()
        self.nav.setObjectName("nav")
        self.nav.setIconSize(QSize(20, 20))
        for name, text in (("compose", t("New message")), ("templates", t("Templates")), ("contacts", t("Contacts")),
                           ("history", t("History")), ("settings", t("Settings"))):
            item = QListWidgetItem(icon(name), "  " + text)
            item.setSizeHint(QSize(0, 44))
            self.nav.addItem(item)
        self.nav.currentRowChanged.connect(self._go)

        brand_icon = QLabel()
        brand_icon.setPixmap(icon("mail", "#7C9BFF", 64).pixmap(30, 30))
        self.account_line = label("", "sideFoot", wrap=True)
        side = QFrame()
        side.setObjectName("sidebar")
        side.setFixedWidth(232)
        side_layout = QVBoxLayout(side)
        side_layout.setContentsMargins(0, 22, 0, 18)
        side_layout.setSpacing(4)
        brand = QHBoxLayout()
        brand.setContentsMargins(22, 0, 22, 0)
        brand.setSpacing(10)
        brand.addWidget(brand_icon)
        brand.addWidget(label("MailDesk", "brand"))
        brand.addStretch(1)
        side_layout.addLayout(brand)
        sub = label(t("Personal e-mails to many people"), "brandSub")
        sub.setContentsMargins(22, 0, 22, 14)
        side_layout.addWidget(sub)
        side_layout.addWidget(self.nav, 1)
        foot = QVBoxLayout()
        foot.setContentsMargins(22, 0, 22, 0)
        foot.addWidget(self.account_line)
        foot.addWidget(label(f"v{__version__}", "sideFoot"))
        side_layout.addLayout(foot)

        root = QWidget()
        layout = QHBoxLayout(root)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(side)
        layout.addWidget(self.stack, 1)
        self.setCentralWidget(root)

        self.compose.sent.connect(self.history.refresh)
        self.compose.open_settings.connect(lambda: self.show_page(SETTINGS))
        self.templates.use.connect(self._use_template)
        self.templates.changed.connect(self.compose.refresh)
        self.contacts.changed.connect(self.compose.refresh)
        self.history.resend.connect(self._resend)
        self.settings.account_changed.connect(self._show_account)
        self.settings.look_changed.connect(self.rebuild)

        self._show_account()
        account = lib.accounts.load()
        self.show_page(COMPOSE if account.email else SETTINGS)

    def show_page(self, index: int) -> None:
        self.nav.setCurrentRow(index)

    def _go(self, index: int) -> None:
        self.stack.setCurrentIndex(index)
        if index == COMPOSE:
            self.compose.refresh()
        elif index == HISTORY:
            self.history.refresh()

    def _use_template(self, template_id: str) -> None:
        self.show_page(COMPOSE)
        self.compose.use_template(template_id)

    def _resend(self, subject: str, body: str, attachments: list, people: list) -> None:
        self.show_page(COMPOSE)
        self.compose.load(subject, body, attachments, people)

    def _show_account(self) -> None:
        account = self.lib.accounts.load()
        self.account_line.setText(t("Sending as\n{email}").format(email=account.email) if account.email
                                  else t("No account yet"))

    def closeEvent(self, event) -> None:
        self.lib.close()
        super().closeEvent(event)

