"""Exact publish times (tests.md, Dec 28).

GitHub starts scheduled jobs hours late: on Dec 27 the evening Shorts slots
of 4:10, 6:40 and 8:40pm Central ran at 8:02pm, 1:21am and 4:23am, and the
long videos meant for 8pm went public at 2:50 and 3:20am. So a job no longer
decides when a video goes public. It uploads whenever GitHub runs it, private
with YouTube's own `publishAt`, and YouTube makes the video public at the
time asked for.

All slot times are Central ("HH:MM"). Nothing here talks to YouTube.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta, timezone
from typing import Callable
from zoneinfo import ZoneInfo

CENTRAL = ZoneInfo("America/Chicago")
LEAD = timedelta(minutes=20)       # room for the upload and YouTube's processing
BOOK_LEAD = timedelta(minutes=10)  # the least YouTube gets once the file is up
AHEAD = timedelta(hours=24)        # Shorts are booked this far ahead
LATE_OK = timedelta(hours=4)       # a long video this late still goes out at once
RENDER = timedelta(hours=2)        # what the day's long videos take to make and upload


def _time(hhmm: str) -> time:
    h, _, m = str(hhmm).partition(":")
    return time(int(h), int(m))


def check(slots: list[str], what: str) -> None:
    """Raise ValueError for anything that is not a list of "HH:MM"."""
    for t in slots:
        try:
            _time(t)
        except ValueError as exc:
            raise ValueError(f"{what}: {t!r} is not HH:MM") from exc


def upcoming(slots: list[str], now: datetime, *, lead: timedelta = LEAD, ahead: timedelta = AHEAD
             ) -> list[tuple[datetime, str]]:
    """(UTC time, "HH:MM") of every slot from now + lead to now + ahead, soonest first."""
    first = now.astimezone(CENTRAL).date()
    out = []
    for d in range(4):
        for s in slots:
            at = datetime.combine(first + timedelta(days=d), _time(s), CENTRAL).astimezone(timezone.utc)
            if now + lead <= at <= now + ahead:
                out.append((at, s))
    return sorted(out)


def day_time(hhmm: str, day: date) -> datetime:
    """`hhmm` Central on `day`, in UTC."""
    return datetime.combine(day, _time(hhmm), CENTRAL).astimezone(timezone.utc)


def daily_time(hhmm: str, now: datetime) -> datetime | None:
    """When a once-a-day video goes public: today's `hhmm` Central if that is
    still ahead, None (at once) up to LATE_OK after it, else tomorrow's."""
    if not hhmm:
        return None
    today = now.astimezone(CENTRAL).date()
    for d in (-1, 0, 1):
        at = day_time(hhmm, today + timedelta(days=d))
        if at >= now + LEAD:
            return at
        if now <= at + LATE_OK:
            return None
    return None


def due_day(hhmm: str, now: datetime, done: Callable[[date], bool]) -> date | None:
    """The Central day whose long videos a run starting now should make: the
    soonest day not `done` whose `hhmm` is at most a day ahead and can still be
    met (or missed by LATE_OK at most) after rendering. None: nothing is due."""
    today = now.astimezone(CENTRAL).date()
    for d in (-1, 0, 1):
        day = today + timedelta(days=d)
        at = day_time(hhmm, day)
        if now + RENDER <= at + LATE_OK and at <= now + AHEAD and not done(day):
            return day
    return None


def rfc3339(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
