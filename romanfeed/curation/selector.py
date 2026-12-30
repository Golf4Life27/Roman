"""Pick the images for one video.

Rules, in order:
  1. Never re-use an asset the ledger says this channel already used
     (when those run out, the ones shown longest ago come back first).
  2. Drop assets that are too small to look good at the target resolution
     (checked after download; we don't trust API metadata for dimensions).
  2b. Drop assets with a solid block of pure black in frame -- usually the
     missing quadrant of a Hubble WFPC2 mosaic, which reads on screen as a
     rectangular hole. Metadata cannot see this; only the pixels can.
      Black-and-white plates from the ground observatories go too.
  2c. Rejections in 2 and 2b only show up after download, so a pool that
     looked big enough can still come up short. When that happens the run
     takes a second pass over used pictures rather than failing, the ones
     shown longest ago first. Every refusal goes in the ledger, so the count
     of pictures still to be shown stays true.
  2d. No two clips in one video share a caption; the archive reuses titles
     across distinct entries, and chapter markers come straight from them.
  3. Prefer Roman assets over warm-up assets when both are present.
  4. Shuffle deterministically by date so a re-run on the same day gives the
     same video (idempotent daily job), but each day differs.
"""
from __future__ import annotations

import logging
import random
import re
from datetime import date

from PIL import Image, ImageChops

from romanfeed.sources.base import ImageAsset, sharp_enough
from romanfeed.state import Ledger
from romanfeed.telescopes import GROUND_ARCHIVES, GROUND_TITLE

log = logging.getLogger(__name__)

# Warn once the fresh pool drops below this many videos' worth of images. Three
# gives a few days' notice at one video a day -- enough to add queries and let a
# run refill the library before anything repeats on screen.
LOW_SUPPLY_FACTOR = 3

# Anything that is not the sky: people, hardware, ceremonies, Earth from orbit.
BLOCKLIST_HINTS = (
    "logo", "portrait", "headshot", "diagram", "chart", "infographic", "poster", "screenshot", "meeting",
    "press conference", "briefing", "visit", "ceremony", "reveal", "engineer", "technician", "clean room",
    "cleanroom", "work stand", "lift", "launch", "prelaunch", "rocket", "falcon", "fairing", "payload",
    "shuttle", "orbiter", "astronaut", "crew", "iss ", "space station", "earth observation", "ksc-",
    "artist", "concept", "illustration", "rendering", "mockup", "model of", "facility", "assembly",
    "integration", "testing", "test of", "administrator", "director", "senator", "congress", "employees",
)
# At least one of these must appear for an image to count as astronomy.
SKY_HINTS = (
    "nebula", "galaxy", "galaxies", "cluster", "supernova", "star-forming", "star forming", "stellar",
    "deep field", "light-years", "light years", "protostar", "quasar", "pulsar", "black hole", "exoplanet",
    "planetary", "milky way", "andromeda", "orion", "carina", "pillars", "cosmic", "interstellar",
    "spiral", "dwarf galaxy", "globular", "remnant", "molecular cloud", "starburst", "constellation",
    "jupiter", "saturn", "mars", "neptune", "uranus", "comet", "aurora", "solar flare", "sun's",
)


# Bare NASA-center photo IDs ("ARC-2010-ACD10-0054-002", "KSC-2012-3155",
# "GSFC_20171208_Archive") make useless captions. Catalog names ("NGC 6302",
# "IC 1396", "M 31") must stay, so match only known center prefixes.
_PHOTO_ID_RE = re.compile(r"^(ARC|KSC|GSFC|JSC|MSFC|NHQ|GRC|LRC|LARC|AFRC|DFRC|SSC|WSTF|JPL|EC|ED|S\d{2})[-_ ]?\d", re.I)
# Posters, legacy retrospectives and event graphics that mention the sky in the title.
_TITLE_BLOCK = ("legacy", "anniversary", "celebrat", "future of", "mission", "team", "workshop", "conference",
                "history of", "timeline", "retrospective", "in memoriam", "award")
