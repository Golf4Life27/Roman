"""Where are Roman's first images (released Dec 7, 2026)? Prints what each
official source returns: the NASA Image Library, NASA's first-images page and
STScI. Read-only; downloads nothing but page text and search results."""
import json
import re
import sys

import requests

UA = {"User-Agent": "romanfeed/0.1 (space ambient channel)"}


def library():
    return
    for q in ("Roman Space Telescope", "Nancy Grace Roman", "Roman first images"):
        try:
            r = requests.get("https://images-api.nasa.gov/search",
                             params={"q": q, "media_type": "image", "year_start": "2026"}, headers=UA, timeout=40)
            items = r.json()["collection"]["items"]
        except Exception as exc:
            print(f"library {q!r}: failed {exc}")
            continue
        print(f"== library {q!r}: {len(items)} items")
        for it in items:
            m = it["data"][0]
            if m.get("date_created", "") >= "2026-12-01":
                print(f"  {m.get('date_created','')[:10]} {m['nasa_id']} | {m['title'][:90]}")
                print(f"     {re.sub(r'<[^>]+>', '', m.get('description',''))[:300]}")


def page(url):
    try:
        r = requests.get(url, headers=UA, timeout=40, allow_redirects=True)
    except Exception as exc:
        print(f"== page {url}: failed {exc}")
        return
    print(f"== page {url}: HTTP {r.status_code}, final {r.url}, {len(r.text)} chars")
    imgs = sorted(set(re.findall(r'https?://[^"\'\s<>]+?\.(?:jpg|jpeg|png|tif|tiff)', r.text, re.I)))
    for u in imgs:
        if "first-images" in u or "first%20" in u.lower() or "/rst/" in u:
            print("  img", u)
    links = sorted(set(re.findall(r'href="([^"]+)"', r.text)))
    for u in links:
        if re.search(r"first-images/.|/image-detail/|/asset/|download|full-res|stsci-opo|\.tif", u, re.I):
            print("  link", u)
    # Captions and credits near each image.
    text = re.sub(r"<[^>]+>", " ", r.text)
    for m in re.finditer(r"(Credit[s]?:[^\n]{0,240})", text):
        print("  credit", " ".join(m.group(1).split())[:240])
    for m in re.finditer(r"([^.]{0,200}light-years[^.]{0,120}\.)", text):
        print("  fact", " ".join(m.group(1).split())[:320])


if __name__ == "__main__":
    library()
    for u in sys.argv[1:] or [
        "https://science.nasa.gov/mission/roman-space-telescope/first-images/",
        "https://science.nasa.gov/mission/roman-space-telescope/images/",
        "https://science.nasa.gov/mission/roman-space-telescope/news/",
    ]:
        page(u)
