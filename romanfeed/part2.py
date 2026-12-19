""""Part 2" pairs: a journey Short that stops short of arriving, and its Part 2
a few hours later (test 40, config `shorts.part2_*`).

Why (Dec 18): a creator with 15.5M YouTube subscribers argues a plain
"subscribe" line is not a reason to follow; the video has to leave something
still to come. Our own numbers agree: round 1 of "how long would it take to
reach it?" (test 22) drew 3.1x the usual views but only 0.5 subscribers per
1,000, because the answer was already on screen. So Part 1 ends before the
answer, with a reason to subscribe, and Part 2 gives it.

  Part 1 (10 s)  the question; a probe leaves Earth and the counter races; at
                 86% of the way the probe and the counter stop, and
                 "ARRIVAL IN PART 2 / Part 2 goes up in a few hours. Subscribe
                 so you see the arrival." comes up; then the subscribe plate.
  Part 2 (10 s)  "PART 2" over the question; the probe picks up where it
                 stopped, arrives, and the counter lands on the answer at
                 Voyager 1's speed; "Light takes ..." for scale; the plate.

The drawing is the reach Short's (romanfeed/reach.py), the numbers worked out
the same way, and every distance is quoted from the NASA page it was read at.
None of these seven targets is in either reach round (tests 22 and 39), and no
fly-into picture is used, so tests 37 and 39 stay clean.

Part 1 takes positions part2_slots (1 and 7) of every run of 16 Shorts, the
two that no running test holds, and only before part2_last_hour (Central), so
Part 2 can go up the same day. Part 2 is not a slot: the first run at least
part2_gap_hours after its Part 1 posts it ahead of that run's slot Short, and
it is left out of the slot count, so every other test keeps its positions.
Tagged `part-two` plus `part-1` or `part-2`, posted to YouTube only."""
from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import numpy as np
from PIL import Image, ImageDraw

from romanfeed import reach as R
from romanfeed.reach import Source, Target, _ly
from romanfeed.render.captions import _font
from romanfeed.scale import CENTRAL, background

PART_TAG = "part-two"
PART1_TAG, PART2_TAG = "part-1", "part-2"
PART_PARENT = "part-two"   # shorts.parent_slug: kept out of the long videos' rotation

SECONDS = 10.0
STOP = 0.86                       # share of the trip Part 1 shows
P1_TRAVEL = (0.4, 5.4)            # Part 1: Earth to the stop
P1_TEASE = 5.6                    # "Arrival in Part 2" comes up
P2_TRAVEL = (0.5, 4.6)            # Part 2: the stop to the arrival
P2_LIGHT = 5.0
PLATE_SECONDS = 2.5

TEASE = "ARRIVAL IN PART 2"
TEASE_LINE = "Part 2 goes up in a few hours. Subscribe so you see the arrival."

_R3 = "read Dec 18, 2026"
_MESSIER = "https://science.nasa.gov/mission/hubble/science/explore-the-night-sky/hubble-messier-catalog/messier-"
TARGETS: tuple[Target, ...] = (
    Target("triangulum", "the Triangulum Galaxy", _ly(3e6), "3 million light-years",
           Source("NASA", _MESSIER + "33/", f"{_R3} (page updated Sep 4, 2026)",
                  "about 3 million light-years from Earth"),
           (190, 210, 255)),
    Target("hercules", "the Hercules Cluster", _ly(25_000), "25,000 light-years",
           Source("NASA", _MESSIER + "13/", f"{_R3} (page updated Sep 1, 2026)",
                  "Located 25,000 light-years from Earth"),
           (255, 236, 200)),
    Target("lagoon", "the Lagoon Nebula", _ly(5_200), "5,200 light-years",
           Source("NASA", _MESSIER + "8/", f"{_R3} (page updated Jan 23, 2026)",
                  "Located 5,200 light-years from Earth"),
           (255, 140, 170)),
    Target("cigar", "the Cigar Galaxy", _ly(12e6), "12 million light-years",
           Source("NASA", _MESSIER + "82/", f"{_R3} (page updated Feb 20, 2026)",
                  "Located 12 million light-years from Earth"),
           (255, 170, 130)),
    Target("trifid", "the Trifid Nebula", _ly(5_000), "5,000 light-years",
           Source("NASA", _MESSIER + "20/", f"{_R3} (page updated Sep 1, 2026)",
                  "located 5,000 light-years away from Earth"),
           (240, 130, 200)),
    Target("pinwheel", "the Pinwheel Galaxy", _ly(25e6), "25 million light-years",
           Source("NASA", _MESSIER + "101/", f"{_R3} (page updated Aug 26, 2026)",
                  "Located 25 million light-years away from Earth"),
           (200, 220, 255)),
    Target("m87", "Galaxy M87", _ly(54e6), "54 million light-years",
           Source("NASA", _MESSIER + "87/", f"{_R3} (page updated Apr 25, 2025)",
                  "located 54 million light-years away from Earth"),
           (255, 210, 150)),
)