# Archive filenames used as titles ("hs-2007-16-e-full_jpg", "opo0501a", "heic1104a.tif").
# No spaces, no capitals, and either an image extension or a run of digits.
_FILENAME_RE = re.compile(r"^[a-z0-9][a-z0-9._-]*$")
_IMAGE_EXT_RE = re.compile(r"[._](jpg|jpeg|png|tif|tiff|gif|webp)$", re.I)
# Category labels the archive uses when an item has no real caption. They pass
# the keyword test but read as filler on screen.
_GENERIC_TITLES = frozenset({
    "space science", "astronomy", "astrophysics", "universe", "space", "science",
    "hubble", "hubble space telescope", "webb", "james webb space telescope",
    "nasa", "esa", "spitzer", "chandra", "untitled", "image", "photo",
})


def _normalized_title(title: str) -> str:
    """Lowercase, whitespace-collapsed, punctuation-trimmed form used both to
    spot generic captions and to keep two clips in one video from sharing one."""
    return re.sub(r"\s+", " ", title).strip().strip(".:-\u2013\u2014").lower()


def _is_filename_title(title: str) -> bool:
    if " " in title or title != title.lower():
        return False
    return bool(_IMAGE_EXT_RE.search(title) or (_FILENAME_RE.match(title) and re.search(r"\d", title)))


# Earth-from-orbit photos (subject "earth"): what must show, and what must not.
EARTH_HINTS = (
    "city lights", "lights of", "aurora", "sunrise", "sunset", "limb", "glacier", "desert", "mountain", "volcano",
    "island", "coast", "river", "lake", "ocean", "sea ", "bay", "reef", "delta", "peninsula", "himalaya", "alps",
    "andes", "sahara", "cloud", "storm", "hurricane", "typhoon", "cyclone", "night", "earth's atmosphere",
    "atmosphere", "airglow", "moon", "milky way", "canyon", "valley", "plateau", "snow", "ice", "sand", "dunes",
)
EARTH_BLOCK = (
    "spacewalk", "spacewalker", "astronaut", "portrait", "crew member", "crew members", "inside", "module",
    "cupola", "robotic arm", "canadarm", "cargo", "dragon", "soyuz", "progress", "cygnus", "dock", "hatch",
    "experiment", "laboratory", "solar array", "radiator", "logo", "diagram", "patch", "boom", "sensor",
    "shuttle", "orbiter", "payload", "spacecraft", "station's", "airplane", "aircraft", "pilatus", "comet",
    "titan", "mars", "martian", "saturn", "jupiter", "venus", "cassini", "hubble", "webb",
)


# Rights: NASA's own astronaut photos are public domain, but the library also
# holds frames credited to partner agencies or outside photographers, which
# carry their own licence terms. Earth videos use only clearly NASA frames, so
# any record naming another rights holder is left out.
_EARTH_RIGHTS_RE = re.compile(
    r"\b(?:ESA|JAXA|CSA|Roscosmos|Canadian Space Agency|European Space Agency|Japan Aerospace|"
    r"Getty|Reuters|AP Photo|Maxar|Planet Labs|Airbus|courtesy of|copyright)\b|©", re.IGNORECASE)


def earth_rights_unclear(asset: ImageAsset) -> bool:
    """True when the record names anyone but NASA as a rights holder."""
    return bool(_EARTH_RIGHTS_RE.search(f"{asset.title} {asset.credit} {asset.description}"))


EARTH_PROOF = ("international space station", "expedition", "sts-", "space shuttle", "crew earth observation",
               "earth observation", "from orbit", "iss0", "iss1", "iss crew", "gemini", "skylab", "apollo")


def is_earth(asset: ImageAsset) -> bool:
    from romanfeed.sources.nasa_images import EARTH_TAG

    return EARTH_TAG in {k.lower() for k in asset.keywords}


def earth_unsuitable(asset: ImageAsset) -> bool:
    """True unless this is a captioned photo of Earth itself. The title has to
    describe the scene (archive frame numbers like "iss070e091714" and bare
    "Earth Observation" make useless captions), and hardware or people in the
    title rule it out. Descriptions say "taken by an Expedition 70 crew
    member" on every frame, so only the title is tested."""
    title = asset.title.strip()
    low = title.lower()
    if _PHOTO_ID_RE.match(title) or _is_filename_title(title) or re.match(r"^iss\d{3}e\d+", low):
        return True
    if re.sub(r"[^a-z ]", "", low).strip() in {"earth observation", "earth observations", "earth science",
                                               "earth", "crew earth observations"}:
        return True
    if low.startswith(("earth observation", "crew earth observations", "earth observations taken")):
        return True
    if any(h in low for h in EARTH_BLOCK) or low.startswith(("the international space station", "space station")):
        return True
    # A title taken from a frame's own caption ("New York City and its
    # suburbs") may name only the place; the scene word is then in the rest
    # of that caption, which is still about this one photo.
    scene = low
    if "captioned frame" in {k.lower() for k in asset.keywords}:
        scene = f"{low} {asset.description[:300].lower()}"
    if not any(h in scene for h in EARTH_HINTS):
        return True
    # The record itself must say it was shot from Earth orbit: a search for
    # "the nile river" also finds Cassini's "Titan Nile-Like River Valley".
    record = f"{low} {asset.description.lower()}"
    return not any(p in record for p in EARTH_PROOF) or earth_rights_unclear(asset)


