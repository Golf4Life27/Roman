"""Roman Space Telescope first images (NASA, released Dec 7, 2026).

The channel was built for this day. Two things come out of it:

* One Short per first image (data/roman_first_images.yaml, `shorts`, in
  order), each opening on an excited but true hook in big type, read in the
  hook voice, with the target in the title and "Roman Space Telescope First
  Images" beside it. Until every one is up, a Roman Short takes each Short
  slot except the sky-event ones (the Geminids are dated). Tagged
  `roman-first-images` so the weekly report keeps them apart.
* One 8-hour video of every first image and NASA's own close-ups, images all
  the way through (no dark stretch: people search for the pictures), titled
  for search. `python -m romanfeed roman-first CONFIG`.

Every file, figure and credit comes from the data file, read by hand on
NASA's pages; nothing here is computed or guessed.
"""
from __future__ import annotations

import logging
import math
import shutil
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path

import requests
import yaml
from PIL import Image, ImageDraw

from romanfeed.render.captions import _font
from romanfeed.sources.base import USER_AGENT, ImageAsset

log = logging.getLogger(__name__)

DATA_FILE = Path(__file__).resolve().parents[1] / "data" / "roman_first_images.yaml"
ROMAN_TAG = "roman-first-images"
ROMAN_PARENT = "roman-first"            # shorts.parent_slug for these Shorts
LONG_SLUG = "roman-first-images"        # the 8-hour cut is LONG_SLUG-8h
SERIES = "Roman Space Telescope First Images"
KICKER = "Roman Space Telescope · First images"
MAX_EDGE = 7680                         # files are cut down to 8K before rendering


@dataclass
class Entry:
    id: str
    target: str
    file: str
    page: str
    credit: str
    hook: str
    fact: str
    say: str
    about: str
    title: str

    @property
    def short_credit(self) -> str:
        return self.credit.split(";")[0].strip()


@dataclass
class LongImage:
    target: str
    file: str


@dataclass
class Catalogue:
    release: str
    read_on: str
    base: str
    news: str
    shorts: list[Entry]
    long: list[LongImage]

    def url(self, file: str) -> str:
        return self.base + file

    def entry_for(self, target: str) -> Entry | None:
        """The Short entry a long-video image belongs to ("Carina Nebula: Cosmic Cliffs" -> Carina Nebula)."""
        t = target.lower()
        return next((e for e in self.shorts if t.startswith(e.target.lower())), None)


def load(path: Path | None = None) -> Catalogue:
    raw = yaml.safe_load(Path(path or DATA_FILE).read_text())
    base = raw["base"]
    if not base.startswith("https://assets.science.nasa.gov/"):
        raise ValueError("Roman first images must come from NASA's own file host")
    shorts = [Entry(**e) for e in raw["shorts"]]
    long = [LongImage(**e) for e in raw["long"]]
    return Catalogue(str(raw["release"]), str(raw["read_on"]), base, raw["news"], shorts, long)


def asset_id(file: str) -> str:
    return "roman-first:" + file.rsplit("/", 1)[-1].replace("%20", "_").rsplit(".", 1)[0]


def trim_edges(im: Image.Image, cap: float = 0.08) -> Image.Image:
    """Cut the ragged black margins Roman's mosaics have where the detector
    tiles stop (the Milky Way core and Orion frames show black notches at the
    sides). Only when black is a border: an image that is mostly black (the
    coronagraph's dark field) is left whole. Never more than `cap` per side."""
    small = im.copy()
    small.thumbnail((800, 800))
    g = small.convert("L")
    w, h = g.size
    px = g.load()
    black = [[px[x, y] <= 6 for x in range(w)] for y in range(h)]
    if sum(map(sum, black)) / (w * h) > 0.15:
        return im
    col = [sum(black[y][x] for y in range(h)) / h for x in range(w)]

    def inward(fr: list[float]) -> int:
        n, lim = 0, int(len(fr) * cap)
        while n < lim and fr[n] > 0.004:
            n += 1
        return min(n + (int(len(fr) * 0.006) if n else 0), lim)

    l, r = inward(col), inward(col[::-1])
    # rows judged inside the side cut, so side notches don't also eat top and bottom
    row = [sum(black[y][x] for x in range(l, w - r)) / max(w - l - r, 1) for y in range(h)]
    t, b = inward(row), inward(row[::-1])
    if not (l or r or t or b):
        return im
    fx, fy = im.width / w, im.height / h
    return im.crop((int(l * fx), int(t * fy), im.width - int(r * fx), im.height - int(b * fy)))


