"""Title, description, and tags for one video.

Everything comes from the channel config templates plus the actual assets in
the video, so every upload is unique and carries real image credits. That
credit list doubles as the value-add YouTube's inauthentic-content policy
looks for: a viewer can see what they are looking at and who imaged it."""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from romanfeed.audio.library import Track
from romanfeed.config import ChannelConfig
from romanfeed.sources.base import ImageAsset
from romanfeed.telescopes import GROUND_ARCHIVES, TELESCOPES, is_ground, telescope_short, telescopes_for

DEFAULT_DESCRIPTION = """{hook}

{subscribe}

{tagline}

IN THIS VIDEO
{chapters}

IMAGE CREDITS
{credits}

MUSIC
{music}

{roman_note}

A new space sleep video every day.
https://spacescreens.app
Not affiliated with or endorsed by NASA or ESA.

{hashtags}
"""

# The first two lines are what search shows under the title, so they carry the
# phrases sleep-searchers type, in a sentence a person would write.
HOOK_SLEEP = (
    "{length} of deep sleep music with slow views of real {telescopes} space telescope images. "
    "The screen fades to black after {dark_after} so the light won't keep you awake; the music plays on."
)
HOOK_SLEEP_NO_DARK = "{length} of deep sleep music with slow views of real {telescopes} space telescope images. Put it on, dim the lights, and let it run."
HOOK = (
    "{length} of relaxing space music for sleep, study and calm: slow views across {n_images} real "
    "{telescopes} space telescope images, opening on {lead}."
)
HASHTAGS = "#sleepmusic #space #deepsleep"
# Earth-from-orbit videos: photos taken by astronauts, not telescope images.
EARTH_HOOK = (
    "{length} of relaxing space music for sleep, study and calm: slow views across {n_images} real photos "
    "of Earth taken from the International Space Station, opening on {lead}."
)
EARTH_HOOK_SLEEP = (
    "{length} of deep sleep music with slow views of Earth from the International Space Station: city lights, "
    "auroras and sunrises over the planet. The screen fades to black after {dark_after} so the light won't keep "
    "you awake; the music plays on."
)
EARTH_HOOK_SLEEP_NO_DARK = ("{length} of deep sleep music with slow views of Earth from the International Space "
                            "Station. Put it on, dim the lights, and let it run.")

# Ocean channel (channel.subject: ocean): real sea photos, credited to their
# photographers, with the channel's own composed music.
OCEAN_DESCRIPTION = """{hook}

{subscribe}

{tagline}

IN THIS VIDEO
{chapters}

PHOTO CREDITS
{credits}
Every photo is public domain or Creative Commons Attribution (CC BY); each licence is named beside its photographer.

MUSIC
{music}
Original music composed for this channel. Free of copyright claims.

ABOUT {channel_upper}
Real underwater and ocean photography, shown slowly, with calm original music for sleep, study and rest.

A new ocean video every day.
{website}

{hashtags}
"""
OCEAN_HOOK = (
    "{length} of calm ocean music for sleep, study and relaxing: slow views across {n_images} real underwater "
    "and ocean photos, opening on {lead}."
)
OCEAN_HOOK_SLEEP = (
    "{length} of deep sleep ocean music with slow views of reefs, whales and open water. The screen fades to "
    "black after {dark_after} so the light won't keep you awake; the music and soft waves play on."
)
OCEAN_HOOK_SLEEP_NO_DARK = ("{length} of deep sleep ocean music with slow views of reefs, whales and open water. "
                            "Put it on, dim the lights, and let it run.")
OCEAN_HASHTAGS = "#oceansounds #sleepmusic #relaxingmusic"
OCEAN_SUBSCRIBE = "Subscribe for a new calm ocean video every day: https://www.youtube.com/{handle}?sub_confirmation=1"


