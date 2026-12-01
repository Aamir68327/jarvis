"""
JARVIS — Google Calendar API Client.

Provides OAuth2 authentication and CRUD operations for Google Calendar events.
On first use, opens a browser for the user to authorize access.
After that, a token.json is cached and no further login is needed.
"""

from __future__ import annotations

import asyncio
import os
from datetime import datetime, date, time, timezone, timedelta
from pathlib import Path
from typing import Any

import structlog

logger = structlog.get_logger(__name__)

# Scopes required for calendar read/write
_SCOPES = ["https://www.googleapis.com/auth/calendar"]

# Paths for credentials and token
_PROJECT_ROOT = Path(__file__).parent.parent.parent
_CONFIG_DIR = _PROJECT_ROOT / "config"
_CREDENTIALS_FILE = _CONFIG_DIR / "google_credentials.json"
_TOKEN_FILE = _CONFIG_DIR / "google_calendar_token.json"


def _get_credentials():
    """Load or create OAuth2 credentials for Google Calendar.

    On first run, opens a browser for the user to authorize.
    After authorization, saves a token.json for future use.

    Returns:
        google.oauth2.credentials.Credentials or None if setup is incomplete.
    """
    try:
        from google.auth.transport.requests import Request
        from google.oauth2.credentials import Credentials
        from google_auth_oauthlib.flow import InstalledAppFlow
    except ImportError:
        logger.error("google_calendar_deps_missing",
                      msg="Install: pip install google-api-python-client google-auth-httplib2 google-auth-oauthlib")
        return None

    if not _CREDENTIALS_FILE.exists():
        logger.error(
            "google_calendar_no_credentials",
            path=str(_CREDENTIALS_FILE),
            msg="Download OAuth credentials from Google Cloud Console and place at config/google_credentials.json",
        )
        return None

    creds = None

    # Load existing token
    if _TOKEN_FILE.exists():
        try:
            creds = Credentials.from_authorized_user_file(str(_TOKEN_FILE), _SCOPES)
        except Exception as e:
            logger.warning("google_calendar_token_load_failed", error=str(e))

    # Refresh or create new token
    if creds and creds.expired and creds.refresh_token:
        try:
            creds.refresh(Request())
        except Exception as e:
            logger.warning("google_calendar_token_refresh_failed", error=str(e))
            creds = None

    if not creds or not creds.valid:
        try:
            flow = InstalledAppFlow.from_client_secrets_file(
                str(_CREDENTIALS_FILE), _SCOPES
            )
            creds = flow.run_local_server(port=0)
            logger.info("google_calendar_authorized_successfully")
        except Exception as e:
            logger.error("google_calendar_auth_failed", error=str(e))
            return None

        # Save token for future use
        _CONFIG_DIR.mkdir(parents=True, exist_ok=True)
        try:
            _TOKEN_FILE.write_text(creds.to_json())
            logger.info("google_calendar_token_saved", path=str(_TOKEN_FILE))
        except Exception as e:
            logger.warning("google_calendar_token_save_failed", error=str(e))

    return creds


def _get_service():
    """Build and return the Google Calendar API service object.

    Returns:
        googleapiclient.discovery.Resource or None.
    """
    creds = _get_credentials()
    if not creds:
        return None

    try:
        from googleapiclient.discovery import build

        service = build("calendar", "v3", credentials=creds)
        return service
    except Exception as e:
        logger.error("google_calendar_service_build_failed", error=str(e))
        return None


async def create_google_event(
    title: str,
    start_time: datetime,
    end_time: datetime,
    description: str | None = None,
    location: str | None = None,
    calendar_id: str = "primary",
) -> dict[str, Any] | None:
    """Create an event on Google Calendar.

    Args:
        title: Event summary/title.
        start_time: Start datetime (timezone-aware).
        end_time: End datetime (timezone-aware).
        description: Optional event description.
        location: Optional event location.
        calendar_id: Google Calendar ID (default: 'primary').

    Returns:
        Dict with event details including 'htmlLink', or None on failure.
    """

    def _create():
        service = _get_service()
        if not service:
            return None

        event_body = {
            "summary": title,
            "start": {
                "dateTime": start_time.isoformat(),
                "timeZone": "Asia/Kolkata",
            },
            "end": {
                "dateTime": end_time.isoformat(),
                "timeZone": "Asia/Kolkata",
            },
            "reminders": {
                "useDefault": True,
            },
        }

        if description:
            event_body["description"] = description
        if location:
            event_body["location"] = location

        try:
            event = service.events().insert(
                calendarId=calendar_id, body=event_body
            ).execute()
            logger.info(
                "google_calendar_event_created",
                event_id=event.get("id"),
                title=title,
                link=event.get("htmlLink"),
            )
            return {
                "id": event.get("id"),
                "htmlLink": event.get("htmlLink"),
                "summary": event.get("summary"),
                "start": event.get("start"),
                "end": event.get("end"),
            }
        except Exception as e:
            logger.error("google_calendar_create_event_failed", error=str(e))
            return None

    return await asyncio.to_thread(_create)


