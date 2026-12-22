"""Picking footage for the true space stories (test 45): contact sheets of
candidate NASA pictures and videos, so a person can choose shots and crops by
eye before anything is pinned in romanfeed/stories.py.

Sources, all NASA's own: the NASA Image and Video Library (images-api.nasa.gov)
and NASA Goddard's Scientific Visualization Studio (svs.gsfc.nasa.gov), whose
animations and visualizations are NASA-made. Every candidate shows its
provenance verdict (romanfeed.stories.provenance)."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

from PIL import Image, ImageDraw

from romanfeed import stories as st
from romanfeed.render.captions import _font
from romanfeed.render.ffmpeg import ffmpeg_path, probe_duration

SVS_SEARCH = "https://svs.gsfc.nasa.gov/api/search/"
SVS_PAGE = "https://svs.gsfc.nasa.gov/api/{id}"
SVS_KINDS = ("Animation", "Visualization", "Produced Video", "B-Roll")


def _download(url: str, dest: Path) -> Path:
    if dest.exists() and dest.stat().st_size:
        return dest
    dest.parent.mkdir(parents=True, exist_ok=True)
    with st._get(url, stream=True) as r:
        with open(dest, "wb") as fh:
            for chunk in r.iter_content(1 << 20):
                fh.write(chunk)
    return dest


def library_files(nasa_id: str) -> list[str]:
    return [i["href"].replace("http://", "https://").replace(" ", "%20")
            for i in st._get(st.ASSET_URL.format(nasa_id=st.quote(nasa_id))).json()["collection"]["items"]]


def image_size(nasa_id: str) -> tuple[int, int]:
    try:
        m = st.clip_meta(st.quote(nasa_id), "image")
    except Exception:
        return 0, 0
    w = m.get("File:ImageWidth") or m.get("EXIF:ImageWidth") or m.get("EXIF:ExifImageWidth") or 0
    h = m.get("File:ImageHeight") or m.get("EXIF:ImageHeight") or m.get("EXIF:ExifImageHeight") or 0
    try:
        return int(w), int(h)
    except (TypeError, ValueError):
        return 0, 0


def svs_search(query: str, limit: int = 8) -> list[dict]:
    r = st._get(SVS_SEARCH, params={"search": query}, headers_extra={"Accept": "application/json"})
    try:
        data = r.json()
    except ValueError:
        raise RuntimeError(f"not JSON (HTTP {r.status_code}, {r.headers.get('content-type')}): "
                           f"{r.text[:120]!r}") from None
    out = []
    for r in data.get("results", []):
        if r.get("result_type") in SVS_KINDS:
            out.append(r)
        if len(out) >= limit:
            break
    return out


def svs_mp4s(page_id: int) -> tuple[list[str], str]:
    """(mp4 urls, page text) for an SVS page: the text is checked for credits."""
    page = st._get(SVS_PAGE.format(id=page_id)).json()
    urls, text = [], [page.get("title", ""), page.get("description", "")]

    def walk(node):
        if isinstance(node, dict):
            for k, v in node.items():
                if k == "url" and isinstance(v, str) and v.lower().endswith(".mp4"):
                    urls.append(v.replace("http://", "https://"))
                elif k in ("description", "caption") and isinstance(v, str):
                    text.append(v)
                else:
                    walk(v)
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(page.get("media_groups", []))
    return list(dict.fromkeys(urls)), " ".join(text)


def svs_pick(urls: list[str], small: bool) -> str | None:
    """A 1080 cut to render from, or the smallest to look at."""
    if not urls:
        return None
    rank = (lambda u: (0 if re.search(r"(360|480|540|preview|web)", u, re.I) else 1, len(u))) if small else \
           (lambda u: (0 if "1080" in u else 1 if "720" in u else 2, len(u)))
    return sorted(urls, key=rank)[0]


def _label(im: Image.Image, text: str) -> Image.Image:
    d = ImageDraw.Draw(im)
    f = _font(14)
    y = im.height - 40
    d.rectangle((0, y, im.width, im.height), fill=(0, 0, 0))
    for i, ln in enumerate([text[:46], text[46:92]]):
        d.text((4, y + 2 + 18 * i), ln, font=f, fill=(255, 255, 255))
    return im


def _tile(cells: list[Image.Image], cols: int, out: Path) -> Path:
    if not cells:
        return out
    w, h = cells[0].size
    rows = -(-len(cells) // cols)
    sheet = Image.new("RGB", (w * cols, h * rows), (20, 20, 20))
    for i, c in enumerate(cells):
        sheet.paste(c, ((i % cols) * w, (i // cols) * h))
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out, "JPEG", quality=80)
    return out


def _thumb(path: Path, w: int = 320, h: int = 240) -> Image.Image:
    with Image.open(path) as im:
        im = im.convert("RGB")
        im.thumbnail((w, h - 40))
        cell = Image.new("RGB", (w, h), (20, 20, 20))
        cell.paste(im, ((w - im.width) // 2, (h - 40 - im.height) // 2))
        return cell


def _frames(video: Path, work: Path, n: int = 6) -> list[tuple[float, Path]]:
    dur = probe_duration(str(video))
    out = []
    for k in range(n):
        t = dur * (0.08 + 0.84 * k / max(n - 1, 1))
        png = work / f"{video.stem}.{k}.jpg"
        subprocess.run([ffmpeg_path(), "-y", "-loglevel", "error", "-ss", f"{t:.2f}", "-i", str(video),
                        "-frames:v", "1", "-vf", "scale=320:-2", str(png)], check=False)
        if png.exists():
            out.append((t / dur, png))
    return out


def sheets(story_id: str, queries: list[str], out: Path, work: Path, limit: int = 10) -> list[str]:
    """Image, video and SVS contact sheets for one story; returns the text listing."""
    lines: list[str] = []
    img_cells, vid_cells = [], []
    seen: set[str] = set()
    for q in queries:
        for media in ("image", "video"):
            try:
                found = st.search_footage(q, limit=limit, media=media)
            except Exception as exc:
                lines.append(f"{media} search {q!r} failed: {exc}")
                continue
            for c in found:
                nid = c["nasa_id"]
                if not nid or nid in seen or not c["nasa_own"]:
                    continue
                seen.add(nid)
                try:
                    files = library_files(nid)
                    if media == "image":
                        thumb = next((f for f in files if f.endswith(("~thumb.jpg", "~small.jpg", "~medium.jpg"))), None)
                        if not thumb:
                            continue
                        p = _download(thumb, work / f"{re.sub(r'[^A-Za-z0-9]', '_', nid)}.jpg")
                        w, h = image_size(nid)
                        img_cells.append(_label(_thumb(p), f"I{len(img_cells)} {nid} {w}x{h}"))
                        lines.append(f"I{len(img_cells) - 1} image {nid} {w}x{h} | {c['title']}")
                    else:
                        small = next((f for f in files if f.endswith(("~mobile.mp4", "~small.mp4", "~preview.mp4"))),
                                     next((f for f in files if f.endswith(".mp4")), None))
                        if not small:
                            continue
                        p = _download(small, work / f"{re.sub(r'[^A-Za-z0-9]', '_', nid)}.mp4")
                        dur = probe_duration(str(p))
                        tag = f"V{len(vid_cells) // 6}"
                        for at, png in _frames(p, work):
                            vid_cells.append(_label(_thumb(png), f"{tag} {nid[:28]} at={at:.2f} ({dur:.0f}s)"))
                        lines.append(f"{tag} video {nid} {dur:.0f}s | {c['title']}")
                except Exception as exc:
                    lines.append(f"{nid}: {exc}")
        try:
            for r in svs_search(q, limit=4):
                key = f"svs{r['id']}"
                if key in seen:
                    continue
                seen.add(key)
                urls, text = svs_mp4s(r["id"])
                bad = st.THIRD_PARTY.search(text)
                small = svs_pick(urls, small=True)
                if not small:
                    continue
                p = _download(small, work / f"{key}.mp4")
                dur = probe_duration(str(p))
                tag = f"V{len(vid_cells) // 6}"
                for at, png in _frames(p, work):
                    vid_cells.append(_label(_thumb(png), f"{tag} SVS {r['id']} at={at:.2f} ({dur:.0f}s)"))
                lines.append(f"{tag} svs {r['id']} {dur:.0f}s {'THIRD-PARTY? ' + bad.group(0) if bad else 'NASA'} | "
                             f"{r.get('result_type')} | {r.get('title')} | render: {svs_pick(urls, small=False)}")
        except Exception as exc:
            lines.append(f"svs search {q!r} failed: {exc}")
    for i in range(0, len(img_cells), 24):
        _tile(img_cells[i:i + 24], 4, out / f"{story_id}-images-{i // 24}.jpg")
    for i in range(0, len(vid_cells), 36):
        _tile(vid_cells[i:i + 36], 6, out / f"{story_id}-videos-{i // 36}.jpg")
    (out / f"{story_id}-candidates.txt").write_text("\n".join(lines) + "\n")
    return lines
