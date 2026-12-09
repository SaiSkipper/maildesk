# MailDesk: design

## Why

Office staff often send the same e-mail to many people: an offer to customers,
a notice to staff, a reminder to suppliers. Doing it by hand means copy, paste,
change the name, send, again and again. Putting everyone in one e-mail exposes
every address to everyone. MailDesk sends one personal copy to each person,
from the user's own Gmail or Outlook account, and keeps the messages they reuse
as templates.

## Goals

- Write a message once and send a personal copy to each person on a list.
- Save many templates (subject, body, attachments) and reuse them.
- Fill `{name}`, `{company}` or any column from the contact list into each copy.
- Keep contact lists; import them from Excel or CSV, drop duplicates, flag bad addresses.
- Preview each copy and send a test to yourself before the real send.
- Keep a history of every send: who got it, who failed and why; resend to the failed only; export to Excel.
- Look like a finished product: sidebar, light and dark theme, English and Arabic (right to left).

## Non-goals

- Not a marketing platform: no tracking pixels, no open or click counting, no unsubscribe pages.
- No scheduling for later in v1 (the app would have to stay open).
- No own mail server: it sends through the user's account.

## Anti-goals

- Storing the password in a file, or sending it anywhere but the user's mail server.
- Getting the user's account flagged as spam: sends are paced and capped per day.
- Letting a contact's data change the e-mail's headers or inject HTML.

## Approaches considered

1. **Desktop app (PySide6) — chosen.** The password stays on the user's PC in
   Windows Credential Manager. Looks like a real product.
2. Web app (Streamlit, free hosting). Easy to show, but the user would hand their
   mail password to a website, and free hosts often block outgoing mail ports.
3. Tkinter desktop app. Same safety as 1, but looks dated next to PySide6.

## How it works

- Core package with no GUI code, fully tested: `store` (JSON files in the user's
  app-data folder, atomic writes), `templates`, `contacts` (import, validate,
  dedupe), `render` (placeholders, values HTML-escaped), `compose` (builds the
  `EmailMessage`: HTML with a plain-text copy, attachments), `account` (SMTP
  settings with Gmail and Outlook presets; password in `keyring`), `sender`
  (one connection, a pause between messages, daily cap, cancel, error sorting),
  `history` (SQLite, Excel export).
- GUI: PySide6 window with pages Compose, Templates, Contacts, History, Settings.
  Sending runs in a worker thread and reports each recipient as it goes.
- Tests run against a local fake SMTP server (aiosmtpd); no real mail is sent.

## Limits (builder's calls)

- Attachments: 20 MB in total per message (Gmail's limit is 25 MB once encoded).
- Imports: 5 MB file, 10,000 rows.
- Default pause 2 s between messages; default daily cap 400 (Gmail allows ~500).
- Unknown placeholders block the send and are named, so nobody gets "Dear {nmae}".