# Ocean channel (Wikimedia Commons photos): the sea and what lives in it.
# Commons search also finds maps, museum drawings, fish markets, dinners and
# dead animals on a beach; none of that belongs in a calm video.
OCEAN_HINTS = (
    "ocean", "sea", "reef", "coral", "underwater", "marine", "whale", "dolphin", "turtle", "shark", "ray", "fish",
    "jellyfish", "medusa", "octopus", "squid", "cuttlefish", "kelp", "seagrass", "anemone", "nudibranch", "seal",
    "sea lion", "otter", "manatee", "dugong", "starfish", "sea star", "urchin", "lagoon", "atoll", "wave", "surf",
    "tide", "coast", "shore", "bay", "seahorse", "eel", "grouper", "clownfish", "plankton", "diver", "snorkel",
    "abyss", "deep-sea", "deep sea", "hydrothermal", "iceberg", "puffin", "penguin", "pelagic", "barracuda",
    "manta", "orca", "cetacea", "gorgonian", "sea fan", "cenote",
)
OCEAN_BLOCK = (
    "map", "chart", "diagram", "logo", "stamp", "coin", "poster", "drawing", "illustration", "painting",
    "engraving", "lithograph", "plate ", "museum", "specimen", "preserved", "skeleton", "skull", "fossil",
    "dead", "carcass", "stranded", "bycatch", "caught", "fishing", "fisherman", "fishermen", "trawler", "net",
    "market", "food", "dish", "sushi", "cooked", "restaurant", "aquarium tank", "plastic", "pollution", "oil spill",
    "garbage", "litter", "debris", "harbour", "harbor", "port of", "ship", "boat", "ferry", "cruise", "navy",
    "warship", "submarine", "tanker", "container", "crane", "pier", "bridge", "building", "hotel", "beach chair",
    "bikini", "swimsuit", "portrait", "selfie", "people", "tourists", "crowd", "festival", "screenshot",
    "infographic", "graph", "label", "sign", "text", "book", "page", "scan", "postcard", "film still",
    # research-cruise photos: the archive's NOAA searches return the ship and
    # its crew as often as the sea
    "scientist", "researcher", "crew", "deck", "laboratory", "lab ", "meeting", "workshop", "sampling",
    "recovery of", "deployment", "launch", "instrument", "equipment", "rov ", "remotely operated",
    # roadside whales and other things shaped like sea life
    "statue", "sculpture", "roadside", "replica", "mural", "inflatable", "concrete", "attraction",
    "theme park", "catoosa",
    # named ships: "Leonardo (A 5301)" reached the first ocean video
    "vessel", "r/v", "nrv ", "hms ", "uss ",
    # the Nov 1-2 videos opened on a journal figure ("East Scotia Ridge · Plos Biol"),
    # an instrument test in a pool and a staged opera
    "plos", "journal", "figure", "fig.", "seismomet", "sismom", "bassin d'essai", "test tank",
    "opera", "theatre", "theater", "stage ",
)


# A naval pennant or hull number in brackets: "(A 5301)", "(F-590)", "(DDG 51)".
_PENNANT_RE = re.compile(r"\((?:[A-Z]{1,3})[\s-]?\d{2,4}\)")
_CATALOGUE_RE = re.compile(r"\b(?:USNM|NMNH|MCZ|AMNH|FMNH|ZMB|NHMUK|BMNH|MNHN|SIO|LACM|CAS|YPM)[\s:-]*\d{3,}", re.I)


