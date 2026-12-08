"""Email sender interface + Mailpit/aiosmtplib implementation.

Spec 3A rule 3: wrap every third-party piece behind our own small interface.
"""

import logging
from typing import Protocol

logger = logging.getLogger(__name__)


class MailSender(Protocol):
    """Interface for sending emails (spec 3A rule 3)."""

    async def send(self, to: str, subject: str, body: str) -> bool:
        """Send an email. Returns True on success."""
        ...


class MailpitSender:
    """Development email sender using Mailpit (localhost SMTP)."""

    def __init__(self, host: str = "localhost", port: int = 1025) -> None:
        self.host = host
        self.port = port

    async def send(self, to: str, subject: str, body: str) -> bool:
        """Send email via Mailpit SMTP."""
        try:
            from email.message import EmailMessage

            import aiosmtplib

            message = EmailMessage()
            message["From"] = "CyberShield <noreply@cybershield.local>"
            message["To"] = to
            message["Subject"] = subject
            message.set_content(body)

            await aiosmtplib.send(
                message,
                hostname=self.host,
                port=self.port,
            )
            logger.info("Email sent to %s via Mailpit", to)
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
    """Factory: return the appropriate sender based on config."""
    from app.core.config import get_settings

    settings = get_settings()
    if settings.debug:
        return MailpitSender(host=settings.smtp_host, port=settings.smtp_port)
    # Production: use real SMTP (implemented in M16)
    return StubSender()
