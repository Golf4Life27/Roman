"""True space stories (test 45, config `shorts.story_*`).

Six Shorts, one a day, each the true story of a machine: real NASA footage,
a lively voice telling it in our own words, captions. Alex sent the Money
Scout channel a reel about short true-story videos and answered "Send to
Space Screens" (Dec 22, 12:39am CT). Opportunity, the rover planned for 90
Martian days that ran almost 15 years, is the example he was shown.

What test 9 taught (narrated explainers lost: 26% watched, 35 views each,
0 subscribers): those read NASA's captions word for word. These are written
here, each opens on its most dramatic moment, and each is read in one of the
refresh's lively voices.

Every fact in a script is on a NASA page listed with its story (SOURCES);
`test_stories.py` checks each script's numbers against those notes. Footage
is pinned per story to NASA Image and Video Library ids, each checked to be
NASA's own (a NASA center, no third-party credit) before it is used, and
again at render time; a story whose footage fails the check is not made and
the slot is a normal Short. Credited to NASA in the description, with a line
that NASA does not endorse the channel. The voice is synthetic, so every
story carries YouTube's altered or synthetic content disclosure.

Tagged `true-story`, posted to YouTube only, never with a hook, opening,
title, imagined-world or end-card treatment, and kept out of every other
test's numbers."""
from __future__ import annotations

import json
import logging
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from zoneinfo import ZoneInfo

import requests
from urllib.parse import quote

log = logging.getLogger(__name__)

CENTRAL = ZoneInfo("America/Chicago")
STORY_TAG = "true-story"
STORY_PARENT = "true-story"      # shorts.parent_slug: kept out of the long videos' rotation
CALL = "Subscribe for more true space stories"
CLOSER = "Subscribe for more true space stories."
MAX_SECONDS = 45.0               # a Short's cap here, as for the hook Shorts
LEAD_IN, TAIL = 0.3, 3.2         # voice starts almost at once; the plate holds the last seconds

SEARCH_URL = "https://images-api.nasa.gov/search"
ASSET_URL = "https://images-api.nasa.gov/asset/{nasa_id}"
META_URL = "https://images-assets.nasa.gov/{kind}/{nasa_id}/metadata.json"

# NASA's own centers as the library names them. A clip from anywhere else,
# or one whose credit names somebody else, is not used.
NASA_CENTERS = frozenset({"ARC", "AFRC", "GRC", "GSFC", "HQ", "JPL", "JSC", "KSC", "LARC", "MSFC", "SSC", "WSTF"})
THIRD_PARTY = re.compile(
    r"\b(ESA|European Space Agency|JAXA|CSA|Roscosmos|Getty|Reuters|Associated Press|AP Photo|SpaceX|Boeing|"
    r"Lockheed|Northrop|Ball Aerospace|Airbus|Sierra Space|Blue Origin|Rocket Lab|courtesy of (?!NASA)|"
    r"used with permission|copyright|©)\b", re.I)


@dataclass(frozen=True)
class Source:
    url: str
    read: str        # when it was read, and the page's own date
    facts: str       # the page's words for the facts the script uses


@dataclass(frozen=True)
class Clip:
    nasa_id: str
    at: float = 0.3      # where in the clip the cut starts, as a share of its length
    seconds: float = 0.0  # 0 = an equal share of the Short
    kind: str = "video"   # or "image": a NASA photo or artwork, drifting slowly closer


@dataclass(frozen=True)
class Shot:
    """One shot: a NASA picture or video cut to fill the vertical frame.

    `src` is a NASA library id, or for a Goddard Scientific Visualization
    Studio animation "svs:<page id>:<mp4 url>". The crop is the tallest 9:16
    window the source allows, divided by `zoom`, centred at (cx, cy) as shares
    of the source; `move` drifts it (in, out, left, right, up, down, still) so
    a still never sits still. `label` is the on-screen credit for the shot
    ("NASA/JPL-Caltech illustration")."""
    src: str
    kind: str = "image"     # image | video | svs
    cx: float = 0.5
    cy: float = 0.5
    zoom: float = 1.0
    move: str = "in"
    at: float = 0.3         # a video's start, as a share of its length
    label: str = "NASA"


@dataclass(frozen=True)
class Story:
    id: str
    hero: str             # the machine, as said
    title: str
    script: tuple[str, ...]   # sentences; the first is the opener
    sources: tuple[Source, ...]
    queries: tuple[str, ...]  # NASA library searches the footage was picked from
    clips: tuple[Clip, ...] = field(default=())
    # Shots for each sentence of the script, then for the closing line: a new
    # picture or framing every 2-3 seconds, matched to the words.
    shots: tuple[tuple[Shot, ...], ...] = field(default=())
    credit: str = "NASA"      # the on-screen and description credit for the footage
    voice: str = ""           # a refresh voice; set per story so six stories get six voices

    @property
    def opener(self) -> str:
        return self.script[0]

    def text(self) -> str:
        return " ".join((*self.script, CLOSER))


# Shots, one group per sentence and one for the closing line. Labels say
# "illustration" or "animation" wherever the picture is not a photograph.
_JPL, _JPL_ILL = "NASA/JPL-Caltech", "NASA/JPL-Caltech illustration"
_GSFC_ANIM = "NASA Goddard animation"
_NH, _NH_ILL = "NASA/JHUAPL/SwRI", "NASA/JHUAPL/SwRI illustration"
_SSI = "NASA/JPL-Caltech/Space Science Institute"


def _i(src, cx=0.5, cy=0.5, zoom=1.0, move="in", label=_JPL):
    return Shot(src, "image", cx, cy, zoom, move, 0.3, label)


def _v(src, at, cx=0.5, cy=0.5, zoom=1.0, label=_JPL):
    return Shot(src, "video", cx, cy, zoom, "still", at, label)


