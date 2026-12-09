"""English and Arabic text for the interface."""

from __future__ import annotations

from .arabic import ARABIC

_language = "en"


def set_language(language: str) -> None:
    global _language
    _language = language if language in ("en", "ar") else "en"


def language() -> str:
    return _language


def t(text: str) -> str:
    return ARABIC.get(text, text) if _language == "ar" else text
