"""List every string passed to t() in the interface, to check each has an Arabic translation."""

from __future__ import annotations

import ast
import sys
from pathlib import Path

UI = Path(__file__).resolve().parents[1] / "src" / "maildesk" / "ui"


def ui_strings() -> list[str]:
    found: list[str] = []
    for path in sorted(UI.glob("*.py")):
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if (isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "t"
                    and node.args and isinstance(node.args[0], ast.Constant) and isinstance(node.args[0].value, str)):
                if node.args[0].value not in found:
                    found.append(node.args[0].value)
    return found


if __name__ == "__main__":
    sys.path.insert(0, str(UI.parents[1]))
    from maildesk.ui.i18n import ARABIC

    missing = [s for s in ui_strings() if s not in ARABIC]
    for text in missing:
        print(repr(text))
    print(f"{len(missing)} missing")
