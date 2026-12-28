"""Fly-into Shorts: a 20-30 second flight into one real galaxy or nebula picture.

Test 16 (config `shorts.fly_into_*`, Nov 21-27): 2 of the day's 8 Shorts are
made by the journey code (romanfeed/journey) instead of the slow pan. The
picture is one the channel's long videos showed that no Short and no journey
has used, chosen the way a journey chooses one: a nebula or galaxy
(journey_subject), from a known telescope (telescope_short), not a headline
title. Its depth is estimated (the model when it can run, else brightness
layering), and the camera opens already moving, lands on a bright region by
second 3, drifts, and ends on a push into the brightest part of the picture.

On screen: the picture's name and telescope once the flight has landed, the
subscribe plate over the last seconds, and the image credit throughout. The
title is the picture's plain name with the motion ("Flying into the
Whirlpool Galaxy"); the description says how the motion is made, in the same
words as the journey videos (it is one still image, and its depth is an
estimate, not a measured distance).

Fly-into Shorts are tagged `fly-into` and never take a hook, punch-in,
anticipation or plain-title treatment, so the weekly report keeps them out
of those tests and compares them against calm-style Shorts on their own
(romanfeed/publish/shorts_styles.py). They post to YouTube only. When one
cannot be made the slot is a normal Short and the log says why
(romanfeed/shorts.py run_shorts)."""
from __future__ import annotations

import dataclasses
import logging
import re
from datetime import datetime, timezone
from zoneinfo import ZoneInfo

from PIL import Image, ImageDraw

from romanfeed.render.captions import _font
from romanfeed.sources.base import ImageAsset

log = logging.getLogger(__name__)

FLY_TAG = "fly-into"
FLY_PARENT = "fly-into"   # shorts.parent_slug: keeps them out of the long videos' rotation
AGAIN = "fly:"          # ledger key prefix when an ordinary Short already used the picture
CENTRAL = ZoneInfo("America/Chicago")
TRIES = 6                 # the shortlist: downloaded, scored like any Short's picture, best first
MAX_UPSCALE = 1.12        # the widest view may enlarge the picture at most this much
SIZE_CAP = 30_000_000     # pixels: past this a picture ranks as big as any (survey plates are 150 MP)
NAME_FADE = 0.5
# Pictures of the surroundings rather than the object, or not from the
# telescope the description would name: a ground-based survey plate of "the
# night sky around the Twin Jet Nebula" is mostly empty sky (dry run, Nov 20),
# and "one real Hubble image" would be untrue of it.
_NOT_THE_OBJECT = re.compile(
    r"ground[- ]based|sky around|around the|surroundings|wide[- ]?field|digiti[sz]ed sky survey|\bDSS\b|"
    r"finder|chart|location of|annotated|compass|compared|comparison|side by side|illustration|artist|"
    r"impression|animation|zoom|mosaic of the sky|wide view|map\b|diagram|overlay|label+ed|scale bar|"
    # a headline about the picture rather than its name (fourth dry run: "NASA's
    # Hubble Finds Life is Too Fast, Too Furious for This Runaway Galaxy")
    r"\b(?:finds|found|reveals|captures|spots|sees|snaps|shows|catches|probes|peers|spies|uncovers|discovers|"
    r"is|are|was|were)\b", re.I)
PLATE_SECONDS = 2.5       # the subscribe plate covers the end of the reveal


def more_window(s, now: datetime | None = None) -> bool:
    """Whether test 37's window (more fly-into Shorts a day) is open."""
    now = now or datetime.now(timezone.utc)
    day = now.astimezone(CENTRAL).date().isoformat()
    return bool(getattr(s, "fly_more_until", "") and getattr(s, "fly_more_per_day", 0)) and (
        not s.fly_more_from or day >= s.fly_more_from) and day <= s.fly_more_until


