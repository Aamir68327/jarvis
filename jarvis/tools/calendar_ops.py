"""
JARVIS — Calendar Operations Tools.

Tools for managing the user's schedule, creating calendar events, and retrieving
planning timelines. Syncs to both local database and Google Calendar.
"""

from __future__ import annotations

import structlog
from datetime import datetime, date, time, timezone, timedelta
from sqlalchemy import select, and_

from jarvis.tools.registry import register_tool
from jarvis.db.session import get_session, get_readonly_session
from jarvis.db.models import CalendarEvent
from jarvis.memory.manager import MemoryManager

logger = structlog.get_logger(__name__)


def _parse_flexible_datetime(dt_str: str | None, default_dt: datetime) -> datetime:
    """Flexible datetime string parser with fallback default."""
    if not dt_str or not str(dt_str).strip():
        return default_dt

    clean_str = str(dt_str).strip()
    formats = [
        "%Y-%m-%d %H:%M:%S",
        "%Y-%m-%d %H:%M",
        "%Y-%m-%dT%H:%M:%S",
        "%Y-%m-%dT%H:%M",
        "%Y-%m-%d",
    ]
    for fmt in formats:
        try:
            return datetime.strptime(clean_str, fmt)
        except ValueError:
            pass

    try:
        return datetime.fromisoformat(clean_str)
    except Exception:
        pass

    return default_dt


@register_tool(
    name="create_calendar_event",
    description="Schedule a new event, meeting, or task on your Google Calendar and local calendar.",
    parameters={
        "type": "object",
        "properties": {
            "title": {
                "type": "string",
                "description": "Title of the event."
            },
            "description": {
                "type": "string",
                "description": "Optional description of the event."
            },
            "start_time": {
                "type": "string",
                "description": "Start datetime in format YYYY-MM-DD HH:MM:SS or ISO format. Defaults to 1 hour from now."
            },
            "end_time": {
                "type": "string",
                "description": "End datetime in format YYYY-MM-DD HH:MM:SS or ISO format. Defaults to 1 hour after start_time."
            },
            "location": {
                "type": "string",
                "description": "Optional location for the event."
            },
            "category": {
                "type": "string",
                "enum": ["College", "Personal", "Projects", "Health", "Shopping", "Finance"],
                "description": "Optional category for the event (default is 'Personal')."
            },
            "is_all_day": {
                "type": "boolean",
                "description": "Flag for all-day events (default is False)."
            }
        },
        "required": ["title"]
    }
)
async def create_calendar_event(
    title: str,
    start_time: str | None = None,
    end_time: str | None = None,
    description: str | None = None,
    location: str | None = None,
    category: str = "Personal",
    is_all_day: bool = False,
) -> str:
    """Create a new calendar event primarily on Google Calendar, with local DB fallback."""
    try:
        now = datetime.now()
        default_start = (now + timedelta(hours=1)).replace(minute=0, second=0, microsecond=0)
        parsed_start = _parse_flexible_datetime(start_time, default_start)

        default_end = parsed_start + timedelta(hours=1)
        parsed_end = _parse_flexible_datetime(end_time, default_end)

        if parsed_end <= parsed_start:
            parsed_end = parsed_start + timedelta(hours=1)

        # Helper function to save to local database & semantic memory
        async def _save_local_db():
            async with get_session() as session:
                event = CalendarEvent(
                    title=title,
                    description=description,
                    start_time=parsed_start,
                    end_time=parsed_end,
                    category=category,
                    is_all_day=is_all_day
                )
                session.add(event)
                await session.flush()

                try:
                    mem_manager = MemoryManager()
                    await mem_manager.store(
                        content=f"Calendar Event: {title}\nCategory: {category}\nTime: {parsed_start} to {parsed_end}\nDescription: {description or 'None'}",
                        content_type="calendar",
                        metadata={
                            "event_id": str(event.id),
                            "title": title,
                            "category": category
                        }
                    )
                except Exception as e:
                    logger.error("calendar_semantic_store_failed", error=str(e))

        # 1. Primary: Google Calendar
        try:
            from jarvis.tools.google_calendar import (
                create_google_event,
                is_google_calendar_configured,
            )

            if is_google_calendar_configured():
                start_aware = parsed_start.astimezone()
                end_aware = parsed_end.astimezone()

                google_event = await create_google_event(
                    title=title,
                    start_time=start_aware,
                    end_time=end_aware,
                    description=description,
                    location=location,
                )

                if google_event:
                    # Also mirror in local DB
                    await _save_local_db()
                    link = google_event.get("htmlLink", "")
                    link_str = f"\n📎 Link: {link}" if link else ""
                    return f"✅ Scheduled on Google Calendar: '{title}' ({parsed_start.strftime('%I:%M %p')} - {parsed_end.strftime('%I:%M %p')}){link_str}"
        except Exception as e:
            logger.error("google_calendar_primary_create_failed", error=str(e))

        # 2. Secondary Fallback: Local Database Calendar
        await _save_local_db()
        return f"⚠️ Google Calendar service unavailable. Saved event to local database calendar: '{title}' ({parsed_start.strftime('%I:%M %p')} - {parsed_end.strftime('%I:%M %p')})"

    except Exception as e:
        logger.error("create_event_failed", error=str(e))
        return f"Error creating calendar event: {str(e)}"


