"""Runs on a GitHub runner: speaks the lines (Google Chirp 3 HD, the channel's
usual free allowance), checks them back with Whisper, and collects NASA picture
candidates. Uploads nothing to YouTube."""
import json, re, sys, base64, os, time
from pathlib import Path
import requests
sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from narrated.seven_skies.script import LINES, VOICES
from romanfeed import stories as st
from romanfeed.narration import TTS_URL
out = Path("narrated-out"); (out/"voice").mkdir(parents=True, exist_ok=True); (out/"img").mkdir(exist_ok=True)
key = os.environ["GOOGLE_TTS_API_KEY"].strip()
def say(text, voice, rate, dest):
    body = {"input": {"text": text}, "voice": {"languageCode": "en-US", "name": voice},
            "audioConfig": {"audioEncoding": "LINEAR16", "sampleRateHertz": 48000, "speakingRate": rate}}
    for k in range(4):
        r = requests.post(TTS_URL, params={"key": key}, json=body, timeout=90)
        if r.ok: dest.write_bytes(base64.b64decode(r.json()["audioContent"])); return
        if r.status_code == 400: body["audioConfig"].pop("speakingRate", None)
        time.sleep(3*(k+1))
    raise SystemExit(f"tts {r.status_code} {r.text[:200]}")
only = set(filter(None, os.environ.get("ONLY", "").split(",")))
for i, v, t, _ in LINES:
    if not only or i in only: say(t, *VOICES[v], out/"voice"/f"{i}.wav")
from faster_whisper import WhisperModel
m = WhisperModel("small.en", device="cpu", compute_type="int8")
heard = {}
for i, v, t, _ in LINES:
    p = out/"voice"/f"{i}.wav"
    if p.exists():
        segs, info = m.transcribe(str(p), word_timestamps=True)
        ws = [(w.word.strip(), round(w.start, 2), round(w.end, 2)) for s in segs for w in s.words]
        heard[i] = {"dur": info.duration, "words": ws}
        print(i, round(info.duration, 2), " ".join(w[0] for w in ws))
(out/"heard.json").write_text(json.dumps(heard))
QUERIES = ["Kepler-16b", "55 Cancri e", "HD 189733b", "HD 80606b", "TRAPPIST-1 planets surface", "TRAPPIST-1e", "Proxima Centauri", "rogue planet",
           "James Webb Space Telescope illustration", "Spitzer Space Telescope artist concept", "Hubble Space Telescope in orbit", "Nancy Grace Roman Space Telescope illustration",
           "Sun Solar Dynamics Observatory full disk", "red dwarf flare", "exoplanet travel poster", "lava planet", "plants on other planets"]
rows = []
for q in ([] if only else QUERIES):
    try: items = st._get(st.SEARCH_URL, params={"q": q, "media_type": "image"}).json()["collection"]["items"][:14]
    except Exception as e: print(q, e); continue
    for it in items:
        d = it["data"][0]; nid = d["nasa_id"]
        if any(r["id"] == nid for r in rows): continue
        thumb = next((l["href"] for l in it.get("links", []) if l["href"].lower().endswith((".jpg", ".png"))), None)
        rows.append({"q": q, "id": nid, "title": d.get("title"), "center": d.get("center"), "desc": (d.get("description") or "")[:900],
                     "credit": d.get("secondary_creator") or d.get("photographer") or "", "date": d.get("date_created", "")[:10], "thumb": thumb})
from PIL import Image, ImageDraw
import io
cells = []
for n, r in enumerate(rows):
    try: im = Image.open(io.BytesIO(requests.get(r["thumb"].replace("http:", "https:").replace(" ", "%20"), timeout=40).content)).convert("RGB")
    except Exception as e: continue
    im.thumbnail((300, 200)); c = Image.new("RGB", (300, 230), (15, 15, 15)); c.paste(im, ((300-im.width)//2, 0))
    ImageDraw.Draw(c).text((4, 204), f"{n} {r['id'][:40]}\n{(r['title'] or '')[:46]}", fill="white"); cells.append(c)
for s in range(0, len(cells), 48):
    part = cells[s:s+48]; sh = Image.new("RGB", (1800, 230*(-(-len(part)//6))))
    for i, c in enumerate(part): sh.paste(c, (i%6*300, i//6*230))
    sh.save(out/"img"/f"sheet{s//48}.jpg", quality=82)
if rows: (out/"img"/"rows.json").write_text(json.dumps(rows, indent=1))
