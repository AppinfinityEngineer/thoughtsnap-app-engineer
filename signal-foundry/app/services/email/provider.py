import smtplib
import ssl
import sys
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from typing import Protocol

from app.config import Settings


@dataclass
class Message:
    to: str
    subject: str
    text: str
    html: str | None = None
    unsubscribe_url: str | None = None


@dataclass
class Receipt:
    transmitted: bool
    message_id: str | None = None


class Provider(Protocol):
    def send(self, message: Message) -> Receipt: ...


class ConsoleProvider:
    def send(self, message: Message) -> Receipt:
        if hasattr(sys.stdout, "reconfigure"):
            sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")
        print(
            f"\n[DRY RUN / NO TRANSMISSION]\nTo: {message.to}\nSubject: {message.subject}\n\n{message.text}\n"
        )
        return Receipt(False)


class SMTPProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send(self, message: Message) -> Receipt:
        s = self.settings
        if not s.smtp_host or not s.smtp_from_email:
            raise ValueError("SMTP_HOST and SMTP_FROM_EMAIL are required")
        email = EmailMessage()
        email["To"] = message.to
        email["From"] = formataddr((s.smtp_from_name, s.smtp_from_email))
        email["Subject"] = message.subject
        email["Message-ID"] = make_msgid(domain=s.smtp_from_email.split("@")[-1])
        if message.unsubscribe_url:
            email["List-Unsubscribe"] = f"<{message.unsubscribe_url}>"
            email["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        email.set_content(message.text)
        if message.html:
            email.add_alternative(message.html, subtype="html")
        smtp_class = smtplib.SMTP_SSL if s.smtp_security == "ssl" else smtplib.SMTP
        with smtp_class(s.smtp_host, s.smtp_port, timeout=30) as smtp:
            if s.smtp_security == "starttls":
                smtp.starttls(context=ssl.create_default_context())
            if s.smtp_username:
                smtp.login(s.smtp_username, s.smtp_password)
            smtp.send_message(email)
        return Receipt(True, str(email["Message-ID"]))


def can_transmit(settings: Settings, kind: str) -> bool:
    return (
        settings.send_enabled
        and settings.email_provider == "smtp"
        and (kind != "customer" or settings.customer_digest_send_enabled)
    )


def deliver(message: Message, settings: Settings, kind: str) -> Receipt:
    # Central gate covers all paths, including previews and admin notifications.
    if not can_transmit(settings, kind):
        return ConsoleProvider().send(message)
    domain = message.to.rsplit("@", 1)[-1].lower()
    if domain in {"example.com", "example.org", "example.net"} or domain.endswith(
        (".test", ".example", ".invalid")
    ):
        return ConsoleProvider().send(message)
    return SMTPProvider(settings).send(message)