_DSN_GOLDSTONE = "PIA23214"
_ING_FIRST_FLIGHT = "JPL-20210419-TECHf-0001-First Video of NASA’s Ingenuity Mars Helicopter in Flight"

_OPPORTUNITY_SHOTS = (
    (_i("PIA04413", 0.47, 0.5, 1.0, "in", _JPL_ILL), _i(_DSN_GOLDSTONE, 0.37, 0.45, 1.1, "in"),
     _i("PIA04928", 0.5, 0.32, 1.8, "down", _JPL_ILL)),
    (_i("PIA04928", 0.5, 0.55, 1.0, "out", _JPL_ILL),),
    (_i("PIA04413", 0.5, 0.72, 2.0, "right", _JPL_ILL), _i("PIA18614", 0.5, 0.45, 1.3, "right")),
    (_i("PIA18615", 0.8, 0.5, 1.5, "left"),),
    (_i("PIA14134", 0.4, 0.45, 1.6, "out"),),
    (_i("PIA22329", 0.43, 0.8, 3.0, "left"), _i("PIA22549", 0.5, 0.5, 1.1, "in")),
    (_i("PIA04413", 0.6, 0.45, 1.8, "left", _JPL_ILL), _i("PIA20328", 0.52, 0.47, 1.6, "in")),
    (_i(_DSN_GOLDSTONE, 0.37, 0.4, 1.5, "up"),),
    (_i("PIA23682", 0.3, 0.45, 1.0, "in"),),
    (_i("PIA16923", 0.45, 0.6, 1.0, "up"), _i("PIA04928", 0.5, 0.55, 1.3, "out", _JPL_ILL)),
    (_i("PIA04413", 0.47, 0.5, 1.0, "out", _JPL_ILL), _i("PIA18614", 0.6, 0.5, 1.2, "left")),
)

_VOYAGER_SHOTS = (
    (_i("PIA17462", 0.62, 0.5, 1.2, "in", _JPL_ILL), _i("PIA04495", 0.45, 0.4, 1.1, "out", _JPL_ILL)),
    (_i("PIA21746", 0.5, 0.5, 1.0, "up", "NASA"), _i("PIA26353", 0.45, 0.45, 1.0, "left", _JPL_ILL)),
    (_i("PIA17462", 0.66, 0.45, 2.5, "out", _JPL_ILL), _i("PIA04495", 0.38, 0.38, 1.6, "in", _JPL_ILL)),
    (_i("PIA04495", 0.4, 0.45, 2.2, "in", _JPL_ILL), _i("PIA26353", 0.5, 0.5, 1.6, "right", _JPL_ILL)),
    (_i(_DSN_GOLDSTONE, 0.37, 0.45, 1.0, "in"), _i("PIA25136", 0.5, 0.5, 1.0, "up")),
    (_i("PIA24163", 0.5, 0.5, 1.0, "in"),),
    (_i("PIA17462", 0.62, 0.5, 1.6, "left", _JPL_ILL), _i("PIA04495", 0.45, 0.4, 1.0, "in", _JPL_ILL)),
    (_i("PIA23682", 0.3, 0.45, 1.0, "in"), _i("PIA26147", 0.7, 0.5, 1.0, "left")),
    (_i("PIA17462", 0.55, 0.5, 1.0, "right", _JPL_ILL),),
    (_i("PIA26353", 0.45, 0.45, 1.0, "out", _JPL_ILL), _i("PIA17462", 0.62, 0.5, 1.2, "out", _JPL_ILL)),
)

_INGENUITY_SHOTS = (
    (_i("PIA24466", 0.6, 0.4, 1.0, "in", _JPL_ILL), _v(_ING_FIRST_FLIGHT, 0.3, 0.49, 0.55, 1.8)),
    (_i("PIA23963", 0.55, 0.45, 1.3, "right", _JPL_ILL), _i("PIA24466", 0.35, 0.62, 2.0, "right", _JPL_ILL)),
    (_v(_ING_FIRST_FLIGHT, 0.45, 0.49, 0.55, 1.8),),
    (_i("PIA23882", 0.5, 0.5, 1.0, "in"), _i("PIA23882", 0.5, 0.35, 2.0, "out")),
    (_i("PIA24593", 0.55, 0.75, 1.0, "down"), _i("PIA24793", 0.5, 0.75, 1.0, "in"), _i("PIA24801", 0.5, 0.5, 1.0, "left")),
    (_v(_ING_FIRST_FLIGHT, 0.6, 0.49, 0.55, 2.2), _i("PIA26242", 0.5, 0.5, 1.0, "right")),
    (_i("PIA26243", 0.6, 0.55, 1.0, "in"), _i("PIA26243", 0.65, 0.6, 1.8, "in")),
    (_i("PIA24466", 0.6, 0.35, 1.6, "out", _JPL_ILL),),
    (_v(_ING_FIRST_FLIGHT, 0.7, 0.49, 0.55, 1.4), _i("PIA24466", 0.6, 0.4, 1.0, "out", _JPL_ILL)),
)

