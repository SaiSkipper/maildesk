"""App preferences: sending pace, daily limit, theme and language."""

from __future__ import annotations

from dataclasses import asdict, dataclass
from pathlib import Path

from .store import read_json, write_json


@dataclass
class Settings:
    pause_seconds: float = 2.0
    daily_limit: int = 400
    theme: str = "light"  # light | dark
    language: str = "en"  # en | ar

    def clean(self) -> Settings:
        self.pause_seconds = min(max(float(self.pause_seconds), 0.0), 60.0)
        self.daily_limit = min(max(int(self.daily_limit), 1), 10_000)
        self.theme = self.theme if self.theme in ("light", "dark") else "light"
        self.language = self.language if self.language in ("en", "ar") else "en"
        return self


def load_settings(path: Path) -> Settings:
    raw = read_json(path, {})
    fields = Settings.__dataclass_fields__
    try:
        settings = Settings(**{k: v for k, v in raw.items() if k in fields}) if isinstance(raw, dict) else Settings()
        return settings.clean()
    except (TypeError, ValueError):
        return Settings()


def save_settings(path: Path, settings: Settings) -> None:
    write_json(path, asdict(settings.clean()))
