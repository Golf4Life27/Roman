"""Spoken "here's what you're looking at" for Shorts.

The script is built only from what NASA and ESA wrote about the image -- its
archive caption -- plus two facts we already hold (which telescope, which
year it was released). Nothing is generated, so nothing can be invented: a
Short never says a distance or a size the source did not say.

  1. the first clean sentence of the caption (what the object is)
  2. the first other sentence that carries a distance or a size, if any
  3. "This image from <telescope> was released in <year>."
  4. "The full 8-hour version is on the channel."
  5. a short subscribe call, rotated by image ("Subscribe to travel through time.")

Captions that are mostly credits, links, instrument boilerplate or "this video
shows" lines yield no script, and the Short picker moves to the next image.

The voice is Google Cloud Text-to-Speech (Chirp 3 HD). At three Shorts a day
the channel uses roughly 30,000 characters a month against a free allowance of
1,000,000, and Google's terms let the customer use the audio commercially. The
key comes from the GOOGLE_TTS_API_KEY environment variable; without it the
Shorts fall back to music only, so a missing key never stops a run."""
from __future__ import annotations

import base64
import html
import logging
import os
import re
from pathlib import Path

import requests

from romanfeed.render import ffmpeg
from romanfeed.sources.base import ImageAsset
from romanfeed.telescopes import TELESCOPES, telescopes_for

log = logging.getLogger(__name__)

TTS_URL = "https://texttospeech.googleapis.com/v1/text:synthesize"
DEFAULT_VOICE = "en-US-Chirp3-HD-Charon"
MAX_WORDS = 62          # ~25 s of speech at a calm pace, leaving room in a 45 s Short
SENTENCE_WORDS = (7, 38)
MIN_FACT_WORDS = 18

_SIZE = re.compile(r"\b(light[- ]years?|parsecs?|across|wide|diameter|times (?:the )?(?:size|mass)|million|billion|thousand|miles|kilometers)\b", re.I)
_JUNK = re.compile(
    r"(credit|acknowledg|read more|https?://|www\.|learn more|for more information|project of international cooperation|"
    r"goddard|space telescope science institute|stsci conducts|manages the telescope|operated by|aura|"
    r"this (?:video|clip|animation|visuali[sz]ation|side-by-side|comparison|composite of two)|"
    r"\b(?:at|on the) (?:left|right)\b|image processing|processed by|instrument[s]? used|filters?\b)",
    re.I,
)


def clean_caption(text: str) -> str:
    """Archive caption -> plain prose: no tags, links, parentheticals or credits."""
    t = html.unescape(re.sub(r"<[^>]+>", " ", text or ""))
    t = re.sub(r"\([^()]*\)", "", t)            # "(NIRCam)", "(also called ...)"
    t = re.sub(r"\[[^\]]*\]", "", t)
    t = re.sub(r"\b(?:Image )?Credit:.*$", "", t, flags=re.I | re.S)
    t = t.replace("’", "'").replace("“", '"').replace("”", '"')
    # "the NASA/ESA/CSA James Webb Space Telescope" is read aloud as three slashes.
    t = re.sub(r"\b(?:NASA|ESA|CSA)(?:/(?:NASA|ESA|CSA))+\s+", "", t)
    # "NASA image release January 13, 2011 These images by ..." -- a dateline glued to the text.
    t = re.sub(r"\b(?:NASA |ESA )?(?:image )?release[sd]?:?\s+[A-Z][a-z]+\.? \d{1,2},? \d{4}\s*", "", t, flags=re.I)
    return " ".join(t.split())


def sentences(text: str) -> list[str]:
    # Split on sentence ends, but not inside "e.g." or after a single capital ("J. Smith").
    parts = re.split(r"(?<=[.!?])\s+(?=[A-Z\"'])", text)
    out = []
    for p in parts:
        p = p.strip().strip('"').strip()
        if p and not re.search(r"\b[A-Z]\.$", p):
            out.append(p if p[-1] in ".!?" else p + ".")
    return out


