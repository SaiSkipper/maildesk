import io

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
