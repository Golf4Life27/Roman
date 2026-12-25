"""Second pass on the runner: re-reads named lines and downloads the NASA
pictures picked by eye, each with its own credit text. No YouTube access."""
import io, json, os, sys, time
from pathlib import Path
import requests
from PIL import Image, ImageDraw
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from romanfeed import stories as st
from romanfeed.story_footage import library_files
Image.MAX_IMAGE_PIXELS = None
want = json.loads(Path(__file__).with_name("want.json").read_text())
out = Path("narrated-out"); (out/"img").mkdir(parents=True, exist_ok=True); (out/"voice").mkdir(exist_ok=True)
from narrated.seven_skies.script import LINES, VOICES
from romanfeed import narration
for i, v, t, _ in LINES:
    if i in want["lines"]: narration.synthesize(t, out/"voice"/f"{i}.wav", api_key=os.environ["GOOGLE_TTS_API_KEY"].strip(), voice=VOICES[v][0], speaking_rate=VOICES[v][1])
meta = {}
for nid in want["images"]:
    try:
        files = [f for f in library_files(nid) if f.lower().endswith((".jpg", ".png", ".tif", ".jpeg"))]
        pick = next((f for k in ("~orig", "~large", "~medium") for f in files if k in f and not f.lower().endswith(".tif")), files[0])
        im = Image.open(io.BytesIO(requests.get(pick, timeout=120).content)).convert("RGB"); im.thumbnail((3200, 3200)); im.save(out/"img"/f"{nid}.jpg", quality=92)
        d = st._get(st.SEARCH_URL, params={"nasa_id": nid}).json()["collection"]["items"][0]["data"][0]
        meta[nid] = {"size": im.size, "url": pick, **{k: d.get(k) for k in ("title", "center", "secondary_creator", "description")}}
    except Exception as e: print(nid, repr(e))
(out/"img"/"meta.json").write_text(json.dumps(meta, indent=1))
rows, cells = [], []
for q in want["search"]:
    for it in st._get(st.SEARCH_URL, params={"q": q, "media_type": "image"}).json()["collection"]["items"][:18]:
        d = it["data"][0]
        if any(r["id"] == d["nasa_id"] for r in rows): continue
        rows.append({"id": d["nasa_id"], "title": d.get("title"), "center": d.get("center"), "credit": d.get("secondary_creator") or d.get("photographer"), "desc": d.get("description", "")[:700]})
        try: im = Image.open(io.BytesIO(requests.get(next(l["href"] for l in it["links"] if l["href"].lower().endswith(".jpg")).replace("http:", "https:").replace(" ", "%20"), timeout=40).content)).convert("RGB")
        except Exception: continue
        im.thumbnail((300, 200)); c = Image.new("RGB", (300, 230)); c.paste(im, (0, 0)); ImageDraw.Draw(c).text((4, 204), f"{d['nasa_id'][:44]}\n{(d.get('title') or '')[:46]}", fill="white"); cells.append(c)
sh = Image.new("RGB", (1800, 230*(-(-len(cells)//6) or 1)))
for i, c in enumerate(cells): sh.paste(c, (i % 6*300, i//6*230))
sh.save(out/"img"/"sheet.jpg", quality=82); (out/"img"/"rows2.json").write_text(json.dumps(rows, indent=1))