async def list_google_events_today(
    calendar_id: str = "primary",
) -> list[dict[str, Any]]:
    """Fetch today's events from Google Calendar.

    Returns:
        List of event dicts with 'summary', 'start', 'end', 'htmlLink'.
    """

    def _list():
        service = _get_service()
        if not service:
            return []

        today = date.today()
        time_min = datetime.combine(today, time.min).astimezone().isoformat()
        time_max = datetime.combine(today, time.max).astimezone().isoformat()

        try:
            events_result = service.events().list(
                calendarId=calendar_id,
                timeMin=time_min,
                timeMax=time_max,
                singleEvents=True,
                orderBy="startTime",
            ).execute()

            events = events_result.get("items", [])
            result = []
            for event in events:
                start = event.get("start", {})
                end = event.get("end", {})
                result.append({
                    "id": event.get("id"),
                    "summary": event.get("summary", "(No title)"),
                    "start": start.get("dateTime", start.get("date", "")),
                    "end": end.get("dateTime", end.get("date", "")),
                    "location": event.get("location", ""),
                    "htmlLink": event.get("htmlLink", ""),
                    "description": event.get("description", ""),
                })
            return result
        except Exception as e:
            logger.error("google_calendar_list_events_failed", error=str(e))
            return []

    return await asyncio.to_thread(_list)


async def delete_google_event(
    event_id: str,
    calendar_id: str = "primary",
) -> bool:
    """Delete a Google Calendar event by ID.

    Returns:
        True if deleted successfully, False otherwise.
    """

    def _delete():
        service = _get_service()
        if not service:
            return False

        try:
            service.events().delete(
                calendarId=calendar_id, eventId=event_id
            ).execute()
            logger.info("google_calendar_event_deleted", event_id=event_id)
            return True
        except Exception as e:
            logger.error("google_calendar_delete_event_failed", error=str(e))
            return False

    return await asyncio.to_thread(_delete)


async def list_google_events_range(
    start_dt: datetime,
    end_dt: datetime,
    query: str | None = None,
    calendar_id: str = "primary",
) -> list[dict[str, Any]]:
    """Fetch events from Google Calendar between start_dt and end_dt, optionally filtered by search query.

    Returns:
        List of event dicts with 'summary', 'start', 'end', 'location', 'htmlLink', 'description'.
    """

    def _list():
        service = _get_service()
        if not service:
            return []

        # Ensure datetimes are timezone aware
        time_min = (start_dt if start_dt.tzinfo else start_dt.astimezone()).isoformat()
        time_max = (end_dt if end_dt.tzinfo else end_dt.astimezone()).isoformat()

        kwargs: dict[str, Any] = {
            "calendarId": calendar_id,
            "timeMin": time_min,
            "timeMax": time_max,
            "singleEvents": True,
            "orderBy": "startTime",
        }
        if query and str(query).strip():
            kwargs["q"] = str(query).strip()

        try:
            events_result = service.events().list(**kwargs).execute()
            events = events_result.get("items", [])
            result = []
            for event in events:
                start = event.get("start", {})
                end = event.get("end", {})
                result.append({
                    "id": event.get("id"),
                    "summary": event.get("summary", "(No title)"),
                    "start": start.get("dateTime", start.get("date", "")),
                    "end": end.get("dateTime", end.get("date", "")),
                    "location": event.get("location", ""),
                    "htmlLink": event.get("htmlLink", ""),
                    "description": event.get("description", ""),
                })
            return result
        except Exception as e:
            logger.error("google_calendar_list_range_failed", error=str(e))
            return []

    return await asyncio.to_thread(_list)


async def list_google_holidays(
    days_ahead: int = 60,
    country_code: str = "indian",
) -> list[dict[str, Any]]:
    """Fetch upcoming public holidays from Google's Public Holiday calendar.

    Args:
        days_ahead: Number of days to look ahead (default: 60).
        country_code: Country calendar identifier e.g. "indian" or "usa".

    Returns:
        List of holiday event dicts.
    """
    now = datetime.now().astimezone()
    end = now + timedelta(days=days_ahead)
    cal_id = f"en.{country_code}#holiday@group.v.calendar.google.com"

    # Primary attempt: country holiday calendar
    holidays = await list_google_events_range(start_dt=now, end_dt=end, calendar_id=cal_id)
    if not holidays and country_code != "usa":
        # Fallback attempt: US holiday calendar
        fallback_id = "en.usa#holiday@group.v.calendar.google.com"
        holidays = await list_google_events_range(start_dt=now, end_dt=end, calendar_id=fallback_id)

    return holidays


def is_google_calendar_configured() -> bool:
    """Check if Google Calendar credentials are available."""
    return _CREDENTIALS_FILE.exists()