_HUBBLE_SHOTS = (
    (_v("GSFC_20080519_HST_m10213-SlowLook1", 0.1, 0.6, 0.5, 1.0, _GSFC_ANIM),
     _v("GSFC_20080520_HST_m10217_Zoom_Out", 0.05, 0.45, 0.5, 1.0, _GSFC_ANIM)),
    (_i("s31-10-018", 0.5, 0.5, 1.0, "in", "NASA"), _i("s90-34002", 0.5, 0.5, 1.0, "out", "NASA illustration")),
    (_v("GSFC_20080520_HST_m10214_Slow_Look2", 0.2, 0.5, 0.5, 1.0, _GSFC_ANIM),
     _v("GSFC_20080520_HST_m10214_Slow_Look2", 0.55, 0.5, 0.5, 1.0, _GSFC_ANIM)),
    (_v("GSFC_20080520_HST_m10216_Whip_Pan", 0.3, 0.5, 0.5, 1.0, _GSFC_ANIM),
     _v("GSFC_20080519_HST_m10213-SlowLook1", 0.6, 0.6, 0.5, 1.0, _GSFC_ANIM)),
    (_i("sts061-73-040", 0.5, 0.5, 1.0, "in", "NASA"),
     _v("GSFC_20080519_HST_m10211_Predator_Atlantis", 0.45, 0.5, 0.5, 1.0, _GSFC_ANIM),
     _i("sts061-99-009", 0.5, 0.45, 1.0, "up", "NASA")),
    (_v("GSFC_20080519_HST_m10212_OutNaround", 0.5, 0.5, 0.5, 1.0, _GSFC_ANIM),),
    (_v("GSFC_20080519_HST_m10212_OutNaround", 0.8, 0.5, 0.5, 1.0, _GSFC_ANIM),
     _i("GSFC_20171208_Archive_e000097", 0.5, 0.5, 1.0, "in", "NASA/ESA"),
     _i("GSFC_20171208_Archive_e000097", 0.68, 0.35, 1.6, "out", "NASA/ESA")),
    (_v("GSFC_20080519_HST_m10213-SlowLook1", 0.7, 0.6, 0.5, 1.0, _GSFC_ANIM),
     _v("GSFC_20080520_HST_m10214_Slow_Look2", 0.85, 0.5, 0.5, 1.0, _GSFC_ANIM)),
)

_NEWHORIZONS_SHOTS = (
    (_i("PIA10075", 0.32, 0.6, 1.3, "in", _NH_ILL), _i("PIA19703", 0.5, 0.45, 1.0, "out", _NH_ILL)),
    (_i("PIA19873", 0.55, 0.5, 1.0, "in", _NH), _i("PIA10075", 0.7, 0.4, 1.2, "left", _NH_ILL)),
    (_i("PIA10075", 0.3, 0.6, 2.2, "in", _NH_ILL), _i("PIA19703", 0.5, 0.45, 1.4, "right", _NH_ILL),
     _i("PIA21590", 0.8, 0.55, 1.0, "up", _NH)),
    (_i(_DSN_GOLDSTONE, 0.37, 0.45, 1.0, "in", _JPL),),
    (_i("PIA25136", 0.5, 0.5, 1.0, "up", _JPL), _i("PIA11709", 0.5, 0.5, 1.0, "in", _NH),
     _i("PIA20200", 0.6, 0.6, 1.5, "down", _NH)),
    (_i("PIA21863", 0.4, 0.5, 1.0, "right", _NH),),
    (_i("PIA11707", 0.45, 0.35, 1.5, "right", _NH), _i("PIA21863", 0.7, 0.5, 1.2, "left", _NH)),
    (_i("PIA21590", 0.2, 0.55, 1.0, "up", _NH), _i("PIA10075", 0.4, 0.5, 1.0, "out", _NH_ILL)),
)

_CASSINI_SHOTS = (
    (_i("PIA03883", 0.42, 0.35, 1.3, "in", _JPL_ILL), _i("PIA22768", 0.5, 0.5, 1.0, "up", _JPL_ILL)),
    (_i("PIA21440", 0.43, 0.5, 1.0, "in", _JPL_ILL), _i("PIA06193", 0.5, 0.5, 1.2, "out", _SSI)),
    (_i("PIA03883", 0.42, 0.35, 2.5, "left", _JPL_ILL),),
    (_i("PIA23175", 0.5, 0.45, 1.0, "in", _JPL_ILL), _i("PIA23175", 0.5, 0.75, 1.6, "down", _JPL_ILL),
     _i("PIA06193", 0.7, 0.5, 1.5, "left", _SSI)),
    (_i("PIA22767", 0.36, 0.5, 1.6, "in", _JPL_ILL), _i("PIA21439", 0.45, 0.45, 1.0, "right", _JPL_ILL)),
    (_i("PIA22768", 0.7, 0.8, 1.6, "in", _JPL_ILL), _i("PIA21440", 0.43, 0.5, 1.6, "in", _JPL_ILL),
     _i("PIA22766", 0.72, 0.5, 1.0, "left", _JPL_ILL)),
    (_i("PIA06193", 0.5, 0.5, 1.6, "in", _SSI), _i("PIA12735", 0.5, 0.5, 1.0, "right", _SSI)),
    (_i("PIA03883", 0.42, 0.4, 1.0, "out", _JPL_ILL), _i("PIA06193", 0.5, 0.5, 1.0, "out", _SSI)),
)


_READ = "read Dec 22, 2026"

