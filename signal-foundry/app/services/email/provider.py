import base64
import smtplib
import ssl
import sys
from dataclasses import dataclass
from email.message import EmailMessage
from email.utils import formataddr, make_msgid
from typing import Protocol
from urllib.parse import quote

import httpx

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


class GraphProvider:
    """Microsoft 365 application Mail.Send over HTTPS; accepted is not inbox delivery."""

    def __init__(self, settings: Settings) -> None:
        self.settings = settings

    def send(self, message: Message) -> Receipt:
        s = self.settings
        if not all(
            (s.graph_tenant_id, s.graph_client_id, s.graph_client_secret, s.smtp_from_email)
        ):
            raise ValueError(
                "GRAPH_TENANT_ID, GRAPH_CLIENT_ID, GRAPH_CLIENT_SECRET and SMTP_FROM_EMAIL are required"
            )
        email = EmailMessage()
        email["To"] = message.to
        email["From"] = formataddr((s.smtp_from_name, s.smtp_from_email))
        email["Subject"] = message.subject
        email["Message-ID"] = make_msgid(domain=s.smtp_from_email.rsplit("@", 1)[-1])
        if message.unsubscribe_url:
            email["List-Unsubscribe"] = f"<{message.unsubscribe_url}>"
            email["List-Unsubscribe-Post"] = "List-Unsubscribe=One-Click"
        email.set_content(message.text)
        if message.html:
            email.add_alternative(message.html, subtype="html")
        with httpx.Client(timeout=30) as client:
            token = client.post(
                f"https://login.microsoftonline.com/{quote(s.graph_tenant_id, safe='')}/oauth2/v2.0/token",
                data={
                    "client_id": s.graph_client_id,
                    "client_secret": s.graph_client_secret,
                    "scope": "https://graph.microsoft.com/.default",
                    "grant_type": "client_credentials",
                },
            )
            token.raise_for_status()
            response = client.post(
                f"https://graph.microsoft.com/v1.0/users/{quote(s.smtp_from_email, safe='')}/sendMail",
                headers={
                    "Authorization": "Bearer " + token.json()["access_token"],
                    "Content-Type": "text/plain",
                },
                content=base64.b64encode(email.as_bytes()),
            )
            if response.status_code != 202:
                response.raise_for_status()
                raise ValueError("Provider did not acknowledge acceptance")
        return Receipt(True, str(email["Message-ID"]))


def provider(settings: Settings):
    return GraphProvider(settings) if settings.email_provider == "graph" else SMTPProvider(settings)


def reserved_address(address: str) -> bool:
    domain = address.rsplit("@", 1)[-1].lower()
    return domain in {"example.com", "example.org", "example.net"} or domain.endswith(
        (".test", ".example", ".invalid")
    )


def transmit_internal_test(message: Message, settings: Settings) -> Receipt:
    # Explicit admin-only operation: fixed internal recipient, independent of the cold-send switch.
    recipient = settings.outreach_test_email or settings.smtp_from_email
    if (
        not recipient
        or message.to != recipient
        or reserved_address(recipient)
        or settings.email_provider not in {"smtp", "graph"}
    ):
        raise ValueError("A live provider and configured internal test address are required")
    return provider(settings).send(message)


def can_transmit(settings: Settings, kind: str) -> bool:
    return (
        settings.send_enabled
        and settings.email_provider in {"smtp", "graph"}
        and (kind != "customer" or settings.customer_digest_send_enabled)
    )


def deliver(message: Message, settings: Settings, kind: str) -> Receipt:
    # Central gate covers all paths, including previews and admin notifications.
    if not can_transmit(settings, kind):
        return ConsoleProvider().send(message)
    if reserved_address(message.to):
        return ConsoleProvider().send(message)
    return provider(settings).send(message)
