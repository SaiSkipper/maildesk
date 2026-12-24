# MailDesk

[![tests](https://github.com/SaiSkipper/maildesk/actions/workflows/tests.yml/badge.svg)](https://github.com/SaiSkipper/maildesk/actions/workflows/tests.yml)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-blue)

**Send one e-mail to many people, with each person getting their own personal copy, from your own Gmail or Outlook account.**

Offices send the same message over and over: a monthly offer to customers, a notice to staff, a payment
reminder to clients. Doing it by hand means copying, pasting and changing the name dozens of times.
Putting everyone in one e-mail shows every address to everyone. MailDesk writes the message once, puts
each person's name and details into their own copy, and sends the copies at a safe pace.

![Compose a message](docs/screenshots/compose.png)

## What it does

- **Personal copies.** Each person gets their own e-mail, so nobody sees the other addresses.
- **Fields from your list.** Write `{first_name}`, `{company}` or any column from your Excel file, and each copy
  gets that person's value. `{name|there}` gives a fallback when someone has no name.
- **Templates.** Save the messages you send often (subject, formatted body and attachments) and load them in one click.
- **Contact lists.** Import Excel or CSV files (English or Arabic headers), or paste addresses. Repeated addresses
  are dropped and invalid ones are listed by row, so you know what to fix.
- **Preview and test.** See exactly what each person will get, and send a test copy to yourself first.
- **Safe pace.** A short wait between e-mails and a daily cap keep your account from being flagged as spam.
- **History.** Who got each message and why any failed. Send again to only those who didn't get it
  (their names and fields come along, even after the computer went off half-way), or export to Excel.
- **Nothing odd goes out.** Before sending it says who has no value for a field, and which `{braces}` would be sent as
  written. Dates and amounts from Excel read like in a letter, and `#N/A` never reaches a customer.
- **Arabic and English**, right-to-left layout, light and dark themes.

| Templates | Contacts |
|---|---|
| ![Templates](docs/screenshots/templates.png) | ![Contacts](docs/screenshots/contacts.png) |

| History | Arabic, dark theme |
|---|---|
| ![History](docs/screenshots/history.png) | ![Arabic, dark](docs/screenshots/compose-arabic-dark.png) |

## Download for Windows

**[Download MailDesk-windows.zip](https://github.com/SaiSkipper/maildesk/releases/latest/download/MailDesk-windows.zip)**,
extract it and start `MailDesk.exe`. Python is not needed.

The program is built from this code by [GitHub Actions](.github/workflows/release.yml), but it is not signed with a
paid certificate. Windows may warn about it, and Smart App Control refuses to start it. If so, use Python as below.

## Run it

With Python 3.10 or newer, on Windows, macOS or Linux:

```powershell
git clone https://github.com/SaiSkipper/maildesk.git
cd maildesk
python -m venv .venv
.venv\Scripts\python -m pip install -e .
.venv\Scripts\python -m maildesk
```

On macOS and Linux, write `.venv/bin/python` instead of `.venv\Scripts\python`.

## Connect your account

MailDesk sends through your own mail account, so replies come back to you.

- **Gmail:** turn on 2-Step Verification, then create an app password at
  [myaccount.google.com/apppasswords](https://myaccount.google.com/apppasswords) and paste it in Settings.
  Your normal Gmail password will not work.
- **Outlook / Microsoft 365, Yahoo, Zoho:** choose the provider and use an app password. Some Microsoft 365
  organisations turn off SMTP sending; your IT admin can tell you.
- **Your company's own mail server:** choose *Other* and enter the server, port and SSL or STARTTLS.

Press **Test connection** to check before you send.

## Security

- **The password stays in your system's credential store** (Windows Credential Manager), never in a file, and is only
  sent to the mail server you chose.
- **Always encrypted.** Connections use SSL or STARTTLS with the server's certificate checked. Sending without
  encryption is refused unless the server is on your own computer.
- **A contact's data can't change the e-mail.** Values are HTML-escaped in the body, line breaks are removed from
  names and subjects, so nobody can add hidden recipients or headers through a spreadsheet.
- **Names are shown as plain text** in the app, so a name in an imported file can't load images or change the layout.
- **Excel files are read safely** (`defusedxml`, size and row limits), and the history export stores every cell as
  text, so nothing in it can run as a formula.
- **No tracking.** No open or click tracking, no analytics, nothing sent anywhere but your mail server.

Your data is kept in `%APPDATA%\MailDesk` (templates, contact lists, settings and a send history in SQLite).

## Tests

```powershell
.venv\Scripts\python -m pip install -e ".[dev]"
.venv\Scripts\python -m pytest
```

The tests send real e-mails to a mail server that runs inside the test on your own computer
([aiosmtpd](https://github.com/aio-libs/aiosmtpd)), so nothing leaves the machine. They cover personal fields,
attachments with Arabic names, a refused address, a wrong password, the daily limit, the stop button,
reconnecting, header injection, imports, the history export, and the full window in English and Arabic.

## How it's built

| Part | File |
|---|---|
| Fields like `{name}` and fallbacks | `src/maildesk/render.py` |
| Importing and checking contacts | `src/maildesk/contacts.py` |
| Building each e-mail | `src/maildesk/compose.py` |
| Sending, pacing and errors | `src/maildesk/sender.py` |
| Account and password storage | `src/maildesk/account.py` |
| Send history and Excel export | `src/maildesk/history.py` |
| Interface (PySide6) | `src/maildesk/ui/` |

Python, PySide6 (Qt), smtplib, keyring, openpyxl, email-validator, SQLite.

The screenshots come from `scripts/screenshots.py`, which uses made-up companies.

## License

MIT
