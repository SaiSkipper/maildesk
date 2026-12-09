"""Settings: the account to send from, sending pace, theme and language."""

from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QLineEdit,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from ..account import PRESETS, Account, AccountError, preset_for
from ..library import Library
from ..sender import SendError, connect
from .i18n import t
from .widgets import button, card, label, page_header, row, run_later, warn

CUSTOM = "Other (your company's server)"


class SettingsPage(QWidget):
    look_changed = Signal()
    account_changed = Signal()

    def __init__(self, lib: Library):
        super().__init__()
        self.setObjectName("page")
        self.lib = lib
        self._task = None

        self.provider = QComboBox()
        for name in PRESETS:
            self.provider.addItem(name, name)
        self.provider.addItem(t(CUSTOM), CUSTOM)
        self.provider.currentIndexChanged.connect(self._apply_preset)
        self.email = QLineEdit()
        self.email.setPlaceholderText("you@company.com")
        self.email.editingFinished.connect(self._guess_provider)
        self.from_name = QLineEdit()
        self.from_name.setPlaceholderText(t("Your name or your company's name"))
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.EchoMode.Password)
        self.host = QLineEdit()
        self.port = QSpinBox()
        self.port.setRange(1, 65535)
        self.port.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.security = QComboBox()
        self.security.addItem("SSL", "ssl")
        self.security.addItem("STARTTLS", "starttls")
        self.username = QLineEdit()
        self.username.setPlaceholderText(t("Only if it is not your e-mail address"))
        self.status = label("", "okNote", wrap=True)
        self.status.hide()
        self.test_button = button(t("Test connection"), on_click=self._test)
        help_text = label(t('For Gmail, turn on 2-Step Verification, then make an app password at '
                            '<a href="https://myaccount.google.com/apppasswords">myaccount.google.com/apppasswords</a> '
                            'and paste it here. Your normal password will not work. The password is kept in Windows '
                            'Credential Manager, never in a file.'), "muted", wrap=True, rich=True)
        help_text.setOpenExternalLinks(True)

        account_form = QFormLayout()
        account_form.setSpacing(10)
        account_form.addRow(t("Provider"), self.provider)
        account_form.addRow(t("E-mail address"), self.email)
        account_form.addRow(t("Name people see"), self.from_name)
        account_form.addRow(t("App password"), self.password)
        account_form.addRow(t("Server (SMTP)"), self.host)
        account_form.addRow(t("Port"), self.port)
        account_form.addRow(t("Security"), self.security)
        account_form.addRow(t("Login name"), self.username)

        self.pause = QDoubleSpinBox()
        self.pause.setRange(0, 60)
        self.pause.setSingleStep(0.5)
        self.pause.setDecimals(1)
        self.pause.setButtonSymbols(QDoubleSpinBox.ButtonSymbols.NoButtons)
        self.pause.setSuffix(t(" seconds"))
        self.limit = QSpinBox()
        self.limit.setRange(1, 10000)
        self.limit.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.limit.setSuffix(t(" e-mails"))
        sending_form = QFormLayout()
        sending_form.setSpacing(10)
        sending_form.addRow(t("Wait between e-mails"), self.pause)
        sending_form.addRow(t("Most e-mails per day"), self.limit)

        self.theme = QComboBox()
        self.theme.addItem(t("Light"), "light")
        self.theme.addItem(t("Dark"), "dark")
        self.language = QComboBox()
        self.language.addItem("English", "en")
        self.language.addItem("العربية", "ar")
        look_form = QFormLayout()
        look_form.setSpacing(10)
        look_form.addRow(t("Theme"), self.theme)
        look_form.addRow(t("Language"), self.language)

        content = QWidget()
        content.setObjectName("page")
        layout = QVBoxLayout(content)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(16)
        layout.addLayout(page_header(t("Settings"), t("MailDesk sends from your own account, so replies come back to you.")))
        layout.addWidget(card(label(t("Account"), "sectionTitle"), help_text, account_form, self.status,
                              row(None, self.test_button, button(t("Save account"), "primary", self._save_account))))
        layout.addWidget(card(label(t("Sending"), "sectionTitle"),
                              label(t("A short wait between e-mails and a daily cap keep your account from being "
                                      "flagged as spam. Gmail allows about 500 a day."), "muted", wrap=True),
                              sending_form, row(None, button(t("Save"), "primary", self._save_prefs))))
        layout.addWidget(card(label(t("Look"), "sectionTitle"), look_form,
                              row(None, button(t("Save"), "primary", self._save_prefs))))
        layout.addStretch(1)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setWidget(content)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.addWidget(scroll)
        self.load()

    def load(self) -> None:
        account = self.lib.accounts.load()
        self.provider.blockSignals(True)
        by_host = next((name for name, (host, _, _) in PRESETS.items() if host == account.host), None)
        if account.host:
            index = self.provider.findData(by_host or CUSTOM)
        else:
            index = self.provider.findData(preset_for(account.email) or "Gmail")
        self.provider.setCurrentIndex(max(index, 0))
        self.provider.blockSignals(False)
        self.email.setText(account.email)
        self.from_name.setText(account.from_name)
        self.username.setText(account.username)
        if account.host:
            self.host.setText(account.host)
            self.port.setValue(int(account.port))
            self.security.setCurrentIndex(max(self.security.findData(account.security), 0))
        else:
            self._apply_preset()
        saved = bool(account.email and self.lib.accounts.password(account))
        self.password.setPlaceholderText(t("Saved. Type a new one to change it.") if saved else t("Paste the app password"))
        s = self.lib.settings
        self.pause.setValue(s.pause_seconds)
        self.limit.setValue(s.daily_limit)
        self.theme.setCurrentIndex(max(self.theme.findData(s.theme), 0))
        self.language.setCurrentIndex(max(self.language.findData(s.language), 0))

    def _apply_preset(self) -> None:
        preset = PRESETS.get(self.provider.currentData())
        custom = preset is None
        for widget in (self.host, self.port, self.security):
            widget.setEnabled(custom)
        if preset:
            host, port, security = preset
            self.host.setText(host)
            self.port.setValue(port)
            self.security.setCurrentIndex(self.security.findData(security))

    def _guess_provider(self) -> None:
        preset = preset_for(self.email.text().strip())
        if preset:
            self.provider.setCurrentIndex(self.provider.findData(preset))

    def _account(self) -> Account:
        account = Account(email=self.email.text().strip(), from_name=self.from_name.text(), host=self.host.text(),
                          port=self.port.value(), security=self.security.currentData(), username=self.username.text().strip())
        account.check()
        return account

    def _show(self, text: str, good: bool) -> None:
        self.status.setObjectName("okNote" if good else "badNote")
        self.status.style().unpolish(self.status)
        self.status.style().polish(self.status)
        self.status.setText(text)
        self.status.show()

    def _save_account(self) -> None:
        try:
            account = self._account()
            self.lib.accounts.save(account, self.password.text() or None)
        except AccountError as exc:
            warn(self, t("Account"), t(str(exc)))
            return
        self.password.clear()
        self.load()
        self._show(t("Account saved."), True)
        self.account_changed.emit()

    def _test(self) -> None:
        try:
            account = self._account()
        except AccountError as exc:
            self._show(t(str(exc)), False)
            return
        password = self.password.text() or self.lib.accounts.password(account)
        if not password:
            self._show(t("Paste the app password first."), False)
            return
        self.test_button.setEnabled(False)
        self.test_button.setText(t("Testing…"))

        def attempt():
            connect(account, password, timeout=20).quit()

        def done(_):
            self._show(t("Connected. MailDesk can send from {email}.").format(email=account.email), True)
            self._reset_test()

        def failed(exc):
            self._show(t(str(exc)) if isinstance(exc, SendError) else str(exc), False)
            self._reset_test()

        self._task = run_later(attempt, done, failed)

    def _reset_test(self) -> None:
        self.test_button.setEnabled(True)
        self.test_button.setText(t("Test connection"))

    def _save_prefs(self) -> None:
        s = self.lib.settings
        s.pause_seconds = self.pause.value()
        s.daily_limit = self.limit.value()
        theme_or_language = (s.theme, s.language) != (self.theme.currentData(), self.language.currentData())
        s.theme = self.theme.currentData()
        s.language = self.language.currentData()
        self.lib.save_settings()
        self._show(t("Saved."), True)
        if theme_or_language:
            self.look_changed.emit()
