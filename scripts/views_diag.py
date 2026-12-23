"""Read-only: why did views fall? Weekly views by format, traffic source and
video, Shorts posted per week. Prints aggregates only. Uploads nothing."""
import re
import sys
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from romanfeed.publish.stats import FORMAT_LABELS, _query, analytics_client
from romanfeed.publish.youtube import client

yt, yta = client(), analytics_client()
today = date.today()
last_full = date(2026, 12, 20)
weeks = []
for k in range(5, 0, -1):
    end = last_full - timedelta(days=7 * (k - 1))
    weeks.append((end - timedelta(days=6), end))
tail = (last_full + timedelta(days=1), today - timedelta(days=1))
print(f"read at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")
print("weeks:", ", ".join(f"{a}..{b}" for a, b in weeks), "| newer days:", f"{tail[0]}..{tail[1]}")


def fmt(v):
    return FORMAT_LABELS.get(v, str(v))


print("\n== DAILY VIEWS BY FORMAT ==")
rows = _query(yta, weeks[0][0], tail[1], "views,estimatedMinutesWatched", dimensions="day,creatorContentType", sort="day")
daily = defaultdict(lambda: defaultdict(int))
for r in rows:
    daily[r["day"]][fmt(r["creatorContentType"])] += int(r["views"])
cols = ["Shorts", "Long videos", "Live streams", "Other"]
print("day        " + "  ".join(f"{c:>12}" for c in cols) + "   total")
for d in sorted(daily):
    v = daily[d]
    print(f"{d} " + "  ".join(f"{v.get(c, 0):>12}" for c in cols) + f"  {sum(v.values()):>6}")

print("\n== WEEKLY VIEWS BY FORMAT ==")
for a, b in weeks + [tail]:
    tot = defaultdict(int)
    for d, v in daily.items():
        if a.isoformat() <= d <= b.isoformat():
            for c, n in v.items():
                tot[c] += n
    print(f"{a}..{b}: total {sum(tot.values())} | " + ", ".join(f"{c} {tot.get(c, 0)}" for c in cols))

print("\n== TRAFFIC SOURCE BY WEEK (views) ==")
for a, b in weeks[-3:] + [tail]:
    try:
        rs = _query(yta, a, b, "views", dimensions="insightTrafficSourceType,creatorContentType", sort="-views")
        lines = [f"{r['insightTrafficSourceType']}/{fmt(r['creatorContentType'])} {r['views']}" for r in rs[:14]]
    except Exception as exc:
        rs = _query(yta, a, b, "views", dimensions="insightTrafficSourceType", sort="-views")
        lines = [f"{r['insightTrafficSourceType']} {r['views']}" for r in rs[:14]] + [f"(split by format failed: {str(exc)[:80]})"]
    print(f"{a}..{b}: " + "; ".join(lines))

uploads = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
vids, token = [], None
while True:
    resp = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, pageToken=token).execute()
    stop = False
    for it in resp.get("items", []):
        pub = it["contentDetails"].get("videoPublishedAt", "")[:10]
        if pub and pub < weeks[0][0].isoformat():
            stop = True
            continue
        vids.append(it["contentDetails"]["videoId"])
    token = resp.get("nextPageToken")
    if stop or not token:
        break
meta = {}
for i in range(0, len(vids), 50):
    for it in yt.videos().list(part="snippet,contentDetails,status", id=",".join(vids[i:i + 50])).execute().get("items", []):
        dur = it["contentDetails"].get("duration", "")
        m = re.match(r"PT(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", dur)
        secs = sum(int(x or 0) * k for x, k in zip(m.groups(), (3600, 60, 1))) if m else 0
        meta[it["id"]] = dict(title=it["snippet"]["title"], pub=it["snippet"]["publishedAt"],
                              secs=secs, privacy=it["status"]["privacyStatus"],
                              live=it["snippet"].get("liveBroadcastContent", "none"))


def kind(m):
    t = m["title"]
    if m["secs"] <= 180:
        if t.startswith("Flying into"):
            return "short:fly-into"
        if "How Long Would It Take" in t:
            return "short:reach/part"
        if "This Week in the Sky" in t or "Geminid" in t:
            return "short:sky-event"
        if "Roman" in t:
            return "short:roman"
        if "Santa" in t or "Elves" in t:
            return "short:santa"
        return "short:regular"
    return "long/live"


print("\n== UPLOADS PER WEEK (public + unlisted, by posting day UTC) ==")
for a, b in weeks + [tail]:
    c = defaultdict(int)
    for v, m in meta.items():
        d = m["pub"][:10]
        if a.isoformat() <= d <= b.isoformat():
            c[kind(m)] += 1
            c["ALL Shorts" if m["secs"] <= 180 else "ALL long/live"] += 1
    print(f"{a}..{b}: " + ", ".join(f"{k} {n}" for k, n in sorted(c.items())))

print("\n== BY VIDEO: last full week vs the one before ==")
(pa, pb), (la, lb) = weeks[-2], weeks[-1]
def per_video(a, b):
    out = {}
    for r in _query(yta, a, b, "views,estimatedMinutesWatched", dimensions="video", sort="-views", maxResults=200):
        out[r["video"]] = (int(r["views"]), float(r["estimatedMinutesWatched"]) / 60)
    return out
prev, last = per_video(pa, pb), per_video(la, lb)
ids = set(prev) | set(last)
missing = [i for i in ids if i not in meta]
for i in range(0, len(missing), 50):
    for it in yt.videos().list(part="snippet,contentDetails", id=",".join(missing[i:i + 50])).execute().get("items", []):
        meta[it["id"]] = dict(title=it["snippet"]["title"], pub=it["snippet"]["publishedAt"], secs=0, privacy="?", live="")
delta = sorted(((last.get(v, (0, 0))[0] - prev.get(v, (0, 0))[0], v) for v in ids))
def line(v):
    m = meta.get(v, {"title": "?", "pub": "?"})
    return f"{prev.get(v,(0,0))[0]:>5} -> {last.get(v,(0,0))[0]:>5}  posted {m['pub'][:10]}  {m['title'][:70]}"
print("biggest losers:")
for d, v in delta[:15]:
    print(f"  {d:>6}  " + line(v))
print("biggest gainers:")
for d, v in delta[-10:][::-1]:
    print(f"  {d:>+6}  " + line(v))
print(f"videos with views: {len(prev)} vs {len(last)} (capped at 200 each)")
s_prev = sum(n for n, _ in prev.values()); s_last = sum(n for n, _ in last.values())
print(f"sum of per-video views: {s_prev} vs {s_last}")

print("\n== NEW SHORTS: views each, within their own posting week ==")
for a, b in weeks[-3:]:
    pv = per_video(a, b)
    new = [v for v, m in meta.items() if m["secs"] <= 180 and a.isoformat() <= m["pub"][:10] <= b.isoformat()]
    tot = sum(pv.get(v, (0, 0))[0] for v in new)
    allshorts = sum(n for v, (n, _) in pv.items() if meta.get(v, {}).get("secs", 999) <= 180 and meta.get(v, {}).get("secs", 0) > 0)
    print(f"{a}..{b}: {len(new)} new Shorts, {tot} views in-week ({tot/max(len(new),1):.1f} each); all Shorts views in week (top-200 list) {allshorts}")
