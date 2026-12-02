"""Time handling. The LMS stores naive datetimes in server-local time (datetime.now()).
Every engagement decision is made in the employee's own time zone."""
from __future__ import annotations

import os
from datetime import date, datetime, timedelta
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

SERVER_TZ_NAME = os.getenv("SERVER_TIMEZONE", "Africa/Nairobi")


def zone(name: str | None) -> ZoneInfo:
    try:
        return ZoneInfo(name or SERVER_TZ_NAME)
    except (ZoneInfoNotFoundError, ValueError):
        return ZoneInfo(SERVER_TZ_NAME)


def valid_zone(name: str) -> bool:
    try:
        ZoneInfo(name)
        return True
    except (ZoneInfoNotFoundError, ValueError):
        return False


SERVER_TZ = zone(SERVER_TZ_NAME)


def to_local(stored: datetime, tz_name: str | None) -> datetime:
    """A stored server-naive datetime as an aware datetime in the user's zone."""
    return stored.replace(tzinfo=SERVER_TZ).astimezone(zone(tz_name))


def local_date(stored: datetime, tz_name: str | None) -> date:
    return to_local(stored, tz_name).date()


def to_server_naive(aware: datetime) -> datetime:
    return aware.astimezone(SERVER_TZ).replace(tzinfo=None)


def in_quiet_hours(hour: int, quiet_start: int, quiet_end: int) -> bool:
    if quiet_start == quiet_end:
        return False
    if quiet_start < quiet_end:
        return quiet_start <= hour < quiet_end
    return hour >= quiet_start or hour < quiet_end   # wraps midnight, e.g. 20 -> 7


def next_send_time(now_server: datetime, *, tz_name: str, reminder_hour: int,
                   quiet_start: int, quiet_end: int, at_reminder_hour: bool) -> datetime:
    """When an email may go out, as server-naive time.

    Reminders go at the employee's preferred hour (today if still ahead, else tomorrow).
    Everything else goes now unless it is quiet hours, then at the end of quiet hours.
    Never at night: a reminder hour inside quiet hours is moved to quiet_end.
    """
    local_now = to_local(now_server, tz_name)
    if at_reminder_hour:
        hour = reminder_hour
        if in_quiet_hours(hour, quiet_start, quiet_end):
            hour = quiet_end
        target = local_now.replace(hour=hour, minute=0, second=0, microsecond=0)
        if target <= local_now:
            target += timedelta(days=1)
        return to_server_naive(target)
    if not in_quiet_hours(local_now.hour, quiet_start, quiet_end):
        return now_server
    target = local_now.replace(hour=quiet_end, minute=0, second=0, microsecond=0)
    if target <= local_now:
        target += timedelta(days=1)
    return to_server_naive(target)


def week_start(day: date) -> date:
    return day - timedelta(days=day.weekday())   # Monday
