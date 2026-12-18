"""Unit tests for the pluggable email sender."""
import logging
import smtplib

import pytest
from pydantic import ValidationError

from app.core.config import Settings, settings
from app.core.email import ConsoleEmailSender, SmtpEmailSender, get_email_sender


def test_default_provider_is_console(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "console")
    assert isinstance(get_email_sender(), ConsoleEmailSender)


def test_smtp_provider_selected(monkeypatch):
    monkeypatch.setattr(settings, "EMAIL_PROVIDER", "smtp")
    assert isinstance(get_email_sender(), SmtpEmailSender)


def test_unknown_email_provider_rejected_at_settings_load():
    with pytest.raises(ValidationError):
        Settings(EMAIL_PROVIDER="sendgrid")


@pytest.mark.asyncio
async def test_console_sender_logs_the_email(caplog):
    with caplog.at_level(logging.INFO, logger="app.email"):
        await ConsoleEmailSender().send("user@example.com", "Subject", "Body text")
    assert any("user@example.com" in r.getMessage() for r in caplog.records)


def test_smtp_sender_uses_a_connect_timeout(monkeypatch):
    captured = {}

    class FakeSMTP:
        def __init__(self, host, port, timeout=None):
            captured["timeout"] = timeout

        def __enter__(self):
            return self

        def __exit__(self, *exc):
            return False

        def starttls(self):
            pass

        def sendmail(self, *args, **kwargs):
            pass

    monkeypatch.setattr(smtplib, "SMTP", FakeSMTP)
    monkeypatch.setattr(settings, "SMTP_HOST", "smtp.example.com")
    monkeypatch.setattr(settings, "SMTP_USERNAME", "")
    monkeypatch.setattr(settings, "SMTP_PASSWORD", "")

    SmtpEmailSender()._send_sync("user@example.com", "Subject", "Body")

    assert captured["timeout"] is not None
