"""Which telescope took this picture?

The intro card names the object and the telescope, and the Shorts say the
same thing, so the answer has to come from what the archives actually tell us:
the source label, the credit line, the title, the keywords. Archive titles
carry instrument tags ("(NIRCam Image)", "WFC3/UVIS") and credit lines carry
agency lists ("NASA, ESA, CSA, STScI" -- CSA only appears on Webb releases),
which between them identify most images.

When nothing matches, the answer is None and callers say less rather than
guess: a wrong telescope on screen is worse than no telescope."""
from __future__ import annotations

import re

from romanfeed.sources.base import ImageAsset

# (key, full name for the intro card, short name for titles, patterns).
# Order matters only for display when several match; Roman first because
# it is the channel's headline act.
TELESCOPES: list[tuple[str, str, str, tuple[str, ...]]] = [
    ("roman", "NASA's Nancy Grace Roman Space Telescope", "Roman", (r"\bnancy grace roman\b", r"\broman space telescope\b")),
    ("webb", "the James Webb Space Telescope", "Webb", (r"\bwebb\b", r"\bjwst\b", r"\bnircam\b", r"\bmiri\b", r"\bniriss\b", r"\bnirspec\b", r"\bcsa\b")),
    ("hubble", "the Hubble Space Telescope", "Hubble", (r"\bhubble\b", r"\bhst\b", r"\bwfc3\b", r"\bwfpc2\b", r"\bacs\b", r"\bstis\b", r"\bnicmos\b")),
    ("spitzer", "NASA's Spitzer Space Telescope", "Spitzer", (r"\bspitzer\b",)),
    ("chandra", "NASA's Chandra X-ray Observatory", "Chandra", (r"\bchandra\b",)),
    ("euclid", "ESA's Euclid space telescope", "Euclid", (r"\beuclid\b",)),
    ("wise", "NASA's WISE space telescope", "WISE", (r"(?<!astro-)\bwise\b", r"\bneowise\b")),
    ("galex", "NASA's GALEX space telescope", "GALEX", (r"\bgalex\b",)),
    ("herschel", "ESA's Herschel Space Observatory", "Herschel", (r"\bherschel\b",)),
    # Not a telescope: the Earth-from-orbit photos (subject "earth"), taken by
    # astronauts with hand-held cameras. Only ever matched on those assets.
    ("iss", "the International Space Station", "the ISS", (r"\binternational space station\b",
                                                           r"\biss\d{3}e\d+", r"\bcrew earth observations?\b")),
]
EARTH = "iss"

# Ground-based observatories whose pictures the ESA archives also host. A
# credit that names one and no telescope above gets no telescope line: a
# wrong telescope on screen is worse than none.
GROUND = re.compile(r"\b(noao|noirlab|aura/nsf|kpno|kitt peak|ctio|cerro tololo|wiyn|gemini observatory|"
                    r"subaru|eso|digiti[sz]ed sky survey|dss2?)\b")


# Archives of telescopes on the ground (sources in the channel config).
GROUND_ARCHIVES = ("NOIRLab", "ESO")


def is_ground(asset: ImageAsset) -> bool:
    """True for a picture taken from the ground: from an observatory's own
    archive, or one the space archives host with only such a credit."""
    if asset.source in GROUND_ARCHIVES:
        return True
    return not telescopes_for(asset) and bool(
        GROUND_TITLE.search(asset.title.lower()) or GROUND.search(f"{asset.credit} {asset.title}".lower()))


# A space archive's own title that says the picture was taken from the
# ground ("Ground-based image of Seyfert galaxy NGC 4395", esahubble.org).
GROUND_TITLE = re.compile(r"\bground[- ]based\b|\bdigiti[sz]ed sky survey\b|\bdss2?\b")
# Sky-survey plates that ESA/Hubble processed. Their credit reads "ESA/Hubble
# & Digitized Sky Survey 2", which names who made the picture, not the camera.
SURVEY = re.compile(r"\bdigiti[sz]ed sky survey\b|\bdss2?\b")

# "ALMA deep view of part of the Hubble Ultra Deep Field": the title names the
# telescope or camera on the ground that took it.
GROUND_CAMERA = re.compile(r"\b(?:alma|vlt|vlti|muse|hawk-i|vista|vst|gemini|decam|dark energy camera|very large telescope)\b")


