"""
Tests for JARVIS — Email Integration.
"""

from __future__ import annotations

import email
import imaplib
import smtplib
from unittest.mock import MagicMock, patch

import pytest

from jarvis.config.settings import get_settings
from jarvis.tools.email_ops import read_emails, send_email, search_emails


@pytest.mark.asyncio
async def test_email_disabled() -> None:
    """Test that email operations return message when email integration is disabled."""
    settings = get_settings()
    settings.email.enabled = False

    res_read = await read_emails()
    assert "Email integration is not enabled" in res_read

    res_send = await send_email("test@example.com", "Subject", "Body")
    assert "Email integration is not enabled" in res_send


@pytest.mark.asyncio
async def test_email_missing_credentials() -> None:
    """Test that email operations fail when credentials are not configured."""
    settings = get_settings()
    settings.email.enabled = True
    settings.email.username = ""
    settings.email.password = ""

    res_read = await read_emails()
    assert "Email username or password is not configured" in res_read

    res_send = await send_email("test@example.com", "Subject", "Body")
    assert "Email username or password is not configured" in res_send


@pytest.mark.asyncio
async def test_read_emails_success() -> None:
    """Test that read_emails successfully connects to IMAP, fetches and parses emails."""
    settings = get_settings()
    settings.email.enabled = True
    settings.email.username = "user@example.com"
    settings.email.password = "password"
    settings.email.imap_host = "imap.example.com"

    # Mock imaplib.IMAP4_SSL
    mock_imap_instance = MagicMock()
    mock_imap_instance.search.return_value = ("OK", [b"1 2"])
    
    # Create a mock email message
    msg = email.message.Message()
    msg["Subject"] = "Test Subject"
    msg["From"] = "Sender <sender@example.com>"
    msg["Date"] = "Mon, 29 Jun 2026 12:00:00 +0000"
    msg.set_payload("Hello from mock email body!")
    
    # mail.fetch returns (status, [response_part1, response_part2, ...])
    # response_part1 is a tuple: (header_bytes, message_bytes)
    mock_imap_instance.fetch.return_value = ("OK", [(None, msg.as_bytes())])

    with patch("imaplib.IMAP4_SSL", return_value=mock_imap_instance):
        result = await read_emails(limit=2)
        
        # Verify calls
        mock_imap_instance.login.assert_called_once_with("user@example.com", "password")
        mock_imap_instance.select.assert_called_once_with("inbox")
        mock_imap_instance.search.assert_called_once_with(None, "UNSEEN")
        mock_imap_instance.fetch.assert_called()
        mock_imap_instance.close.assert_called_once()
        mock_imap_instance.logout.assert_called_once()

        # Check output content
        assert "Successfully fetched latest" in result
        assert "From: Sender <sender@example.com>" in result
        assert "Subject: Test Subject" in result
        assert "Snippet: Hello from mock email body!" in result


@pytest.mark.asyncio
async def test_read_emails_no_unread_fallback_to_all() -> None:
    """Test read_emails when there are no unread emails, it falls back to all emails."""
    settings = get_settings()
    settings.email.enabled = True
    settings.email.username = "user@example.com"
    settings.email.password = "password"
    settings.email.imap_host = "imap.example.com"

    mock_imap_instance = MagicMock()
    # Search for UNSEEN returns empty list or not OK
    mock_imap_instance.search.side_effect = [
        ("OK", [b""]),          # UNSEEN search
        ("OK", [b"1 2 3"])      # ALL search fallback
    ]
    
    msg = email.message.Message()
    msg["Subject"] = "Fallback Subject"
    msg["From"] = "Sender <sender@example.com>"
    msg["Date"] = "Mon, 29 Jun 2026 12:00:00 +0000"
    msg.set_payload("Body content")
    mock_imap_instance.fetch.return_value = ("OK", [(None, msg.as_bytes())])

    with patch("imaplib.IMAP4_SSL", return_value=mock_imap_instance):
        result = await read_emails(limit=1)
        
        assert "Fallback Subject" in result
        mock_imap_instance.search.assert_any_call(None, "UNSEEN")
        mock_imap_instance.search.assert_any_call(None, "ALL")