STORIES: tuple[Story, ...] = (
    Story(
        "opportunity", "Opportunity",
        "Opportunity: The 90-Day Mars Rover That Lasted 15 Years",
        ("Engineers sent more than a thousand commands to a rover that had gone silent on Mars.",
         "Its name was Opportunity.",
         "It landed in January 2004, built to last just 90 Martian days.",
         "It kept going. And going.",
         "It drove more than 28 miles across Mars.",
         "Then, in June 2018, a dust storm spread across the whole planet.",
         "Opportunity ran on sunlight. Its last message came on June 10.",
         "For eight months, NASA kept calling.",
         "In February 2019, they sent the final call.",
         "A 90-day mission had lasted almost 15 years."),
        (Source("https://science.nasa.gov/missions/mer/nasas-opportunity-rover-mission-on-mars-comes-to-end/",
                f"{_READ} (page updated Nov 7, 2024)",
                "landed in the Meridiani Planum region of Mars on Jan. 24, 2004; designed to last just 90 Martian "
                "days; more than 28 miles (45 kilometers); Mars-wide dust storm June 2018; final communication was "
                "received June 10; more than a thousand commands to restore contact; eight-month recovery effort; "
                "late on Feb. 12, 2019 the last commands; almost 15 years exploring the surface of Mars; "
                "solar-powered rover"),),
        ("Opportunity rover", "Mars Exploration Rover animation", "Mars rover animation Spirit Opportunity", "Opportunity Mars dust storm", "MER"),
        shots=_OPPORTUNITY_SHOTS,
        credit="NASA/JPL-Caltech",
        voice="en-US-Chirp3-HD-Kore",
    ),
    Story(
        "voyager1", "Voyager 1",
        "How NASA Fixed Voyager 1 From 15 Billion Miles Away",
        ("On November 14, 2023, the farthest machine humans ever built stopped making sense.",
         "Voyager 1 had been launched in 1977 to fly past Jupiter and Saturn.",
         "Now it was more than 15 billion miles away, and nothing it sent back could be read.",
         "One chip in its memory had failed. Nobody could reach it to fix it.",
         "Every message took 22 and a half hours to get there.",
         "So engineers did something wild.",
         "They split the broken code into pieces and tucked them into other parts of its memory.",
         "In April 2024, Voyager 1 answered, and it made sense again.",
         "No spacecraft has gone farther."),
        (Source("https://science.nasa.gov/blogs/voyager/2024/04/22/nasas-voyager-1-resumes-sending-engineering-updates-to-earth/",
                f"{_READ} (post of Apr 22, 2024)",
                "stopped sending readable science and engineering data back to Earth on Nov. 14, 2023; a single "
                "chip responsible for storing a portion of the FDS memory; split the code into sections and store "
                "those sections in different places; over 15 billion miles (24 billion kilometers) from Earth; "
                "about 22.5 hours one way; commands sent April 18, response April 20, 2024"),
         Source("https://science.nasa.gov/mission/voyager/voyager-1/", f"{_READ} (page updated Dec 11, 2026)",
                "Launched in 1977 to fly by Jupiter and Saturn; No spacecraft has gone farther than NASA's "
                "Voyager 1")),
        ("Voyager 1", "Voyager spacecraft animation", "Voyager", "Voyager interstellar", "Voyager launch 1977"),
        shots=_VOYAGER_SHOTS,
        credit="NASA/JPL-Caltech",
        voice="en-US-Chirp3-HD-Charon",
    ),
    Story(
        "ingenuity", "Ingenuity",
        "Ingenuity: Built for 5 Flights on Mars, It Flew 72",
        ("NASA hoped its little helicopter would fly five times on Mars. It flew seventy-two.",
         "Ingenuity rode to Mars on the belly of the Perseverance rover, and landed in February 2021.",
         "It became the first aircraft on another world.",
         "It was only meant to try up to five test flights, over 30 days.",
         "Instead it spent more than two hours in the Martian sky, and flew more than 14 times farther than planned.",
         "On January 18, 2024, it made its 72nd flight. It climbed to 40 feet, hovered, and came down.",
         "But a rotor blade was damaged on landing. It would never fly again.",
         "Five flights planned. Seventy-two flown."),
        (Source("https://www.nasa.gov/news-release/after-three-years-on-mars-nasas-ingenuity-helicopter-mission-ends/",
                f"{_READ} (release of Jan 25, 2024)",
                "up to five experimental test flights over 30 days; performed 72 flights; more than two hours of "
                "total flight time; flew more than 14 times farther than planned; the first aircraft on another "
                "world; attached to the belly of NASA's Perseverance rover; landed on Mars Feb. 18, 2021; "
                "Jan. 18, 2024 flight reached a maximum altitude of 40 feet (12 meters); one or more of its rotor "
                "blades sustained damage during landing; no longer capable of flight"),),
        ("Ingenuity helicopter flight", "Ingenuity Mars helicopter"),
        shots=_INGENUITY_SHOTS,
        credit="NASA/JPL-Caltech",
        voice="en-US-Chirp3-HD-Fenrir",
    ),
    Story(
        "hubble", "Hubble",
        "Hubble Launched Blurry. Here's How NASA Fixed It",
        ("NASA put a giant telescope into space, and its pictures came back blurry.",
         "Hubble launched in 1990. Then the world found out its main mirror had a flaw.",
         "The mistake was less than the width of a human hair.",
         "But that was enough to blur every image it took.",
         "So in December 1993, a space shuttle flew up to Hubble to fix it, and fitted it with corrective optics.",
         "It worked.",
         "Hubble turned into an astronomical powerhouse, sending the kind of pictures everyone had hoped for."),
        (Source("https://science.nasa.gov/mission/hubble/impacts-and-benefits/comeback-story/",
                f"{_READ} (page updated Mar 19, 2024)",
                "After Hubble's launch in 1990, the world discovered that the much-anticipated telescope's mirror "
                "had a tiny flaw; less than the width of a human hair, but enough to ensure that its images would "
                "be blurry; installation of corrective optics during Hubble's dramatic first servicing mission in "
                "1993 turned the telescope into an astronomical powerhouse, delivering the kind of images that had "
                "initially been anticipated; Dec. 2, 1993: The space shuttle Endeavour blasts off"),),
        ("Hubble Space Telescope deployment", "Hubble Space Telescope animation", "Hubble 1990 deploy STS-31", "Hubble servicing mission 1993 animation", "Hubble"),
        shots=_HUBBLE_SHOTS,
        credit="NASA",
        voice="en-US-Chirp3-HD-Aoede",
    ),
    Story(
        "newhorizons", "New Horizons",
        "New Horizons Went Silent 10 Days Before Pluto",
        ("Ten days before reaching Pluto, the spacecraft went silent.",
         "It was July 4, 2015. New Horizons was almost 3 billion miles from home.",
         "Its autopilot had found a problem, switched to its backup computer, and put itself in safe mode.",
         "A message there and back took nine hours.",
         "The team got it talking again that same afternoon, and found the cause: a timing flaw hidden in its commands.",
         "By July 7 it was ready to go back to work.",
         "And on July 14, New Horizons became the first spacecraft to explore Pluto up close."),
        (Source("https://www.nasa.gov/missions/new-horizons-team-responds-to-spacecraft-anomaly/",
                f"{_READ} (post of Jul 5, 2015)",
                "the afternoon of July 4; contact lost 1:54 p.m. EDT, regained 3:15 p.m. EDT; switched from the "
                "main to the backup computer; placed the spacecraft in safe mode; almost 3 billion miles "
                "(4.9 billion kilometers); 9-hour, round trip communication delay; now 10 days from arrival at "
                "Pluto"),
         Source("https://www.nasa.gov/missions/nasas-new-horizons-plans-july-7-return-to-normal-science-operations/",
                f"{_READ} (post of Jul 6, 2015)",
                "a hard-to-detect timing flaw in the spacecraft command sequence; resume the originally planned "
                "science operations on July 7"),
         Source("https://science.nasa.gov/mission/new-horizons/", f"{_READ} (page updated May 11, 2026)",
                "the first spacecraft to explore Pluto up close, flying by the dwarf planet and its moons on "
                "July 14, 2015")),
        ("New Horizons Pluto flyby", "New Horizons spacecraft animation", "Pluto New Horizons", "Pluto flyover", "New Horizons"),
        shots=_NEWHORIZONS_SHOTS,
        credit="NASA/JHUAPL/SwRI",
        voice="en-US-Chirp3-HD-Puck",
    ),
    Story(
        "cassini", "Cassini",
        "Why NASA Crashed Cassini Into Saturn on Purpose",
        ("NASA flew one of its greatest spacecraft straight into Saturn, on purpose.",
         "Cassini launched in 1997, and spent 13 years exploring Saturn and its moons.",
         "But its fuel was almost gone.",
         "Left alone, it might one day crash into a moon like Enceladus or Titan, worlds NASA wanted to keep clean.",
         "So for its finale, Cassini dove 22 times through the gap between Saturn and its rings.",
         "Then, on September 15, 2017, it plunged into Saturn, sending science home until the very end.",
         "Its last signal reached Earth at 7:55 in the morning, Eastern time."),
        (Source("https://www.nasa.gov/news-release/nasas-cassini-spacecraft-ends-its-historic-exploration-of-saturn/",
                f"{_READ} (release of Sep 15, 2017)",
                "Loss of contact with the Cassini spacecraft occurred at 7:55 a.m. EDT; Sept. 15, 2017; ending its "
                "13-year tour of the ringed planet; Cassini launched in 1997; a series of 22 weekly Grand Finale "
                "dives between Saturn and its rings; sent back a unique final set of science observations"),
         Source("https://science.nasa.gov/mission/cassini/grand-finale/overview/", f"{_READ} (page updated Nov 3, 2024)",
                "Having expended almost every bit of the rocket propellant it carried to Saturn; to avoid the "
                "unlikely possibility of Cassini someday colliding with one of these moons (Enceladus and Titan)")),
        ("Cassini Grand Finale", "Cassini Saturn animation", "Cassini", "Cassini final plunge", "Saturn rings Cassini dive"),
        shots=_CASSINI_SHOTS,
        credit="NASA/JPL-Caltech/Space Science Institute",
        voice="en-US-Chirp3-HD-Orus",
    ),
)


