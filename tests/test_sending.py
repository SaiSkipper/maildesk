import smtplib

import pytest
from fake_server import PASSWORD, USER, start

from maildesk.account import Account, AccountError, AccountStore, preset_for
from maildesk.compose import Attachment, ComposeError, build_message, html_to_text, load_attachments
from maildesk.contacts import Contact
from maildesk.history import History
from maildesk.sender import FAILED, SENT, SKIPPED, Job, SendError, connect, send_all


@pytest.fixture
def server():
    controller, handler, port = start()
    yield handler, port
    controller.stop()


def local_account(port, user=USER):
    return Account(email=user, from_name="Blue Harbor", host="127.0.0.1", port=port, security="none")


PEOPLE = [
    Contact("ali@example.com", "Ali Hassan", {"code": "A1"}),
    Contact("nobody@example.com", "Ghost"),
    Contact("sara@example.com", "سارة", {"code": "S2"}),
]


def test_each_person_gets_their_own_copy(server):
    handler, port = server
    job = Job(local_account(port), PASSWORD, PEOPLE, "Offer for {first_name}",
              "<p>Hi {name}, code <b>{code|none}</b></p>", [Attachment("عرض.pdf", b"%PDF-1.4 test")], pause=0)
    seen = []
    results = send_all(job, on_result=lambda i, r: seen.append((i, r.status)))

    assert [r.status for r in results] == [SENT, FAILED, SENT]
    assert seen == [(0, SENT), (1, FAILED), (2, SENT)]
    assert "550" in results[1].error

    assert [to for to, _ in handler.messages] == [["ali@example.com"], ["sara@example.com"]]
    first = handler.messages[0][1]
    assert first["Subject"] == "Offer for Ali"
    assert first["To"] == "Ali Hassan <ali@example.com>"
    assert "Bcc" not in first and "Cc" not in first
    html = first.get_body(("html",)).get_content()
    assert "<b>A1</b>" in html
    assert "Hi Ali Hassan, code A1" in first.get_body(("plain",)).get_content()
    names = [part.get_filename() for part in first.iter_attachments()]
    assert names == ["عرض.pdf"]
    assert handler.messages[1][1]["Subject"] == "Offer for سارة"


def test_wrong_password_stops_before_sending(server, monkeypatch):
    handler, port = server

    def refuse(self, user, password, **kwargs):
        raise smtplib.SMTPAuthenticationError(535, b"5.7.8 Username and Password not accepted")

    monkeypatch.setattr(smtplib.SMTP, "login", refuse)
    with pytest.raises(SendError, match="refused the e-mail or app password"):
        send_all(Job(local_account(port), "wrong", PEOPLE, "s", "b", pause=0))
    assert handler.messages == []


def test_unreachable_server():
    account = Account(email=USER, host="127.0.0.1", port=1, security="none")
    with pytest.raises(SendError):
        connect(account, "x", timeout=3)


def test_stop_button_skips_the_rest(server):
    handler, port = server
    people = [Contact(f"p{i}@example.com") for i in range(5)]
    done = []
    results = send_all(Job(local_account(port), PASSWORD, people, "s", "b", pause=0),
                       on_result=lambda i, r: done.append(i), should_stop=lambda: len(done) >= 2)
    assert [r.status for r in results] == [SENT, SENT, SKIPPED, SKIPPED, SKIPPED]
    assert len(handler.messages) == 2


def test_daily_limit_from_server_stops_the_rest(server):
    handler, port = server
    handler.quota_after = 1
    people = [Contact(f"p{i}@example.com") for i in range(4)]
    results = send_all(Job(local_account(port), PASSWORD, people, "s", "b", pause=0))
    assert [r.status for r in results] == [SENT, FAILED, SKIPPED, SKIPPED]
    assert "limit" in results[2].error


def test_pause_between_messages_and_not_after_last(server):
    _, port = server
    waits = []
    send_all(Job(local_account(port), PASSWORD, PEOPLE[:2], "s", "b", pause=1.0), sleep=waits.append)
    assert sum(waits) == pytest.approx(1.0)


def test_reconnects_once_if_the_server_drops():
    class Flaky:
        def __init__(self, fail):
            self.fail = fail

        def send_message(self, msg):
            if self.fail:
                raise smtplib.SMTPServerDisconnected("gone")

        def quit(self):
            pass

    servers = [Flaky(True), Flaky(False)]
    results = send_all(Job(Account(email=USER), "p", PEOPLE[:1], "s", "b", pause=0),
                       connector=lambda a, p: servers.pop(0))
    assert results[0].status == SENT


def test_message_headers_cannot_be_injected():
    evil = Contact("ali@example.com", "Ali\r\nBcc: victim@example.com")
    msg = build_message(from_name="Me\nX-Evil: 1", from_email=USER, to=evil,
                        subject="Hi {name}", body_html="<p>{name}</p>", attachments=[])
    headers = msg.as_bytes().split(b"\r\n\r\n", 1)[0]
    assert b"\nBcc:" not in headers and b"\nX-Evil" not in headers
    assert msg["To"] == '"Ali Bcc: victim@example.com" <ali@example.com>'


