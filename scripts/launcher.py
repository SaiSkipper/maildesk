"""What MailDesk.exe runs: the app, or, with --check FOLDER, a quick try-out of the packed program.

The release workflow runs the check before it publishes, because a packed program can miss a file
that is there when the same code runs from its folder.
"""

import sys
import traceback
from pathlib import Path


def check(folder: Path) -> None:
    import keyring
    import openpyxl
    from PySide6.QtWidgets import QApplication

    from maildesk.app import build
    from maildesk.library import Library

    if "WinVault" not in type(keyring.get_keyring()).__name__:
        raise RuntimeError(f"passwords would not go to Windows Credential Manager but to {keyring.get_keyring()}")
    if not openpyxl.DEFUSEDXML:
        raise RuntimeError("defusedxml is not packed")
    app = QApplication([])
    library = Library(folder / "data")
    window = build(app, library)
    window.show()
    app.processEvents()
    window.close()
    library.close()



def main() -> int:
    if sys.argv[1:2] != ["--check"]:
        from maildesk.app import main as start

        return start()
    folder = Path(sys.argv[2])
    folder.mkdir(parents=True, exist_ok=True)
    try:
        check(folder)
    except BaseException:  # a packed window has no console, so the reason goes to a file
        (folder / "error.txt").write_text(traceback.format_exc(), encoding="utf-8")
        return 1
    (folder / "ok.txt").write_text("ok", encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