def by_id(story_id: str) -> Story | None:
    return next((s for s in STORIES if s.id == story_id), None)


def asset_id(story: Story) -> str:
    return f"story:{story.id}"


def next_story(posted_ids: list[str]) -> Story | None:
    done = set(posted_ids)
    return next((s for s in STORIES if asset_id(s) not in done and s.shots), None)


# --- when ---------------------------------------------------------------------

def in_window(s, now: datetime | None = None) -> bool:
    now = now or datetime.now(timezone.utc)
    day = now.astimezone(CENTRAL).date().isoformat()
    return bool(getattr(s, "story_from", "")) and day >= s.story_from and (
        not s.story_until or day <= s.story_until)


def slot_due(s, posted_total: int, posted_today: int, now: datetime | None = None) -> bool:
    """A regular Short's slot becomes the day's story when the window is open,
    no story has posted this Central day, it is past story_hour Central, and
    a story is left. It takes a regular slot, so the day still has 8 Shorts."""
    now = now or datetime.now(timezone.utc)
    return (in_window(s, now) and posted_today < 1 and posted_total < len(STORIES)
            and now.astimezone(CENTRAL).hour >= s.story_hour)


# --- footage ------------------------------------------------------------------

def provenance(meta: dict) -> tuple[bool, str]:
    """(NASA's own?, why). A clip counts as NASA's own when the library names
    a NASA center for it and no credit or description names anybody else."""
    center = str(meta.get("AVAIL:Center") or meta.get("center") or "").strip().upper()
    if center not in NASA_CENTERS:
        return False, f"center {center or 'missing'} is not a NASA center"
    text = " ".join(str(meta.get(k) or "") for k in (
        "AVAIL:Description", "AVAIL:Photographer", "AVAIL:SecondaryCreator", "XMP:Credit", "IPTC:Credit",
        "EXIF:Copyright", "XMP:Rights", "description", "photographer", "secondary_creator"))
    m = THIRD_PARTY.search(text)
    if m:
        return False, f"credit names {m.group(0)!r}"
    return True, f"center {center}"


def _get(url: str, headers_extra: dict | None = None, **kw):
    from romanfeed.sources.base import USER_AGENT
    r = requests.get(url, timeout=60, headers={"User-Agent": USER_AGENT, **(headers_extra or {})}, **kw)
    r.raise_for_status()
    return r


def clip_meta(nasa_id: str, kind: str = "video") -> dict:
    return _get(META_URL.format(kind=kind, nasa_id=nasa_id)).json()


_PREFER = {"video": ("~large.mp4", "~medium.mp4", "~orig.mp4", "~small.mp4", "~mobile.mp4"),
           "image": ("~orig.jpg", "~large.jpg", "~orig.png", "~large.png", "~medium.jpg", "~orig.tif")}