def ocean_unsuitable(asset: ImageAsset) -> bool:
    """True unless this reads as a calm photo of the sea or sea life."""
    title = asset.title.strip()
    low = title.lower()
    if len(low) < 4 or _is_filename_title(title) or _normalized_title(title) in _GENERIC_TITLES:
        return True
    if any(re.search(rf"\b{re.escape(b.strip())}", low) for b in OCEAN_BLOCK):
        return True
    # Museum catalogue numbers ("Asteroidea (USNM 1450538)"): a specimen on a tray.
    if _CATALOGUE_RE.search(title) or _PENNANT_RE.search(title):
        return True
    # The title, the search term or the file's categories must say "sea" (the
    # subject tag, keywords[0], is on every photo and proves nothing). Many
    # good files carry only a Latin name, so a sea-life search term counts;
    # place-name searches (Okeanos Explorer, Papahanaumokuakea) have no sea
    # word, so their photos must show it in the title or categories.
    head = f"{low} {' '.join(asset.keywords[1:8]).lower()}"
    return not any(h in head for h in OCEAN_HINTS)


# Aviation channel (Wikimedia Commons photos): calm flight. Aircraft in the
# sky, clouds, sunsets, night runways, landscapes from above. Commons search
# for aircraft also finds crashes, airshows, cockpit panels, museum halls,
# terminals full of signs, models and spotter shots of parked planes.
AVIATION_HINTS = (
    "aircraft", "airplane", "aeroplane", "airliner", "plane", "jet", "boeing", "airbus", "douglas", "lockheed",
    "mcdonnell", "concorde", "embraer", "bombardier", "fokker", "antonov", "ilyushin", "tupolev", "de havilland",
    "cessna", "piper", "beechcraft", "junkers", "dornier", "convair", "vickers", "avro", "caravelle", "biplane",
    "seaplane", "floatplane", "glider", "sailplane", "propeller", "turboprop", "flight", "flying", "aviation",
    "airport", "runway", "contrail", "vapor trail", "vapour trail", "condensation trail", "cloud", "sky",
    "sunset", "sunrise", "dusk", "dawn", "aerial", "night", "approach", "landing", "takeoff", "take-off",
    "wing", "cockpit", "window", "trimotor", "ju 52", "dc-3", "dc-6", "tiger moth",
)
# Proof of the sky, read from the title and the file's categories (never the
# search term, which says "in flight" on every result of an aircraft search):
# a photo of a parked plane names an airport, not a flight.
AVIATION_SKY = (
    "in flight", "in-flight", "flying", "airborne", "landing", "approach", "takeoff", "take-off",
    "taking off", "departure", "departing", "climb", "overhead", "flypast", "fly-by", "flyby", "above", " over ",
    "sky", "skies", "cloud", "contrail", "vapor trail", "vapour trail", "condensation trail", "sunset", "sunrise",
    "dusk", "dawn", "twilight", "golden hour", "blue hour", "night", "lights", "long exposure", "moon", "aurora",
    "aerial", "from the air", "from above", "bird's eye", "birds eye", "from an aircraft", "from aircraft",
    "from an airplane", "from airplane", "from a plane", "from plane", "views from", "window",
)
# Matched at a word start, like OCEAN_BLOCK ("crash" also turns away "crashed").
AVIATION_BLOCK = (
    # crashes and accidents
    "crash", "wreck", "accident", "incident", "disaster", "collision", "ditching", "hijack", "emergency",
    "burning", "burnt", "explosion", "smoke", "salvage", "debris", "remains of", "memorial",
    # military combat and weapons
    "combat", "weapon", "missile", "bomb", "gunship", "munition", "ordnance", "rocket", "airstrike",
    "air strike", "strike", "attack", "fighter", "fighting", "warplane", "warship", "dogfight", "air raid",
    "invasion", "paratroop", "parachut", "skydiv", "refuel",
    # airshows and crowds
    "airshow", "air show", "aerobatic", "display team", "red arrows", "blue angels", "thunderbirds", "frecce",
    "patrouille", "crowd", "spectator", "audience",
    # people
    "portrait", "pilot", "crew", "passenger", "person", "selfie", "attendant", "stewardess", "steward",
    "ceremony", "visit", "president", "minister", "prince", "princess", "queen", "family", "tourist",
    "official", "employee", "worker", "mechanic", "engineer", "technician", "maintenance", "repair",
    "inspection",
    # cockpit panels and cabins
    "instrument", "gauge", "dashboard", "avionics", "throttle", "yoke", "control column", "simulator",
    "interior", "galley", "lavatory", "landing gear", "undercarriage", "engine nacelle", "close-up", "closeup",
    # diagrams, maps, logos, tickets, print
    "diagram", "route map", "emblem", "insignia", "badge", "patch", "ticket", "boarding pass", "timetable",
    "schedule", "brochure", "poster", "advert", "postcard", "stamp", "coin", "drawing", "blueprint",
    "three-view", "3-view", "illustration", "painting", "artwork", "rendering", "screenshot", "infographic",
    "graph", "document", "manual", "label", "signage", "magazine", "newspaper", "cartoon", "journal", "figure",
    "fig.",
    # terminals
    "terminal", "concourse", "check-in", "baggage", "luggage", "lounge", "duty free", "departure board",
    "departures board", "arrivals board", "flight information", "security", "escalator", "jet bridge",
    "jetway", "airbridge",
    # models and toys
    "model", "die-cast", "diecast", "miniature", "replica", "mock-up", "mockup", "radio control",
    "radio-control", "paper plane",
    # museums and the ground
    "museum", "exhibit", "display", "static", "hangar", "preserved", "restoration", "storage", "stored",
    "boneyard", "graveyard", "scrap", "parked", "apron", "pushback", "de-icing", "deicing", "loading",
    "cargo hold", "towing", "statue", "sculpture", "mural", "monument", "cemetery",
    # not aircraft
    "space shuttle", "launch", "satellite",
)
# Short words that would match inside longer ones ("car" in "cargo", "chart"
# in "charter", "art" in "Arthur"), so these must stand alone.
AVIATION_BLOCK_WORDS = frozenset({
    "map", "maps", "chart", "charts", "art", "kit", "toy", "toys", "lego", "gun", "guns", "war", "fire",
    "logo", "logos", "sign", "signs", "text", "card", "seat", "seats", "panel", "panels", "gate", "gates",
    "hall", "shop", "car", "cars", "bus", "truck", "train", "people", "man", "men", "woman", "women", "boy",
    "girl", "kids", "children", "rc", "3d", "cgi", "page", "book", "menu", "meal", "food", "kite", "staff",
})
# A cockpit or a cabin counts only with the sky in the frame: "sunset from the
# cockpit" stays, "Boeing 737 cockpit" (a wall of instruments and text) goes.
_INSIDE = ("cockpit", "flight deck", "cabin")
_INSIDE_SKY = ("sunset", "sunrise", "dusk", "dawn", "sky", "cloud", "night", "moon", "star", "aurora", "horizon",
               "view", "window", "approach", "landing", "above", "over ")