@register_tool(
    name="get_today_schedule",
    description="Retrieve your schedule for today from Google Calendar (or local database fallback).",
    parameters={
        "type": "object",
        "properties": {}
    }
)
async def get_today_schedule() -> str:
    """Retrieve today's schedule from Google Calendar primarily, falling back to local DB."""
    try:
        today = date.today()
        start_of_today = datetime.combine(today, time.min)
        end_of_today = datetime.combine(today, time.max)

        # 1. Primary: Try Google Calendar
        try:
            from jarvis.tools.google_calendar import (
                list_google_events_today,
                is_google_calendar_configured,
            )

            if is_google_calendar_configured():
                google_events = await list_google_events_today()
                if google_events is not None:
                    if not google_events:
                        return f"Your Google Calendar schedule is clear for today ({today.strftime('%A, %b %d')}), sir."

                    formatted = [f"📅 Today's Google Calendar Schedule ({today.strftime('%A, %b %d')}):"]
                    for ge in google_events:
                        title = ge.get("summary", "(No title)")
                        desc = ge.get("description", "")
                        desc_str = f" — {desc}" if desc else ""

                        start_str = ge.get("start", "")
                        end_str = ge.get("end", "")
                        try:
                            if "T" in start_str:
                                ge_start = datetime.fromisoformat(start_str).strftime("%I:%M %p")
                            else:
                                ge_start = "All day"
                        except Exception:
                            ge_start = start_str

                        try:
                            if "T" in end_str:
                                ge_end = datetime.fromisoformat(end_str).strftime("%I:%M %p")
                            else:
                                ge_end = ""
                        except Exception:
                            ge_end = end_str

                        time_range = f"{ge_start} - {ge_end}" if ge_end else ge_start
                        formatted.append(f"  • {time_range}: {title}{desc_str}")

                    return "\n".join(formatted)
        except Exception as e:
            logger.error("google_calendar_primary_fetch_failed", error=str(e))

        # 2. Secondary Fallback: Local Database Calendar
        async with get_readonly_session() as session:
            stmt = select(CalendarEvent).where(
                and_(
                    CalendarEvent.start_time >= start_of_today,
                    CalendarEvent.start_time <= end_of_today
                )
            ).order_by(CalendarEvent.start_time.asc())

            result = await session.execute(stmt)
            db_events = result.scalars().all()

        if not db_events:
            return f"Your schedule is clear for today ({today.strftime('%A, %b %d')}), sir. (Note: Google Calendar unavailable, checked local database)"

        formatted = [f"📅 Today's Schedule [Local DB Fallback] ({today.strftime('%A, %b %d')}):"]
        for e in db_events:
            time_str = e.start_time.strftime("%I:%M %p") if e.start_time else "All day"
            end_str = e.end_time.strftime("%I:%M %p") if e.end_time else ""
            time_range = f"{time_str} - {end_str}" if end_str else time_str
            desc_str = f" — {e.description}" if e.description else ""
            category_str = f" [{e.category.upper()}]" if e.category else ""
            formatted.append(f"  • {time_range}:{category_str} {e.title}{desc_str}")

        return "\n".join(formatted)

    except Exception as e:
        logger.error("get_today_schedule_failed", error=str(e))
        return f"Error retrieving today's schedule: {str(e)}"


