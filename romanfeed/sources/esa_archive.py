"""ESA/Hubble and ESA/Webb public archives (Djangoplicity).

A second supplier, because NASA's library alone is not deep enough. Eleven
search terms there returned 775 images; widening to 48 only reached 1212,
because the terms overlap. One hour-long video eats about 78 images, so that
pool is spent in a few days and the channel starts repeating itself.

These archives are a genuinely separate collection -- ESA/Hubble alone lists
over 5,500 images -- and they are browsed by category rather than searched,
so a handful of categories returns the whole set rather than the first 100
hits of each phrase.

Two things here are better than the NASA path:

  * Pixel dimensions arrive in the listing, so images too small for 1080p are
    dropped before we spend a download on them.
  * Every record carries an explicit credit and licence, so nothing has to be
    scraped out of prose.

Licence: ESA/Hubble and ESA/Webb images are CC BY 4.0 -- free to reuse with a
visible credit, which the description already renders for every image in the
video. See https://esahubble.org/copyright/.
"""
from __future__ import annotations

import ast
import logging
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import requests

from romanfeed.sources.base import USER_AGENT, ImageAsset, ImageSource, sharp_enough

log = logging.getLogger(__name__)

# Djangoplicity serves a JSON array per category at this path. The plain
# /images/json/ endpoint ignores pagination and only ever returns the newest
# 100, which is why categories are used instead.
CATEGORY_JSON = "{base}/images/archive/category/{category}/json/"
# Later pages of the same listing. Djangoplicity paginates its archive views;
# reading only the first page reached 590 of the 5,500+ images (Oct 2026).
# The page number goes after /json/: "/page/2/json/" is a 404 and "?page=2"
# quietly serves page 1 again (both measured in CI, Oct 2026).
CATEGORY_PAGE_JSON = "{base}/images/archive/category/{category}/json/page/{page}/"
MAX_PAGES = 80
# A page that times out or gets a server error is tried again before the
# listing stops. Without this, one slow page quietly ended the category: from
# Dec 22 2026 the daily run read 200 of ESA/Hubble's 1,888 galaxy images and
# 200 of its 434 cosmology images (pages take 14-38 seconds, six categories
# load at once), so every long video recycled old pictures.
PAGE_TRIES = 3
RETRY_WAIT = 10.0
# However slow the archive is, one category never holds up the render longer
# than this; it goes ahead with the pages read by then.
CATEGORY_BUDGET = 20 * 60.0

# Sky only. The archives also carry `spacecraft`, `mission`, `illustrations`,
# `anniversary` and `misc`, which are hardware, artwork and event graphics --
# exactly what the curation filter exists to reject, so they are never fetched.
DEFAULT_CATEGORIES = ("nebulae", "galaxies", "starclusters", "stars", "cosmology", "blackholes")

# Resource entries, best first. "Large" is the full source resolution as a
# JPEG; "Original" is usually a TIFF, which is slower to fetch and decode for
# no visible gain at 1080p.
_RESOURCE_PREFERENCE = ("Large", "Original", "Screen", "Small")


# Djangoplicity's JSON export serialises Python bytes, so text fields arrive
# as the *repr* of a bytes object: the literal string `b'Galaxy NGC 2525'`,
# backslash escapes and all. Left alone it reaches the burned-in caption and
# the chapter list verbatim.
_BYTES_REPR_RE = re.compile(r"^b(['\"])(?:\\.|(?!\1).)*\1$", re.S)


def _text(value) -> str:
    """Unwrap a bytes-repr string back into real text.

    This matters beyond tidiness: the same quirk hits the Credit field, and
    ESA/Hubble and ESA/Webb images are CC BY 4.0, whose attribution term
    requires the credit be reproduced clearly and unaltered.
    """
    if isinstance(value, bytes):
        return value.decode("utf-8", "replace")
    if value is None:
        return ""
    if not isinstance(value, str):
        return str(value)
    if not _BYTES_REPR_RE.match(value):
        return value
    try:
        decoded = ast.literal_eval(value)
    except (ValueError, SyntaxError, MemoryError, RecursionError):
        return value
    if isinstance(decoded, bytes):
        return decoded.decode("utf-8", "replace")
    return str(decoded)


# ESA concatenates the acknowledgement onto the credit with no separator,
# giving "…A. Riess and the SH0ES teamAcknowledgment: Mahdi Zamani". The
# credit is burned into every frame, so it needs the break put back.
_ACK_RE = re.compile(r"(?<=[a-z)\].])(Acknowledge?ments?\s*:)", re.I)


def _credit(value) -> str:
    return _ACK_RE.sub(r" — \1", _text(value)).strip()


def _dimension(value) -> int:
    """Dimensions arrive as numbers or as strings like "1663.0"."""
    try:
        return int(float(value))
    except (TypeError, ValueError):
        return 0


