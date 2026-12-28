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

from datetime import datetime, time, timedelta, timezone
from zoneinfo import ZoneInfo

CENTRAL = ZoneInfo("America/Chicago")
LEAD = timedelta(minutes=20)       # room for the upload and YouTube's processing
AHEAD = timedelta(hours=48)        # never book further ahead than this
LATE_OK = timedelta(hours=4)       # a long video this late still goes out at once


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


def upcoming(slots: list[str], now: datetime) -> list[tuple[datetime, str]]:
    """(UTC time, "HH:MM") of every slot from now + LEAD to now + AHEAD, soonest first."""
    first = now.astimezone(CENTRAL).date()
    out = []
    for d in range(4):
        for s in slots:
            at = datetime.combine(first + timedelta(days=d), _time(s), CENTRAL).astimezone(timezone.utc)
            if now + LEAD <= at <= now + AHEAD:
                out.append((at, s))
    return sorted(out)


def choose(slots: list[str], taken: set[datetime], now: datetime, *, reserved: list[str] = (),
           use_reserved: bool = False, ok=None) -> datetime | None:
    """The next free slot, or None when the next two days are full.

    `reserved` slots are kept for one kind of Short (`use_reserved`): that
    kind takes the first free one, and any other slot only when they are all
    gone. Every other Short leaves them alone unless the next 24 hours hold
    nothing else. `ok(at)` can turn a slot down."""
    free = [(at, s) for at, s in upcoming(slots, now) if at not in taken and (ok is None or ok(at))]
    mine = [at for at, s in free if (s in reserved) == use_reserved]
    if use_reserved:
        return (mine or [at for at, _ in free] or [None])[0]
    day = now + timedelta(hours=24)
    for pool in ([at for at in mine if at <= day], [at for at, _ in free if at <= day], [at for at, _ in free]):
        if pool:
            return pool[0]
    return None


def daily_time(hhmm: str, now: datetime) -> datetime | None:
    """When a once-a-day video goes public: today's `hhmm` Central if that is
    still ahead, None (at once) up to LATE_OK after it, else tomorrow's."""
    if not hhmm:
        return None
    today = now.astimezone(CENTRAL).date()
    for d in (-1, 0, 1):
        at = datetime.combine(today + timedelta(days=d), _time(hhmm), CENTRAL).astimezone(timezone.utc)
        if at >= now + LEAD:
            return at
        if now <= at + LATE_OK:
            return None
    return None


def rfc3339(at: datetime) -> str:
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")