def clip_url(nasa_id: str, kind: str = "video") -> str:
    items = [i["href"] for i in _get(ASSET_URL.format(nasa_id=quote(nasa_id))).json()["collection"]["items"]]
    for suffix in _PREFER[kind]:
        for href in items:
            if href.endswith(suffix):
                return href.replace("http://", "https://").replace(" ", "%20")
    raise RuntimeError(f"{nasa_id}: no {kind} file in the library record")


def fetch_clip(nasa_id: str, cache: Path, kind: str = "video") -> Path:
    cache.mkdir(parents=True, exist_ok=True)
    ext = ".mp4" if kind == "video" else ".img"
    dest = cache / f"{re.sub(r'[^A-Za-z0-9_.-]', '_', nasa_id)}{ext}"
    if dest.exists() and dest.stat().st_size > 0:
        return dest
    ok, why = provenance(clip_meta(quote(nasa_id), kind))
    if not ok:
        raise RuntimeError(f"{nasa_id}: not NASA's own footage ({why})")
    with _get(clip_url(nasa_id, kind), stream=True) as r:
        tmp = dest.with_suffix(".part")
        with open(tmp, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
        tmp.rename(dest)
    return dest


def search_footage(query: str, limit: int = 15, media: str = "video") -> list[dict]:
    """Library records (video or image) for a query, each with its provenance verdict."""
    data = _get(SEARCH_URL, params={"q": query, "media_type": media}).json()
    out = []
    for item in data.get("collection", {}).get("items", [])[:limit]:
        d = (item.get("data") or [{}])[0]
        ok, why = provenance(d)
        out.append({"nasa_id": d.get("nasa_id"), "title": d.get("title"), "center": d.get("center"),
                    "date": (d.get("date_created") or "")[:10], "nasa_own": ok, "why": why,
                    "description": re.sub(r"\s+", " ", str(d.get("description") or ""))[:400],
                    "keywords": d.get("keywords") or []})
    return out


# --- the picture --------------------------------------------------------------

KICKER_SECONDS = 3.5


def _font(size: int, bold: bool = True):
    from romanfeed.render.captions import _font as f
    return f(size, bold=bold)


def _kicker(story: Story, width: int, height: int):
    from PIL import Image
    from romanfeed.render.cards import _centered

    s = width / 1080
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    y = _centered(layer, int(height * 0.085), "TRUE SPACE STORY", _font(int(42 * s)), (255, 214, 110, 250), blur=10,
                  shadow_alpha=240)
    _centered(layer, y + int(10 * s), story.hero.upper(), _font(int(84 * s)), (255, 255, 255, 255), blur=12,
              shadow_alpha=240)
    return layer


def caption(text: str, width: int, height: int):
    """A caption in the lower third on a dark rounded plate: big enough to read
    on a phone, below the subject, above the player's own buttons."""
    from PIL import Image, ImageDraw
    from romanfeed.render.cards import _wrap

    s = width / 1080
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    font = _font(int(66 * s))
    lines = _wrap(d, text, font, width * 0.80, 3)  # never cut a word off: a long chunk takes a third line
    line_h = int(84 * s)
    pad = int(26 * s)
    widths = [d.textlength(ln, font=font) for ln in lines]
    box_w = max(widths) + 2 * pad
    top = int(height * 0.665)
    box = ((width - box_w) / 2, top, (width + box_w) / 2, top + line_h * len(lines) + 2 * pad - int(10 * s))
    d.rounded_rectangle(box, radius=int(24 * s), fill=(0, 0, 0, 165))
    for i, ln in enumerate(lines):
        d.text(((width - widths[i]) / 2, top + pad + i * line_h - int(6 * s)), ln, font=font,
               fill=(255, 255, 255, 255))
    return layer


def credit(label: str, width: int, height: int):
    from PIL import Image
    from romanfeed.render.cards import _centered

    s = width / 1080
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    _centered(layer, int(height * 0.6255), label, _font(int(26 * s), bold=False), (230, 232, 240, 230), blur=6,
              shadow_alpha=230)
    return layer


def end_plate(width: int, height: int):
    """The close: the subscribe line alone, in the middle of the screen."""
    from PIL import Image, ImageDraw
    from romanfeed.render.cards import _wrap

    s = width / 1080
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 90))
    d = ImageDraw.Draw(layer)
    font = _font(int(70 * s))
    lines = _wrap(d, CALL, font, width * 0.76, 3)
    line_h = int(90 * s)
    pad = int(40 * s)
    widths = [d.textlength(ln, font=font) for ln in lines]
    box_w = max(widths) + 2 * pad
    top = int(height * 0.42)
    d.rounded_rectangle(((width - box_w) / 2, top, (width + box_w) / 2, top + line_h * len(lines) + 2 * pad),
                        radius=int(36 * s), fill=(204, 0, 0, 240))
    for i, ln in enumerate(lines):
        d.text(((width - widths[i]) / 2, top + pad + i * line_h - int(4 * s)), ln, font=font, fill=(255, 255, 255, 255))
    return layer


def _ease(u: float) -> float:
    u = min(max(u, 0.0), 1.0)
    return u * u * (3 - 2 * u)