def _best_resource(record: dict, max_pixels: int = 0) -> tuple[str, int, int]:
    """Pick the largest usable JPEG and its dimensions, from metadata alone.
    A picture over `max_pixels` (sky survey mosaics reach 1.7 billion pixels
    and 800 MB, and Pillow refuses them) gives its 4,000-pixel version."""
    by_type = {}
    for res in record.get("Resources") or []:
        if res.get("MediaType") != "Image" or not res.get("URL"):
            continue
        by_type.setdefault(res.get("ResourceType"), res)

    for wanted in _RESOURCE_PREFERENCE:
        res = by_type.get(wanted)
        if not res:
            continue
        url = str(res["URL"])
        # A TIFF original is fine for Pillow but costs several times the bytes;
        # take it only when there is no JPEG at all.
        if url.lower().endswith((".tif", ".tiff")) and any(
            t in by_type for t in ("Large", "Screen", "Small")
        ):
            continue
        dims = res.get("Dimensions") or []
        w = _dimension(dims[0]) if len(dims) > 0 else 0
        h = _dimension(dims[1]) if len(dims) > 1 else 0
        if max_pixels and w * h > max_pixels:
            small = str((record.get("formats_url") or {}).get("publicationjpg") or "")
            if not small:
                continue
            k = 4000 / max(w, h)
            return small, round(w * k), round(h * k)
        return url, w, h

    # No Resources array: fall back to the format map.
    formats = record.get("formats_url") or {}
    for key in ("large", "screen", "banner1920"):
        if formats.get(key):
            return str(formats[key]), 0, 0
    return "", 0, 0


def _image_id(record: dict) -> str:
    return _text(record.get("ID") or record.get("ResourceID"))


# Observations that are not a view of the sky, by title: data plots, marked-up
# copies of a picture and side-by-side sets.
_NOT_A_VIEW = re.compile(r"\bspectr(?:um|a)\b|(?<!un)(?<!no )(?<!non-)annotat|\bwith labels\b|\blabell?ed\b|\bfinder\b|"
                         r"\blocation of\b|\bcompar(?:ison|ed)\b|\bbefore and after\b|\bmontage\b|\bcollage\b|"
                         r"\bwide[- ]field view\b|\bimage of the field\b|\bcomparing\b|"
                         r"\bfield around\b|\blensing map\b|\bmass distribution\b|\b(?:radio|gamma-ray) burst\b|\bGRB|"
                         r"^SN ?\d{4}\w*$", re.I)
# Sky-survey plates around an object ("CG4_DSS_16b_..."): mostly empty sky.
_SURVEY_ID = re.compile(r"_DSS_", re.I)


def _keywords(record: dict) -> list[str]:
    """Category and object name, flattened. These feed the curation filter,
    which needs at least one sky word to accept an image at all."""
    out: list[str] = []
    for field in ("Subject.Category", "Subject.Name", "Type"):
        value = record.get(field)
        if isinstance(value, list):
            out.extend(_text(v) for v in value if v)
        elif value:
            out.append(_text(value))
    # "Galaxies > Interacting" -> both halves, so the filter sees "galaxies".
    flat: list[str] = []
    for k in out:
        flat.extend(part.strip() for part in str(k).split(">") if part.strip())
    return list(dict.fromkeys(flat))[:20]


