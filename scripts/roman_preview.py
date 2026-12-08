"""Contact sheet of Roman's first-image files (read-only download, small
thumbnails only), so the right file goes with each target."""
import io
import sys
from pathlib import Path

import requests
from PIL import Image, ImageDraw

Image.MAX_IMAGE_PIXELS = None
B = "https://assets.science.nasa.gov/content/dam/science/missions/rst/"
FILES = [l.strip() for l in open(sys.argv[1]) if l.strip() and not l.startswith("#")]
thumbs = []
for rel in FILES:
    url = B + rel
    try:
        r = requests.get(url, timeout=600, headers={"User-Agent": "romanfeed/0.1"})
        r.raise_for_status()
        im = Image.open(io.BytesIO(r.content))
        w, h = im.size
        if im.format == "JPEG":
            im.draft("RGB", (max(1, w // 8), max(1, h // 8)))
        im = im.convert("RGB")
        im.thumbnail((420, 300))
    except Exception as exc:
        print("fail", rel, exc)
        continue
    tile = Image.new("RGB", (430, 340), (20, 20, 20))
    tile.paste(im, ((430 - im.width) // 2, 2))
    d = ImageDraw.Draw(tile)
    d.text((4, 306), rel.rsplit("/", 1)[-1][:60], fill=(255, 255, 0))
    d.text((4, 322), f"{len(thumbs)}  {w}x{h}", fill=(255, 255, 255))
    thumbs.append(tile)
    print(len(thumbs) - 1, rel, w, h)
cols = 4
rows = (len(thumbs) + cols - 1) // cols
sheet = Image.new("RGB", (cols * 430, rows * 340))
for i, t in enumerate(thumbs):
    sheet.paste(t, ((i % cols) * 430, (i // cols) * 340))
Path("preview").mkdir(exist_ok=True)
sheet.save("preview/sheet.jpg", quality=82)
