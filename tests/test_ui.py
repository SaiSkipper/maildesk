"""The window opens in both languages, and a send through the interface reaches the fake server."""

import pytest
from fake_server import PASSWORD, USER, start
from PySide6.QtWidgets import QApplication, QMessageBox
from scripts_path import ui_strings  # noqa: F401  (adds scripts/ to the path)

from maildesk.account import Account
from maildesk.contacts import Contact, ContactList
from maildesk.library import Library
from maildesk.templates import Template
from maildesk.ui import dialogs
from maildesk.ui.i18n import set_language
from maildesk.ui.main_window import COMPOSE, HISTORY, SETTINGS, MainWindow
from maildesk.ui.theme import style_sheet


@pytest.fixture
def lib(tmp_path):
    library = Library(tmp_path / "lib")
    yield library
    library.close()


@pytest.fixture(autouse=True)
def english():
    set_language("en")
    yield
    set_language("en")


def window(qtbot, lib, theme="light"):
    QApplication.instance().setStyleSheet(style_sheet(theme))
    w = MainWindow(lib)
    qtbot.addWidget(w)
    return w


def test_every_interface_string_has_arabic():
    from maildesk.ui.arabic import ARABIC

    assert [s for s in ui_strings.ui_strings() if s not in ARABIC] == []


def test_opens_on_settings_until_an_account_exists(qtbot, lib):
    assert window(qtbot, lib).stack.currentIndex() == SETTINGS
    lib.accounts.save(Account(email=USER, host="smtp.gmail.com", port=465), password="x")
    assert window(qtbot, lib).stack.currentIndex() == COMPOSE


def test_arabic_dark_window_builds_every_page(qtbot, lib):
    set_language("ar")
    w = window(qtbot, lib, theme="dark")
    for index in range(5):
        w.show_page(index)
    assert w.compose.send_button.text() == "إرسال"


def test_compose_counts_people_and_blocks_unknown_fields(qtbot, lib):
    lib.contacts.save(ContactList("Customers", [Contact("a@example.com", "Ali", {"city": "Madaba"}),
                                                Contact("b@example.com", "Sara")]))
    w = window(qtbot, lib)
    page = w.compose
    page.refresh()
    page.list_box.setCurrentIndex(1)
    page.extra.setText("c@example.com, a@example.com")
    assert len(page.recipients()) == 3
    assert page.send_button.text() == "Send to 3 people"

    page.editor.subject.setText("Hi {name}")
    page.editor.body.setPlainText("Your code is {code}")
    assert page.problem.isVisibleTo(page) and "{code}" in page.problem.text()
    assert not page.send_button.isEnabled()

    page.editor.body.setPlainText("See you in {city|town}")
    assert not page.problem.isVisibleTo(page)
    assert page.send_button.isEnabled()


def test_template_loads_into_compose(qtbot, lib):
    saved = lib.templates.save(Template("Welcome", "Welcome {first_name}", "<p>Glad to have you</p>"))
    w = window(qtbot, lib)
    w.templates.refresh(saved.id)
    w.templates.use.emit(saved.id)
    assert w.stack.currentIndex() == COMPOSE
    assert w.compose.editor.subject.text() == "Welcome {first_name}"
    assert "Glad to have you" in w.compose.editor.body.toPlainText()


def test_send_through_the_interface(qtbot, lib, monkeypatch):
    controller, handler, port = start()
    try:
        lib.accounts.save(Account(email=USER, from_name="Blue Harbor", host="127.0.0.1", port=port, security="none"),
                          password=PASSWORD)
        lib.settings.pause_seconds = 0
        lib.contacts.save(ContactList("Team", [Contact("ali@example.com", "Ali"), Contact("nobody@example.com", "X"),
                                               Contact("sara@example.com", "Sara")]))
        monkeypatch.setattr(QMessageBox, "exec", lambda self: 0)
        monkeypatch.setattr("maildesk.ui.compose_page.ask", lambda *a: True)
        shown = []

        def run(self):
            shown.append(self)
            self.wait()
            QApplication.processEvents()
            return 1

        monkeypatch.setattr(dialogs.SendDialog, "exec", run)

        w = window(qtbot, lib)
        page = w.compose
        page.refresh()
        page.list_box.setCurrentIndex(1)
        page.editor.subject.setText("Hello {first_name}")
        page.editor.body.setPlainText("Meeting at 10.")
        page.send_button.click()

        assert [to for to, _ in handler.messages] == [["ali@example.com"], ["sara@example.com"]]
        qtbot.waitUntil(lambda: shown[0].progress.value() == 3)
        assert shown[0].counts == {"sent": 2, "failed": 1, "skipped": 0}

        w.show_page(HISTORY)
        summary = lib.history.sends()[0]
        assert (summary.sent, summary.failed, summary.list_name) == (2, 1, "Team")
        assert w.history.retry_button.text() == "Send again to 1 who didn't get it"
        w.history.retry_button.click()
        assert w.stack.currentIndex() == COMPOSE
        assert [p.email for p in page.recipients()] == ["nobody@example.com"]
    finally:
        controller.stop()


def test_names_from_files_are_never_shown_as_html(qtbot, lib):
    from PySide6.QtCore import Qt

    lib.contacts.save(ContactList('<img src="http://example.com/x.png">Team', [Contact("a@example.com")]))
    w = window(qtbot, lib)
    w.contacts.refresh()
    assert w.contacts.title.textFormat() == Qt.TextFormat.PlainText
    assert w.contacts.title.text().startswith("<img")
