from __future__ import annotations

import hashlib
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

import requests

from romanfeed.config import SourceSettings

USER_AGENT = "RomanFeed/0.1 (+https://github.com/Golf4Life27/Roman)"


def check_image(path: Path, content_length: str | None = None) -> None:
    """Raise if a downloaded image is cut short or will not decode.

    A half-written photo otherwise gets picked, then stops the render hours
    later ("image file is truncated"). JPEGs decode at 1/8 scale, which still
    reads the whole file but costs a fraction of a full decode."""
    size = path.stat().st_size
    if content_length and content_length.isdigit() and size != int(content_length):
        raise ValueError(f"download cut short: {size} of {content_length} bytes")
    from PIL import Image

    with Image.open(path) as im:
        if im.format == "JPEG":
            im.draft("RGB", (max(1, im.width // 8), max(1, im.height // 8)))
        im.load()


# A long video shows a picture this narrow for its height whole, on a blurred
# copy of itself, instead of filling the frame (render/captions.fit_canvas).
SHOWN_WHOLE_RATIO = 16 / 9 * 0.65


def sharp_enough(width: int, height: int, min_width: int) -> bool:
    """Big enough for the 16:9 frame. A picture that fills it needs `min_width`.
    One shown whole only has to be as tall as a 16:9 picture of that width:
    1100 x 1100 on screen is sharper than 1600 x 900. Thin upright strips are
    left out: they are mostly rows of cut-outs."""
    if width >= min_width:
        return True
    return height * 0.6 <= width <= height * SHOWN_WHOLE_RATIO and height * 16 >= min_width * 9


@dataclass
class ImageAsset:
    """One still image with everything needed to render and credit it."""

    asset_id: str  # stable, unique across sources (e.g. "nasa:PIA14417")
    title: str
    url: str  # full-resolution download URL
    source: str  # human-readable source name for on-screen credit
    credit: str = ""  # e.g. "NASA/ESA/CSA/STScI"
    description: str = ""
    date: str = ""
    width: int = 0
    height: int = 0
    licence: str = "public-domain"  # public-domain | cc-by | restricted
    keywords: list[str] = field(default_factory=list)
    local_path: Path | None = None
    # Optional lazy resolver: called once at download time to swap `url` for a
    # better (e.g. original-resolution) URL, so listing 800 candidates costs
    # 800 search rows, not 800 extra HTTP calls.
    resolver: Callable[[], str | None] | None = field(default=None, repr=False, compare=False)

    @property
    def short_description(self) -> str:
        text = " ".join(self.description.split())
        if len(text) <= 160:
            return text
        cut = text[:160].rsplit(" ", 1)[0]
        return cut.rstrip(",.;:") + "…"

    def download(self, cache_dir: str | Path, timeout: int = 60) -> Path:
        cache_dir = Path(cache_dir)
        cache_dir.mkdir(parents=True, exist_ok=True)
        if self.resolver is not None:
            better = self.resolver()
            if better:
                self.url = better
            self.resolver = None
        digest = hashlib.sha1(self.url.encode()).hexdigest()[:12]
        suffix = Path(self.url.split("?")[0]).suffix or ".jpg"
        dest = cache_dir / f"{self.asset_id.replace(':', '_')}_{digest}{suffix}"
        if not dest.exists():
            with requests.get(self.url, stream=True, timeout=timeout, headers={"User-Agent": USER_AGENT}) as r:
                r.raise_for_status()
                tmp = dest.with_suffix(dest.suffix + ".part")
                with open(tmp, "wb") as f:
                    for chunk in r.iter_content(1 << 16):
                        f.write(chunk)
                try:
                    check_image(tmp, r.headers.get("Content-Length"))
                except Exception:
                    tmp.unlink(missing_ok=True)
                    raise
                tmp.rename(dest)
        self.local_path = dest
        return dest


class ImageSource(ABC):
    name: str = "base"

    def __init__(self, settings: SourceSettings):
        self.settings = settings

    @abstractmethod
    def fetch(self) -> list[ImageAsset]:
        """Return candidate assets. Must be cheap enough to call daily."""