# --- when ---------------------------------------------------------------------

def _central(now: datetime | None) -> datetime:
    return (now or datetime.now(timezone.utc)).astimezone(CENTRAL)


def in_window(s, now: datetime | None = None) -> bool:
    day = _central(now).date().isoformat()
    return bool(s.part2_from and s.part2_slots) and day >= s.part2_from and (
        not s.part2_until or day <= s.part2_until)


def slot_due(s, n: int, posted: int, now: datetime | None = None) -> bool:
    """Short number `n` (lifetime count, Part 2s left out) starts a pair, with
    `posted` pairs already started: a part2_slots position, a target left, and
    early enough in the Central day for Part 2 to follow the same day, and
    not before part2_first_hour (the first Part 1 went out at 12:58 am CT on
    Dec 19 and its Part 2 waited until midday)."""
    hour = _central(now).hour
    return (posted < len(TARGETS) and in_window(s, now) and n % 16 in set(s.part2_slots)
            and s.part2_first_hour <= hour < s.part2_last_hour)


def asset_id(t: Target, part: int) -> str:
    return f"part{part}:{t.id}"


def target_of(aid: str) -> Target | None:
    tid = aid.split(":", 1)[-1]
    return next((t for t in TARGETS if t.id == tid), None)


def next_target(posted_ids: list[str]) -> Target | None:
    done = set(posted_ids)
    return next((t for t in TARGETS if asset_id(t, 1) not in done), None)


@dataclass(frozen=True)
class Pending:
    target: Target
    part1_video: str
    part1_at: str


def pending(rows: list[tuple[str, str, str]], *, gap_hours: float,
            now: datetime | None = None) -> Pending | None:
    """The oldest Part 1 whose Part 2 has not gone up, if `gap_hours` have
    passed since it did. `rows` are (asset_id, youtube_id, created_at UTC) of
    the uploaded Part Shorts. A Part 2 that misses its day still goes up at the
    next run: Part 1 promised it."""
    done = {a for a, _, _ in rows}
    now = (now or datetime.now(timezone.utc)).astimezone(timezone.utc)
    for aid, vid, at in sorted(rows, key=lambda r: r[2]):
        t = target_of(aid)
        if not aid.startswith("part1:") or t is None or asset_id(t, 2) in done:
            continue
        posted = datetime.fromisoformat(at)
        if posted.tzinfo is None:
            posted = posted.replace(tzinfo=timezone.utc)
        if now - posted >= timedelta(hours=gap_hours):
            return Pending(t, vid, at)
        return None   # the oldest open pair waits; a later one never jumps it
    return None


# --- the picture --------------------------------------------------------------

def _vt(p: float) -> float:
    """The reach clock time at which a reach Short has done share `p` of the
    trip (inverse of reach.progress), so reach's frame and counter draw it."""
    p = min(max(p, 0.0), 1.0)
    u = 1 - (1 - p) ** (1 / 2.2)
    return R.TRAVEL_FROM + (R.TRAVEL_TO - R.TRAVEL_FROM) * u


def _ease_out(u: float) -> float:
    u = min(max(u, 0.0), 1.0)
    return 1 - (1 - u) ** 2


def share(part: int, t: float) -> float:
    """Share of the trip done at `t` seconds into Part `part`."""
    if part == 1:
        a, b = P1_TRAVEL
        return STOP * _ease_out((t - a) / (b - a))
    a, b = P2_TRAVEL
    return STOP + (1 - STOP) * _ease_out((t - a) / (b - a))


def badge_card(part: int, width: int, height: int) -> Image.Image:
    from romanfeed.render.cards import _centered

    s = width / 1080
    layer = R._layer(width, height)
    _centered(layer, int(height * 0.025), f"PART {part}", _font(int(40 * s), bold=True),
              (255, 214, 110, 255), blur=6)
    return layer


def tease_card(width: int, height: int) -> Image.Image:
    from romanfeed.render.cards import _centered, _wrap

    s = width / 1080
    layer = R._layer(width, height)
    d = ImageDraw.Draw(layer)
    y = _centered(layer, int(height * 0.66), TEASE, _font(int(64 * s), bold=True), (255, 214, 110, 255), blur=10)
    f = _font(int(40 * s), bold=True)
    y += int(26 * s)
    for ln in _wrap(d, TEASE_LINE, f, width * 0.86, 3):
        y = _centered(layer, y, ln, f, (235, 240, 255, 250), blur=8) + int(6 * s)
    return layer


