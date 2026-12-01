"""
JARVIS — Email Operations Tools.

Tools for fetching, reading, and sending emails via IMAP and SMTP.
"""

from __future__ import annotations

import imaplib
import email
from email.header import decode_header
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import structlog
from typing import Any

from jarvis.tools.registry import register_tool
from jarvis.config.settings import get_settings

logger = structlog.get_logger(__name__)


def _get_email_credentials():
    from jarvis.config.preferences import get_user_preferences
    prefs = get_user_preferences()
    settings = get_settings()

    username = prefs.get("email_address") or settings.email.username
    password = prefs.get("email_password") or settings.email.password
    enabled = settings.email.enabled or bool(username and password)
    imap_host = settings.email.imap_host or "imap.gmail.com"
    smtp_host = settings.email.smtp_host or "smtp.gmail.com"

    return enabled, username, password, imap_host, smtp_host


@register_tool(
    name="read_emails",
    description="Fetch the latest unread emails from the inbox using the configured IMAP settings.",
    parameters={
        "type": "object",
        "properties": {
            "limit": {
                "type": "integer",
                "description": "Maximum number of emails to fetch (default is 5).",
                "default": 5
            }
        }
    }
)
async def read_emails(limit: int = 5) -> str:
    """Fetch latest unread emails from the inbox."""
    enabled, username, password, imap_host, smtp_host = _get_email_credentials()
    if not enabled:
        return "Email integration is not enabled. Please set your email address and password in JARVIS Settings."
        
    if not username or not password:
        return "Email username or password is not configured. Please set your credentials in JARVIS Settings."
        
    try:
        # Connect to the IMAP server
        mail = imaplib.IMAP4_SSL(imap_host)
        mail.login(username, password)
        mail.select("inbox")
        
        # Search for unseen/unread emails
        status, messages = mail.search(None, 'UNSEEN')
        if status != "OK":
            status, messages = mail.search(None, 'ALL')
            
        mail_ids = messages[0].split()
        if not mail_ids:
            # Fall back to fetching recent emails if no unread
            status, messages = mail.search(None, 'ALL')
            mail_ids = messages[0].split()
            
        if not mail_ids:
            mail.close()
            mail.logout()
            return "No emails found in your inbox."
            
        # Get the latest `limit` emails
        latest_ids = mail_ids[-limit:]
        latest_ids.reverse()
        
        email_list = []
        for mail_id in latest_ids:
            res, msg_data = mail.fetch(mail_id, "(RFC822)")
            for response_part in msg_data:
                if isinstance(response_part, tuple):
                    msg = email.message_from_bytes(response_part[1])
                    
                    # Decode Subject
                    subject, encoding = decode_header(msg["Subject"] or "")[0]
                    if isinstance(subject, bytes):
                        subject = subject.decode(encoding or "utf-8", errors="ignore")
                        
                    # Decode From sender details
                    from_sender, encoding = decode_header(msg["From"] or "")[0]
                    if isinstance(from_sender, bytes):
                        from_sender = from_sender.decode(encoding or "utf-8", errors="ignore")
                        
                    # Extract body payload
                    body = ""
                    if msg.is_multipart():
                        for part in msg.walk():
                            content_type = part.get_content_type()
                            content_disposition = str(part.get("Content-Disposition"))
                            if content_type == "text/plain" and "attachment" not in content_disposition:
                                payload = part.get_payload(decode=True)
                                if payload:
                                    body = payload.decode(errors="ignore")
                                    break
                    else:
                        payload = msg.get_payload(decode=True)
                        if payload:
                            body = payload.decode(errors="ignore")
                            
                    # Limit body length for context efficiency
                    body_snippet = body.strip()[:300] + "..." if len(body.strip()) > 300 else body.strip()
                    email_list.append(
                        f"From: {from_sender}\nSubject: {subject}\nDate: {msg['Date']}\nSnippet: {body_snippet}\n"
                    )
                    
        mail.close()
        mail.logout()
        
        result_text = f"Successfully fetched latest {len(email_list)} emails:\n\n" + "\n---\n".join(email_list)
        return result_text
        
    except Exception as e:
        logger.error("read_emails_failed", error=str(e))
        return f"Failed to read emails: {str(e)}"


