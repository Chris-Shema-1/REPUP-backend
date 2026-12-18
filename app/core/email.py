import asyncio
import logging
import smtplib
from abc import ABC, abstractmethod
from email.mime.text import MIMEText

from app.core.config import settings

logger = logging.getLogger("app.email")


class EmailSender(ABC):
    @abstractmethod
    async def send(self, to: str, subject: str, body_text: str) -> None: ...


class ConsoleEmailSender(EmailSender):
    async def send(self, to: str, subject: str, body_text: str) -> None:
        logger.info("Email to=%s subject=%r body=%r", to, subject, body_text)


class SmtpEmailSender(EmailSender):
    async def send(self, to: str, subject: str, body_text: str) -> None:
        await asyncio.to_thread(self._send_sync, to, subject, body_text)

    def _send_sync(self, to: str, subject: str, body_text: str) -> None:
        message = MIMEText(body_text)
        message["Subject"] = subject
        message["From"] = settings.EMAIL_FROM
        message["To"] = to

        with smtplib.SMTP(settings.SMTP_HOST, settings.SMTP_PORT, timeout=10) as client:
            if settings.SMTP_USE_TLS:
                client.starttls()
            if settings.SMTP_USERNAME and settings.SMTP_PASSWORD:
                client.login(settings.SMTP_USERNAME, settings.SMTP_PASSWORD)
            client.sendmail(settings.EMAIL_FROM, [to], message.as_string())


def get_email_sender() -> EmailSender:
    if settings.EMAIL_PROVIDER == "smtp":
        return SmtpEmailSender()
    return ConsoleEmailSender()