def crop_rect(sw: int, sh: int, shot: Shot, u: float, w: int, h: int) -> tuple[float, float, float, float]:
    """(x0, y0, x1, y1) of the source shown at progress u (0-1) of the shot."""
    aspect = w / h
    if sw / sh > aspect:
        ch, cw = sh, sh * aspect
    else:
        cw, ch = sw, sw / aspect
    k = _ease(u)
    z = shot.zoom
    if shot.move == "in":
        z = z * (1 + 0.14 * k)
    elif shot.move == "out":
        z = z * (1.14 - 0.14 * k)
    cw, ch = cw / max(z, 1.0), ch / max(z, 1.0)
    cx, cy = shot.cx * sw, shot.cy * sh
    drift = 0.10 * cw if shot.move in ("left", "right") else 0.10 * ch
    shift = (k - 0.5) * drift
    if shot.move == "right":
        cx += shift
    elif shot.move == "left":
        cx -= shift
    elif shot.move == "down":
        cy += shift
    elif shot.move == "up":
        cy -= shift
    cx = min(max(cx, cw / 2), sw - cw / 2)
    cy = min(max(cy, ch / 2), sh - ch / 2)
    return cx - cw / 2, cy - ch / 2, cx + cw / 2, cy + ch / 2


def _image_segment(path: Path, shot: Shot, seconds: float, out: Path, w: int, h: int, fps: int) -> Path:
    import numpy as np
    from PIL import Image
    from romanfeed.journey.render import encode_frames

    # Big enough for the tightest crop at full resolution, no bigger. A JPEG is
    # decoded straight at a reduced size, so a 14400-pixel picture never sits
    # in memory at full size.
    with Image.open(path) as im:
        sw, sh = im.size
        x0, y0, x1, y1 = crop_rect(sw, sh, shot, 1.0 if shot.move != "out" else 0.0, w, h)
        scale = min(1.0, 2.0 * w / max(x1 - x0, 1))
        if scale < 0.5 and im.format == "JPEG":
            im.draft("RGB", (int(sw * scale), int(sh * scale)))
        im = im.convert("RGB")
    scale = min(1.0, scale * sw / im.size[0])
    sw, sh = im.size
    if scale < 1.0:
        im = im.resize((max(1, int(sw * scale)), max(1, int(sh * scale))), Image.LANCZOS)
    sw, sh = im.size
    n = max(1, int(round(seconds * fps)))

    def frames():
        for i in range(n):
            box = crop_rect(sw, sh, shot, i / max(n - 1, 1), w, h)
            yield np.asarray(im.resize((w, h), Image.BILINEAR, box=box))
    return encode_frames(frames(), out, w, h, fps, crf=19)


def _video_segment(path: Path, shot: Shot, seconds: float, out: Path, w: int, h: int, fps: int) -> Path:
    from romanfeed.render import ffmpeg
    from romanfeed.render.ffmpeg import probe_duration

    length = probe_duration(str(path))
    start = max(0.0, min(length * shot.at, length - seconds - 0.1))
    z = max(shot.zoom, 1.0)
    vf = (f"scale={w}*{z:.3f}:{h}*{z:.3f}:force_original_aspect_ratio=increase,"
          f"crop={w}:{h}:x='(iw-{w})*{shot.cx:.3f}':y='(ih-{h})*{shot.cy:.3f}',fps={fps},setsar=1,format=yuv420p,"
          f"tpad=stop_mode=clone:stop_duration={seconds:.3f}")
    n = max(1, int(round(seconds * fps)))
    ffmpeg.run(["-ss", f"{start:.3f}", "-i", str(path), "-an", "-vf", vf, "-frames:v", str(n),
                "-c:v", "libx264", "-preset", "veryfast", "-crf", "19", "-r", str(fps), str(out)])
    return out


def fetch_shot(shot: Shot, cache: Path) -> Path:
    if shot.kind == "svs":
        _, page, url = shot.src.split(":", 2)
        dest = cache / f"svs{page}-{re.sub(r'[^A-Za-z0-9_.-]', '_', url.rsplit('/', 1)[-1])}"
        if not (dest.exists() and dest.stat().st_size):
            cache.mkdir(parents=True, exist_ok=True)
            if not url.startswith("https://svs.gsfc.nasa.gov/"):
                raise RuntimeError(f"{shot.src}: not a NASA Goddard address")
            with _get(url, stream=True) as r:
                with open(dest, "wb") as fh:
                    for chunk in r.iter_content(1 << 20):
                        fh.write(chunk)
        return dest
    return fetch_clip(shot.src, cache, "video" if shot.kind == "video" else "image")


def timeline(story: Story, voice_secs: float, total: float) -> list[tuple[float, float, Shot]]:
    """(start, end, shot) for every shot: each sentence's time (its share of
    the characters read) split evenly among its shots; the first shot starts
    at 0 and the last runs to the end."""
    sents = [*story.script, CLOSER]
    if len(story.shots) != len(sents):
        raise RuntimeError(f"{story.id}: {len(story.shots)} shot groups for {len(sents)} sentences")
    chars = sum(len(x) + 1 for x in sents)
    out, t = [], LEAD_IN
    for sent, group in zip(sents, story.shots):
        d = voice_secs * (len(sent) + 1) / chars
        for k, shot in enumerate(group):
            out.append([t + d * k / len(group), t + d * (k + 1) / len(group), shot])
        t += d
    out[0][0] = 0.0
    out[-1][1] = total
    return [(a, b, sh) for a, b, sh in out]