# The pilot's own view is a view, not a portrait.
_VIEW_PHRASES = re.compile(r"\bpilots?'?s?\s+(?:eye\s+)?view\b|\bview from the cockpit\b|\bfrom the cockpit\b")
# Aircraft registrations: US "N12345"/"N747PA", hyphenated "G-ABCD", "D-AIMA",
# "VH-OQA", "9V-SKA", and the all-digit kinds "B-18701", "RA-96005", "JA8089",
# "HL7461". Type names ("747-436", "C-130", "F-35A", "DC-3") never match.
AIRCRAFT_REG = r"(?:N[1-9][0-9A-Z]{1,4}|[A-Z0-9]{1,2}-[A-Z]{3,4}|(?:B|RA|UR|EW|UN|EX|HL|JA|4X)-?\d{4,5}[A-Z]?)"
_REG_IN_BRACKETS_RE = re.compile(rf"[(\[][^()\[\]]*\b{AIRCRAFT_REG}\b[^()\[\]]*[)\]]")
_AVIATION_GENERIC = frozenset({"aircraft", "airplane", "aeroplane", "plane", "planes", "airliner", "aviation",
                               "flight", "jet", "sky", "clouds"})


def aviation_unsuitable(asset: ImageAsset) -> bool:
    """True unless this reads as a calm photo of flight: an aircraft in the
    sky, clouds, a sunset, a night runway or the land from above."""
    title = asset.title.strip()
    low = title.lower()
    if len(low) < 4 or _is_filename_title(title) or _normalized_title(title) in _GENERIC_TITLES \
            or _normalized_title(title) in _AVIATION_GENERIC:
        return True
    # A registration in brackets ("Cessna 172 (N12345)") is a spotter's record
    # of one airframe, almost always on the ground; a museum or archive number
    # is a catalogue entry.
    if _REG_IN_BRACKETS_RE.search(title) or _CATALOGUE_RE.search(title):
        return True
    text = _VIEW_PHRASES.sub(" cockpit view ", low)
    if any(re.search(rf"\b{re.escape(b.strip())}", text) for b in AVIATION_BLOCK):
        return True
    if AVIATION_BLOCK_WORDS.intersection(re.findall(r"[a-z0-9]+", text)):
        return True
    if any(w in text for w in _INSIDE) and not any(s in f"{text} " for s in _INSIDE_SKY):
        return True
    # The title or the search term must be about flight (keywords[0] is the
    # subject tag on every photo and proves nothing) ...
    head = f"{low} {' '.join(asset.keywords[1:8]).lower()}"
    if not any(h in head for h in AVIATION_HINTS):
        return True
    # ... and the title or the file's own categories must show the sky.
    seen = f" {low} {' '.join(asset.keywords[2:14]).lower()} "
    return not any(s in seen for s in AVIATION_SKY)


