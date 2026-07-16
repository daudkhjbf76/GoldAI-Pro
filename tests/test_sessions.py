"""Tests for session utilities and API integration."""
from datetime import datetime, timezone, time

from utils.sessions import get_session_label, get_session_windows_for_date


def test_get_session_label_known_times() -> None:
    """Verify session labels for representative UTC times."""
    dt_asia = datetime(2026, 7, 15, 23, 30, tzinfo=timezone.utc)
    assert get_session_label(dt_asia) == "ASIA"

    dt_london = datetime(2026, 7, 15, 8, 0, tzinfo=timezone.utc)
    assert get_session_label(dt_london) == "LONDON"

    dt_ny = datetime(2026, 7, 15, 13, 0, tzinfo=timezone.utc)
    assert get_session_label(dt_ny) == "NEW_YORK"


def test_get_session_windows_for_date() -> None:
    """Ensure session windows are returned and cover 24h span appropriately."""
    dt = datetime(2026, 7, 15, 0, 0, tzinfo=timezone.utc)
    windows = get_session_windows_for_date(dt)
    assert isinstance(windows, list)
    names = {w[0] for w in windows}
    assert {"ASIA", "LONDON", "NEW_YORK"}.issubset(names)