def test_plain_text_copy():
    text = html_to_text('<html><head><style>p {color:red}</style></head><body><p>Hello</p>'
                        '<ul><li>One</li></ul><p><a href="https://example.com">Site</a></p></body></html>')
    assert text == "Hello\n\n- One\n\nSite (https://example.com)\n"


def test_attachment_limits(tmp_path):
    small = tmp_path / "a.txt"
    small.write_bytes(b"hello")
    assert load_attachments([str(small)])[0].data == b"hello"
    with pytest.raises(ComposeError, match="missing"):
        load_attachments([str(tmp_path / "gone.pdf")])
    big = tmp_path / "big.bin"
    big.write_bytes(b"0" * (20 * 1024 * 1024 + 1))
    with pytest.raises(ComposeError, match="too big"):
        load_attachments([str(big)])


def test_account_rules_and_password_in_keyring(tmp_path, isolated):
    with pytest.raises(AccountError, match="only allowed"):
        Account(email=USER, host="mail.example.com", port=25, security="none").check()
    store = AccountStore(tmp_path / "account.json")
    store.save(Account(email="Me@Gmail.com", host="smtp.gmail.com", port=465), password="secret")
    assert "secret" not in (tmp_path / "account.json").read_text(encoding="utf-8")
    account = store.load()
    assert store.password(account) == "secret"
    store.save(Account(email="other@gmail.com", host="smtp.gmail.com", port=465), password="two")
    assert ("MailDesk", "Me@gmail.com") not in isolated.items
    assert preset_for("x@hotmail.com") == "Outlook / Microsoft 365"


def test_history_records_and_exports(tmp_path):
    from io import BytesIO

    from openpyxl import load_workbook

    from maildesk.sender import Result

    history = History(tmp_path / "history.db")
    send_id = history.start(subject="Hi", body_html="<p>x</p>", attachments=[], list_name="Staff",
                            template_name="", total=3)
    history.record(send_id, Result(Contact("a@example.com"), SENT))
    history.record(send_id, Result(Contact("=HYPERLINK(\"http://x\")@example.com", "=1+1"), FAILED, "550"))
    history.record(send_id, Result(Contact("c@example.com", fields={"k": "v"}), SKIPPED, "Stopped"))

    summary = history.sends()[0]
    assert (summary.total, summary.sent, summary.failed, summary.skipped) == (3, 1, 1, 1)
    assert [c.email for c in history.not_delivered(send_id)][1] == "c@example.com"
    assert history.not_delivered(send_id)[1].fields == {"k": "v"}
    assert history.sent_today() == 1

    sheet = load_workbook(BytesIO(history.to_excel(send_id))).active
    assert sheet["D3"].value == "=1+1" and sheet["D3"].data_type == "s"
    history.delete(send_id)
    assert history.sends() == [] and history.deliveries(send_id) == []
    history.close()


def test_one_odd_address_does_not_stop_the_rest():
    class Picky:
        def __init__(self):
            self.sent = []

        def send_message(self, msg):
            if "müller" in msg["To"]:
                raise smtplib.SMTPNotSupportedError("SMTPUTF8 not supported")
            if "odd" in msg["To"]:
                raise ValueError("odd header")
            self.sent.append(msg["To"])

        def quit(self):
            pass

    server = Picky()
    people = [Contact("müller@example.com"), Contact("odd@example.com"), Contact("ali@example.com")]
    results = send_all(Job(Account(email=USER), "p", people, "s", "b", pause=0), connector=lambda a, p: server)
    assert [r.status for r in results] == [FAILED, FAILED, SENT] and server.sent == ["ali@example.com"]


def test_saved_mails_and_archives_can_be_attached():
    files = [Attachment("old.eml", b"Subject: x\r\n\r\nhi"), Attachment("a.tar.gz", b"\x1f\x8b")]
    msg = build_message(from_name="", from_email=USER, to=Contact("a@example.com"), subject="s", body_html="<p>b</p>",
                        attachments=files)
    parts = list(msg.iter_attachments())
    assert [p.get_content_type() for p in parts] == ["application/octet-stream"] * 2
    assert parts[0].get_content() == files[0].data


def test_a_send_that_was_cut_short_can_be_finished(tmp_path):
    from maildesk.sender import Result

    path = tmp_path / "history.db"
    history = History(path)
    send_id = history.start(subject="Hi", body_html="x", attachments=[], list_name="", template_name="", total=3,
                            people=PEOPLE)
    history.record(send_id, Result(PEOPLE[0], SENT))
    history.close()  # the computer went off here

    history = History(path)
    assert history.not_delivered(send_id) == PEOPLE[1:]
    summary = history.sends()[0]
    assert (summary.sent, summary.failed, summary.skipped) == (1, 0, 2)
    history.close()