def pick_ocean_subject(assets: list[ImageAsset]) -> str:
    themes = {
        "Coral Reef": ("reef", "coral"), "Whales": ("whale",), "Sea Turtles": ("turtle",),
        "Jellyfish": ("jelly", "medusa"), "Kelp Forest": ("kelp",), "Sharks & Rays": ("shark", "manta", " ray"),
        "Dolphins": ("dolphin",), "Ocean Waves": ("wave", "surf"), "Deep Sea": ("deep sea", "deep-sea", "abyss"),
    }
    scores = {k: 0 for k in themes}
    for a in assets:
        blob = f" {a.title} {' '.join(a.keywords[:2])}".lower()
        for theme, hints in themes.items():
            if any(h in blob for h in hints):
                scores[theme] += 1
    if not any(scores.values()):
        return "Underwater"
    top = max(scores.values())
    # On a tie the opening photo's theme wins, so the title's two names agree.
    lead = f" {assets[0].title} {' '.join(assets[0].keywords[:2])}".lower() if assets else ""
    tied = [k for k, v in scores.items() if v == top]
    return next((k for k in tied if any(h in lead for h in themes[k])), tied[0])


# Aviation channel (channel.subject: aviation): real flight photos, credited
# to their photographers, with the channel's own composed music and cabin hum.
AVIATION_DESCRIPTION = """{hook}

{subscribe}

{tagline}

IN THIS VIDEO
{chapters}

PHOTO CREDITS
{credits}
Every photo is public domain or Creative Commons Attribution (CC BY); each licence is named beside its photographer.

MUSIC
{music}
Original music composed for this channel, over a soft airplane cabin hum. Free of copyright claims.

ABOUT {channel_upper}
Real photos of airliners and vintage aircraft in flight, views above the clouds, sunsets from the window and runways at night, shown slowly, with calm original music for sleep, study and rest.

A new calm flight every day.
{website}
Not affiliated with or endorsed by any airline or aircraft maker.

{hashtags}
"""
AVIATION_HOOK = (
    "{length} of airplane white noise and calm music for sleep, study and relaxing: soft cabin hum and slow "
    "views across {n_images} real photos of aircraft, skies and night runways, opening on {lead}."
)
AVIATION_HOOK_SLEEP = (
    "{length} of airplane white noise for deep sleep, with slow views above the clouds, sunsets and night "
    "runways. The screen fades to black after {dark_after} so the light won't keep you awake; the cabin hum "
    "and music play on."
)
AVIATION_HOOK_SLEEP_NO_DARK = ("{length} of airplane white noise for deep sleep, with slow views above the clouds, "
                               "sunsets and night runways. Put it on, dim the lights, and let it run.")
AVIATION_HASHTAGS = "#airplanewhitenoise #sleepmusic #relaxingmusic"
AVIATION_SUBSCRIBE = ("Subscribe for a new calm flight every day: "
                      "https://www.youtube.com/{handle}?sub_confirmation=1")


def pick_aviation_subject(assets: list[ImageAsset]) -> str:
    themes = {
        "Night Flight": ("night", "runway lights", "approach lights", "city lights", "moon", "aurora", "stars"),
        "Sunset Flight": ("sunset", "sunrise", "dusk", "dawn", "golden hour", "twilight"),
        "Above the Clouds": ("cloud", "above the", "stratosphere", "overcast"),
        "Vintage Aircraft": ("vintage", "historic", "classic", "dc-3", "dc-6", "constellation", "tiger moth",
                             "biplane", "trimotor", "ju 52", "piper cub", "stearman", "beech 18", "de havilland"),
        "Airliners": ("airliner", "boeing", "airbus", "concorde", "embraer", "747", "777", "787", "737", "a380",
                      "a350", "a330", "a320"),
        "Contrails": ("contrail", "vapor trail", "vapour trail", "condensation trail"),
    }
    scores = {k: 0 for k in themes}
    for a in assets:
        blob = f" {a.title} {' '.join(a.keywords[:2])}".lower()
        for theme, hints in themes.items():
            if any(h in blob for h in hints):
                scores[theme] += 1
    if not any(scores.values()):
        return "Above the Clouds"
    top = max(scores.values())
    # On a tie the opening photo's theme wins, so the title's two names agree.
    lead = f" {assets[0].title} {' '.join(assets[0].keywords[:2])}".lower() if assets else ""
    tied = [k for k, v in scores.items() if v == top]
    return next((k for k in tied if any(h in lead for h in themes[k])), tied[0])


