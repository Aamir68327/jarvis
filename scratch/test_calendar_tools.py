import asyncio
from datetime import datetime, timedelta

from jarvis.tools.calendar_ops import (
    _parse_date_range_expression,
    get_schedule_for_range,
    search_calendar_events,
    get_upcoming_holidays,
)

async def test_date_parser():
    print("--- Testing Natural Date Parser ---")
    now = datetime.now()
    
    exprs = ["today", "tomorrow", "next 4 days", "next week", "this month", "this weekend", "2026-10-01 to 2026-10-05"]
    for expr in exprs:
        start, end = _parse_date_range_expression(expr)
        print(f"Expr: '{expr}' -> Start: {start.strftime('%Y-%m-%d %H:%M:%S')}, End: {end.strftime('%Y-%m-%d %H:%M:%S')}")

async def test_tools():
    print("\n--- Testing Calendar Tool Handlers ---")
    res_range = await get_schedule_for_range(time_range="next 4 days")
    print("get_schedule_for_range('next 4 days'):\n", res_range.encode('ascii', 'ignore').decode('ascii'))
    
    res_search = await search_calendar_events(query="meeting", time_range="next week")
    print("\nsearch_calendar_events('meeting', 'next week'):\n", res_search.encode('ascii', 'ignore').decode('ascii'))
    
    res_holidays = await get_upcoming_holidays(days_ahead=60)
    print("\nget_upcoming_holidays(60):\n", res_holidays.encode('ascii', 'ignore').decode('ascii'))

if __name__ == "__main__":
    asyncio.run(test_date_parser())
    asyncio.run(test_tools())
