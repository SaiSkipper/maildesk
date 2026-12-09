"""Make the README screenshots from made-up demo data. Nothing is sent and your own data is not touched.

    python scripts/screenshots.py
"""

from __future__ import annotations

import os
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

import keyring  # noqa: E402
from keyring.backend import KeyringBackend  # noqa: E402
from PySide6.QtGui import QFont  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from maildesk.account import Account  # noqa: E402
from maildesk.contacts import Contact, ContactList  # noqa: E402
from maildesk.library import Library  # noqa: E402
from maildesk.sender import FAILED, SENT, Result  # noqa: E402
from maildesk.templates import Template  # noqa: E402
from maildesk.ui.i18n import set_language  # noqa: E402
from maildesk.ui.main_window import MainWindow  # noqa: E402
from maildesk.ui.theme import style_sheet  # noqa: E402

OUT = ROOT / "docs" / "screenshots"


class _Memory(KeyringBackend):
    priority = 1
    items: dict = {}

    def set_password(self, s, u, p):
        self.items[(s, u)] = p

    def get_password(self, s, u):
        return self.items.get((s, u))

    def delete_password(self, s, u):
        self.items.pop((s, u), None)


BODY = ("<p>Dear {first_name},</p><p>Our <b>winter offer</b> is here: 20% off all office supplies until the end "
        "of the month for <b>{company}</b>.</p><ul><li>Free delivery inside Amman</li><li>Invoices sent the same day"
        "</li></ul><p>Reply to this e-mail to order.</p><p>Best regards,<br>Blue Harbor Supplies</p>")
BODY_AR = ("<p dir='rtl'>مرحباً {first_name}،</p><p dir='rtl'>يسعدنا أن نقدم لشركة <b>{company}</b> خصماً "
           "<b>20%</b> على جميع اللوازم المكتبية حتى نهاية الشهر.</p><p dir='rtl'>مع التحية،<br>شركة الميناء الأزرق</p>")


def demo(root: Path) -> Library:
    lib = Library(root)
    lib.accounts.save(Account(email="sales@blueharbor.example", from_name="Blue Harbor Supplies",
                              host="smtp.gmail.com", port=465, security="ssl"), password="demo")
    people = [
        ("Lina Haddad", "lina@cedarlogistics.example", "Cedar Logistics", "Amman"),
        ("Omar Khalil", "omar@sunrisedental.example", "Sunrise Dental", "Irbid"),
        ("Sara Nasser", "sara@olivetree.example", "Olive Tree Cafe", "Madaba"),
        ("Yousef Ali", "yousef@desertbuild.example", "Desert Build", "Zarqa"),
        ("Rana Saleh", "rana@pinkpetals.example", "Pink Petals", "Amman"),
        ("Kareem Odeh", "kareem@northwind.example", "Northwind Travel", "Aqaba"),
        ("Dana Fares", "dana@brightminds.example", "Bright Minds Academy", "Salt"),
        ("Tariq Mansour", "tariq@greenline.example", "Greenline Pharmacy", "Amman"),
    ]
    customers = ContactList("Customers", [Contact(e, n, {"company": c, "city": city}) for n, e, c, city in people])
    lib.contacts.save(customers)
    lib.contacts.save(ContactList("Suppliers", [Contact("orders@paperhouse.example", "Paper House")]))
    lib.contacts.save(ContactList("Staff", [Contact(f"staff{i}@blueharbor.example", f"Staff {i}") for i in range(14)]))
    lib.templates.save(Template("Winter offer", "A winter offer for {company}", BODY))
    lib.templates.save(Template("Payment reminder", "Invoice reminder for {company}", "<p>Dear {name},</p>"))
    lib.templates.save(Template("عرض الشتاء", "عرض خاص لشركة {company}", BODY_AR))
    lib.templates.save(Template("Staff meeting", "Monday meeting at 10:00", "<p>Hi {first_name|team},</p>"))

    send = lib.history.start(subject="A winter offer for {company}", body_html=BODY, attachments=[],
                             list_name="Customers", template_name="Winter offer", total=len(customers.contacts))
    for i, person in enumerate(customers.contacts):
        bad = i == 5
        lib.history.record(send, Result(person, FAILED if bad else SENT,
                                        "550 5.1.1 The e-mail account that you tried to reach does not exist." if bad else ""))
    other = lib.history.start(subject="Monday meeting at 10:00", body_html="<p>x</p>", attachments=[],
                              list_name="Staff", template_name="Staff meeting", total=14)
    for person in lib.contacts.all()[1].contacts:
        lib.history.record(other, Result(person, SENT))
    return lib


def shoot(app: QApplication, lib: Library, language: str, theme: str, pages: dict[int, str]) -> None:
    lib.settings.language, lib.settings.theme = language, theme
    set_language(language)
    from PySide6.QtCore import Qt

    app.setLayoutDirection(Qt.LayoutDirection.RightToLeft if language == "ar" else Qt.LayoutDirection.LeftToRight)
    app.setStyleSheet(style_sheet(theme))
    window = MainWindow(lib)
    window.resize(1280, 820)
    window.show()
    for index, name in pages.items():
        window.show_page(index)
        if index == 0:
            page = window.compose
            wanted = "Winter offer" if language == "en" else "عرض الشتاء"
            page.use_template(next(x.id for x in lib.templates.all() if x.name == wanted))
            page.list_box.setCurrentIndex(page.list_box.findText("Customers", Qt.MatchFlag.MatchStartsWith))
        if index == 2:
            window.contacts.refresh(next(x.id for x in lib.contacts.all() if x.name == "Customers"))
        for _ in range(3):
            app.processEvents()
        window.grab().save(str(OUT / f"{name}.png"))
    window.hide()


def main() -> None:
    keyring.set_keyring(_Memory())
    app = QApplication.instance() or QApplication([])
    app.setFont(QFont("Segoe UI", 10))
    OUT.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory() as tmp:
        lib = demo(Path(tmp))
        shoot(app, lib, "en", "light", {0: "compose", 1: "templates", 2: "contacts", 3: "history", 4: "settings"})
        shoot(app, lib, "ar", "dark", {0: "compose-arabic-dark"})
        lib.close()
    print("saved to", OUT)


if __name__ == "__main__":
    main()