def fetch(cat: Catalogue, file: str, target: str, cache: Path, *, credit: str = "",
          description: str = "") -> ImageAsset:
    """Download one file (once), cut down to MAX_EDGE on its long side, as an
    ImageAsset ready to render. The LMC file is 52,205 px wide (1.3 GB): a
    JPEG decodes at a fraction of its size first, so it never needs 5 GB."""
    aid = asset_id(file)
    out = cache / "roman-first" / f"{aid.split(':', 1)[1]}-v2.jpg"
    if not out.exists():
        out.parent.mkdir(parents=True, exist_ok=True)
        raw = out.with_suffix(".download")
        with requests.get(cat.url(file), headers={"User-Agent": USER_AGENT}, timeout=900, stream=True) as r:
            r.raise_for_status()
            with open(raw, "wb") as fh:
                for chunk in r.iter_content(1 << 20):
                    fh.write(chunk)
        Image.MAX_IMAGE_PIXELS = None
        with Image.open(raw) as im:
            if im.format == "JPEG" and max(im.size) > MAX_EDGE * 2:
                f = max(im.size) // MAX_EDGE
                im.draft("RGB", (im.width // f, im.height // f))
            im = trim_edges(im.convert("RGB"))
            im.thumbnail((MAX_EDGE, MAX_EDGE), Image.LANCZOS)
            im.save(out, "JPEG", quality=93)
        raw.unlink(missing_ok=True)
    with Image.open(out) as im:
        w, h = im.size
    return ImageAsset(
        asset_id=aid, title=f"{target} (Roman Space Telescope first images)", url=cat.url(file),
        source="NASA Roman Space Telescope", credit=credit or "NASA, STScI, Caltech/IPAC",
        description=description or f"{target}, from the first images of NASA's Nancy Grace Roman Space Telescope.",
        date=cat.release, width=w, height=h, licence="public-domain",
        keywords=["roman", "roman space telescope", "nancy grace roman", "first images"], local_path=out)


# -- Shorts ---------------------------------------------------------------

def pending(cat: Catalogue, posted: set[str]) -> list[Entry]:
    """Short entries not yet posted, in the file's order."""
    return [e for e in cat.shorts if asset_id(e.file) not in posted]


def hook_card(e: Entry, width: int, height: int) -> Image.Image:
    """The hook in big type over a soft band: the first thing a viewer reads."""
    from romanfeed.render.cards import _centered, _wrap
    from romanfeed.sky_events import _band

    s = width / 1080
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    y0 = int(height * 0.14)
    y = y0
    big = _font(int(84 * s), bold=True)
    for ln in _wrap(d, e.hook.upper() + "!", big, width * 0.86, 4):
        y = _centered(layer, y, ln, big, (255, 255, 255, 255), blur=10) + int(14 * s)
    out = _band(width, height, max(y0 - int(height * 0.08), 0), min(y + int(height * 0.07), int(height * 0.8)), 210)
    out.alpha_composite(layer)
    return out


def name_layer(e: Entry, width: int, height: int) -> Image.Image:
    """Standing layer: what this is at the top, the credit low, on screen throughout."""
    from romanfeed.render.cards import _centered, _wrap

    s = width / 1080
    layer = Image.new("RGBA", (width, height), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    y = int(height * 0.06)
    y = _centered(layer, y, KICKER.upper(), _font(int(30 * s), bold=True), (255, 206, 120, 240), blur=6) + int(10 * s)
    y = _centered(layer, y, e.target, _font(int(54 * s), bold=True), (255, 255, 255, 250), blur=8) + int(8 * s)
    _centered(layer, y, e.fact, _font(int(32 * s)), (200, 225, 255, 240), blur=6)
    small = _font(int(26 * s))
    lines = _wrap(d, f"Image: {e.short_credit} · Released by NASA Dec 7, 2026", small, width * 0.82, 2)
    y = int(height * 0.79) - len(lines) * int(34 * s)
    for ln in lines:
        y = _centered(layer, y, ln, small, (225, 230, 240, 230), blur=6) + int(8 * s)
    return layer


def script(e: Entry) -> str:
    from romanfeed.narration import subscribe_call

    return f"{' '.join(e.say.split())} {subscribe_call(asset_id(e.file))[0]}"


def short_title(e: Entry) -> str:
    for t in (f"{e.title} | {SERIES}", f"{e.title} | Roman First Images", e.title):
        if len(t) <= 100:
            return t
    return e.title[:100]


def short_metadata(cfg, cat: Catalogue, e: Entry, *, link_id: str | None, link_label: str, tracks):
    from romanfeed.publish.metadata import VideoMetadata

    music = ", ".join(dict.fromkeys(t.title or t.id for t in tracks)) or "ambient"
    lines = [
        f"{e.target}: one of the Roman first images from NASA's Nancy Grace Roman Space Telescope, "
        "released December 7, 2026.",
        e.about, "",
        f"NASA's page for this image: {e.page}",
        f"All of Roman's first images: {cat.news}",
        f"Image: {e.credit}",
        f"Music: {music}",
    ]
    if link_id:
        lines += ["", f"Full {link_label} video: https://youtu.be/{link_id}"]
    handle = cfg.channel.handle.strip()
    if handle:
        lines += ["", f"Subscribe for more space to fall asleep to: https://www.youtube.com/{handle}?sub_confirmation=1"]
    lines += ["", "#shorts #space #RomanSpaceTelescope #NASA"]
    tags = list(dict.fromkeys([ROMAN_TAG, "shorts", "space", "roman space telescope",
                               "nancy grace roman space telescope", "roman first images", "nasa",
                               "nancy grace roman", "first images", e.target.lower(), "telescope images",
                               "space for sleep"]))
    return VideoMetadata(
        title=short_title(e), description="\n".join(lines)[:5000], tags=tags[:20],
        category_id=cfg.publish.category_id, privacy=cfg.shorts.privacy, made_for_kids=cfg.publish.made_for_kids)


def long_link(ledger, channel: str) -> tuple[str, float] | None:
    """(YouTube id, seconds) of the Roman 8-hour video once it is up."""
    for v in ledger.videos(channel):
        if v.video_slug.startswith(LONG_SLUG + "-") and v.youtube_id:
            return v.youtube_id, v.duration_s
    return None


# -- the 8-hour video -----------------------------------------------------

LONG_TITLE = "Roman Space Telescope First Images | 8 Hours of NASA's Newest Views of Space"


def long_metadata(cfg, cat: Catalogue, imgs: list[LongImage], *, seconds_per_image: float, total: float, tracks):
    from romanfeed.publish.metadata import VideoMetadata, _hms

    music = ", ".join(dict.fromkeys(t.title or t.id for t in tracks)) or "ambient"
    lines = [
        "The first images from NASA's Nancy Grace Roman Space Telescope, released December 7, 2026, "
        "shown full screen for 8 hours with calm music. No talking, no ads in the picture: "
        "put it on a TV, fall asleep to it, or just look.",
        "",
        "In this video:",
    ]
    for e in cat.shorts:
        lines.append(f"• {e.target}: {e.about}")
    lines += ["", "Chapters (the first hour; the images then repeat in a new order):"]
    for i, im in enumerate(imgs):
        lines.append(f"{_hms(i * seconds_per_image)} {im.target}")
    lines += ["", "Images and credits:"]
    for e in cat.shorts:
        lines.append(f"• {e.target}: {e.credit}. {e.page}")
    lines += [f"NASA's release: {cat.news}", "", f"Music: {music}"]
    handle = cfg.channel.handle.strip()
    if handle:
        lines += ["", f"Subscribe for more space to fall asleep to: https://www.youtube.com/{handle}?sub_confirmation=1"]
    lines += ["", "#RomanSpaceTelescope #NASA #space #sleep"]
    tags = [ROMAN_TAG, "roman space telescope", "nancy grace roman space telescope", "roman first images",
            "nasa", "space", "8 hours", "sleep", "ambient", "orion nebula", "carina nebula", "milky way",
            "space screensaver", "telescope images", "space for sleep"]
    return VideoMetadata(title=LONG_TITLE, description="\n".join(lines)[:5000], tags=tags,
                         category_id=cfg.publish.category_id, privacy=cfg.publish.privacy,
                         made_for_kids=cfg.publish.made_for_kids)


def run_long(cfg, *, data_dir: Path = Path("data"), output_dir: Path = Path("output"), dry_run: bool = False,
             hours: float = 8.0, seconds_per_image: float = 40.0, limit: int | None = None) -> str | None:
    """Render and (unless a dry run or publish.mode is dry-run) upload the
    8-hour Roman video. Returns the YouTube id, or None. Refuses a second
    upload when the ledger already has one."""
    from romanfeed.audio import build_soundtrack
    from romanfeed.audio.composer import open_library
    from romanfeed.pipeline import build_thumbnail, log_disk_free
    from romanfeed.publish import publish
    from romanfeed.render import render_video_with_clips
    from romanfeed.render.compose import concat_clips, mux_audio, repeat_order, sleep_cut_sequence
    from romanfeed.render.ffmpeg import probe_duration
    from romanfeed.state import Ledger, VideoRecord

    upload = cfg.publish.mode == "upload" and not dry_run
    mode = "upload" if upload else "dry-run"
    cat = load()
    imgs = cat.long[:limit] if limit else cat.long
    slug = cfg.channel.slug
    work = data_dir / "work" / LONG_SLUG
    work.mkdir(parents=True, exist_ok=True)
    out_dir = output_dir / slug
    out_dir.mkdir(parents=True, exist_ok=True)
    cache = data_dir / "cache" / "images"
    with Ledger(data_dir / "state.db") as ledger:
        if upload and long_link(ledger, slug):
            log.info("roman-first: the 8-hour video is already up (%s); not uploading another", long_link(ledger, slug))
            return None
        assets = []
        for im in imgs:
            e = cat.entry_for(im.target)
            assets.append(fetch(cat, im.file, im.target, cache, credit=e.short_credit if e else "",
                                description=e.about if e else ""))
            log.info("roman-first: %s %dx%d", im.target, assets[-1].width, assets[-1].height)
        spi = seconds_per_image
        library = open_library(cfg.audio, work_dir=work, seed=LONG_SLUG, artist=cfg.channel.name)
        base_audio, _ = build_soundtrack(
            library, genre=cfg.audio.genre, duration=spi * len(assets), out_path=work / "soundtrack.m4a",
            fade=cfg.audio.fade_seconds, crossfade=cfg.audio.crossfade_seconds, gain_db=cfg.audio.gain_db,
            allow_placeholder=cfg.audio.allow_placeholder or mode == "dry-run", seed=LONG_SLUG)
        log_disk_free(out_dir, "before render")
        primary = out_dir / f"{LONG_SLUG}.mp4"
        _, clips, opener = render_video_with_clips(assets, cfg, work_dir=work, audio_path=base_audio,
                                                   out_path=primary, seconds_per_image=spi, opener=True)
        passes = max(1, math.ceil(hours * 3600 / (spi * len(assets))))
        order = repeat_order(len(assets), passes, seed=LONG_SLUG)
        seq, _ = sleep_cut_sequence(order, clips, opener=opener, dark=None, seconds_per_image=spi, dark_after_s=0)
        total = spi * len(order)
        audio, tracks = build_soundtrack(
            library, genre=cfg.audio.genre, duration=total, out_path=work / f"soundtrack-{hours:g}h.m4a",
            fade=cfg.audio.fade_seconds, crossfade=cfg.audio.crossfade_seconds, gain_db=cfg.audio.gain_db,
            allow_placeholder=cfg.audio.allow_placeholder or mode == "dry-run", seed=f"{LONG_SLUG}-{hours:g}h")
        if upload and any(not t.publishable for t in tracks):
            raise RuntimeError("refusing to upload: soundtrack contains non-publishable tracks")
        cut_slug = f"{LONG_SLUG}-{hours:g}h"
        cut = out_dir / f"{cut_slug}.mp4"
        silent = concat_clips(seq, work / "silent-cut.mp4")
        mux_audio(silent, audio, cut, faststart=False)
        silent.unlink(missing_ok=True)
        meta = long_metadata(cfg, cat, imgs, seconds_per_image=spi, total=total, tracks=tracks)
        thumb = build_thumbnail(assets, total, out_dir / f"{cut_slug}.thumb.jpg", subject="ROMAN FIRST IMAGES")
        log.info("roman-first: %s, %d clips, %.1f h, title %r", cut.name, len(order), total / 3600, meta.title)
        vid = publish(cut, meta, mode=mode, thumbnail=thumb)
        now = datetime.now(timezone.utc).isoformat(timespec="seconds")
        if upload:
            # The primary row lets parents() group the cut; it was never uploaded.
            ledger.record_video(VideoRecord(video_slug=LONG_SLUG, channel=slug, path=str(primary),
                                            duration_s=probe_duration(str(primary)), rendered_at=now,
                                            youtube_id=None, published_at=None, title=meta.title))
            ledger.record_video(VideoRecord(video_slug=cut_slug, channel=slug, path=str(cut),
                                            duration_s=probe_duration(str(cut)), rendered_at=now,
                                            youtube_id=vid, published_at=None, title=meta.title))
            if vid:
                ledger.mark_published(cut_slug, vid, meta.title)
    shutil.rmtree(work, ignore_errors=True)
    return vid
