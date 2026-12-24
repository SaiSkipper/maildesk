"""Start MailDesk."""

from __future__ import annotations

import sys

from PySide6.QtCore import Qt, QThread
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QApplication, QMessageBox

from .library import Library
from .ui.i18n import set_language
from .ui.main_window import MainWindow
from .ui.theme import style_sheet


def build(app: QApplication, lib: Library) -> MainWindow:
    """Make the window in the chosen language and theme. Called again when either changes."""
    set_language(lib.settings.language)
    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if lib.settings.language == "ar" else Qt.LayoutDirection.LeftToRight)
    app.setStyleSheet(style_sheet(lib.settings.theme))
    return MainWindow(lib)


def _show_errors(app: QApplication) -> None:
    """Show an unexpected error in the window: the Windows download has no console to print one to."""
    showing = False

    def show(kind, error, trace) -> None:
        nonlocal showing
        if sys.stderr:
            sys.__excepthook__(kind, error, trace)
        if not showing and QThread.currentThread() is app.thread():  # one at a time, and only from the window's thread
            showing = True
            QMessageBox.critical(None, "Something went wrong",
                                 f"That did not work because of an unexpected error:\n\n{kind.__name__}: {error}")
            showing = False

    sys.excepthook = show


def main() -> int:
    app = QApplication.instance() or QApplication(sys.argv)
    app.setApplicationName("MailDesk")
    _show_errors(app)
    app.setFont(QFont("Segoe UI", 10))
    lib = Library()
    holder: dict[str, MainWindow] = {}

    def show() -> None:
        old = holder.get("window")
        window = build(app, lib)
        window.rebuild.connect(lambda: _swap(old_window=window))
        if old is not None:
            window.setGeometry(old.geometry())
        window.show()
        holder["window"] = window

    def _swap(old_window: MainWindow) -> None:
        geometry = old_window.geometry()
        window = build(app, lib)
        window.rebuild.connect(lambda: _swap(old_window=window))
        window.setGeometry(geometry)
        window.show_page(4)
        window.show()
        old_window.hide()
        old_window.deleteLater()
        holder["window"] = window

    show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