def _parse_date_range_expression(
    time_range_expression: str | None = None,
    days_ahead: int | None = None,
) -> tuple[datetime, datetime]:
    """Parse natural language date expressions into start and end datetimes.

    Supports expressions like 'today', 'tomorrow', 'next 4 days', 'next week',
    'this month', 'this weekend', or ISO date strings.
    """
    now = datetime.now()
    today_start = datetime.combine(now.date(), time.min)
    today_end = datetime.combine(now.date(), time.max)

    if not time_range_expression or not str(time_range_expression).strip():
        span = days_ahead if (days_ahead and days_ahead > 0) else 7
        return today_start, datetime.combine((now + timedelta(days=span)).date(), time.max)

    expr = str(time_range_expression).strip().lower()

    if expr == "today":
        return today_start, today_end

    if expr == "tomorrow":
        tomorrow_date = (now + timedelta(days=1)).date()
        return datetime.combine(tomorrow_date, time.min), datetime.combine(tomorrow_date, time.max)

    if "weekend" in expr:
        # Calculate days until Saturday (weekday 5)
        days_until_sat = (5 - now.weekday()) % 7
        sat_date = (now + timedelta(days=days_until_sat)).date()
        sun_date = sat_date + timedelta(days=1)
        return datetime.combine(sat_date, time.min), datetime.combine(sun_date, time.max)

    # Check for patterns like "next N days" or "N days"
    import re
    match_days = re.search(r"(\d+)\s*days?", expr)
    if match_days:
        n_days = int(match_days.group(1))
        return today_start, datetime.combine((now + timedelta(days=n_days)).date(), time.max)

    if "week" in expr:
        return today_start, datetime.combine((now + timedelta(days=7)).date(), time.max)

    if "month" in expr:
        return today_start, datetime.combine((now + timedelta(days=30)).date(), time.max)

    # Check for date strings e.g. "2026-09-20 to 2026-09-25" or "2026-09-20"
    dates = re.findall(r"\d{4}-\d{2}-\d{2}", expr)
    if len(dates) >= 2:
        d1 = datetime.strptime(dates[0], "%Y-%m-%d")
        d2 = datetime.strptime(dates[1], "%Y-%m-%d")
        return datetime.combine(d1.date(), time.min), datetime.combine(d2.date(), time.max)
    elif len(dates) == 1:
        d1 = datetime.strptime(dates[0], "%Y-%m-%d")
        return datetime.combine(d1.date(), time.min), datetime.combine(d1.date(), time.max)

    # Fallback to days_ahead or 7 days
    span = days_ahead if (days_ahead and days_ahead > 0) else 7
    return today_start, datetime.combine((now + timedelta(days=span)).date(), time.max)


def _format_event_list(events: list[dict[str, Any]], title_header: str) -> str:
    """Format list of event dicts into readable output."""
    if not events:
        return f"No events found for {title_header}."

    formatted = [f"📅 {title_header}:"]
    for ge in events:
        summary = ge.get("summary", "(No title)")
        desc = ge.get("description", "")
        desc_str = f" — {desc}" if desc else ""
        location = ge.get("location", "")
        loc_str = f" 📍 {location}" if location else ""

        start_str = str(ge.get("start", ""))
        end_str = str(ge.get("end", ""))

        try:
            if "T" in start_str:
                dt_start = datetime.fromisoformat(start_str)
                time_fmt = dt_start.strftime("%a, %b %d at %I:%M %p")
            else:
                time_fmt = f"{start_str} (All day)"
        except Exception:
            time_fmt = start_str

        formatted.append(f"  • {time_fmt}: {summary}{loc_str}{desc_str}")

    return "\n".join(formatted)


@register_tool(
    name="get_schedule_for_range",
    description="Retrieve all calendar events for a specified date range or timeframe (e.g. 'next week', 'next 4 days', 'tomorrow', 'this month').",
    parameters={
        "type": "object",
        "properties": {
            "time_range": {
                "type": "string",
                "description": "Natural language timeframe or date range e.g. 'next 4 days', 'next week', 'tomorrow', 'this month', '2026-10-01 to 2026-10-05'."
            },
            "days_ahead": {
                "type": "integer",
                "description": "Optional number of days ahead to fetch (default: 7)."
            }
        }
    }
)
async def get_schedule_for_range(
    time_range: str | None = None,
    days_ahead: int | None = None,
) -> str:
    """Fetch calendar events over a date range specified by the user."""
    try:
        start_dt, end_dt = _parse_date_range_expression(time_range, days_ahead)
        range_desc = time_range if time_range else f"{start_dt.strftime('%b %d')} to {end_dt.strftime('%b %d')}"

        # 1. Primary: Google Calendar
        try:
            from jarvis.tools.google_calendar import (
                list_google_events_range,
                is_google_calendar_configured,
            )

            if is_google_calendar_configured():
                events = await list_google_events_range(start_dt=start_dt, end_dt=end_dt)
                return _format_event_list(events, f"Google Calendar Schedule ({range_desc})")
        except Exception as e:
            logger.error("google_calendar_range_schedule_failed", error=str(e))

        # 2. Secondary Fallback: Local DB
        async with get_readonly_session() as session:
            stmt = select(CalendarEvent).where(
                and_(
                    CalendarEvent.start_time >= start_dt,
                    CalendarEvent.start_time <= end_dt
                )
            ).order_by(CalendarEvent.start_time.asc())

            result = await session.execute(stmt)
            db_events = result.scalars().all()

        if not db_events:
            return f"Your schedule is clear for {range_desc}, sir."

        formatted = [f"📅 Schedule for {range_desc} [Local DB Fallback]:"]
        for e in db_events:
            time_str = e.start_time.strftime("%a, %b %d at %I:%M %p") if e.start_time else "All day"
            desc_str = f" — {e.description}" if e.description else ""
            formatted.append(f"  • {time_str}: {e.title}{desc_str}")

        return "\n".join(formatted)

    except Exception as e:
        logger.error("get_schedule_for_range_failed", error=str(e))
        return f"Error retrieving schedule for range: {str(e)}"