def _usable(sentence: str) -> bool:
    n = len(sentence.split())
    return SENTENCE_WORDS[0] <= n <= SENTENCE_WORDS[1] and not _JUNK.search(sentence)


# An opening line has to stand on its own: "It is based on new observations..."
# points at something the listener never heard.
_DANGLING = re.compile(r"^(?:It|They|Them|Its|Their|Those|These (?:are|were|show)|He|She|Here|There)\b")


def _telescope_name(asset: ImageAsset) -> str | None:
    keys = telescopes_for(asset)
    if not keys:
        return None
    full = {k: f for k, f, _s, _p in TELESCOPES}[keys[0]]
    return re.sub(r"^(NASA's |ESA's )", "the ", full) if not full.startswith("the ") else full


# Subscribe calls, rotated by image so the feed does not hear the same line
# three times a day. (spoken, on-screen headline). All literally true: every
# image is old light, and Shorts post daily.
SUBSCRIBE_CALLS: list[tuple[str, str]] = [
    ("Subscribe to travel through time.", "Subscribe to travel through time"),
    ("Hit subscribe for a new corner of the universe every day.", "A new corner of the universe every day"),
    ("Subscribe, and fall asleep among the stars tonight.", "Fall asleep among the stars tonight"),
    ("Everything you just saw is light from the past. Subscribe to see more.", "Subscribe to see light from the past"),
]


# Earth-from-orbit photos: the "old light" lines above are not true of a city
# at night seen from 400 km up, so these say what is.
EARTH_SUBSCRIBE_CALLS: list[tuple[str, str]] = [
    ("Subscribe to see Earth the way astronauts do.", "See Earth the way astronauts do"),
    ("Hit subscribe, and fall asleep above the clouds tonight.", "Fall asleep above the clouds tonight"),
    ("Subscribe for a new view from orbit every week.", "A new view from orbit every week"),
]


# Test 41 (Dec 20-26): a subscribe line that gives a reason, after the claim
# in the reel Alex sent Dec 17 that "hit subscribe" alone is not a call to
# action. True every day of the window: four fly-into Shorts a day (test 37)
# fly into a real nebula or galaxy picture.
REASON_CALL: tuple[str, str] = (
    "Subscribe, because every day we fly you into a real galaxy or nebula.",
    "Every day: fly into a real galaxy or nebula",
)


def subscribe_call(key: str, *, earth: bool = False) -> tuple[str, str]:
    import hashlib

    calls = EARTH_SUBSCRIBE_CALLS if earth else SUBSCRIBE_CALLS
    return calls[int(hashlib.sha1(key.encode()).hexdigest(), 16) % len(calls)]


def fact_script(asset: ImageAsset, *, full_label: str, include_size: bool = True) -> str | None:
    """The spoken script for one image, or None if its caption is not usable."""
    good = [s for s in sentences(clean_caption(asset.description)) if _usable(s)]
    while good and _DANGLING.match(good[0]):
        good.pop(0)
    if not good:
        return None
    lines = [good[0]]
    size = next((s for s in good[1:] if _SIZE.search(s)), None)
    if size is None and not _SIZE.search(good[0]) and len(good) > 1:
        size = good[1]
    if include_size and size and len((lines[0] + " " + size).split()) <= MAX_WORDS:
        lines.append(size)
    if len(" ".join(lines).split()) < (MIN_FACT_WORDS if include_size else 10):
        return None  # one thin line is not a reason to stop scrolling
    tele = _telescope_name(asset)
    earth = bool(tele) and telescopes_for(asset)[0] == "iss"
    # Only the ESA archives date an image by its release. NASA's library dates
    # are often the upload date (a 2011 release filed in 2017), and a wrong
    # year read aloud is worse than none.
    year = (asset.date or "")[:4] if asset.source.upper().startswith("ESA") else ""
    if earth:
        lines.append("This photo was taken by astronauts on the International Space Station.")
    elif tele and year.isdigit():
        lines.append(f"This image from {tele} was released in {year}.")
    elif tele:
        lines.append(f"This image comes from {tele}.")
    lines.append(f"The full {full_label} version is on the channel.")
    # Said while the end card is up (captions stop at "The full ...").
    lines.append(subscribe_call(asset.asset_id, earth=earth)[0])
    return " ".join(lines)