def looks_unsuitable(asset: ImageAsset, subject: str = "space") -> bool:
    """True if the asset does not belong in a video about `subject`.

    space: sky imagery only. Titles and keywords carry the most signal;
    descriptions mention 'galaxy' even for press photos, so the positive test
    uses title+keywords, and the blocklist scans everything.
    earth: only the Earth-from-orbit source's photos, judged by earth_unsuitable."""
    if subject == "earth":
        return not is_earth(asset) or earth_unsuitable(asset)
    if subject == "ocean":
        return ocean_unsuitable(asset)
    if subject == "aviation":
        return aviation_unsuitable(asset)
    if is_earth(asset):
        return True
    title = asset.title.strip()
    if _PHOTO_ID_RE.match(title) or any(h in title.lower() for h in _TITLE_BLOCK):
        return True
    if _is_filename_title(title) or _normalized_title(title) in _GENERIC_TITLES:
        return True
    # "Hubble sees stars as numerous as grains of sand (ground-based image)":
    # the title on screen would credit a telescope that did not take it.
    if GROUND_TITLE.search(title.lower()) and re.search(r"\b(?:hubble|webb|jwst)\b", title, re.I):
        return True
    head = f"{title} {' '.join(asset.keywords)}".lower()
    blob = f"{head} {asset.description}".lower()
    if any(h in blob for h in BLOCKLIST_HINTS):
        return True
    return not any(h in head for h in SKY_HINTS)


def flat_black_fraction(asset: ImageAsset, sample: int = 256) -> float:
    """Fraction of the frame that is exactly black.

    Sky is noisy -- real background pixels are almost never exactly 0, so a
    large count of them means a synthetic fill rather than empty space. The
    common case is the stair-step notch left by Hubble's WFPC2 detector.
    Sampled with NEAREST so exact zeros survive the resize."""
    if asset.local_path is None:
        raise ValueError("asset must be downloaded before probing")
    with Image.open(asset.local_path) as im:
        small = im.convert("L").resize((sample, sample), Image.NEAREST)
    return small.histogram()[0] / float(sample * sample)


def is_grey(asset: ImageAsset, sample: int = 128) -> bool:
    """True for a black-and-white picture: next to no pixel carries a colour."""
    if asset.local_path is None:
        raise ValueError("asset must be downloaded before probing")
    with Image.open(asset.local_path) as im:
        small = im.convert("RGB").resize((sample, sample))
    r, g, b = small.split()
    spread = ImageChops.subtract(ImageChops.lighter(ImageChops.lighter(r, g), b),
                                 ImageChops.darker(ImageChops.darker(r, g), b))
    return sum(spread.histogram()[13:]) < 0.005 * sample * sample


def probe_dimensions(asset: ImageAsset) -> tuple[int, int]:
    if asset.local_path is None:
        raise ValueError("asset must be downloaded before probing")
    with Image.open(asset.local_path) as im:
        asset.width, asset.height = im.size
    return asset.width, asset.height


