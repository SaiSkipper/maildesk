import io
from datetime import datetime

import pytest
from openpyxl import Workbook

from maildesk.contacts import (
    Contact,
    ContactImportError,
    ContactList,
    ContactStore,
    check_email,
    contacts_from_rows,
    contacts_from_text,
    read_table,
)
from maildesk.render import fill


def test_check_email():
    assert check_email(" Ali@Example.com ") == "Ali@example.com"
    assert check_email("<sara@example.org>") == "sara@example.org"
    for bad in ("", "ali", "ali@", "@x.com", "a b@x.com", "x" * 250 + "@x.com"):
        assert check_email(bad) is None


def test_csv_with_header_keeps_other_columns_as_fields():
    data = b"Name,Email,Company\nAli Hassan,ali@example.com,Blue Ltd\nSara,sara@example.com,\n"
    result = contacts_from_rows(read_table("people.csv", data))
    assert [c.email for c in result.contacts] == ["ali@example.com", "sara@example.com"]
    assert result.contacts[0].name == "Ali Hassan"
    assert result.contacts[0].fields == {"company": "Blue Ltd"}
    assert result.contacts[0].values()["first_name"] == "Ali"
    assert "company" in result.columns


def test_arabic_headers_and_semicolons():
    data = "الاسم;البريد الإلكتروني;المدينة\nسارة;sara@example.com;مادبا\n".encode()
    result = contacts_from_rows(read_table("x.csv", data))
    assert result.contacts[0].name == "سارة"
    assert result.contacts[0].fields == {"المدينة": "مادبا"}


def test_windows_arabic_encoding():
    data = "name,email\nسارة,sara@example.com\n".encode("cp1256")
    result = contacts_from_rows(read_table("x.csv", data))
    assert result.contacts[0].name == "سارة"


def test_no_header_finds_the_address_column():
    data = b"Ali,ali@example.com\nSara,sara@example.com\n"
    result = contacts_from_rows(read_table("x.csv", data))
    assert len(result.contacts) == 2
    assert result.contacts[0].fields == {"column_1": "Ali"}


def test_duplicates_and_bad_rows_are_counted_with_row_numbers():
    data = b"email\nali@example.com\nALI@example.com\nnot-an-email\n\nsara@example.com\n"
    result = contacts_from_rows(read_table("x.csv", data))
    assert [c.email for c in result.contacts] == ["ali@example.com", "sara@example.com"]
    assert result.duplicates == 1
    assert result.invalid == [(4, "not-an-email")]


def test_excel_import():
    book = Workbook()
    sheet = book.active
    sheet.append(["Full Name", "E-mail", "Amount"])
    sheet.append(["Omar", "omar@example.com", 12.5])
    out = io.BytesIO()
    book.save(out)
    result = contacts_from_rows(read_table("people.xlsx", out.getvalue()))
    assert result.contacts[0].name == "Omar"
    assert result.contacts[0].fields == {"amount": "12.5"}


def test_bad_files_give_clear_errors():
    with pytest.raises(ContactImportError, match="too big"):
        read_table("x.csv", b"a" * (5 * 1024 * 1024 + 1))
    with pytest.raises(ContactImportError, match="Excel"):
        read_table("x.xlsx", b"PK\x03\x04 not really a zip")
    with pytest.raises(ContactImportError, match="No column"):
        contacts_from_rows([["name"], ["Ali"]])
    with pytest.raises(ContactImportError, match="Use an Excel"):
        read_table("x.pdf", b"%PDF")


def test_pasted_addresses():
    text = "Ali <ali@example.com>, sara@example.com; bad@\nsara@example.com"
    result = contacts_from_text(text)
    assert [(c.name, c.email) for c in result.contacts] == [("Ali", "ali@example.com"), ("", "sara@example.com")]
    assert result.duplicates == 1
    assert len(result.invalid) == 1


def test_list_add_skips_addresses_already_there():
    lst = ContactList("Customers", [Contact("ali@example.com")])
    added, dupes = lst.add([Contact("ALI@example.com"), Contact("sara@example.com")])
    assert (added, dupes) == (1, 1)
    assert lst.columns()[:3] == ["name", "first_name", "email"]


def test_store_round_trip_and_unique_names(tmp_path):
    store = ContactStore(tmp_path / "contacts.json")
    saved = store.save(ContactList("Staff", [Contact("a@example.com", "A", {"team": "HR"})]))
    again = ContactStore(tmp_path / "contacts.json")
    assert again.get(saved.id).contacts[0].fields == {"team": "HR"}
    with pytest.raises(ValueError, match="already"):
        again.save(ContactList("staff"))
    again.delete(saved.id)
    assert ContactStore(tmp_path / "contacts.json").all() == []


def workbook(*sheets):
    book = Workbook()
    book.remove(book.active)
    for i, rows in enumerate(sheets):
        sheet = book.create_sheet(f"S{i}")
        for row in rows:
            sheet.append(row)
    out = io.BytesIO()
    book.save(out)
    return out.getvalue()


def test_excel_values_read_like_a_letter():
    data = workbook([["E-mail", "Due", "Meeting", "Amount (JOD)", "Visits", "Code"],
                     ["a@example.com", datetime(2026, 12, 5), datetime(2026, 12, 5, 14, 30), 39.989999999999995, 5.0, "#N/A"]])
    person = contacts_from_rows(read_table("x.xlsx", data)).contacts[0]
    assert person.fields == {"due": "2026-12-05", "meeting": "2026-12-05 14:30", "amount_jod": "39.99", "visits": "5"}
    assert fill("{Amount JOD} {amount_jod}", person.values(), as_html=False) == "39.99 39.99"


def test_people_on_the_second_sheet_and_a_title_above_the_names():
    data = workbook([["Read me first"]], [["Customers 2026"], [], ["Name", "E-mail"], ["Ali", "ali@example.com"], [None, "bad"]])
    result = contacts_from_rows(read_table("x.xlsx", data))
    assert [(c.name, c.email) for c in result.contacts] == [("Ali", "ali@example.com")]
    assert result.invalid == [(5, "bad")]  # the row number Excel shows


def test_two_columns_with_one_name_are_both_kept():
    result = contacts_from_rows([["Email", "Phone", "Phone"], ["a@example.com", "1", "2"]])
    assert result.contacts[0].fields == {"phone": "1", "phone_2": "2"}


def test_csv_separators_and_unicode_text():
    text = "Name;Note;Email\nO'Neil;'a, b';a@example.com\nSara;c, d;b@example.com\n"
    result = contacts_from_rows(read_table("x.csv", text.encode()))
    assert result.contacts[0].fields == {"note": "'a, b'"} and result.contacts[1].fields == {"note": "c, d"}
    result = contacts_from_rows(read_table("x.txt", "الاسم\tEmail\nسارة\ta@example.com\n".encode("utf-16")))
    assert result.contacts[0].name == "سارة"
