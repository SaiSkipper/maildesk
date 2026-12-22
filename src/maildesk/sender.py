"""Send the personal copies over one secure connection, at a steady pace."""

from __future__ import annotations

import smtplib
import socket
import ssl
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from .account import Account
from .compose import Attachment, build_message
from .contacts import Contact

SENT, FAILED, SKIPPED = "sent", "failed", "skipped"


class SendError(Exception):
    """A problem that stops the whole send (wrong password, no connection, daily limit)."""


@dataclass
class Result:
    contact: Contact
    status: str
    error: str = ""


@dataclass
class Job:
    account: Account
    password: str
    recipients: list[Contact]
    subject: str
    body_html: str
    attachments: list[Attachment] = field(default_factory=list)
    pause: float = 2.0


def connect(account: Account, password: str, timeout: float = 30) -> smtplib.SMTP:
    """Log in to the mail server. Certificates are always checked."""
    context = ssl.create_default_context()
    try:
        if account.security == "ssl":
            server: smtplib.SMTP = smtplib.SMTP_SSL(account.host, account.port, timeout=timeout, context=context)
        else:
            server = smtplib.SMTP(account.host, account.port, timeout=timeout)
            if account.security == "starttls":
                server.starttls(context=context)
        server.login(account.login, password)
        return server
    except smtplib.SMTPAuthenticationError as exc:
        raise SendError("The server refused the e-mail or app password. Check them in Settings.") from exc
    except smtplib.SMTPNotSupportedError as exc:
        raise SendError("This server does not offer a secure connection or a login on this port.") from exc
    except ssl.SSLCertVerificationError as exc:
        raise SendError("The server's security certificate could not be trusted.") from exc
    except ssl.SSLError as exc:
        raise SendError("A secure connection failed. Check the port and the SSL/STARTTLS choice.") from exc
    except socket.gaierror as exc:
        raise SendError(f'The server "{account.host}" was not found. Check its name and your internet.') from exc
    except TimeoutError as exc:
        raise SendError("The server did not answer in time.") from exc
    except (OSError, smtplib.SMTPException) as exc:
        raise SendError(f"Could not connect to the server: {exc}") from exc


def _is_quota(exc: smtplib.SMTPException) -> bool:
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        replies = [msg for _code, msg in exc.recipients.values()]
    else:
        replies = [getattr(exc, "smtp_error", b"")]
    text = " ".join(r.decode("utf-8", "replace") if isinstance(r, bytes) else str(r) for r in replies).lower()
    return any(word in text for word in ("quota", "limit exceeded", "too many", "rate limit"))


def _reason(exc: Exception) -> str:
    if isinstance(exc, smtplib.SMTPRecipientsRefused):
        for code, msg in exc.recipients.values():
            text = msg.decode("utf-8", "replace") if isinstance(msg, bytes) else str(msg)
            return f"The server refused this address: {code} {' '.join(text.split())}"[:300]
        return "The server refused this address."
    if isinstance(exc, smtplib.SMTPResponseException):
        text = exc.smtp_error.decode("utf-8", "replace") if isinstance(exc.smtp_error, bytes) else str(exc.smtp_error)
        return f"{exc.smtp_code} {' '.join(text.split())}"[:300]
    return str(exc)[:300] or exc.__class__.__name__


def send_all(job: Job, *, on_result: Callable[[int, Result], None] = lambda i, r: None,
             should_stop: Callable[[], bool] = lambda: False,
             connector: Callable[[Account, str], smtplib.SMTP] = connect,
             sleep: Callable[[float], None] = time.sleep) -> list[Result]:
    """Send each person their copy. Problems with one address don't stop the rest.

    Raises SendError only if the very first login fails; a stop later on marks the rest as skipped.
    """
    server = connector(job.account, job.password)
    results: list[Result] = []
    stop_reason = ""

    def finish(index: int, result: Result) -> None:
        results.append(result)
        on_result(index, result)

    try:
        for index, contact in enumerate(job.recipients):
            if not stop_reason and should_stop():
                stop_reason = "Stopped before sending."
            if stop_reason:
                finish(index, Result(contact, SKIPPED, stop_reason))
                continue
            try:
                message = build_message(from_name=job.account.from_name, from_email=job.account.email, to=contact,
                                        subject=job.subject, body_html=job.body_html, attachments=job.attachments)
            except (ValueError, LookupError) as exc:
                finish(index, Result(contact, FAILED, _reason(exc)))
                continue
            for attempt in (1, 2):
                try:
                    server.send_message(message)
                    finish(index, Result(contact, SENT))
                    break
                except smtplib.SMTPServerDisconnected:
                    if attempt == 2:
                        stop_reason = "The server closed the connection."
                        finish(index, Result(contact, FAILED, stop_reason))
                        break
                    try:
                        server = connector(job.account, job.password)
                    except SendError as exc:
                        stop_reason = str(exc)
                        finish(index, Result(contact, FAILED, stop_reason))
                        break
                except smtplib.SMTPRecipientsRefused as exc:
                    if _is_quota(exc):
                        stop_reason = "Your account's sending limit was reached. Try the rest later."
                    finish(index, Result(contact, FAILED, _reason(exc)))
                    break
                except smtplib.SMTPResponseException as exc:
                    if _is_quota(exc):
                        stop_reason = "Your account's sending limit was reached. Try the rest later."
                    finish(index, Result(contact, FAILED, _reason(exc)))
                    break
                except smtplib.SMTPNotSupportedError:
                    finish(index, Result(contact, FAILED, "The server does not accept addresses with these letters."))
                    break
                except (smtplib.SMTPException, OSError, ValueError) as exc:  # one odd address never stops the rest
                    finish(index, Result(contact, FAILED, _reason(exc)))
                    break
            if index < len(job.recipients) - 1 and not stop_reason and job.pause > 0:
                waited = 0.0
                while waited < job.pause and not should_stop():
                    step = min(0.2, job.pause - waited)
                    sleep(step)
                    waited += step
    finally:
        try:
            server.quit()
        except (smtplib.SMTPException, OSError):
            pass
    return results