@pytest.mark.asyncio
async def test_send_email_success_ssl() -> None:
    """Test send_email with SMTP SSL (port 465)."""
    settings = get_settings()
    settings.email.enabled = True
    settings.email.username = "user@example.com"
    settings.email.password = "password"
    settings.email.smtp_host = "smtp.example.com:465"

    mock_smtp_instance = MagicMock()

    with patch("smtplib.SMTP_SSL", return_value=mock_smtp_instance) as mock_smtp_ssl:
        result = await send_email("recipient@example.com", "Test Subject", "Body content")
        
        mock_smtp_ssl.assert_called_once_with("smtp.example.com", 465, timeout=15)
        mock_smtp_instance.login.assert_called_once_with("user@example.com", "password")
        mock_smtp_instance.sendmail.assert_called_once()
        mock_smtp_instance.quit.assert_called_once()
        
        assert "Successfully sent email to recipient@example.com" in result


@pytest.mark.asyncio
async def test_send_email_success_tls() -> None:
    """Test send_email with SMTP TLS (port 587)."""
    settings = get_settings()
    settings.email.enabled = True
    settings.email.username = "user@example.com"
    settings.email.password = "password"
    settings.email.smtp_host = "smtp.example.com:587"

    mock_smtp_instance = MagicMock()

    with patch("smtplib.SMTP", return_value=mock_smtp_instance) as mock_smtp:
        result = await send_email("recipient@example.com", "Test Subject", "Body content")
        
        mock_smtp.assert_called_once_with("smtp.example.com", 587, timeout=15)
        mock_smtp_instance.starttls.assert_called_once()
        mock_smtp_instance.login.assert_called_once_with("user@example.com", "password")
        mock_smtp_instance.sendmail.assert_called_once()
        mock_smtp_instance.quit.assert_called_once()
        
        assert "Successfully sent email to recipient@example.com" in result


@pytest.mark.asyncio
async def test_search_emails_disabled() -> None:
    """Test search_emails when email integration is disabled."""
    settings = get_settings()
    settings.email.enabled = False

    res = await search_emails("query")
    assert "Email integration is not enabled" in res


@pytest.mark.asyncio
async def test_search_emails_missing_credentials() -> None:
    """Test search_emails when credentials are not configured."""
    settings = get_settings()
    settings.email.enabled = True
    settings.email.username = ""
    settings.email.password = ""

    res = await search_emails("query")
    assert "Email username or password is not configured" in res


@pytest.mark.asyncio
async def test_search_emails_success() -> None:
    """Test search_emails successfully queries the IMAP server and parses matching emails."""
    settings = get_settings()
    settings.email.enabled = True
    settings.email.username = "user@example.com"
    settings.email.password = "password"
    settings.email.imap_host = "imap.example.com"

    mock_imap_instance = MagicMock()
    mock_imap_instance.search.return_value = ("OK", [b"1 2"])
    
    msg = email.message.Message()
    msg["Subject"] = "Flight Booking Confirmation"
    msg["From"] = "Airline <airline@example.com>"
    msg["Date"] = "Mon, 29 Jun 2026 12:00:00 +0000"
    msg.set_payload("Your booking reference is ABCXYZ.")
    mock_imap_instance.fetch.return_value = ("OK", [(None, msg.as_bytes())])

    with patch("imaplib.IMAP4_SSL", return_value=mock_imap_instance):
        result = await search_emails("flight", limit=2)
        
        mock_imap_instance.login.assert_called_once_with("user@example.com", "password")
        mock_imap_instance.select.assert_called_once_with("inbox")
        mock_imap_instance.search.assert_called_once_with("utf-8", "TEXT", '"flight"')
        mock_imap_instance.fetch.assert_called()
        mock_imap_instance.close.assert_called_once()
        mock_imap_instance.logout.assert_called_once()

        assert "Successfully found 2 emails matching 'flight'" in result
        assert "From: Airline <airline@example.com>" in result
        assert "Subject: Flight Booking Confirmation" in result
        assert "Snippet: Your booking reference is ABCXYZ." in result


@pytest.mark.asyncio
async def test_search_emails_no_results() -> None:
    """Test search_emails when no matching emails are found."""
    settings = get_settings()
    settings.email.enabled = True
    settings.email.username = "user@example.com"
    settings.email.password = "password"
    settings.email.imap_host = "imap.example.com"

    mock_imap_instance = MagicMock()
    mock_imap_instance.search.return_value = ("OK", [b""])

    with patch("imaplib.IMAP4_SSL", return_value=mock_imap_instance):
        result = await search_emails("nonexistent")
        
        assert "No emails found matching query: 'nonexistent'" in result

