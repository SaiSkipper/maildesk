"""Fill {name}-style fields with each person's details.

`{name}` takes the contact's value. `{name|there}` falls back to "there" when the
contact has no name. Field names ignore case, and spaces count as underscores,
so `{First Name}` and `{first_name}` are the same field.
"""

from __future__ import annotations

import html
import re
import unicodedata

MAX_FIELD = 41
FIELD = re.compile(r"\{\s*(\w[\w ]{0,40}?)\s*(?:\|([^{}<>\n]{0,80}))?\}")


def field_key(name: str) -> str:
    """The name a field is written with: "Amount (JOD)" is {amount_jod}. Only letters, digits and _ remain."""
    name = "".join(ch for ch in unicodedata.normalize("NFC", name) if unicodedata.category(ch) != "Mn" and ch != "ـ")
    return re.sub(r"[\W_]+", "_", name).strip("_")[:MAX_FIELD].casefold()


def fields_in(*texts: str) -> dict[str, bool]:
    """Every field used, and whether each use has a fallback."""
    found: dict[str, bool] = {}
    for text in texts:
        for match in FIELD.finditer(text or ""):
            key = field_key(match.group(1))
            has_default = match.group(2) is not None
            found[key] = found.get(key, True) and has_default
    return found


def unknown_fields(texts: list[str], known: set[str]) -> list[str]:
    """Fields with no column behind them and no fallback: sending would leave them blank."""
    known = {field_key(k) for k in known}
    return sorted(k for k, has_default in fields_in(*texts).items() if k not in known and not has_default)


def blank_fields(texts: list[str], values: dict[str, str]) -> list[str]:
    """Fields this person has no value for and that have no fallback."""
    values = {field_key(k): v for k, v in values.items()}
    return sorted(k for k, has_default in fields_in(*texts).items() if not has_default and not values.get(k, "").strip())


def fill(text: str, values: dict[str, str], *, as_html: bool) -> str:
    """Put each person's values into the text. Values are escaped in HTML, so they stay plain text."""
    values = {field_key(k): v for k, v in values.items()}

    def swap(match: re.Match[str]) -> str:
        value = values.get(field_key(match.group(1)), "").strip()
        if not value and match.group(2) is not None:
            value = match.group(2).strip()
            if as_html:
                value = html.unescape(value)  # the fallback is already HTML text: "Tom &amp; Jerry"
        return html.escape(value, quote=True) if as_html else value

    return FIELD.sub(swap, text or "")


def fill_subject(subject: str, values: dict[str, str]) -> str:
    """A subject is one line: line breaks from a contact's data are turned into spaces."""
    return " ".join(fill(subject, values, as_html=False).split())
