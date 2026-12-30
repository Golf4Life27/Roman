"""Read-only probe (Dec 30): which sky categories the two ground archives have, and how many never-shown pictures each size rule adds. Uploads nothing."""
import logging, sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
import requests
from romanfeed.config import load_config
from romanfeed.curation.selector import looks_unsuitable
from romanfeed.sources import build_source
from romanfeed.sources.base import USER_AGENT, sharp_enough
from romanfeed.sources.esa_archive import _best_resource, _image_id, _text
from romanfeed.state import Ledger
from romanfeed.telescopes import telescopes_for
logging.basicConfig(level=logging.INFO, format="%(message)s")
H = {"User-Agent": USER_AGENT}
slugs = "stars blackholes cosmology quasars quasarsblackholes exoplanets solarsystem supernovae supernova surveys deepfields comets nebulas milkyway planets asteroids cosmos astrophotography darksky theskies nightskies wallpapers survey starclusters galaxyclusters misc stellarevolution interstellar".split()
def get(a):
    base, slug = a
    try:
        r = requests.get(f"{base}/images/archive/category/{slug}/json/", headers=H, timeout=90)
        d = r.json() if r.ok else []
        return base, slug, r.status_code, len(d), Counter(_text(x.get("Type")) for x in d).most_common(4), [_text(x.get("Title"))[:40] for x in d[:6]]
    except Exception as e: return base, slug, str(e)[:60], 0, [], []
with ThreadPoolExecutor(6) as ex:
    for r in ex.map(get, [(b, s) for b in ("https://noirlab.edu/public", "https://www.eso.org/public") for s in slugs]):
        if r[2] == 200 and r[3] or not isinstance(r[2], int): print(*r)
for b in ("https://noirlab.edu/public", "https://www.eso.org/public"):
    import re
    for path in ("/images/", "/images/archive/"):
        try:
            t = requests.get(b + path, headers=H, timeout=90).text
            print(b, path, sorted(set(re.findall(r"/images/archive/category/([\w-]+)", t))))
        except Exception as e: print(b, e)
cfg = load_config("config/channels/deep-space-ambient.yaml")
with Ledger("data/state.db") as led:
    used = led.used_asset_ids("deep-space-ambient") | led.refused_asset_ids("deep-space-ambient")
    print("refused rows", Counter(r[0].split()[-1] for r in led.conn.execute("SELECT reason FROM assets_refused")))
for s in cfg.enabled_sources:
    if s.type != "esa_archive": continue
    src = build_source(s); got = src.fetch()
    fresh = [a for a in got if a.asset_id not in used and not looks_unsuitable(a)]
    print("FRESH", src.name, len(fresh), "of them under 1600 wide", sum(a.width < 1600 for a in fresh))
    if s.options.get("label") in ("NOIRLab", "ESO"):
        print("  names a space telescope:", [(a.asset_id, telescopes_for(a), a.title[:50], a.credit[:200]) for a in got if telescopes_for(a)])
    else:
        import re as R
        G = R.compile(r"ground[- ]based|digiti[sz]ed sky survey|\bdss|kitt peak|very large telescope|\bvlt\b|subaru|gemini|\beso\b", R.I)
        print("  ground words but named after a space telescope:")
        for a in got:
            if telescopes_for(a) and (m := G.search(f"{a.title} {a.credit}")): print("   ", a.asset_id, telescopes_for(a), "|", a.title[:80], "|", a.credit[:140])
