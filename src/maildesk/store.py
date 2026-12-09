"""Where MailDesk keeps its files, and safe JSON reads and writes."""

from __future__ import annotations

import json
import os
import tempfile
from pathlib import Path
from typing import Any

APP_NAME = "MailDesk"


def data_dir() -> Path:
    """The folder for templates, contacts, settings and history.

    MAILDESK_HOME overrides it (tests and portable use).
    """
    override = os.environ.get("MAILDESK_HOME")
    if override:
        base = Path(override)
    elif os.name == "nt":
        base = Path(os.environ.get("APPDATA") or Path.home()) / APP_NAME
    else:
        base = Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "maildesk"
    base.mkdir(parents=True, exist_ok=True)
    return base


def read_json(path: Path, default: Any) -> Any:
    """Read a JSON file. A missing file gives `default`; a broken one is kept aside as *.broken."""
    try:
        with open(path, encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return default
    except (json.JSONDecodeError, UnicodeDecodeError):
        path.replace(path.with_name(path.name + ".broken"))
        return default


def write_json(path: Path, data: Any) -> None:
    """Write JSON so a crash half-way never leaves a cut-off file behind."""
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix=path.name + ".", suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, path)
    except BaseException:
        Path(tmp).unlink(missing_ok=True)
        raise