def _named(text: str) -> set[str]:
    return {key for key, _full, _short, pats in TELESCOPES if any(re.search(p, text) for p in pats)}


def telescopes_for(asset: ImageAsset) -> list[str]:
    """Keys of every telescope the asset's metadata names, in TELESCOPES order."""
    order = [t[0] for t in TELESCOPES]
    title, credit = asset.title.lower(), asset.credit.lower()
    if GROUND_TITLE.search(title):
        return []
    if asset.source in GROUND_ARCHIVES:
        # An observatory's title may name a space telescope it did not use
        # ("The Hubble Ultra Deep Field seen with MUSE"), so the credit line
        # has to name it. A credit that names a telescope on the ground too is
        # a composite: then the title has to say it as well.
        found = set() if GROUND_CAMERA.search(title) else _named(credit)
        if GROUND.search(credit):
            found &= _named(title)
        return sorted(found, key=order.index)
    if SURVEY.search(credit):
        return sorted(_named(title), key=order.index)
    # "Roman" alone is too common a word (the Roman empire, a person) to trust
    # outside the dedicated source; the patterns above need the full name.
    # The archive's own name ("ESA/Hubble") is left out: it says where the
    # picture is hosted, not what took it (see the fallback below).
    found = _named(" ".join([credit, title, " ".join(asset.keywords).lower()]))
    # The archive is the fallback when the credit, title and keywords name no
    # telescope: esawebb.org and esahubble.org mostly host their own images.
    # Only a fallback, because each also hosts the other's pictures (an Orion
    # Bar credited to Hubble on esawebb.org read "Webb & Hubble", Dec 7) and
    # ground-based ones (NOAO pictures on esahubble.org read "Hubble").
    src = asset.source.lower()
    if not found and not GROUND.search(f"{credit} {title}"):
        found |= {key for key in ("webb", "hubble") if f"esa/{key}" in src}
    if "roman" in src:
        found.add("roman")
    return sorted(found, key=order.index)


def telescope_line(asset: ImageAsset) -> str | None:
    """'Imaged by the James Webb Space Telescope' -- or None if unknown.

    Two telescopes (a Hubble + Webb comparison, a Chandra composite) are both
    named; three or more read as a list nobody finishes, so the first two win."""
    keys = telescopes_for(asset)
    if not keys:
        return None
    if keys[0] == EARTH:
        return "Photographed from the International Space Station"
    full = {k: f for k, f, _s, _p in TELESCOPES}
    names = [full[k] for k in keys[:2] if k != EARTH]
    if len(names) == 2:
        # "the James Webb Space Telescope and the Hubble Space Telescope" is a
        # mouthful; drop the repeated article/agency on the second.
        second = re.sub(r"^(the |NASA's |ESA's )", "", names[1])
        return f"Imaged by {names[0]} and {second}"
    return f"Imaged by {names[0]}"


def telescope_short(asset: ImageAsset) -> str | None:
    """'Webb', 'Hubble & Webb' -- for titles, or None if unknown."""
    keys = telescopes_for(asset)
    if not keys:
        return None
    if keys[0] == EARTH:
        return None   # "by the ISS" reads wrong in a title; Earth titles say it themselves
    short = {k: s for k, _f, s, _p in TELESCOPES}
    return " & ".join(short[k] for k in keys[:2] if k != EARTH)


LEAD_WIDTH = 1600


def prefer_known_lead(assets: list[ImageAsset]) -> list[ImageAsset]:
    """Move the first asset with a known telescope to the front.

    The lead image names the video and opens it with the intro card; an intro
    that cannot say which telescope took the picture is half an intro. The
    rest of the curated order is untouched. It is also the thumbnail, so a
    small picture never leads while a full-width one is there."""
    wide = [not 0 < a.width < LEAD_WIDTH for a in assets]
    known = [bool(telescope_line(a)) for a in assets]
    for ok in ([w and k for w, k in zip(wide, known)], wide, known):
        if any(ok):
            i = ok.index(True)
            return [assets[i]] + assets[:i] + assets[i + 1:]
    return list(assets)
