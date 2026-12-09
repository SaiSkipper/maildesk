"""The account MailDesk sends from. The password lives in Windows Credential Manager, never in a file."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

import keyring
from keyring.errors import KeyringError

from .contacts import check_email
from .store import read_json, write_json

SERVICE = "MailDesk"
SECURITY = ("ssl", "starttls", "none")
LOCAL_HOSTS = {"localhost", "127.0.0.1", "::1"}

# name: (host, port, security)
PRESETS: dict[str, tuple[str, int, str]] = {
    "Gmail": ("smtp.gmail.com", 465, "ssl"),
    "Outlook / Microsoft 365": ("smtp.office365.com", 587, "starttls"),
    "Yahoo": ("smtp.mail.yahoo.com", 465, "ssl"),
    "Zoho": ("smtp.zoho.com", 465, "ssl"),
}
_DOMAINS = {
    "gmail.com": "Gmail", "googlemail.com": "Gmail",
    "outlook.com": "Outlook / Microsoft 365", "hotmail.com": "Outlook / Microsoft 365",
    "live.com": "Outlook / Microsoft 365",
    "yahoo.com": "Yahoo", "zoho.com": "Zoho",
}


class AccountError(ValueError):
    """Account settings that can't be used."""


@dataclass
class Account:
    email: str = ""
    from_name: str = ""
    host: str = ""
    port: int = 465
    security: str = "ssl"
    username: str = ""

    @property
    def login(self) -> str:
        return self.username.strip() or self.email

    def check(self) -> None:
        clean = check_email(self.email)
        if not clean:
            raise AccountError("Enter the e-mail address you send from.")
        self.email = clean
        self.host = self.host.strip().lower()
        if not self.host:
            raise AccountError("Enter the mail server (SMTP) address.")
        if not 1 <= int(self.port) <= 65535:
            raise AccountError("The port must be a number from 1 to 65535.")
        if self.security not in SECURITY:
            raise AccountError("Choose SSL or STARTTLS.")
        if self.security == "none" and self.host not in LOCAL_HOSTS:
            raise AccountError("Unencrypted sending is only allowed to a server on this computer.")
        self.from_name = " ".join(self.from_name.split())


def preset_for(email: str) -> str | None:
    return _DOMAINS.get(email.rpartition("@")[2].lower())


class AccountStore:
    """Account details in account.json; the password in the system's credential store."""

    def __init__(self, path: Path):
        self.path = path

    def load(self) -> Account:
        raw = read_json(self.path, {})
        fields = Account.__dataclass_fields__
        try:
            return Account(**{k: v for k, v in raw.items() if k in fields}) if isinstance(raw, dict) else Account()
        except TypeError:
            return Account()

    def save(self, account: Account, password: str | None = None) -> None:
        account.check()
        old = self.load()
        write_json(self.path, asdict(account))
        if password:
            try:
                keyring.set_password(SERVICE, account.login, password)
            except KeyringError as exc:
                raise AccountError("Windows could not store the password safely.") from exc
        if old.login and old.login != account.login:
            self.forget_password(old.login)

    def password(self, account: Account) -> str | None:
        try:
            return keyring.get_password(SERVICE, account.login)
        except KeyringError:
            return None

    def forget_password(self, login: str) -> None:
        try:
            keyring.delete_password(SERVICE, login)
        except KeyringError:
            pass