def select_assets(
    candidates: list[ImageAsset],
    *,
    channel: str,
    ledger: Ledger,
    count: int,
    min_width: int,
    cache_dir: str,
    seed: str | None = None,
    prefer_keyword: str = "roman",
    max_flat_black: float = 0.02,
    subject: str = "space",
    fills_frame: bool = True,
) -> list[ImageAsset]:
    used = ledger.used_asset_ids(channel)
    suitable = [a for a in candidates if not looks_unsuitable(a, subject)]
    refused = ledger.refused_asset_ids(channel)
    pool = [a for a in suitable if a.asset_id not in used and a.asset_id not in refused]
    # Exhaustion is silent until the day it isn't: the run still produces a video,
    # just one full of images viewers saw last week. Warn while there is still
    # time to widen the source queries, not after it shows up in a description.
    if count and len(pool) < count * LOW_SUPPLY_FACTOR:
        log.warning(
            "LOW SUPPLY: %d fresh images left for %s, about %.1f more videos at %d each "
            "(%d suitable of %d fetched). Widen the source queries.",
            len(pool), channel, len(pool) / count, count, len(suitable), len(candidates),
        )
    rng = random.Random(seed or date.today().isoformat())

    def ordered(items: list[ImageAsset]) -> list[ImageAsset]:
        out = list(items)
        rng.shuffle(out)
        # Stable partition: preferred assets first, then everything else.
        out.sort(key=lambda a: 0 if prefer_keyword in {k.lower() for k in a.keywords} else 1)
        return out

    chosen: list[ImageAsset] = []
    rejected: set[str] = set()
    titles: set[str] = set()

    def refuse(asset: ImageAsset, reason: str) -> None:
        rejected.add(asset.asset_id)
        if asset.asset_id not in used:   # shown before the check existed: keep it as shown
            ledger.refuse_asset(channel, asset.asset_id, reason)

    def take(items: list[ImageAsset]) -> None:
        for asset in items:
            if len(chosen) >= count:
                return
            # Distinct archive entries share captions ("Space Science" three
            # times over). Chapter titles come straight from here, so two clips
            # in one video must never carry the same one. Metadata-only, so it
            # costs nothing -- check before spending a download on it.
            key = _normalized_title(asset.title)
            if key in titles:
                log.debug("skipping %s: duplicate title %r", asset.asset_id, asset.title)
                rejected.add(asset.asset_id)
                continue
            try:
                asset.download(cache_dir)
                w, h = probe_dimensions(asset)
            except Exception as e:  # noqa: BLE001 - one bad asset must not kill the run
                log.warning("skipping %s: %s", asset.asset_id, e)
                rejected.add(asset.asset_id)
                continue
            if not (w >= min_width if fills_frame else sharp_enough(w, h, min_width)):
                log.debug("skipping %s: %dx%d below min_width %d", asset.asset_id, w, h, min_width)
                refuse(asset, f"too small, {w}x{h}")
                continue
            if max_flat_black > 0:
                try:
                    black = flat_black_fraction(asset)
                except Exception as e:  # noqa: BLE001 - a probe failure must not kill the run
                    log.warning("black-region check failed for %s: %s", asset.asset_id, e)
                    black = 0.0
                if black > max_flat_black:
                    log.info("skipping %s: %.0f%% of frame is a flat black block", asset.asset_id, black * 100)
                    refuse(asset, f"{black * 100:.0f}% flat black")
                    continue
            # The observatories' archives hold many old black-and-white plates.
            if asset.source in GROUND_ARCHIVES:
                try:
                    grey = is_grey(asset)
                except Exception as e:  # noqa: BLE001 - a probe failure must not kill the run
                    log.warning("colour check failed for %s: %s", asset.asset_id, e)
                    grey = False
                if grey:
                    refuse(asset, "black and white")
                    continue
            titles.add(key)
            chosen.append(asset)

    take(ordered(pool))

    # Everything above is judged on metadata; min_width and the black-block
    # check only speak up once a file is on disk. If too few are left, the
    # fresh-asset rule is what has to give -- a repeated image beats no video
    # at all -- and the pictures shown longest ago come back first. (A shuffle
    # of them all made 72 of the Dec 29 video's 80 pictures repeats of the
    # seven videos before it.)
    fresh = len(chosen)
    if fresh < count and used:
        log.warning("only %d/%d never shown after download checks; the rest are the ones shown longest ago, for %s",
                    fresh, count, channel)
        seen = {a.asset_id for a in chosen} | rejected | (refused - used)
        shown = ledger.last_shown(channel)
        again = ordered([a for a in suitable if a.asset_id not in seen])
        again.sort(key=lambda a: shown.get(a.asset_id, "")[:10])   # by day; the shuffle stands within one
        take(again)
    log.info("%d of %d pictures were never shown before", fresh, len(chosen))

    if len(chosen) < count:
        log.warning("only %d/%d assets selected for %s", len(chosen), count, channel)
    return chosen