# The "hook" style (owner, 2026-10-31: the calm read is educational but not
# gripping). It opens on the most striking true line the caption holds, keeps
# one fact, and is read faster by a livelier voice. Every hook is built from
# the caption's own numbers or is true of every image of its kind, so nothing
# is invented here either.
HOOK_VOICE = "en-US-Chirp3-HD-Puck"
_QUAL = r"(?:(about|around|roughly|nearly|almost|some|over|more than)\s+)?"
# ESA writes big numbers with a space between groups ("160 000 light-years"),
# which read as "000 years" when only the last group matched (Dec 7).
_NUM = r"((?:\d{1,3}(?:[ \u00a0\u202f]\d{3})+|\d[\d,.]*)(?:\s+(?:million|billion|thousand))?)"
_DISTANCE = re.compile(_QUAL + _NUM + r"\s+light[- ]years?\s+(?:away|from (?:Earth|us|the Sun))", re.I)
_EXTENT = re.compile(_QUAL + _NUM + r"\s+light[- ]years?\s+(across|wide|long|in diameter)", re.I)
SPACE_HOOKS = [
    "Stop scrolling. This is a real photo of deep space.",
    "Everything you're about to see is real.",
    "No art, no effects. This is what the telescope saw.",
]
EARTH_HOOKS = [
    "This is a real photo of Earth, taken from orbit.",
    "Astronauts saw this out of their window.",
]


def _grouped(num: str) -> str:
    """'160 000' -> '160,000', so the voice and the captions read one number."""
    return re.sub(r"(?<=\d)[ \u00a0\u202f](?=\d{3}\b)", ",", num)


def _rotate(lines: list[str], key: str) -> str:
    import hashlib

    return lines[int(hashlib.sha1(key.encode()).hexdigest(), 16) % len(lines)]


def hook_line(asset: ImageAsset, text: str) -> str:
    """The opening line: a distance or a size from the caption, said so it lands."""
    m = _DISTANCE.search(text)
    if m:
        qual = f"{m.group(1).lower()} " if m.group(1) else ""
        return f"The light in this picture has been traveling for {qual}{_grouped(m.group(2))} years to reach you."
    m = _EXTENT.search(text)
    if m:
        qual = f"{m.group(1).lower()} " if m.group(1) else ""
        return f"What you're looking at is {qual}{_grouped(m.group(2))} light-years {m.group(3).lower()}."
    earth = bool(telescopes_for(asset)) and telescopes_for(asset)[0] == "iss"
    return _rotate(EARTH_HOOKS if earth else SPACE_HOOKS, asset.asset_id)


def hook_script(asset: ImageAsset, *, full_label: str, brief: bool = False,
                early_sub: bool = False, reason_sub: bool = False, opener: str | None = None,
                imagine: list[str] | None = None) -> str | None:
    """The hook style: the hook, one fact, the pointer and a quick subscribe.
    `brief` (test 29) leaves the fact out, for a Short of about 12-15 s;
    `early_sub` (test 34) says the subscribe line right after the hook;
    `reason_sub` (test 41) says the subscribe line that gives a reason;
    `opener` (test 44) replaces the hook, and `imagine` (test 44) adds the
    labeled imagined part after the fact."""
    good = [s for s in sentences(clean_caption(asset.description)) if _usable(s)]
    while good and _DANGLING.match(good[0]):
        good.pop(0)
    if not good:
        return None
    hook = opener or hook_line(asset, " ".join(good))
    fact = good[0]
    if len(fact.split()) > 30 and len(good) > 1 and len(good[1].split()) <= 30:
        fact = good[1] if not _DANGLING.match(good[1]) else fact
    earth = bool(telescopes_for(asset)) and telescopes_for(asset)[0] == "iss"
    sub = REASON_CALL[0] if reason_sub and not earth else subscribe_call(asset.asset_id, earth=earth)[0]
    body = [*([] if brief else [fact]), *(imagine or []), f"The full {full_label} version is on the channel."]
    return " ".join([hook, sub, *body] if early_sub else [hook, *body, sub])


