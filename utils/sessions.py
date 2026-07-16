"""Market session utilities.

Provides simple timezone-aware session labeling for XAUUSD analysis.
Sessions (UTC ranges):
- ASIA: 22:00 - 07:00 UTC (approx, 23:00 JST overlap)
- LONDON: 07:00 - 16:00 UTC
- NEW_YORK: 12:00 - 21:00 UTC

These ranges are intentionally broad and approximate; they are sufficient for
session-aware heuristics and testing. The module exports helpers to map a
datetime to a session label and to return session windows for a date.
"""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, time, timezone, timedelta
from typing import Tuple, List
import logging

logger = logging.getLogger(__name__)


@dataclass
class SessionWindow:
    """Represents a trading session time window in UTC."""

    name: str
    start_utc: time
    end_utc: time


# Define approximate session windows in UTC
_SESSION_WINDOWS: List[SessionWindow] = [
    SessionWindow("ASIA", time(hour=22, minute=0), time(hour=7, minute=0)),
    SessionWindow("LONDON", time(hour=7, minute=0), time(hour=12, minute=0)),
    SessionWindow("NEW_YORK", time(hour=12, minute=0), time(hour=21, minute=0)),
]


def _is_time_in_window(t: time, start: time, end: time) -> bool:
    """Return True if time t is within [start, end).

    Handles windows that cross midnight when start > end.
    """
    if start <= end:
        return start <= t < end
    # crosses midnight
    return t >= start or t < end


def get_session_label(dt: datetime) -> str:
    """Return the session label for a UTC-aware datetime.

    Args:
        dt: timezone-aware datetime. If naive, treated as UTC.

    Returns:
        One of 'ASIA', 'LONDON', 'NEW_YORK', or 'UNKNOWN'.
    """
    if dt.tzinfo is None:
        # Treat naive datetimes as UTC for simplicity
        dt = dt.replace(tzinfo=timezone.utc)

    utc = dt.astimezone(timezone.utc)
    t = utc.time()

    for win in _SESSION_WINDOWS:
        if _is_time_in_window(t, win.start_utc, win.end_utc):
            return win.name

    logger.debug("No session matched for time %s", utc)
    return "UNKNOWN"


def get_session_windows_for_date(date_dt: datetime) -> List[Tuple[str, datetime, datetime]]:
    """Return session windows (name, start_dt_utc, end_dt_utc) for the UTC date of date_dt.

    Args:
        date_dt: Any datetime; its UTC date is used as anchor.

    Returns:
        List of tuples with session name and timezone-aware UTC datetimes marking start and end.
    """
    if date_dt.tzinfo is None:
        date_dt = date_dt.replace(tzinfo=timezone.utc)
    anchor = date_dt.astimezone(timezone.utc).date()
    windows: List[Tuple[str, datetime, datetime]] = []

    for win in _SESSION_WINDOWS:
        # Determine start and end datetimes; handle windows crossing midnight
        start_dt = datetime.combine(anchor, win.start_utc, tzinfo=timezone.utc)
        end_dt = datetime.combine(anchor, win.end_utc, tzinfo=timezone.utc)
        if win.start_utc > win.end_utc:
            # crosses midnight -> end is next day
            end_dt = end_dt + timedelta(days=1)
        windows.append((win.name, start_dt, end_dt))
    return windows