def overlay(cfg, target: Target, part: int, *, seconds: float, link_label: str):
    from romanfeed import narration
    from romanfeed.journey.render import alpha_overlay, chain
    from romanfeed.render.cards import short_cta_card

    s = cfg.shorts
    w, h = s.width, s.height
    handle = cfg.channel.handle or cfg.channel.name
    call = narration.subscribe_call(asset_id(target, part))[1]
    end = seconds - PLATE_SECONDS
    badge = alpha_overlay(badge_card(part, w, h), 0.0, end, 0.0)
    q = alpha_overlay(R.question_card(target, w, h), 0.0, end, 0.0)
    plate = alpha_overlay(short_cta_card(w, h, full_label=link_label, handle=handle, call=call),
                          end, seconds + 1.0, 0.4)
    src = alpha_overlay(R.source_card(target, w, h), 0.0, seconds + 1.0, 0.0)
    extra = (alpha_overlay(tease_card(w, h), P1_TEASE, end + 0.4, 0.3) if part == 1
             else alpha_overlay(R.light_card(target, w, h), P2_LIGHT, end + 0.4, 0.3))
    steps = 30
    cache: dict[int, Image.Image] = {}

    def counter(t: float, fr: np.ndarray) -> np.ndarray:
        if t >= end:
            return fr
        k = int(round(share(part, t) * steps * 4))   # redrawn at most ~120 times over the trip
        card = cache.get(k)
        if card is None:
            card = cache[k] = R.counter_card(target, _vt(k / (steps * 4)), w, h)
        return alpha_overlay(card, 0.0, seconds, 0.0)(t, fr)

    return chain(src, badge, q, counter, extra, plate)


def frame(target: Target, part: int, t: float, width: int, height: int, *, bg=None, stars=None) -> np.ndarray:
    return R.frame(target, _vt(share(part, t)), width, height, bg=bg, stars=stars)


def render(target: Target, part: int, out, *, cfg, audio, link_label: str, seconds: float = SECONDS):
    from romanfeed.journey.render import encode_frames
    from romanfeed.render import ffmpeg

    s = cfg.shorts
    w, h, fps = s.width, s.height, s.fps
    bg = background(w, h)
    stars = R._stars(w, h, sum(map(ord, target.id)))   # the same sky in both parts
    over = overlay(cfg, target, part, seconds=seconds, link_label=link_label)
    n = int(round(seconds * fps))
    frames = (over(i / fps, frame(target, part, i / fps, w, h, bg=bg, stars=stars)) for i in range(n))
    silent = out.with_name(out.stem + ".silent.mp4")
    encode_frames(frames, silent, w, h, fps)
    ffmpeg.run(["-i", str(silent), "-i", str(audio), "-map", "0:v:0", "-map", "1:a:0", "-c:v", "copy",
                "-c:a", "aac", "-b:a", "192k", "-af", f"afade=t=out:st={max(0.0, seconds - 1.5):.2f}:d=1.5",
                "-t", f"{seconds:.3f}", "-movflags", "+faststart", str(out)])
    silent.unlink(missing_ok=True)
    return out


# --- words ----------------------------------------------------------------------

def title(target: Target, part: int) -> str:
    q = f"How Long Would It Take to Reach {target.name}?"
    return f"{q} Part 1 🚀" if part == 1 else f"Part 2: {q} 🚀"


def metadata(cfg, target: Target, part: int, *, link_id: str | None, link_label: str, tracks,
             part1_video: str | None = None):
    from romanfeed.publish.metadata import VideoMetadata

    music = ", ".join(dict.fromkeys(tr.title or tr.id for tr in tracks)) or "ambient"
    name = target.name[0].upper() + target.name[1:]
    lines = []
    if part == 2 and part1_video:
        lines += [f"Part 1: https://youtu.be/{part1_video}", ""]
    if link_id:
        lines += [f"Full {link_label} sleep video: https://youtu.be/{link_id}", ""]
    if part == 1:
        lines += [f"{name} is {target.shown} away. A probe sets off from Earth at Voyager 1's speed, "
                  "17 km per second. Part 2, the arrival and the answer, goes up on this channel in a few hours.",
                  ""]
    else:
        lines += [f"{name} is {target.shown} away. At Voyager 1's speed, 17 km per second, the trip would take "
                  f"about {R.fmt(*R.probe_time(target))}. Light takes {R.fmt(*R.light_time(target))}.", ""]
    lines += ["Drawn to illustrate; times worked out from NASA's figures and rounded.",
              f"Distance: {target.source.org}, {target.source.url}",
              f"Voyager 1's speed: {R.VOYAGER.org}, {R.VOYAGER.url}", "",
              f"Music: {music} (composed for this channel)"]
    handle = cfg.channel.handle.strip()
    if handle:
        lines += ["", f"Subscribe for more space: https://www.youtube.com/{handle}?sub_confirmation=1"]
    lines += ["", "#shorts #space #astronomy"]
    tags = list(dict.fromkeys([PART_TAG, PART1_TAG if part == 1 else PART2_TAG, "shorts", "space",
                               "how long would it take", "voyager 1", target.name.removeprefix("the ").lower(),
                               "space facts", "astronomy", "speed of light"]))
    return VideoMetadata(
        title=title(target, part), description="\n".join(lines)[:5000], tags=tags[:20],
        category_id=cfg.publish.category_id, privacy=cfg.shorts.privacy, made_for_kids=cfg.publish.made_for_kids)