ROMAN_NOTE = (
    "ABOUT {channel_upper}\n"
    "Real images from Hubble, Webb and other public NASA and ESA archives, shown slowly. "
    "When NASA's Nancy Grace Roman Space Telescope begins releasing science images in 2027, "
    "they appear here automatically."
)


@dataclass
class VideoMetadata:
    title: str
    description: str
    tags: list[str] = field(default_factory=list)
    category_id: str = "28"
    privacy: str = "private"
    made_for_kids: bool = False
    chapters: list[tuple[float, str]] = field(default_factory=list)
    # Altered or synthetic content (YouTube's disclosure): the cozy scenes
    # are AI-generated. Telescope imagery is real and leaves this False.
    synthetic: bool = False
    # RFC 3339 time YouTube makes the video public by itself
    # (romanfeed/publish/schedule.py); blank = public as soon as it is up.
    publish_at: str = ""


def _hms(seconds: float) -> str:
    s = int(seconds)
    h, rem = divmod(s, 3600)
    m, s = divmod(rem, 60)
    return f"{h}:{m:02d}:{s:02d}" if h else f"{m}:{s:02d}"


def length_text(seconds: float) -> str:
    """'8 Hours', '1 Hour', '45 Minutes' — for titles and descriptions."""
    hours = seconds / 3600
    if hours >= 1:
        n = int(round(hours))
        return f"{n} Hour{'s' if n != 1 else ''}"
    mins = max(int(round(seconds / 60)), 1)
    return f"{mins} Minute{'s' if mins != 1 else ''}"


def pick_subject(assets: list[ImageAsset]) -> str:
    """A human subject for the title: the most common broad theme in the set."""
    themes = {
        "Nebulae": ("nebula",), "Galaxies": ("galaxy", "galaxies"), "Star Clusters": ("cluster",),
        "Deep Fields": ("deep field",), "Planets": ("jupiter", "saturn", "mars", "planet"),
        "Roman Telescope Images": ("roman",),
    }
    scores = {k: 0 for k in themes}
    for a in assets:
        blob = f"{a.title} {' '.join(a.keywords)}".lower()
        for theme, hints in themes.items():
            if any(h in blob for h in hints):
                scores[theme] += 1
    # Roman is the headline act: any Roman science image makes it the subject.
    if scores["Roman Telescope Images"] > 0:
        return "Roman Telescope Images"
    best = max(scores, key=scores.get)
    return best if scores[best] > 0 else "Deep Space"


def _clip_title(title: str, limit: int = 80) -> str:
    """Chapter captions are capped so the description stays under YouTube's
    5000 characters. A hard slice cuts mid-word ("...over 160,000 lig"), so
    fall back to the last word boundary and mark the cut."""
    text = " ".join(title.split())
    if len(text) <= limit:
        return text
    head = text[: limit - 1]
    cut = head.rsplit(" ", 1)[0] if " " in head else head
    return cut.rstrip(" ,;:-") + "\u2026"


# Archive titles carry instrument tags ("(NIRCam Image)") and long subtitles
# after a dash ("Westerlund 2 - Hubble's 25th anniversary image"). Neither
# belongs in a video title.
_PAREN_SUFFIX = re.compile(r"\s*\([^()]*\)\s*$")
_DASH_TAIL = re.compile(r"\s+[-–—]\s+.*$", re.DOTALL)
_TRAILING_JUNK = " \t.,;:-–—…"


def _shorten(text: str, limit: int) -> str:
    """Cut to at most `limit` characters, at a word boundary where there is one."""
    text = " ".join(text.split())
    if len(text) <= limit:
        return text
    if limit <= 0:
        return ""
    head = text[:limit]
    cut = head.rsplit(" ", 1)[0] if " " in head else head
    return cut.rstrip(_TRAILING_JUNK) or head.rstrip(_TRAILING_JUNK)


