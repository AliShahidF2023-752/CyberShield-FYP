"""Email sender interface + Mailpit/aiosmtplib implementation.

Spec 3A rule 3: wrap every third-party piece behind our own small interface.
"""

import logging
import socket
from typing import Protocol

logger = logging.getLogger(__name__)


class MailSender(Protocol):
    """Interface for sending emails (spec 3A rule 3)."""

    async def send(self, to: str, subject: str, body: str) -> bool:
        """Send an email. Returns True on success."""
        ...


class MailpitSender:
    """Development email sender using Mailpit (localhost SMTP)."""

    def __init__(
        self,
        host: str = "localhost",
        port: int = 1025,
        username: str | None = None,
        password: str | None = None,
        use_tls: bool = False,
        start_tls: bool = False,
        sender: str = "CyberShield <noreply@cybershield.local>",
    ) -> None:
        self.host = host
        self.port = port
        # Treat empty env values (SMTP_USER=, SMTP_PASSWORD=) as "no auth".
        # Mailpit has no SMTP AUTH; passing empty credentials makes aiosmtplib
        # attempt AUTH and fail the delivery.
        self.username = username or None
        self.password = password or None
        self.use_tls = use_tls
        self.start_tls = start_tls
        self.sender = sender

    async def send(self, to: str, subject: str, body: str) -> bool:
        """Send email via Mailpit SMTP."""
        try:
            from email.message import EmailMessage

            import aiosmtplib

            message = EmailMessage()
            message["From"] = self.sender
            message["To"] = to
            message["Subject"] = subject
            message.set_content(body)

            send_kwargs: dict[str, object] = {}
            if self.username:
                send_kwargs["username"] = self.username
            if self.password:
                send_kwargs["password"] = self.password

            await aiosmtplib.send(
                message,
                hostname=self.host,
                port=self.port,
                # Do not let aiosmtplib call socket.getfqdn() for EHLO: on
                # laptops with unreachable reverse DNS that blocks for ~35 s
                # per email. The bare hostname resolves locally and is fast.
                local_hostname=socket.gethostname() or "localhost",
                use_tls=self.use_tls,
                start_tls=self.start_tls,
                **send_kwargs,
            )
            logger.info("Email sent to %s via SMTP", to)
            return True
        except Exception as e:
            logger.error("Failed to send email to %s: %s", to, e)
            return False


class StubSender:
    """Stub sender for testing — logs instead of sending."""

    def __init__(self) -> None:
        self.sent: list[dict[str, str]] = []

    async def send(self, to: str, subject: str, body: str) -> bool:
        """Record the email instead of sending."""
        self.sent.append({"to": to, "subject": subject, "body": body})
        logger.info("Stub email to %s: %s", to, subject)
        return True


def get_mail_sender() -> MailSender:
    """Factory: return the configured SMTP sender.

    Local development points at Mailpit by default. Production must provide
    real SMTP settings; connection failures are returned as ``False`` instead
    of being reported as successful stub deliveries.
    """
    from app.core.config import get_settings

    settings = get_settings()
    return MailpitSender(
        host=settings.smtp_host,
        port=settings.smtp_port,
        username=settings.smtp_user,
        password=settings.smtp_password,
        use_tls=settings.smtp_use_tls,
        start_tls=settings.smtp_start_tls,
        sender=settings.smtp_from,
    )
