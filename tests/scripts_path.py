"""Lets tests import helpers from the scripts/ folder."""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import ui_strings  # noqa: E402,F401
