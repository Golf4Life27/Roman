"""Read-only: where do subscribers come from? (Dec 26). Uploads nothing."""
import re
import statistics
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from romanfeed.publish import shorts_styles as ss
from romanfeed.publish.stats import FORMAT_LABELS, _query, analytics_client
from romanfeed.publish.youtube import client
from romanfeed.state import Ledger

yt, yta = client(), analytics_client()
today = date.today()
print(f"read at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")
ch = yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
print("live subscriber count:", ch.get("subscriberCount"))

# --- complete days ---
daily = _query(yta, today - timedelta(days=30), today, "views,subscribersGained,subscribersLost", dimensions="day", sort="day")
dv = {r["day"]: r for r in daily}
days = sorted(dv)
last_complete = None
for d in reversed(days):
    prior = [int(dv[x]["views"]) for x in days if x < d][-7:]
    if prior and int(dv[d]["views"]) >= 0.6 * statistics.median(prior):
        last_complete = date.fromisoformat(d)
        break
print("days in Analytics:", days[0], "to", days[-1], "| last complete day (views >= 60% of prior-7 median):", last_complete)
print("\n== DAILY (views, gained, lost) ==")
for d in days[-16:]:
    r = dv[d]
    print(d, r["views"], "+" + str(r["subscribersGained"]), "-" + str(r["subscribersLost"]))

end = last_complete
w7 = (end - timedelta(days=6), end)
w14 = (end - timedelta(days=13), end)
for a, b in (w14, w7):
    print(f"\n== WINDOW {a}..{b} ==")
    t = _query(yta, a, b, "views,subscribersGained,subscribersLost")
    print("total:", t)
    print("-- by format (creatorContentType):")
    for r in _query(yta, a, b, "views,subscribersGained,subscribersLost", dimensions="creatorContentType"):
        v, g, l = int(r["views"]), int(r["subscribersGained"]), int(r["subscribersLost"])
        print(f"  {FORMAT_LABELS.get(r['creatorContentType'], r['creatorContentType'])}: views {v}, gained {g}, lost {l}, "
              f"gained per 1,000 {1000 * g / v:.1f}" if v else f"  {r['creatorContentType']}: views 0, gained {g}, lost {l}")
    for dim in ("insightTrafficSourceType", "insightPlaybackLocationType", "subscribedStatus"):
        try:
            rows = _query(yta, a, b, "views,subscribersGained,subscribersLost", dimensions=dim, sort="-views")
            print(f"-- by {dim}:", "; ".join(f"{r[dim]} v{r['views']} +{r['subscribersGained']} -{r['subscribersLost']}" for r in rows[:12]))
        except Exception as exc:
            try:
                rows = _query(yta, a, b, "views", dimensions=dim, sort="-views")
                print(f"-- by {dim}: subscriber split NOT GIVEN by YouTube ({str(exc)[:90]}); views only:",
                      "; ".join(f"{r[dim]} {r['views']}" for r in rows[:12]))
            except Exception as exc2:
                print(f"-- by {dim}: not given ({str(exc2)[:120]})")

    # per video
    rows = _query(yta, a, b, "views,subscribersGained,subscribersLost,estimatedMinutesWatched",
                  dimensions="video", sort="-subscribersGained", maxResults=200)
    ids = [r["video"] for r in rows]
    meta = {}
    for i in range(0, len(ids), 50):
        for it in yt.videos().list(part="snippet,contentDetails,liveStreamingDetails", id=",".join(ids[i:i + 50])).execute().get("items", []):
            m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", it["contentDetails"].get("duration") or "")
            secs = sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0
            tags = [t.lower() for t in it["snippet"].get("tags") or []]
            meta[it["id"]] = (it["snippet"]["title"], it["snippet"]["publishedAt"][:10], secs, bool(it.get("liveStreamingDetails")), tags)
    with Ledger("data/state.db") as led:
        shorts = ss.collect(yt, yta, led, "deep-space-ambient", a - timedelta(days=60), b)
    kind = {}
    for s in shorts:
        k = ("story" if s.story else f"part {s.part}" if s.part else "fly-into" if s.fly else "sky event" if s.sky
             else "how long to reach" if s.reach else "scale" if s.scale else "roman" if s.roman
             else "imagined world" if s.imagined else "regular hook" if s.style == "hook" else "calm")
        kind[s.video_id] = k
    agg = defaultdict(lambda: [0, 0, 0, 0])
    print("-- videos with any subscriber gained or lost:")
    for r in rows:
        vid = r["video"]
        title, pub, secs, live, tags = meta.get(vid, ("?", "?", 0, False, []))
        if vid in kind:
            k = "Short: " + kind[vid]
        elif live:
            k = "live recording"
        elif secs <= 180:
            k = "Short: other/older"
        else:
            k = "long video"
        g, l, v = int(r["subscribersGained"]), int(r["subscribersLost"]), int(r["views"])
        a_ = agg[k]
        a_[0] += 1; a_[1] += v; a_[2] += g; a_[3] += l
        if g or l:
            print(f"  +{g} -{l} | views {v} | {k} | {pub} | {title[:70]}")
    print("-- by kind (videos with views in window; top 200 by subs):")
    for k, (n, v, g, l) in sorted(agg.items(), key=lambda kv: -kv[1][2]):
        print(f"  {k}: {n} videos, views {v}, gained {g}, lost {l}, gained per 1,000 {1000 * g / v:.1f}" if v else f"  {k}: {n} videos, 0 views, +{g} -{l}")
