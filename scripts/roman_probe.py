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


if __name__ == "__main__":
    base = "https://science.nasa.gov/mission/roman-space-telescope/first-images/"
    r = get(base)
    links = sorted(set(urljoin(base, h) for h in re.findall(r'href="([^"#]+)"', r.text)))
    pages = [u for u in links if re.search(r"science\.nasa\.gov/(image-detail|asset|mission/roman-space-telescope/first-images/.)", u)]
    print("== candidate pages")
    for u in pages:
        print(" ", u)
    files = sorted(set(u.split("?")[0] for u in re.findall(r'https://assets\.science\.nasa\.gov/[^"\'\s<>)]+', r.text)
                       if "/rst/" in u and re.search(r"\.(jpg|png|tif)", u, re.I)))
    print("== files on main page")
    for u in files:
        print(" ", u, "|", dims(u))
    for u in pages[:30]:
        detail(u)
    for u in sys.argv[1:]:
        detail(u)