def in_window(s, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    day = now.astimezone(CENTRAL).date().isoformat()
    return more_window(s, now) or bool(s.fly_into_until and s.fly_into_slots and s.fly_into_per_day) and (
        not s.fly_into_from or day >= s.fly_into_from) and day <= s.fly_into_until


def slots(s, now: datetime | None = None) -> set[int]:
    """The fly-into positions in every run of 16 Shorts at `now`."""
    base = set(s.fly_into_slots or [])
    return base | set(s.fly_more_slots or []) if more_window(s, now) else base


def cap(s, now: datetime | None = None) -> int:
    """Fly-into Shorts allowed in any 24 hours at `now`."""
    return s.fly_more_per_day if more_window(s, now) else s.fly_into_per_day


def slot_due(s, n: int, now: datetime | None = None) -> bool:
    """Whether Short number `n` (lifetime count) is a fly-into slot.

    The slots are positions in every run of 16 Shorts, like the sky-event
    ones (romanfeed/sky_events.py slot_due). Hook and calm alternate on n % 2
    (shorts.hook_every 2), the opening tests on n // 2 % 2 and the title test
    on n // 4 % 2. The sky-event slots [0, 6, 11, 13] take one of each
    combination whose three bits add up to an even number; the default
    [2, 4, 9, 15] takes one of each odd one. So each test loses the same
    number from both sides, and while both run the other 8 Shorts in 16 hold
    every combination exactly once. 4 in 16: 2 a day at 8 a day."""
    return in_window(s, now) and n % 16 in slots(s, now)


def is_the_object(asset: ImageAsset) -> bool:
    """False for a picture of an object's surroundings, a chart, a comparison,
    an illustration or a ground-based survey plate (judged on title and credit)."""
    return not _NOT_THE_OBJECT.search(f"{asset.title} {asset.credit}")


_CLASS = r"(?:Nebula|Galaxy|Galaxies|Cluster|Remnant|Quintet|Sextet|Triplet|Cloud)"
# Capitalised words before a class word, the class word not possessive
# ("the Andromeda Galaxy's giant stellar stream" is not the galaxy).
_PROPER = re.compile(rf"((?:[A-Z][\w'’.-]*\s+){{1,4}}{_CLASS})\b(?!['’])")
_SPECIAL = re.compile(r"\b(Pillars of Creation|Cosmic Cliffs|Mystic Mountain)\b", re.I)
_DESIGNATION = re.compile(r"\b(?:NGC|IC|UGC|Arp|Abell|ESO|RCW|LEDA|Messier)\s?-?\d+(?:-\d+)?[A-Za-z]?\b|\bM\s?\d{1,3}\b")
# Words that describe a kind of object rather than name one ("Barred Spiral
# Galaxy", "Word Bank: Dwarf Galaxy": the third dry run's pick, Nov 20).
_GENERIC = {
    "a", "an", "the", "of", "barred", "spiral", "dwarf", "elliptical", "irregular", "lenticular", "ring", "ghost",
    "giant", "massive", "distant", "nearby", "bright", "faint", "peculiar", "interacting", "starburst", "majestic",
    "planetary", "emission", "reflection", "dark", "globular", "open", "star", "stellar", "supernova", "galaxy",
    "galaxies", "nebula", "cluster", "remnant", "hubble", "webb", "hubble's", "webb's", "hubble’s",
    "webb’s", "nasa", "esa", "word", "bank", "new", "young", "old", "active", "edge-on", "face-on", "tiny",
    "huge", "isolated", "lonely", "cosmic", "colourful", "colorful", "spectacular", "beautiful", "image", "view",
    "this", "that", "compact", "runaway", "early", "radio", "distorted", "disrupted", "merging", "jellyfish",
    "big", "ancient", "dancing", "caught", "marching", "across", "field", "unveils", "myriad",
    "multi-wavelength", "infrared", "ultraviolet", "unusual", "mysterious", "hidden", "first", "last", "galactic"}


def object_name(asset: ImageAsset) -> str | None:
    """The object's own name as the archive title gives it: "Whirlpool
    Galaxy", "Cat's Paw Nebula", "Pillars of Creation", "NGC 1300", or None
    when the title names no one object (a kind of galaxy, part of one, a
    headline). A fly-into Short's title is this name and nothing else."""
    title = asset.title or ""
    m = _SPECIAL.search(title)
    if m:
        return m.group(1)
    for m in _PROPER.finditer(title):
        words = m.group(1).split()
        while words[:-1] and words[0].lower() in _GENERIC:
            words.pop(0)
        if len(words) > 1:
            return " ".join(words)
    m = _DESIGNATION.search(title)
    return re.sub(r"\s+", " ", m.group(0)) if m else None


def rank_key(asset: ImageAsset, weights: dict[str, float] | None = None) -> tuple[float, int]:
    """For the shortlist: the subject test's winner (galaxies,
    shorts.subject_weights) first, then bigger, up to SIZE_CAP. The
    shortlist is then ordered by how strong the picture looks, like any
    Short's (shorts.ranked_candidates)."""
    from romanfeed.why import subject

    return (weights or {}).get(subject(asset), 0.0), min(asset.width * asset.height, SIZE_CAP)


def fits(width: int, height: int, out_w: int, out_h: int) -> bool:
    """Whether a picture is big enough to fly into on a vertical screen: the
    widest view enlarges it at most MAX_UPSCALE (the flight closes in from
    there, as far as the picture's detail allows)."""
    if width <= 0 or height <= 0:
        return False
    return max(out_w / width, out_h / height) <= MAX_UPSCALE


def name(asset: ImageAsset) -> str:
    """"the Whirlpool Galaxy", "NGC 602": the object's name with the journey
    videos' article rule."""
    from romanfeed.journey.metadata import with_article

    obj = object_name(asset) or asset.title
    if re.search(rf"\bthe\s+{re.escape(obj)}", asset.title or "", re.I):
        return "the " + obj        # the archive says "The Cat's Paw Nebula"
    n = with_article(obj)
    return "the " + n[4:] if n.startswith("The ") else n


def title(asset: ImageAsset) -> str:
    return f"Flying into {name(asset)}"[:100]


def metadata(cfg, asset: ImageAsset, *, link_id: str | None, link_label: str, tracks, depth_source: str):
    """Title, description and tags, in the Shorts' usual shape."""
    from romanfeed.journey.metadata import DEPTH_WORDS, journey_subject
    from romanfeed.publish.metadata import VideoMetadata, lead_name
    from romanfeed.telescopes import telescope_line, telescope_short

    lead = lead_name(asset.title, limit=60) or asset.title
    tele = telescope_short(asset)
    line = telescope_line(asset)
    music = ", ".join(dict.fromkeys(t.title or t.id for t in tracks)) or "ambient"
    lines = []
    if link_id:
        lines += [f"Full {link_label} sleep video: https://youtu.be/{link_id}", ""]
    lines += [
        f"{lead}." + (f" {line}." if line else ""),
        f"Flying into {name(asset)}: every frame of this Short comes from one real "
        f"{tele + ' ' if tele else ''}image. Nothing is added or painted in. {DEPTH_WORDS[depth_source]}",
        "",
        f"Image: {asset.credit or asset.source}",
        f"Music: {music} (composed for this channel)",
    ]
    handle = cfg.channel.handle.strip()
    if handle:
        lines += ["", f"Subscribe for more space to fall asleep to: https://www.youtube.com/{handle}?sub_confirmation=1"]
    lines += ["", "#shorts #space #sleep"]
    subject = journey_subject(asset) or "space"
    tags = list(dict.fromkeys([FLY_TAG, "shorts", "space", "flying into space", "space journey",
                               f"{subject} flythrough", lead.lower(), *(t.lower() for t in [tele] if t), subject,
                               "space for sleep", "relaxing space"]))
    return VideoMetadata(
        title=title(asset), description="\n".join(lines)[:5000], tags=tags[:20],
        category_id=cfg.publish.category_id, privacy=cfg.shorts.privacy, made_for_kids=cfg.publish.made_for_kids)


def credit_card(asset: ImageAsset, width: int, height: int) -> Image.Image:
    """The image credit, small, just above the Shorts player's bottom fifth."""
    from romanfeed.render.cards import _centered, _wrap

    s = width / 1080
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    small = _font(int(26 * s))
    lines = _wrap(d, f"Image: {asset.credit or asset.source}", small, width * 0.80, 2)
    y = int(height * 0.79) - len(lines) * int(34 * s)
    for ln in lines:
        y = _centered(layer, y, ln, small, (225, 230, 240, 230), blur=6) + int(8 * s)
    return layer


# Test 43: a fly-into Short has no voice, so its plate is the whole ask; it
# says "Subscribe" and the reason, in two lines on the plate. True every day
# Dec 21-27: four fly-into
# Shorts a day (test 37) fly into a real nebula or galaxy picture.
REASON_PLATE = "Subscribe: we fly into real space every day"


def overlay(cfg, asset: ImageAsset, *, seconds: float, link_label: str, end_card: bool = False,
            reason: bool = False):
    """The cards, as one overlay(seconds, frame) for render_journey_short:
    nothing but the credit until the flight lands (it opens already moving,
    with no title card), the name and telescope until the final reveal
    starts, the subscribe plate over its last seconds."""
    from romanfeed import narration
    from romanfeed.curation.selector import is_earth
    from romanfeed.journey.render import alpha_overlay, chain
    from romanfeed.journey.short import PAYOFF_BY, REVEAL_FOR
    from romanfeed.render.cards import short_cta_card, short_overlay

    s = cfg.shorts
    handle = cfg.channel.handle or cfg.channel.name
    call = narration.subscribe_call(asset.asset_id, earth=is_earth(asset))[1]
    if reason and not is_earth(asset):
        call = REASON_PLATE   # test 43: the plate gives a reason to subscribe
    # On screen, the same name as the title ("Antennae Galaxies", not the
    # archive's "Antennae Galaxies reloaded").
    shown = dataclasses.replace(asset, title=object_name(asset) or asset.title)
    named = short_overlay(shown, s.width, s.height, full_label=link_label, handle=handle, cta=False)
    plate = short_cta_card(s.width, s.height, full_label=link_label, handle=handle, call=call)
    layers = [
        alpha_overlay(named, PAYOFF_BY, seconds - REVEAL_FOR, NAME_FADE),
        alpha_overlay(plate, seconds - PLATE_SECONDS, seconds + 1.0, 0.4),
        alpha_overlay(credit_card(asset, s.width, s.height), 0.0, seconds + 1.0, 0.0),
    ]
    if end_card:
        # Test 35: the big SUBSCRIBE card from test 20 over the last seconds.
        from romanfeed.render.cards import short_end_card
        card = short_end_card(s.width, s.height, channel_name=cfg.channel.name)
        layers.append(alpha_overlay(card, max(seconds - s.end_card_seconds, 0.0), seconds + 1.0, 0.3))
    return chain(*layers)
