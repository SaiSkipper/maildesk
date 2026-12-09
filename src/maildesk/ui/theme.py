"""Colours and the Qt style sheet for the light and dark themes."""

from __future__ import annotations

PALETTES = {
    "light": {
        "bg": "#F5F6FA", "surface": "#FFFFFF", "border": "#E3E6ED", "text": "#18202F", "muted": "#667085",
        "primary": "#2F5BEA", "primary_hover": "#2449C9", "primary_text": "#FFFFFF", "soft": "#EEF2FF",
        "side": "#111827", "side_text": "#C7CEDB", "side_active": "#1F2A44", "side_muted": "#7D879A",
        "input": "#FFFFFF", "ok": "#12805C", "ok_soft": "#E3F5EC", "bad": "#C2362F", "bad_soft": "#FDE7E5",
        "warn": "#A15C00", "warn_soft": "#FFF4DB", "row_alt": "#FAFBFD",
    },
    "dark": {
        "bg": "#0F131A", "surface": "#171C26", "border": "#283042", "text": "#E7EAF0", "muted": "#9AA4B5",
        "primary": "#5B7FFF", "primary_hover": "#7593FF", "primary_text": "#FFFFFF", "soft": "#1E2640",
        "side": "#0A0D13", "side_text": "#C2C9D6", "side_active": "#1C2333", "side_muted": "#6F7A8E",
        "input": "#11161F", "ok": "#3DD68C", "ok_soft": "#123326", "bad": "#FF6B61", "bad_soft": "#3A1716",
        "warn": "#F5B84B", "warn_soft": "#3A2A0E", "row_alt": "#1A202B",
    },
}


def style_sheet(theme: str) -> str:
    c = PALETTES.get(theme, PALETTES["light"])
    return f"""
* {{ font-family: "Segoe UI", "Noto Sans Arabic", sans-serif; font-size: 10pt; color: {c['text']}; }}
QMainWindow, QDialog, #page {{ background: {c['bg']}; }}
QToolTip {{ background: {c['surface']}; color: {c['text']}; border: 1px solid {c['border']}; padding: 4px; }}

#sidebar {{ background: {c['side']}; border: none; }}
#sidebar * {{ color: {c['side_text']}; }}
#brand {{ font-size: 15pt; font-weight: 700; color: #FFFFFF; }}
#brandSub, #sideFoot {{ color: {c['side_muted']}; font-size: 9pt; }}
#nav {{ background: transparent; border: none; outline: none; }}
#nav::item {{ padding: 10px 12px; margin: 2px 10px; border-radius: 8px; color: {c['side_text']}; }}
#nav::item:hover {{ background: {c['side_active']}; }}
#nav::item:selected {{ background: {c['primary']}; color: #FFFFFF; }}

#title {{ font-size: 18pt; font-weight: 700; }}
#subtitle, #muted {{ color: {c['muted']}; }}
#sectionTitle {{ font-size: 11pt; font-weight: 600; }}
#card {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 12px; }}
#badge {{ background: {c['soft']}; color: {c['primary']}; border-radius: 10px; padding: 3px 10px; font-weight: 600; }}
#okNote {{ background: {c['ok_soft']}; color: {c['ok']}; border-radius: 8px; padding: 8px 12px; }}
#badNote {{ background: {c['bad_soft']}; color: {c['bad']}; border-radius: 8px; padding: 8px 12px; }}
#warnNote {{ background: {c['warn_soft']}; color: {c['warn']}; border-radius: 8px; padding: 8px 12px; }}

QLineEdit, QTextEdit, QTextBrowser, QPlainTextEdit, QSpinBox, QDoubleSpinBox, QComboBox {{
    background: {c['input']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 7px 10px;
    selection-background-color: {c['primary']}; selection-color: #FFFFFF;
}}
QTextEdit, QTextBrowser {{ padding: 10px; }}
QLineEdit:focus, QTextEdit:focus, QSpinBox:focus, QDoubleSpinBox:focus, QComboBox:focus {{ border: 1px solid {c['primary']}; }}
QComboBox::drop-down {{ border: none; width: 24px; }}
QComboBox QAbstractItemView {{ background: {c['surface']}; border: 1px solid {c['border']};
    selection-background-color: {c['soft']}; selection-color: {c['text']}; outline: none; }}

QPushButton {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 8px; padding: 8px 16px; font-weight: 600; }}
QPushButton:hover {{ border-color: {c['primary']}; color: {c['primary']}; }}
QPushButton:disabled {{ color: {c['muted']}; border-color: {c['border']}; }}
QPushButton#primary {{ background: {c['primary']}; color: {c['primary_text']}; border: 1px solid {c['primary']}; }}
QPushButton#primary:hover {{ background: {c['primary_hover']}; color: {c['primary_text']}; }}
QPushButton#primary:disabled {{ background: {c['border']}; border-color: {c['border']}; color: {c['muted']}; }}
QPushButton#danger:hover {{ border-color: {c['bad']}; color: {c['bad']}; }}
QToolButton {{ background: transparent; border: 1px solid transparent; border-radius: 6px; padding: 4px 8px; font-weight: 600; }}
QToolButton:hover {{ background: {c['soft']}; border-color: {c['border']}; }}
QToolButton:checked {{ background: {c['soft']}; color: {c['primary']}; border-color: {c['primary']}; }}
QToolButton::menu-indicator {{ image: none; }}
#editorBar {{ background: {c['bg']}; border: 1px solid {c['border']}; border-radius: 8px; }}

QListWidget, QTableWidget {{ background: {c['surface']}; border: 1px solid {c['border']}; border-radius: 10px;
    alternate-background-color: {c['row_alt']}; outline: none; }}
QListWidget::item {{ padding: 8px 10px; border-radius: 6px; }}
QListWidget::item:selected, QTableWidget::item:selected {{ background: {c['soft']}; color: {c['text']}; }}
QHeaderView::section {{ background: {c['surface']}; color: {c['muted']}; border: none;
    border-bottom: 1px solid {c['border']}; padding: 8px; font-weight: 600; }}
QTableWidget {{ gridline-color: transparent; }}
QTableCornerButton::section {{ background: {c['surface']}; border: none; }}

QProgressBar {{ background: {c['border']}; border: none; border-radius: 5px; height: 10px; text-align: center; color: transparent; }}
QProgressBar::chunk {{ background: {c['primary']}; border-radius: 5px; }}
QScrollArea {{ border: none; background: transparent; }}
QScrollBar:vertical {{ background: transparent; width: 10px; margin: 2px; }}
QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; width: 0; }}
QScrollBar:horizontal {{ background: transparent; height: 10px; margin: 2px; }}
QScrollBar::handle:horizontal {{ background: {c['border']}; border-radius: 4px; min-width: 30px; }}
QCheckBox::indicator {{ width: 16px; height: 16px; }}
QMessageBox QLabel {{ min-width: 280px; }}
"""


def status_colour(theme: str, status: str) -> str:
    c = PALETTES.get(theme, PALETTES["light"])
    return {"sent": c["ok"], "failed": c["bad"], "skipped": c["warn"]}.get(status, c["muted"])
