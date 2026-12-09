"""Everything MailDesk keeps, opened from one folder."""

from __future__ import annotations

from pathlib import Path

from .account import AccountStore
from .contacts import ContactStore
from .history import History
from .settings import load_settings, save_settings
from .store import data_dir
from .templates import TemplateStore


class Library:
    def __init__(self, root: Path | None = None):
        self.root = root or data_dir()
        self.root.mkdir(parents=True, exist_ok=True)
        self.templates = TemplateStore(self.root / "templates.json")
        self.contacts = ContactStore(self.root / "contacts.json")
        self.accounts = AccountStore(self.root / "account.json")
        self.history = History(self.root / "history.db")
        self._settings_path = self.root / "settings.json"
        self.settings = load_settings(self._settings_path)

    def save_settings(self) -> None:
        save_settings(self._settings_path, self.settings)

    def close(self) -> None:
        self.history.close()