# NOAA sanctuary file names open on the sanctuary's code ("FKNMS green moray
# eel", "NMSAS Rose Atoll"); viewers don't know them, so the title drops them.
_SANCTUARY_CODE = re.compile(r"^(?:[A-Z]{0,6}NMS[A-Z]{0,3}|NOAA|NMFS|NPS)\b[\s·:,-]*")


def _ocean_lead(title: str) -> str:
    text = re.sub(r"\s*\([^)]*\)", "", title).strip(" ,-")
    # The code comes off before the "· site · uploader" tail, or "NMSAS · swains
    # island" would keep only "NMSAS" (the Nov 4 titles did).
    trimmed = _SANCTUARY_CODE.sub("", text).strip(" ,-·")
    text = trimmed or text
    text = re.sub(r"\s*·.*$", "", text).strip(" ,-")  # "Spinner Dolphins · Flickr · uploader"
    return text[:1].upper() + text[1:]


# Spotter-style file names carry the airframe's registration, its serial and
# the date ("British Airways Boeing 747-436 G-BNLN c/n 24047 2009-06-12");
# the title keeps the plane and the place.
_SERIAL = re.compile(r"\b(?:c/n|msn|s/n|cn|ln)[\s.:#]*\d[\d/-]*\b", re.I)
_ISO_DATE = re.compile(r"\b(?:19|20)\d{2}[-./]\d{1,2}[-./]\d{1,2}\b")


def _aviation_lead(title: str) -> str:
    from romanfeed.curation.selector import AIRCRAFT_REG

    text = re.sub(r"\s*[(\[][^)\]]*[)\]]", "", title).strip(" ,-")   # airline codes, registrations, Latin
    text = re.sub(r"\s*·.*$", "", text).strip(" ,-")                    # "· Flickr · uploader"
    text = re.sub(rf"\b{AIRCRAFT_REG}\b", " ", text)
    text = _ISO_DATE.sub(" ", _SERIAL.sub(" ", text))
    text = re.sub(r"\s+([,;:])", r"\1", " ".join(text.split())).strip(" ,;:-")
    text = re.sub(r"(?:\s+(?:at|in|on|of|over|from|near|with|and|-))+$", "", text, flags=re.I)
    return text[:1].upper() + text[1:] if text else title.strip()


def display_name(asset: ImageAsset) -> str:
    """The name a photo goes by on screen and in titles, before shortening.
    Aviation photos lose their registrations and serials; everything else is
    shown as the archive names it."""
    if asset.keywords[:1] == ["aviation"]:
        return _aviation_lead(asset.title)
    return asset.title


def lead_name(title: str, limit: int = 40) -> str:
    """A short human name for one image, for the title's {lead} token.

    Chapters show the asset title nearly verbatim; a title has far less room
    and is read at a glance, so the archive furniture comes off: a trailing
    parenthetical instrument tag, anything after a dash, trailing ellipsis
    from an already-clipped title."""
    text = " ".join(str(title or "").split())
    for _ in range(2):  # a tag can hide a dash and vice versa
        text = _DASH_TAIL.sub("", text)
        while True:
            stripped = _PAREN_SUFFIX.sub("", text)
            if stripped == text:
                break
            text = stripped
    text = text.rstrip(_TRAILING_JUNK)
    return _shorten(text, limit)


