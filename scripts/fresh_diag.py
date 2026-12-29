"""Read-only proof (Dec 29): runs the real picture choice for coming days on a copy of the ledger. Renders, uploads and saves nothing."""
import shutil, sys, logging, time
T0 = time.time()
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import date, timedelta
from pathlib import Path
from PIL import Image, ImageDraw
from romanfeed import winner
from romanfeed.config import load_config
from romanfeed.curation import selector as sel
from romanfeed.sources import build_source
from romanfeed.state import Ledger, VideoRecord

logging.basicConfig(level=logging.INFO, format="%(message)s")
logging.getLogger("romanfeed.curation.selector").addFilter(lambda r: "skipping" not in r.getMessage() or r.levelno > 20)
cfg = load_config("config/channels/deep-space-ambient.yaml")
shutil.copy("data/state.db", "/tmp/copy.db")
cands = []
with ThreadPoolExecutor(6) as ex:
    built = [build_source(s) for s in cfg.enabled_sources if s.options.get("subject") != "earth"]
    for b, got in zip(built, ex.map(lambda b: b.fetch(), built)):
        print(b.name, len(got)); cands += got
out = Path("out"); out.mkdir(exist_ok=True)
print(f"[{time.time() - T0:.0f}s] listings read")
import requests
seen = set()
for q in ("", "?sort=release_date", "?sort=-release_date", "?&sort=id", "?sort=title", "?sort=-title"):
    try:
        d = requests.get("https://www.eso.org/public/images/archive/category/nebulae/json/" + q, timeout=60).json(); ids = {x.get("ID") for x in d}
        print("ESO sort", q, len(ids), "new", len(ids - seen)); seen |= ids
    except Exception as e: print("ESO sort", q, str(e)[:80])
C = "deep-space-ambient"; n = cfg.video.images_per_video
with Ledger("/tmp/copy.db") as led:
    for k in range(int(sys.argv[1]) if len(sys.argv) > 1 else 10):
        day = date(2026, 12, 30) + timedelta(days=k)
        used = led.used_asset_ids(C)
        plan = winner.plan_for(cfg, day)
        th = winner.narrow(cands, plan.theme, used | led.refused_asset_ids(C), n); label = plan.theme
        if th is None:
            alt = winner.other_theme(plan); th = winner.narrow(cands, alt.theme, used | led.refused_asset_ids(C), n); label = f"{plan.theme}->{alt.theme}"
        if th is None:
            th, label = cands, plan.theme + "->mixed"
        pics = sel.select_assets(th, channel=C, ledger=led, count=n, min_width=1600, cache_dir="data/cache/images", seed=day.isoformat(), max_flat_black=0.02)
        fresh = [a for a in pics if a.asset_id not in used]
        week = {a for i in range(1, 8) for a in led.assets_of_video(f"{C}-{day - timedelta(days=i)}")}
        print(f"[{time.time() - T0:.0f}s]", end=" "); print(f"== {day} {label}: {len(pics)} pictures, {len(fresh)} never shown, {sum(a.asset_id in week for a in pics)} shown in the 7 days before; from {dict(Counter(a.source for a in pics))}")
        if k < 4:
            for s in range(0, len(pics), 40):
                sheet = Image.new("RGB", (8 * 244, 5 * 172), (60, 60, 120)); d = ImageDraw.Draw(sheet)
                for i, a in enumerate(pics[s:s + 40]):
                    with Image.open(a.local_path) as im:
                        im.draft("RGB", (960, 960)); im = im.convert("RGB"); im.thumbnail((240, 135))
                    sheet.paste(im, ((i % 8) * 244, (i // 8) * 172))
                    d.text(((i % 8) * 244 + 2, (i // 8) * 172 + 137), f"{a.asset_id[:36]}\n{a.title[:38]}".encode("latin-1", "replace").decode("latin-1"), fill=(255, 255, 0))
                sheet.save(out / f"{day}-{s // 40}.jpg", quality=82)
        for a in pics:
            a.local_path and a.local_path.unlink(missing_ok=True)
        slug = f"{C}-{day}"
        led.mark_assets_used(C, [a.asset_id for a in pics], slug); led.record_video_assets(slug, pics)
        led.record_video(VideoRecord(video_slug=slug, channel=C, path="", duration_s=3600, rendered_at=f"{day}T09:00:00+00:00", youtube_id="proof", published_at=None, title=""))
        sys.stdout.flush()
