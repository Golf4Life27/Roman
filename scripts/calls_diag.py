"""Read-only: booked Shorts, subscriber count (Dec 28). Uploads nothing."""
from datetime import datetime, timedelta, timezone

from romanfeed import shorts as sh
from romanfeed.config import load_config
from romanfeed.publish.youtube import client
from romanfeed.state import Ledger

cfg, yt, CT = load_config("config/channels/deep-space-ambient.yaml"), client(), sh.schedule.CENTRAL
now = datetime.now(timezone.utc)
print(f"read {now:%Y-%m-%d %H:%M:%S} UTC; subs", yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]["subscriberCount"])


def loc(t):
    return f"{datetime.fromisoformat(t.replace('Z', '+00:00')).astimezone(CT):%m-%d %H:%M:%S} CT" if t else "-"


with Ledger("data/state.db") as led:
    times = led.publish_times(cfg.channel.slug)
    since = (now - timedelta(hours=30)).isoformat()
    ids = [r[0] for r in led.conn.execute("SELECT youtube_id FROM shorts WHERE channel = ? AND created_at > ? AND youtube_id IS NOT NULL", (cfg.channel.slug, since))]
    for v in yt.videos().list(part="snippet,status,statistics", id=",".join(ids[:50])).execute()["items"]:
        st = v["status"]
        print(v["id"], st["privacyStatus"], "booked", loc(times.get(v["id"])), "publishAt", loc(st.get("publishAt")), "published", loc(v["snippet"]["publishedAt"]), "views", v["statistics"].get("viewCount"), "|", v["snippet"]["title"][:60])
    print("open:", [(f"{a.astimezone(CT):%a %H:%M}", k) for a, k in sh.open_slots(cfg, led)])
