"""Read-only: how many pictures are left to fly into, and why (Dec 28). Uploads nothing."""
from collections import Counter
from datetime import datetime, timezone

from romanfeed import fly_into as fly, shorts as sh
from romanfeed.config import load_config
from romanfeed.journey.metadata import is_headline, journey_subject
from romanfeed.journey.run import ledger_key
from romanfeed.publish.youtube import client
from romanfeed.state import Ledger
from romanfeed.telescopes import telescope_short

cfg = load_config("config/channels/deep-space-ambient.yaml")
s, slug = cfg.shorts, cfg.channel.slug
yt = client()
print(f"read {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC; subs",
      yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]["subscriberCount"])
for v in yt.videos().list(part="snippet,status,statistics", id="howefcCzCGw,M3SEbhBWNJI").execute()["items"]:
    print(v["id"], v["status"]["privacyStatus"], v["status"].get("publishAt"), v["snippet"]["publishedAt"], v["statistics"].get("viewCount"), v["snippet"]["title"])
with Ledger("data/state.db") as led:
    print("open slots:", [(f"{a.astimezone(sh.schedule.CENTRAL):%a %H:%M}", k) for a, k in sh.open_slots(cfg, led)])
    rows = led.conn.execute("SELECT asset_id, parent_slug, created_at FROM shorts WHERE channel = ?", (slug,)).fetchall()
    flown = {a for a, p, _ in rows if p == fly.FLY_PARENT}
    journeys = led.used_asset_ids(ledger_key(cfg))
    used = {a for a, _, _ in rows}
    ids = {a for v in led.videos(slug) if v.youtube_id for a in led.assets_of_video(v.video_slug)}
    meta = led.asset_meta(sorted(ids))
    print("pictures in long videos:", len(ids), "with metadata:", len(meta), "| used by any Short:", len(used), "flown:", len(flown), "journeys:", len(journeys))
    why, ok = Counter(), []
    for a, m in meta.items():
        x = sh.asset_from_meta(m)
        r = ("earth" if sh.is_earth(x) else "not nebula/galaxy" if not journey_subject(x) else "no telescope" if not telescope_short(x)
             else "headline" if is_headline(x.title) else "not the object" if not fly.is_the_object(x) else "no object name" if not fly.object_name(x)
             else "too small" if x.width and x.height and not fly.fits(x.width, x.height, s.width, s.height) else "")
        why[r or "FITS FLY-INTO"] += 1
        if not r:
            ok.append(x)
    print(dict(why))
    for days in (30, 21, 14):
        recent = sh.recent_short_objects(led, slug, days)
        flown_obj = {sh.object_key(sh.asset_from_meta(m)) for m in led.asset_meta(sorted(flown)).values()}
        a = [x for x in ok if x.asset_id not in used and sh.object_key(x) not in recent]
        b = [x for x in ok if x.asset_id not in flown | journeys and sh.object_key(x) not in recent]
        c = [x for x in b if sh.object_key(x) not in flown_obj]
        print(f"{days}-day object rule: never used {len(a)} | used by a regular Short allowed {len(b)} ({len({sh.object_key(x) for x in b})} objects) "
              f"| and object never flown {len({sh.object_key(x) for x in c})} objects")
        if days == 30:
            for x in c[:45]:
                print("   ", x.asset_id, "|", fly.object_name(x), "|", x.title[:60], x.width, x.height)

    pool = sh.fly_into_pool(led, cfg)
    objs = [(a.asset_id, fly.object_name(a)) for _, a in pool]
    print("NEW POOL:", len(objs), "pictures,", len({n for _, n in objs}), "names")
    for o in objs: print("  +", o)