def synthesize(text: str, out_path: Path, *, api_key: str, voice: str = DEFAULT_VOICE,
               speaking_rate: float = 1.0, timeout: int = 60) -> Path:
    """Speak `text` with Google Cloud TTS and write a WAV."""
    lang = "-".join(voice.split("-")[:2])
    audio = {"audioEncoding": "LINEAR16", "sampleRateHertz": 44100}
    if speaking_rate != 1.0:
        audio["speakingRate"] = speaking_rate
    body = {"input": {"text": text}, "voice": {"languageCode": lang, "name": voice}, "audioConfig": audio}
    r = requests.post(TTS_URL, params={"key": api_key}, timeout=timeout, json=body)
    if r.status_code == 400 and "speakingRate" in audio:
        log.warning("voice %s refused speakingRate; reading at the normal pace", voice)
        audio.pop("speakingRate")
        r = requests.post(TTS_URL, params={"key": api_key}, timeout=timeout, json=body)
    if r.status_code != 200:
        raise RuntimeError(f"text-to-speech failed: HTTP {r.status_code}: {r.text[:300]}")
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(base64.b64decode(r.json()["audioContent"]))
    return out_path


def api_key() -> str | None:
    return os.environ.get("GOOGLE_TTS_API_KEY", "").strip() or None


def working_key(key: str | None, work: Path) -> str | None:
    """`key` if the voice service still takes it, else None.

    A key the service refuses (HTTP 401 or 403: the API switched off, the
    key revoked, billing stopped) would fail every Short of the run, so the
    run goes on music only, as with no key, and says why. Any other failure
    keeps the key: it may be passing."""
    if not key:
        return key
    try:
        synthesize("Space.", work / "voice-check.wav", api_key=key, timeout=30)
    except RuntimeError as exc:
        if "HTTP 401" in str(exc) or "HTTP 403" in str(exc):
            log.warning("the voice service refused the key (%s); this run's Shorts are music only", str(exc)[:120])
            # Shown on the run's page too: the run passes, so nothing else says it.
            print("::warning title=No voice::Google's voice service refused the key; Shorts are music only", flush=True)
            return None
    except requests.RequestException:
        pass
    return key


def caption_chunks(text: str, *, start: float, duration: float, words_per_chunk: int = 6) -> list[tuple[float, float, str]]:
    """Split the script into on-screen chunks timed by their share of the characters.

    Without word timestamps from the voice, character share is a close proxy
    for speaking time; chunks never cross a sentence end, so a caption never
    shows the tail of one sentence and the head of the next."""
    chunks: list[str] = []
    for sent in sentences(text):
        words = sent.split()
        n = max(1, round(len(words) / words_per_chunk))
        size = -(-len(words) // n)
        chunks += [" ".join(words[i:i + size]) for i in range(0, len(words), size)]
    total = sum(len(c) + 1 for c in chunks) or 1
    out, t = [], start
    for c in chunks:
        d = duration * (len(c) + 1) / total
        out.append((round(t, 3), round(t + d, 3), c))
        t += d
    return out


def mix_voice(voice_wav: Path, music: Path, out_path: Path, *, voice_start: float, duration: float, music_gain: float = 0.22) -> Path:
    """Voice over music: the music sits well under the voice for the whole Short."""
    ms = int(voice_start * 1000)
    ffmpeg.run([
        "-i", str(music), "-i", str(voice_wav),
        "-filter_complex",
        f"[0:a]volume={music_gain}[m];[1:a]adelay={ms}|{ms},volume=1.0[v];"
        f"[m][v]amix=inputs=2:duration=first:normalize=0,alimiter=limit=0.95[out]",
        "-map", "[out]", "-t", f"{duration:.3f}", "-c:a", "aac", "-b:a", "160k", str(out_path),
    ])
    return out_path