@register_tool(
    name="search_calendar_events",
    description="Search for specific events in your Google Calendar by keyword (e.g. 'doctor', 'meeting', 'exam', 'party') and optional date range.",
    parameters={
        "type": "object",
        "properties": {
            "query": {
                "type": "string",
                "description": "Keyword or title to search for."
            },
            "time_range": {
                "type": "string",
                "description": "Optional timeframe e.g. 'next week', 'next 4 days', 'this month'."
            },
            "days_ahead": {
                "type": "integer",
                "description": "Optional number of days ahead to search (default: 30)."
            }
        },
        "required": ["query"]
    }
)
async def search_calendar_events(
    query: str,
    time_range: str | None = None,
    days_ahead: int = 30,
) -> str:
    """Search Google Calendar events matching a query keyword."""
    try:
        start_dt, end_dt = _parse_date_range_expression(time_range, days_ahead)

        # 1. Primary: Google Calendar
        try:
            from jarvis.tools.google_calendar import (
                list_google_events_range,
                is_google_calendar_configured,
            )

            if is_google_calendar_configured():
                events = await list_google_events_range(
                    start_dt=start_dt,
                    end_dt=end_dt,
                    query=query,
                )
                return _format_event_list(events, f"Google Calendar Search Results for '{query}'")
        except Exception as e:
            logger.error("google_calendar_search_failed", error=str(e))

        # 2. Secondary Fallback: Local DB filter
        async with get_readonly_session() as session:
            stmt = select(CalendarEvent).where(
                and_(
                    CalendarEvent.start_time >= start_dt,
                    CalendarEvent.start_time <= end_dt,
                    CalendarEvent.title.ilike(f"%{query}%")
                )
            ).order_by(CalendarEvent.start_time.asc())

            result = await session.execute(stmt)
            db_events = result.scalars().all()

        if not db_events:
            return f"No events matching '{query}' found in your local calendar database."

        formatted = [f"📅 Search Results for '{query}' [Local DB Fallback]:"]
        for e in db_events:
            time_str = e.start_time.strftime("%a, %b %d at %I:%M %p") if e.start_time else "All day"
            formatted.append(f"  • {time_str}: {e.title}")

        return "\n".join(formatted)

    except Exception as e:
        logger.error("search_calendar_events_failed", error=str(e))
        return f"Error searching calendar events: {str(e)}"


@register_tool(
    name="get_upcoming_holidays",
    description="See upcoming public and national holidays for a specified timeframe (e.g. next 30 days, next 60 days).",
    parameters={
        "type": "object",
        "properties": {
            "days_ahead": {
                "type": "integer",
                "description": "Number of days ahead to look for public holidays (default: 60)."
            },
            "country_code": {
                "type": "string",
                "description": "Country calendar identifier e.g. 'indian' or 'usa' (default: 'indian')."
            }
        }
    }
)
async def get_upcoming_holidays(
    days_ahead: int = 60,
    country_code: str = "indian",
) -> str:
    """Retrieve upcoming public holidays from Google's Public Holiday calendar."""
    try:
        from jarvis.tools.google_calendar import (
            list_google_holidays,
            is_google_calendar_configured,
        )

        if is_google_calendar_configured():
            holidays = await list_google_holidays(days_ahead=days_ahead, country_code=country_code)
            if holidays:
                return _format_event_list(holidays, f"Upcoming Public Holidays (Next {days_ahead} Days)")

        return (
            f"Unable to fetch Google Public Holiday calendar directly. "
            f"Please ensure `google_credentials.json` is placed in `config/` directory."
        )
    except Exception as e:
        logger.error("get_upcoming_holidays_failed", error=str(e))
        return f"Error fetching upcoming holidays: {str(e)}"