def render(story: Story, out: Path, *, cfg, voice_wav: Path, voice_secs: float, music: Path, link_label: str,
           work: Path, cache: Path) -> Path:
    """The Short: one full-screen shot after another (a new picture or framing
    every 2-3 seconds, matched to the words), the voice over the music, a
    caption plate in the lower third, the TRUE SPACE STORY title for the first
    seconds, each shot's credit, and the subscribe line alone at the end."""
    from romanfeed import narration
    from romanfeed.render import ffmpeg

    if not story.shots:
        raise RuntimeError(f"{story.id}: no shots pinned")
    s = cfg.shorts
    w, h, fps = s.width, s.height, s.fps
    dur = min(MAX_SECONDS, voice_secs + LEAD_IN + TAIL)
    work.mkdir(parents=True, exist_ok=True)
    plan = timeline(story, voice_secs, dur)
    segs = []
    for i, (t0, t1, shot) in enumerate(plan):
        src = fetch_shot(shot, cache)
        seg = work / f"{story.id}.seg{i:02d}.mp4"
        # Whole frames, counted from the start, so the pictures never drift
        # from the words and credits laid over them.
        secs = (round(t1 * fps) - round(t0 * fps)) / fps
        if shot.kind == "image":
            _image_segment(src, shot, secs, seg, w, h, fps)
        else:
            _video_segment(src, shot, secs, seg, w, h, fps)
        segs.append(seg)
    listing = work / f"{story.id}.segs.txt"
    listing.write_text("".join(f"file '{p.resolve()}'\n" for p in segs))
    base = work / f"{story.id}.base.mp4"
    ffmpeg.run(["-f", "concat", "-safe", "0", "-i", str(listing), "-c", "copy", str(base)])

    audio = narration.mix_voice(voice_wav, music, work / f"{story.id}.mix.m4a", voice_start=LEAD_IN,
                                duration=dur, music_gain=0.28)
    layers: list[tuple[Path, str]] = []

    def add(img, name: str, enable: str):
        png = work / f"{story.id}.{name}.png"
        img.save(png, "PNG")
        layers.append((png, enable))

    add(_kicker(story, w, h), "kicker", f"lt(t,{KICKER_SECONDS:.3f})")
    body = " ".join(story.script)
    body_secs = voice_secs * len(body) / max(len(story.text()), 1)
    end_at = LEAD_IN + body_secs
    for i, (t0, t1, text) in enumerate(narration.caption_chunks(body, start=LEAD_IN, duration=body_secs,
                                                                 words_per_chunk=5)):
        add(caption(text, w, h), f"cap{i:02d}", f"between(t,{t0:.3f},{t1:.3f})")
    labels: dict[str, list[tuple[float, float]]] = {}
    for t0, t1, shot in plan:
        labels.setdefault(shot.label, []).append((t0, min(t1, end_at)))
    for j, (label, spans) in enumerate(labels.items()):
        add(credit(label, w, h), f"credit{j}", "+".join(f"between(t,{a:.3f},{b:.3f})" for a, b in spans if b > a))
    add(end_plate(w, h), "end", f"gte(t,{end_at:.3f})")

    inputs = ["-i", str(base)]
    parts, prev = [], "[0:v]"
    for k, (png, enable) in enumerate(layers, start=1):
        inputs += ["-loop", "1", "-framerate", str(fps), "-i", str(png)]
        parts.append(f"{prev}[{k}:v]overlay=0:0:format=auto:enable='{enable}'[o{k}]")
        prev = f"[o{k}]"
    parts.append(f"{prev}fade=t=out:st={max(dur - 0.6, 0):.3f}:d=0.6,format=yuv420p[v]")
    a_idx = len(layers) + 1
    ffmpeg.run([*inputs, "-i", str(audio), "-filter_complex", ";".join(parts), "-map", "[v]", "-map", f"{a_idx}:a:0",
                "-t", f"{dur:.3f}", "-r", str(fps), "-c:v", "libx264", "-preset", "veryfast", "-crf", "20",
                "-c:a", "aac", "-b:a", "160k", "-movflags", "+faststart", str(out)])
    for p in [*segs, listing, base, *(png for png, _ in layers)]:
        Path(p).unlink(missing_ok=True)
    Path(audio).unlink(missing_ok=True)
    return out


def shot_count(story: Story) -> int:
    return sum(len(g) for g in story.shots)


# --- words ----------------------------------------------------------------------

def metadata(cfg, story: Story, *, link_id: str | None, link_label: str, tracks, voice: str | None = None):
    from romanfeed.publish.metadata import VideoMetadata

    music = ", ".join(dict.fromkeys(t.title or t.id for t in tracks)) or "ambient"
    lines = [" ".join(story.script), ""]
    lines += ["A true story, told in our own words. Every fact is from NASA:"]
    lines += [f"- {src.url}" for src in story.sources]
    srcs = list(dict.fromkeys(sh.src if sh.kind != "svs" else "svs.gsfc.nasa.gov/" + sh.src.split(":")[1]
                              for g in story.shots for sh in g))
    kinds = sorted({w for g in story.shots for sh in g for w in ("illustration", "animation")
                    if w in sh.label.lower()})
    lines += ["", f"Footage: {story.credit}" + (f", including {' and '.join(kinds)}s" if kinds else "")
              + " (NASA Image and Video Library and NASA Goddard's Scientific Visualization Studio: "
              + ", ".join(srcs) + ").",
              "NASA does not endorse this channel or this video.",
              "Narration is a synthetic voice.", "",
              f"Music: {music} (composed for this channel)"]
    if link_id:
        lines += ["", f"Full {link_label} sleep video: https://youtu.be/{link_id}"]
    handle = cfg.channel.handle.strip()
    if handle:
        lines += ["", f"Subscribe for more true space stories: https://www.youtube.com/{handle}?sub_confirmation=1"]
    lines += ["", "#shorts #space #nasa #truestory"]
    voice_tag = [f"voice-{voice.rsplit('-', 1)[-1].lower()}"] if voice else []
    tags = list(dict.fromkeys([STORY_TAG, *voice_tag, "shorts", "space", "true story", "nasa", story.hero.lower(),
                               "space history", "astronomy", "space facts"]))
    return VideoMetadata(
        title=story.title[:100], description="\n".join(lines)[:5000], tags=tags[:20],
        category_id=cfg.publish.category_id, privacy=cfg.shorts.privacy, made_for_kids=cfg.publish.made_for_kids,
        synthetic=True)


def manifest(stories=STORIES) -> str:
    """The six stories as JSON (opener, sources, pinned clips) for the test log."""
    return json.dumps([{"id": s.id, "title": s.title, "opener": s.opener,
                        "sources": [src.url for src in s.sources],
                        "shots": shot_count(s)} for s in stories], indent=2)
