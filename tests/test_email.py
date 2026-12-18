"""Unit tests for the pluggable email sender."""
import pytest

from app.core.config import settings
from app.core.email import ConsoleEmailSender, SmtpEmailSender, get_email_sender


def test_default_provider_is_console(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "console")
    assert isinstance(get_email_sender(), ConsoleEmailSender)


def test_smtp_provider_selected(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "smtp")
    assert isinstance(get_email_sender(), SmtpEmailSender)


@pytest.mark.asyncio
async def test_console_sender_does_not_raise():
    sender = ConsoleEmailSender()
    await sender.send("user@example.com", "Subject", "Body")