def _fit_title(template: str, lead: str, tokens: dict, limit: int = 100, *, keep_tail: bool = False) -> str:
    """Render the title, shrinking {lead} until it fits.

    YouTube cuts titles at 100 characters. The search phrases live at the tail,
    so overflow comes out of the lead -- at a word boundary -- not off the end."""
    title = template.format(lead=lead, **tokens)
    if len(title) <= limit or not lead:
        return title
    # A whole name beats a fixed tail phrase: drop a last " · " or " | " segment
    # that carries no token ("| Telescope Screensaver") before cutting the name.
    # If the name is still too long without it, the name is cut in the shorter
    # title: the sleep phrase stays and the name keeps more of its words.
    # keep_tail: the winner format keeps every segment and shortens the name.
    parts = re.split(r"(\s+[·|]\s+)", template)
    if not keep_tail and len(parts) >= 3 and "{" not in parts[-1]:
        template = "".join(parts[:-2])
        title = template.format(lead=lead, **tokens)
        if len(title) <= limit:
            return title
    lead = _shorten(lead, len(lead) - (len(title) - limit))
    # "Cosmic Cliffs in the" reads as a mistake; end on a content word.
    lead = re.sub(r"(?:\s+(?:the|of|in|and|a|an|at|with|from|by|on|&))+$", "", lead, flags=re.IGNORECASE)
    return template.format(lead=lead, **tokens)


def drop_segment(template: str, token: str) -> str:
    """Remove the ' · '/' | '-separated part of a title template holding `token`.

    The sleep template says "Dark Screen After {dark_after}"; a sleep cut that
    does not go dark (older uploads, or the setting off) must not claim it."""
    if token not in template:
        return template
    parts = re.split(r"(\s+[·|]\s+)", template)
    keep: list[str] = []
    for i in range(0, len(parts), 2):
        if token in parts[i]:
            continue
        if keep:
            keep.append(parts[i - 1])
        keep.append(parts[i])
    return "".join(keep)


def _minutes(seconds: float) -> str:
    return f"{int(round(seconds / 60))} Min"


def telescope_names(assets: list[ImageAsset]) -> str:
    """'Hubble and Webb' -- the telescopes behind most of the set, for prose."""
    counts: dict[str, int] = {}
    for a in assets:
        for k in telescopes_for(a):
            counts[k] = counts.get(k, 0) + 1
    short = {k: s for k, _f, s, _p in TELESCOPES}
    top = [short[k] for k, _ in sorted(counts.items(), key=lambda kv: -kv[1])[:2]]
    return " and ".join(sorted(top)) if top else "NASA and ESA"


def _say_ground(text: str, assets: list[ImageAsset]) -> str:
    """The description's own claims, true for a set that also shows pictures
    from telescopes on the ground (NOIRLab and ESO, from Dec 30)."""
    if not any(is_ground(a) for a in assets):
        return text
    if any(telescopes_for(a) for a in assets):
        text = re.sub(r"(\w+)(?: and (\w+))? space telescope images",
                      lambda m: (f"{m[1]}, {m[2]}" if m[2] else m[1]) + " and ground-based telescope images", text)
    else:
        text = text.replace("NASA and ESA space telescope images", "ground-based telescope images")
    text = text.replace("Real space telescope imagery", "Real telescope imagery")
    names = [n for n in GROUND_ARCHIVES if any(a.source == n for a in assets)]
    if names:
        text = text.replace("other public NASA and ESA archives", f"other public archives (NASA, ESA, {', '.join(names)})")
    return text


