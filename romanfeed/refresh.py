"""Format refresh, Dec 22 - Jan 4 (tests.md, test 44).

Alex, Dec 21: the Shorts are stale, "the same monotone voice every single
video". Inside refresh_from..refresh_until (Central):

- every narrated hook Short is read by one of several lively voices, picked
  by the picture, a little faster than before;
- a picture released in the last NEWS_DAYS days opens on its release date
  and Alex's own hook ("you're one of the first people to ever see this");
- half the regular hook Shorts ((n // 2) odd) become "imagined worlds": the
  real facts first, then a clearly labeled imagined part grounded in what is
  physically possible there, and a question to the viewer.

Every imagined line says it is imagined, in the voice, on screen (the
captions) and in the description. Nothing here invents a fact about the
picture: the imagined part speaks in "could" and "picture", and the numbers
it uses are general ones about galaxies, nebulae and clusters.
"""
from __future__ import annotations

import hashlib
from datetime import date, datetime, timedelta, timezone

from romanfeed.sources.base import ImageAsset

IMAGINED_TAG = "imagined-world"
NEWS_TAG = "news-release"
VOICE_TAG_PREFIX = "voice-"
NEWS_DAYS = 21
IMAGINE_MARK = "Now let's imagine."
IMAGINED_NOTE = ("The second half of this Short is imagined: a guess at what could be there, "
                 "based on what is physically possible. The picture and the facts before it are real.")

# Said after the real facts. Each line is labeled by the voice itself
# ("let's imagine", "picture", "could"), and the general numbers are the
# usual estimates for objects of that kind, not claims about this one.
IMAGINE_LINES: dict[str, list[str]] = {
    "galaxy": [
        IMAGINE_MARK,
        "A galaxy like this holds billions of stars, and if it's anything like ours, "
        "many of them have rocky planets where water could stay liquid.",
        "Picture one: oceans under a sky full of stars, with nobody there to see them. Or somebody.",
        "What do you think lives there? Tell me in the comments.",
    ],
    "nebula": [
        IMAGINE_MARK,
        "Clouds like this are where new stars and planets are born.",
        "Picture standing on a young planet here: a glowing pink and blue sky, "
        "new suns switching on, and a surface still too hot for life. For now.",
        "What would you name that world? Tell me in the comments.",
    ],
    "cluster": [
        IMAGINE_MARK,
        "In a crowd of stars like this, a planet's night sky could hold thousands of bright stars.",
        "Picture a world where it never gets truly dark, and nobody has ever seen a black night sky.",
        "What would life be like there? Tell me in the comments.",
    ],
    "other": [
        IMAGINE_MARK,
        "Somewhere out there, there could be a planet where someone is looking back at us.",
        "Picture their sky, and our Sun as one faint dot in it.",
        "What do you think they'd see? Tell me in the comments.",
    ],
}


def in_window(s, now: datetime | None = None) -> bool:
    from romanfeed.shorts import _in_window
    return _in_window(s.refresh_from, s.refresh_until, now)


def voice_for(s, asset_id: str) -> str:
    """One of the refresh voices, the same for a picture every time."""
    voices = list(s.refresh_voices) or [s.hook_voice]
    return voices[int(hashlib.sha1(asset_id.encode()).hexdigest(), 16) % len(voices)]


def voice_tag(voice: str) -> str:
    return VOICE_TAG_PREFIX + voice.rsplit("-", 1)[-1].lower()


def imagine_due(s, n: int, now: datetime | None = None) -> bool:
    """Short n (lifetime count) is an imagined-world Short: (n // 2) odd, inside the window."""
    return in_window(s, now) and (n // 2) % 2 == 1


def imagine_lines(asset: ImageAsset) -> list[str]:
    from romanfeed.why import subject
    return IMAGINE_LINES.get(subject(asset), IMAGINE_LINES["other"])


def released(asset: ImageAsset) -> date | None:
    try:
        return date.fromisoformat((asset.date or "")[:10])
    except ValueError:
        return None


def news_opener(asset: ImageAsset, now: datetime | None = None) -> str | None:
    """Alex's hook (Dec 7) for a picture released in the last NEWS_DAYS days,
    with the release date said, or None."""
    day = released(asset)
    today = (now or datetime.now(timezone.utc)).date()
    if day is None or not (today - timedelta(days=NEWS_DAYS) <= day <= today):
        return None
    when = f"{day:%B} {day.day}"
    return f"This picture came out on {when}. You're one of the first people to ever see it."
