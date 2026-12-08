"""Where are Roman's first images (released Dec 7, 2026)? Read-only: follows
NASA's first-images page to each image's own page and prints the file links,
titles, credits and pixel sizes it finds."""
import re
import struct
import sys
from urllib.parse import urljoin

import requests

UA = {"User-Agent": "romanfeed/0.1 (space ambient channel)"}
S = requests.Session()
S.headers.update(UA)


def get(url):
    try:
        r = S.get(url, timeout=40, allow_redirects=True)
        return r
    except Exception as exc:
        print(f"  failed {url}: {exc}")
        return None


def dims(url):
    """Pixel size and byte count of an image without keeping it."""
    try:
        r = S.get(url, timeout=120, stream=True)
        head = r.raw.read(400000)
        size = r.headers.get("content-length", "?")
        r.close()
    except Exception as exc:
        return f"failed {exc}"
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        w, h = struct.unpack(">II", head[16:24])
        return f"png {w}x{h} {size}B"
    i = 2
    while i < len(head) - 9:
        if head[i] != 0xFF:
            i += 1
            continue
        m = head[i + 1]
        if m in (0xC0, 0xC1, 0xC2):
            h, w = struct.unpack(">HH", head[i + 5:i + 9])
            return f"jpg {w}x{h} {size}B"
        i += 2 + struct.unpack(">H", head[i + 2:i + 4])[0]
    return f"{r.headers.get('content-type')} {size}B"


def text_of(html):
    return " ".join(re.sub(r"<[^>]+>", " ", html).split())


def detail(url):
    r = get(url)
    if r is None:
        return
    t = re.search(r"<title>(.*?)</title>", r.text, re.S)
    print(f"\n## {url} HTTP {r.status_code} | {t.group(1).strip() if t else ''}")
    for u in sorted(set(re.findall(r'https://assets\.science\.nasa\.gov/[^"\'\s<>)]+', r.text))):
        if re.search(r"\.(jpg|jpeg|png|tif|tiff)", u, re.I) and "/rst/" in u:
            print("  file", u.split("?")[0])
    tx = text_of(r.text)
    for m in re.finditer(r"(Credit[s]?:.{0,260})", tx):
        print("  credit", m.group(1)[:260])
    for m in re.finditer(r"((?:Download|Full|Original|Resolution)[^.]{0,120})", tx):
        print("  dl", m.group(1)[:140])
    d = re.search(r'<meta name="description" content="([^"]+)"', r.text)
    if d:
        print("  desc", d.group(1)[:400])


ARTICLES = [
    "https://science.nasa.gov/missions/roman-space-telescope/nasas-roman-sees-stellar-melting-pot-in-carina-nebula-complex/",
    "https://science.nasa.gov/missions/roman-space-telescope/nasas-roman-captures-oddball-stars-blinking-in-large-magellanic-cloud/",
    "https://science.nasa.gov/missions/roman-space-telescope/in-single-new-image-nasas-roman-captures-galaxy-in-flux/",
    "https://science.nasa.gov/missions/roman-space-telescope/nasas-roman-reveals-cosmic-confetti-sprinkled-in-distant-galaxy-cluster/",
    "https://science.nasa.gov/missions/roman-space-telescope/nasas-roman-reveals-milky-way-heart-home-of-monster-black-hole/",
    "https://science.nasa.gov/missions/roman-space-telescope/nasas-roman-image-of-orion-nebula-showcases-widespread-star-birth/",
    "https://science.nasa.gov/missions/roman-space-telescope/nasas-roman-successfully-masks-glare-of-nearby-star-beta-carinae/",
    "https://www.nasa.gov/news-release/nasa-releases-first-images-from-nancy-grace-roman-space-telescope/",
]


def article(url):
    r = get(url)
    if r is None:
        return
    html = r.text
    t = re.search(r"<title>(.*?)</title>", html, re.S)
    print(f"\n## {url} HTTP {r.status_code} | {t.group(1).strip() if t else ''}")
    ids = []
    for m in re.finditer(r"/(rst/(?:releases|science)/[\w/%.-]+?)(STScI-01[A-Z0-9]{24}|[\w%.-]+\.(?:jpg|png|tif|mp4))", html):
        k = m.group(1) + m.group(2)
        if k not in ids:
            ids.append(k)
    for k in ids:
        full = "https://assets.science.nasa.gov/content/dam/science/missions/" + k + ("" if "." in k.rsplit("/", 1)[1] else ".jpg")
        print("  file", full, "|", dims(full) if not full.endswith(".mp4") else "video")
    tx = text_of(html)
    for m in re.finditer(r"(Credit[s]?:.{0,330})", tx):
        print("  credit", m.group(1)[:330])
    for m in re.finditer(r"([^.]{0,160}(?:light-years|pixels|million|billion)[^.]{0,160}\.)", tx):
        print("  fact", m.group(1).strip()[:330])


if __name__ == "__main__":
    for u in sys.argv[1:] or ARTICLES:
        article(u)