def build_metadata(cfg: ChannelConfig, assets: list[ImageAsset], tracks: list[Track], *, seconds_per_image: float,
                   when: date | None = None, chapter_limit: int | None = None, total_seconds: float | None = None,
                   sleep: bool = False, dark_after: float | None = None,
                   winner=None) -> VideoMetadata:
    """`total_seconds` is the running time when it is longer than the images
    shown (a sleep cut that goes dark); `dark_after` is when it goes dark.
    `winner` (romanfeed.winner.DayPlan) sets the title's template, subject and,
    for a remake, its name."""
    when = when or date.today()
    total = total_seconds or seconds_per_image * len(assets)
    length = length_text(total)
    ocean = cfg.channel.subject == "ocean"
    aviation = cfg.channel.subject == "aviation"
    photos = ocean or aviation   # credited Commons photos, not telescope or station images
    if ocean:
        subject = pick_ocean_subject(assets)
    elif aviation:
        subject = pick_aviation_subject(assets)
    else:
        subject = winner.subject if winner else pick_subject(assets)

    chapters = [(i * seconds_per_image, _clip_title(a.title)) for i, a in enumerate(assets)]
    # An 8-hour cut has hundreds of chapters; the description caps at 5000
    # characters, so listing them all would silently swallow the credits.
    shown = chapters if chapter_limit is None else chapters[:chapter_limit]

    def chapter_block(n: int) -> str:
        lines = [f"{_hms(t)} {title}" for t, title in shown[:n]]
        if dark_after:
            if n < len(shown):
                lines.append("…")
            lines.append(f"{_hms(dark_after)} Screen fades to black, music continues to {_hms(total)}")
        elif n < len(chapters) or total > seconds_per_image * len(assets):
            lines.append(f"(then the sequence continues to {_hms(total)})")
        return "\n".join(lines)
    credits = "\n".join(sorted({f"- {a.credit or a.source}" for a in assets}))
    music = "\n".join(f"- {t.title or t.id}" + (f" — {t.artist}" if t.artist else "") for t in {t.id: t for t in tracks}.values()) or "- (none)"

    # The first chapter names the video: the same set of images with a different
    # opener gets a different title, so runs do not stack up identical uploads.
    lead = lead_name(assets[0].title, limit=60) if assets else ""
    if ocean and assets:
        # Commons file names carry Latin names and photo numbers ("Green sea
        # turtle (Chelonia mydas) at Kona"); the title keeps the plain name.
        lead = lead_name(_ocean_lead(assets[0].title), limit=60)
    elif aviation and assets:
        lead = lead_name(_aviation_lead(assets[0].title), limit=60)
    tele = telescope_short(assets[0]) if assets and not photos else None
    from romanfeed.curation.selector import is_earth

    earth = not photos and bool(assets) and all(is_earth(a) for a in assets)
    if earth:
        template = (cfg.earth.sleep_title_template if sleep else "") or cfg.earth.title_template
    elif winner:
        template = winner.title_template
    else:
        template = (cfg.publish.sleep_title_template if sleep else "") or cfg.publish.title_template
    if winner and winner.lead:
        lead = winner.lead
    if not dark_after:
        template = drop_segment(template, "{dark_after}")
    title_lead = lead
    if "{lead_by}" in template:
        # "{lead_by}" is "{lead} by Webb" when the telescope is known. It goes
        # through the same shrink-to-fit as {lead}, and a shrink that eats the
        # telescope must not leave a dangling "by".
        template = template.replace("{lead_by}", "{lead}")
        title_lead = f"{lead} by {tele}" if tele and not any(t.lower() in lead.lower() for t in tele.split(" & ")) else lead
    dark_label = _minutes(dark_after) if dark_after else ""
    title = _fit_title(
        template, title_lead,
        {"length": length, "subject": subject, "date": when.isoformat(), "channel": cfg.channel.name,
         "telescope": tele or "Telescope", "dark_after": dark_label},
        keep_tail=winner is not None,
    )
    title = re.sub(r"\s+by(?=\s*(?:[|·]|$))", "", title)
    telescopes = telescope_names(assets)
    if ocean:
        dark_words = _minutes(dark_after).replace("Min", "minutes") if dark_after else ""
        hook = ((OCEAN_HOOK_SLEEP if dark_after else OCEAN_HOOK_SLEEP_NO_DARK) if sleep else OCEAN_HOOK).format(
            length=length, n_images=len(assets), lead=lead or "the open ocean", dark_after=dark_words)
    elif aviation:
        dark_words = _minutes(dark_after).replace("Min", "minutes") if dark_after else ""
        hook = ((AVIATION_HOOK_SLEEP if dark_after else AVIATION_HOOK_SLEEP_NO_DARK) if sleep else AVIATION_HOOK).format(
            length=length, n_images=len(assets), lead=lead or "the sky above the clouds", dark_after=dark_words)
    elif earth:
        dark_words = _minutes(dark_after).replace("Min", "minutes") if dark_after else ""
        hook = ((EARTH_HOOK_SLEEP if dark_after else EARTH_HOOK_SLEEP_NO_DARK) if sleep else EARTH_HOOK).format(
            length=length, n_images=len(assets), lead=lead or "Earth", dark_after=dark_words)
    elif sleep:
        hook = (HOOK_SLEEP if dark_after else HOOK_SLEEP_NO_DARK).format(
            length=length, telescopes=telescopes, dark_after=_minutes(dark_after).replace("Min", "minutes") if dark_after else "")
    else:
        hook = HOOK.format(length=length, n_images=len(assets), telescopes=telescopes, lead=lead or "deep space")
    if not (ocean or aviation or earth):
        hook = _say_ground(hook, assets)
    handle = cfg.channel.handle.strip()
    if ocean:
        subscribe = OCEAN_SUBSCRIBE.format(handle=handle) if handle else ""
    elif aviation:
        subscribe = AVIATION_SUBSCRIBE.format(handle=handle) if handle else ""
    else:
        subscribe = (f"Subscribe for more space to fall asleep to: https://www.youtube.com/{handle}?sub_confirmation=1"
                     if handle else "")
    template = cfg.publish.description_template or (
        OCEAN_DESCRIPTION if ocean else AVIATION_DESCRIPTION if aviation else DEFAULT_DESCRIPTION)
    hashtags = OCEAN_HASHTAGS if ocean else AVIATION_HASHTAGS if aviation else HASHTAGS
    def render(n: int) -> str:
        text = template.format(
            tagline=_say_ground(cfg.channel.tagline, assets), length=length, n_images=len(assets), genre=cfg.audio.genre,
            chapters=chapter_block(n), credits=credits, music=music,
            roman_note=_say_ground(ROMAN_NOTE.format(channel_upper=cfg.channel.name.upper()), assets), date=when.isoformat(),
            hook=hook, subscribe=subscribe, hashtags=hashtags, lead=lead,
            channel_upper=cfg.channel.name.upper(), website=cfg.channel.website,
        )
        return re.sub(r"\n{3,}", "\n\n", text).strip() + "\n"

    # YouTube stops at 5000 characters. Chapters are the only part that can
    # give way: credits are a licence condition (CC BY), and the dark-screen
    # chapter and the hashtags matter more than chapter 61.
    n = len(shown)
    description = render(n)
    while len(description) > 5000 and n > 1:
        n = max(1, n - max(1, (len(description) - 5000) // 60))
        description = render(n)
    if len(description) > 5000:
        # Eighty different observatory credits can pass 5000 on their own.
        # Each picture carries its credit on screen; the list says so rather
        # than being cut in the middle.
        rows = credits.split("\n")
        while len(rows) > 1 and len(description) > 5000:
            rows = rows[:-max(1, (len(description) - 5000) // 120)]
            credits = "\n".join(rows + ["- and the others, each credited on screen with its picture"])
            description = render(n)
    extra = ["sleep music", "deep sleep music", "black screen sleep music", "fall asleep fast"] if sleep else (
        ["ocean music for sleep"] if ocean else ["airplane white noise for sleep"] if aviation
        else ["space music for sleep"])
    base_tags = (cfg.earth.tags + cfg.publish.tags) if earth else cfg.publish.tags
    if ocean:
        tail = ["ocean", "underwater", "relaxing music", "ambient"]
    elif aviation:
        tail = ["aviation", "airplane", "relaxing music", "ambient"]
    else:
        tail = ["space", "sleep screen", "ambient"]
    tags = list(dict.fromkeys(base_tags + extra + [subject.lower()] + tail))[:30]
    return VideoMetadata(
        title=title[:100], description=description[:5000], tags=tags, category_id=cfg.publish.category_id,
        privacy=cfg.publish.privacy, made_for_kids=cfg.publish.made_for_kids, chapters=chapters,
    )