class EsaArchive(ImageSource):
    """One ESA Djangoplicity archive. Configure one source block per site."""

    name = "ESA Archive"

    def __init__(self, settings):
        super().__init__(settings)
        opts = settings.options or {}
        self.base = str(opts.get("base_url", "https://esahubble.org")).rstrip("/")
        self.prefix = str(opts.get("id_prefix", "esa"))
        self.name = str(opts.get("label", "ESA/Hubble"))
        self.categories = list(opts.get("categories") or DEFAULT_CATEGORIES)
        self.timeout = int(opts.get("timeout", 60))
        # For archives that host more than sky pictures (NOIRLab, ESO): keep
        # only these record types, and only records whose own rights line says
        # Creative Commons Attribution.
        self.only_types = set(opts.get("only_types") or ())
        self.cc_by_only = bool(opts.get("cc_by_only", False))
        # A site that serves one page whatever page is asked for (ESO) still
        # serves a different hundred for each order it can sort by.
        self.sorts = list(opts.get("sorts") or ())
        self.max_pixels = int(opts.get("max_pixels", 120_000_000))
        # One session per worker thread: categories are read side by side,
        # and a requests.Session is not safe to share across threads.
        self._local = threading.local()
        # category -> (kept, records read), for `romanfeed supply`
        self.per_category: dict[str, tuple[int, int]] = {}
        self.too_small = 0

    @property
    def session(self) -> requests.Session:
        s = getattr(self._local, "session", None)
        if s is None:
            s = self._local.session = requests.Session()
            s.headers["User-Agent"] = USER_AGENT
        return s

    def _get(self, url: str) -> list[dict]:
        resp = self.session.get(url, timeout=self.timeout)
        resp.raise_for_status()
        data = resp.json()
        return data if isinstance(data, list) else []

    def _page(self, url: str) -> list[dict]:
        """One listing page, tried again after a timeout, a dropped connection
        or a server error. A 404 (past the last page) is raised at once."""
        last: Exception | None = None
        for attempt in range(PAGE_TRIES):
            try:
                return self._get(url)
            except (requests.Timeout, requests.ConnectionError) as e:
                last = e
            except requests.HTTPError as e:
                status = getattr(e.response, "status_code", None)
                # ESO answered 400 to every listing for a minute on Dec 30 2026
                # and served them all minutes later.
                if status is None or (status < 500 and status not in (400, 429)):
                    raise
                last = e
            if attempt + 1 < PAGE_TRIES:
                time.sleep(RETRY_WAIT * (attempt + 1))
        assert last is not None
        raise last

    def _category(self, category: str) -> list[dict]:
        """Every page of one category. Stops at the first missing page (past
        the end), an empty page, or one that brings no new image (a site that
        ignores the page number serves page 1 again). A page that still fails
        after PAGE_TRIES ends the listing with a warning, so the shortfall
        shows in the log instead of as recycled pictures weeks later."""
        started = time.monotonic()
        records = self._page(CATEGORY_JSON.format(base=self.base, category=category))
        seen = {_image_id(r) for r in records}
        for page in range(2, MAX_PAGES + 1):
            if time.monotonic() - started > CATEGORY_BUDGET:
                log.warning("%s: %r stopped at page %d, over %d minutes; %d images read",
                            self.name, category, page, CATEGORY_BUDGET // 60, len(records))
                break
            try:
                batch = self._page(CATEGORY_PAGE_JSON.format(base=self.base, category=category, page=page))
            except requests.HTTPError as e:
                status = getattr(e.response, "status_code", None)
                if status is not None and status != 404:
                    log.warning("%s: %r stopped at page %d after %d tries (%s); %d images read",
                                self.name, category, page, PAGE_TRIES, e, len(records))
                break
            except (requests.RequestException, ValueError) as e:
                log.warning("%s: %r stopped at page %d after %d tries (%s); %d images read",
                            self.name, category, page, PAGE_TRIES, e, len(records))
                break
            new = [r for r in batch if _image_id(r) not in seen]
            if not new:
                break
            seen.update(_image_id(r) for r in new)
            records.extend(new)
        for order in self.sorts:
            try:
                batch = self._page(CATEGORY_JSON.format(base=self.base, category=category) + f"?sort={order}")
            except (requests.RequestException, ValueError) as e:
                log.warning("%s: %r sorted by %s failed (%s)", self.name, category, order, e)
                continue
            new = [r for r in batch if _image_id(r) not in seen]
            seen.update(_image_id(r) for r in new)
            records.extend(new)
        return records

    def _wanted(self, record: dict) -> bool:
        if self.only_types and (_text(record.get("Type")) not in self.only_types
                                or _NOT_A_VIEW.search(_text(record.get("Title")))
                                or _SURVEY_ID.search(_image_id(record))):
            return False
        return not self.cc_by_only or _text(record.get("Rights")).startswith("Creative Commons Attribution")

    def fetch(self) -> list[ImageAsset]:
        out: dict[str, ImageAsset] = {}
        too_small = 0
        # Each page takes about 16 seconds to serve (measured in CI, Oct 2026)
        # and ESA/Hubble alone is some 55 pages, so reading the categories one
        # after another overran a 20-minute job. Side by side, the wait is the
        # longest single category instead of the sum of all of them.
        def read(category):
            try:
                return self._category(category)
            except (requests.RequestException, ValueError) as e:
                # One unreachable category must not cost us the other five.
                log.warning("%s: category %r failed: %s", self.name, category, e)
                return None

        with ThreadPoolExecutor(max_workers=max(1, len(self.categories))) as pool:
            listings = list(pool.map(read, self.categories))

        for category, records in zip(self.categories, listings):
            if records is None:
                continue

            kept = 0
            for record in records:
                image_id = _image_id(record)
                if not image_id or not self._wanted(record):
                    continue
                asset_id = f"{self.prefix}:{image_id}"
                if asset_id in out:
                    continue  # an image can sit in several categories
                url, width, height = _best_resource(record, self.max_pixels)
                if not url:
                    continue
                # Dimensions come with the listing, so undersized images cost
                # nothing to reject -- unlike the NASA path, which must
                # download first to find out.
                if width and not sharp_enough(width, height, self.settings.min_width):
                    too_small += 1
                    continue
                out[asset_id] = ImageAsset(
                    asset_id=asset_id,
                    title=_text(record.get("Title")) or image_id,
                    url=url,
                    source=self.name,
                    credit=_credit(record.get("Credit")) or self.name,
                    description=_text(record.get("Description")) or _text(record.get("Headline")),
                    date=_text(record.get("Date"))[:10],
                    width=width,
                    height=height,
                    licence="cc-by",
                    # The listing it came from says what it shows; NOIRLab and
                    # ESO records often carry only a catalogue code.
                    keywords=_keywords(record) + ([category] if self.only_types else []),
                )
                kept += 1
            log.info("%s: %s -> %d of %d records", self.name, category, kept, len(records))
            self.per_category[category] = (kept, len(records))

        self.too_small = too_small
        log.info(
            "%s: %d candidate assets from %d categories (%d below min_width %d)",
            self.name, len(out), len(self.categories), too_small, self.settings.min_width,
        )
        return list(out.values())