@register_tool(
    name="send_email",
    description="Send an email to a recipient.",
    parameters={
        "type": "object",
        "properties": {
            "to_email": {
                "type": "string",
                "description": "Recipient's email address."
            },
            "subject": {
                "type": "string",
                "description": "Subject of the email."
            },
            "body": {
                "type": "string",
                "description": "Body/content of the email."
            }
        },
        "required": ["to_email", "subject", "body"]
    }
)
async def send_email(to_email: str, subject: str, body: str) -> str:
    """Send an email."""
    enabled, username, password, imap_host, smtp_host = _get_email_credentials()
    if not enabled:
        return "Email integration is not enabled. Please set your email address and password in JARVIS Settings."
        
    if not username or not password:
        return "Email username or password is not configured. Please set your credentials in JARVIS Settings."
        
    try:
        # Create message envelope
        msg = MIMEMultipart()
        msg["From"] = username
        msg["To"] = to_email
        msg["Subject"] = subject
        msg.attach(MIMEText(body, "plain"))
        
        # Connect to SMTP server (using port 587 for TLS or 465 for SSL)
        host_parts = smtp_host.split(":")
        host = host_parts[0]
        port = int(host_parts[1]) if len(host_parts) > 1 else 587
        
        server = None
        try:
            if port == 465:
                server = smtplib.SMTP_SSL(host, 465, timeout=15)
            else:
                server = smtplib.SMTP(host, port, timeout=15)
                server.starttls()
        except Exception as e:
            alt_port = 465 if port != 465 else 587
            logger.warning("smtp_primary_port_failed_trying_fallback", primary_port=port, alt_port=alt_port, error=str(e))
            if alt_port == 465:
                server = smtplib.SMTP_SSL(host, 465, timeout=15)
            else:
                server = smtplib.SMTP(host, 587, timeout=15)
                server.starttls()

        server.login(username, password)
        server.sendmail(username, to_email, msg.as_string())
        server.quit()
        
        return f"Successfully sent email to {to_email} with subject '{subject}'."
        
    except Exception as e:
        logger.error("send_email_failed", error=str(e))
        return f"Failed to send email: {str(e)}"


@register_tool(
    name="search_emails",
    description="Search emails in the inbox using a search query (e.g. keywords, sender, or subject).",
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "The search term or keyword to look for in emails (e.g., 'train', 'invoice', 'IRCTC')."
            },
            "limit": {
                "type": "integer",
                "description": "Maximum number of search results to return (default is 5).",
                "default": 5
            }
        },
        "required": ["query"]
    }
)
async def search_emails(query: str, limit: int = 5) -> str:
    """Search emails in the inbox by query."""
    enabled, username, password, imap_host, smtp_host = _get_email_credentials()
    if not enabled:
        return "Email integration is not enabled. Please set your email address and password in JARVIS Settings."
        
    if not username or not password:
        return "Email username or password is not configured. Please set your credentials in JARVIS Settings."
        
    try:
        # Connect to the IMAP server
        mail = imaplib.IMAP4_SSL(imap_host)
        mail.login(username, password)
        mail.select("inbox")
        
        # Search for emails matching the query in text
        # We use utf-8 for search query charset
        status, messages = mail.search("utf-8", "TEXT", f'"{query}"')
        if status != "OK":
            mail.close()
            mail.logout()
            return f"Failed to search emails for query: {query}"
            
        mail_ids = messages[0].split()
        if not mail_ids:
            mail.close()
            mail.logout()
            return f"No emails found matching query: '{query}'"
            
        # Get the latest `limit` matching emails
        latest_ids = mail_ids[-limit:]
        latest_ids.reverse()
        
        email_list = []
        for mail_id in latest_ids:
            res, msg_data = mail.fetch(mail_id, "(RFC822)")
            for response_part in msg_data:
                if isinstance(response_part, tuple):
                    msg = email.message_from_bytes(response_part[1])
                    
                    # Decode Subject
                    subject, encoding = decode_header(msg["Subject"] or "")[0]
                    if isinstance(subject, bytes):
                        subject = subject.decode(encoding or "utf-8", errors="ignore")
                        
                    # Decode From sender details
                    from_sender, encoding = decode_header(msg["From"] or "")[0]
                    if isinstance(from_sender, bytes):
                        from_sender = from_sender.decode(encoding or "utf-8", errors="ignore")
                        
                    # Extract body payload
                    body = ""
                    if msg.is_multipart():
                        for part in msg.walk():
                            content_type = part.get_content_type()
                            content_disposition = str(part.get("Content-Disposition"))
                            if content_type == "text/plain" and "attachment" not in content_disposition:
                                payload = part.get_payload(decode=True)
                                if payload:
                                    body = payload.decode(errors="ignore")
                                    break
                    else:
                        payload = msg.get_payload(decode=True)
                        if payload:
                            body = payload.decode(errors="ignore")
                            
                    # Limit body length for context efficiency
                    body_snippet = body.strip()[:300] + "..." if len(body.strip()) > 300 else body.strip()
                    email_list.append(
                        f"From: {from_sender}\nSubject: {subject}\nDate: {msg['Date']}\nSnippet: {body_snippet}\n"
                    )
                    
        mail.close()
        mail.logout()
        
        result_text = f"Successfully found {len(email_list)} emails matching '{query}':\n\n" + "\n---\n".join(email_list)
        return result_text
        
    except Exception as e:
        logger.error("search_emails_failed", error=str(e))
        return f"Failed to search emails: {str(e)}"

