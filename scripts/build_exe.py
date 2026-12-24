"""Build dist/MailDesk/MailDesk.exe with PyInstaller.   python scripts/build_exe.py"""

import sys
from pathlib import Path

import PyInstaller.__main__

ROOT = Path(__file__).resolve().parents[1]

PyInstaller.__main__.run([
    str(ROOT / "scripts" / "launcher.py"),
    "--name", "MailDesk",
    "--windowed",
    "--noconfirm",
    "--paths", str(ROOT / "src"),
    "--collect-submodules", "keyring.backends",
    "--copy-metadata", "keyring",
    "--exclude-module", "tkinter",
    "--distpath", str(ROOT / "dist"),
    "--workpath", str(ROOT / "build" / "pyinstaller"),
    "--specpath", str(ROOT / "build"),
    *sys.argv[1:],
])
