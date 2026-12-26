"""Read-only, run 2 (Dec 26): full per-kind totals, Shorts subs per day, test sections. Uploads nothing."""
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from romanfeed.publish import shorts_styles as ss
from romanfeed.publish.stats import FORMAT_LABELS, _query, analytics_client
from romanfeed.publish.youtube import client
from romanfeed.state import Ledger

yt, yta = client(), analytics_client()
today = date.today()
print(f"read at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")
END = date(2026, 12, 23)   # last complete day per run 1

print("\n== SHORTS SUBS PER DAY (Analytics, creatorContentType=SHORTS) ==")
rows = _query(yta, date(2026, 12, 13), END, "views,subscribersGained,subscribersLost", dimensions="day,creatorContentType", sort="day")
per = defaultdict(lambda: [0, 0, 0])
for r in rows:
    if FORMAT_LABELS.get(r["creatorContentType"], r["creatorContentType"]) == "Shorts":
        d = r["day"]
        per[d] = [int(r["views"]), int(r["subscribersGained"]), int(r["subscribersLost"])]
for d in sorted(per):
    print(d, "views", per[d][0], "+%d -%d" % (per[d][1], per[d][2]))
for a, b in (("2026-12-13", "2026-12-19"), ("2026-12-20", END.isoformat())):
    ds = [d for d in per if a <= d <= b]
    g = sum(per[d][1] for d in ds); v = sum(per[d][0] for d in ds); l = sum(per[d][2] for d in ds)
    print(f"{a}..{b}: {len(ds)} days, Shorts views {v}, gained {g}, lost {l}, gained/day {g / max(1, len(ds)):.2f}")

with Ledger("data/state.db") as led:
    shorts60 = ss.collect(yt, yta, led, "deep-space-ambient", END - timedelta(days=60), END)
    s20 = ss.collect(yt, yta, led, "deep-space-ambient", date(2026, 12, 20), today)
kind = {}
for s in shorts60:
    kind[s.video_id] = ("story" if s.story else f"part {s.part}" if s.part else "fly-into" if s.fly else "sky event" if s.sky
                        else "how long to reach" if s.reach else "scale" if s.scale else "roman" if s.roman
                        else "imagined world" if s.imagined else "regular hook" if s.style == "hook" else "calm")

uploads_pl = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
UPLOADS, tok = [], None
while True:
    resp = yt.playlistItems().list(part="contentDetails", playlistId=uploads_pl, maxResults=50, pageToken=tok).execute()
    UPLOADS += [it["contentDetails"]["videoId"] for it in resp.get("items", [])]
    tok = resp.get("nextPageToken")
    if not tok:
        break
print("uploads:", len(UPLOADS))
for a, b in ((END - timedelta(days=13), END), (END - timedelta(days=6), END)):
    allrows = []
    for i in range(0, len(UPLOADS), 200):
        allrows += _query(yta, a, b, "views,subscribersGained,subscribersLost", dimensions="video",
                          filters="video==" + ",".join(UPLOADS[i:i + 200]))
    ids = [r["video"] for r in allrows]
    meta = {}
    for i in range(0, len(ids), 50):
        for it in yt.videos().list(part="contentDetails,liveStreamingDetails", id=",".join(ids[i:i + 50])).execute().get("items", []):
            m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", it["contentDetails"].get("duration") or "")
            secs = sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0
            meta[it["id"]] = (secs, bool(it.get("liveStreamingDetails")))
    agg = defaultdict(lambda: [0, 0, 0, 0])
    for r in allrows:
        vid = r["video"]; secs, live = meta.get(vid, (0, False))
        k = ("Short: " + kind[vid]) if vid in kind else "live recording" if live else "Short: other/older" if secs <= 180 else "long video"
        x = agg[k]; x[0] += 1; x[1] += int(r["views"]); x[2] += int(r["subscribersGained"]); x[3] += int(r["subscribersLost"])
    print(f"\n== ALL VIDEOS BY KIND {a}..{b} ({len(allrows)} videos with views) ==")
    for k, (n, v, g, l) in sorted(agg.items(), key=lambda kv: (-kv[1][2], -kv[1][1])):
        print(f"  {k}: {n} videos, views {v}, gained {g}, lost {l}, gained per 1,000 {1000 * g / v:.1f}" if v else f"  {k}: {n} videos, 0 views, +{g} -{l}")

print("\n== SHORTS TEST SECTIONS SINCE DEC 20 (live views now; Analytics subs through the lag) ==")
print("\n".join(ss.report_lines(s20, date(2026, 12, 20), today)))
