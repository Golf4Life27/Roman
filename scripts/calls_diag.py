"""Read-only (Dec 28): subscriber count check, uploads, subs per kind, calls 37/40/44. Uploads nothing."""
import re
import time
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from romanfeed.publish import shorts_styles as ss
from romanfeed.publish.stats import FORMAT_LABELS, _query, analytics_client
from romanfeed.publish.youtube import client
from romanfeed.state import Ledger

CT = timezone(timedelta(hours=-6))
yt, yta = client(), analytics_client()
today = date.today()
D = date


def now():
    return f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC"


def subs_read(label, **kw):
    r = yt.channels().list(part="statistics,id", **kw).execute()["items"][0]
    print(f"{now()} {label}: subs {r['statistics']['subscriberCount']} views {r['statistics']['viewCount']} videos {r['statistics']['videoCount']}")
    return r["id"]


print("== SUBSCRIBER COUNT, read live ==")
cid = subs_read("mine=True", mine=True)
subs_read("by id", id=cid)
subs_read("by handle", forHandle="@SpaceScreens")

print("\n== CHANNEL DAYS (Analytics) ==")
days = _query(yta, D(2026, 9, 1), today, "views,subscribersGained,subscribersLost", dimensions="day", sort="day")
cum = 0
for r in days:
    cum += int(r["subscribersGained"]) - int(r["subscribersLost"])
    r["cum"] = cum
    if r["day"] >= "2026-12-05":
        print(f"  {r['day']} views {r['views']} +{r['subscribersGained']} -{r['subscribersLost']} running total since Sep 1 {cum}")
complete = [r["day"] for r in days if int(r["views"]) > 0]
LAST = D.fromisoformat(complete[-1])
print("last day with views:", LAST)
tot = _query(yta, D(2020, 1, 1), today, "subscribersGained,subscribersLost,views")
print("lifetime:", tot)
print("by country/none check:", _query(yta, D(2026, 12, 14), LAST, "views,subscribersGained,subscribersLost", dimensions="subscribedStatus") if False else "skipped")

print("\n== SUBS BY FORMAT PER DAY ==")
rows = _query(yta, D(2026, 12, 10), LAST, "views,subscribersGained,subscribersLost", dimensions="day,creatorContentType", sort="day")
fmt = defaultdict(lambda: defaultdict(lambda: [0, 0, 0]))
for r in rows:
    f = FORMAT_LABELS.get(r["creatorContentType"], r["creatorContentType"])
    fmt[f][r["day"]] = [int(r["views"]), int(r["subscribersGained"]), int(r["subscribersLost"])]
for f in fmt:
    print(f, " ".join(f"{d[5:]}:{v[0]}v+{v[1]}-{v[2]}" for d, v in sorted(fmt[f].items())))
for a, b in (("2026-12-13", "2026-12-19"), ("2026-12-20", "2026-12-26")):
    ds = {d: v for d, v in fmt["Shorts"].items() if a <= d <= min(b, LAST.isoformat())}
    print(f"Shorts {a}..{b}: {len(ds)} days, views {sum(v[0] for v in ds.values())}, gained {sum(v[1] for v in ds.values())}, "
          f"per day {sum(v[1] for v in ds.values()) / max(1, len(ds)):.2f}")

# all uploads
pl = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, tok = [], None
while True:
    resp = yt.playlistItems().list(part="contentDetails", playlistId=pl, maxResults=50, pageToken=tok).execute()
    ids += [it["contentDetails"]["videoId"] for it in resp.get("items", [])]
    tok = resp.get("nextPageToken")
    if not tok:
        break
V = {}
for i in range(0, len(ids), 50):
    for v in yt.videos().list(part="snippet,contentDetails,status,statistics,liveStreamingDetails", id=",".join(ids[i:i + 50])).execute().get("items", []):
        m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", v["contentDetails"].get("duration") or "")
        secs = sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1))) if m else 0
        V[v["id"]] = dict(t=datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00")).astimezone(CT), secs=secs,
                          priv=v["status"]["privacyStatus"], pub_at=v["status"].get("publishAt"), live=bool(v.get("liveStreamingDetails")),
                          views=int(v["statistics"].get("viewCount", 0)), title=v["snippet"]["title"], tags=v["snippet"].get("tags") or [])

with Ledger("data/state.db") as led:
    shorts = ss.collect(yt, yta, led, "deep-space-ambient", LAST - timedelta(days=75), LAST)
KIND = {}
for s in shorts:
    KIND[s.video_id] = ("story" if s.story else f"Part {s.part}" if s.part else "fly-into" if s.fly else "sky event" if s.sky
                        else "how long to reach" if s.reach else "scale" if s.scale else "roman" if s.roman
                        else "imagined world" if s.imagined else "regular hook" if s.style == "hook" else "calm")


def kind(vid):
    if vid in KIND:
        return "Short: " + KIND[vid]
    v = V.get(vid)
    if not v:
        return "not in uploads list"
    if v["live"]:
        return "live recording"
    if v["secs"] <= 180:
        return "Short: older/other"
    if "cozy" in v["title"].lower():
        return "long: cozy"
    if v["title"].lower().startswith("flying into"):
        return "long: fly-into journey"
    if "roman space telescope first" in v["title"].lower():
        return "long: Roman 8h"
    return "long: 8 hour" if v["secs"] > 5 * 3600 else "long: 1 hour" if v["secs"] > 1800 else "long: other"


print("\n== UPLOADS BY CT DAY ==")
for day in (D(2026, 12, 26), D(2026, 12, 27), D(2026, 12, 28)):
    d = sorted(((v["t"], k, v) for k, v in V.items() if v["t"].date() == day), key=lambda x: x[0])
    print(f"-- {day}: {sum(1 for x in d if x[2]['secs'] <= 180)} Shorts, {sum(1 for x in d if x[2]['secs'] > 180)} longer")
    for t, vid, v in d:
        print(f"  {t:%H:%M:%S} CT {vid} {v['secs']}s {v['priv']} views {v['views']} [{kind(vid)}] {v['title'][:75]}")

print("\n== BY KIND ==")
for a in (LAST - timedelta(days=13), LAST - timedelta(days=6)):
    got = []
    for i in range(0, len(ids), 200):
        got += _query(yta, a, LAST, "views,subscribersGained,subscribersLost,estimatedMinutesWatched", dimensions="video", filters="video==" + ",".join(ids[i:i + 200]))
    agg = defaultdict(lambda: [0, 0, 0, 0, 0.0])
    top = []
    for r in got:
        x = agg[kind(r["video"])]
        g = int(r["subscribersGained"])
        x[0] += 1; x[1] += int(r["views"]); x[2] += g; x[3] += int(r["subscribersLost"]); x[4] += float(r["estimatedMinutesWatched"]) / 60
        if g:
            top.append((g, int(r["views"]), r["video"], kind(r["video"]), V.get(r["video"], {}).get("title", "")[:60], str(V.get(r["video"], {}).get("t", ""))[:10]))
    print(f"-- {a}..{LAST}")
    for pre in ("long", "Short", "live"):
        n = [x for k, x in agg.items() if k.startswith(pre)]
        v, g = sum(x[1] for x in n), sum(x[2] for x in n)
        print(f"  ALL {pre}: views {v} gained {g} per 1,000 {1000 * g / max(1, v):.1f}")
    for k, x in sorted(agg.items(), key=lambda kv: -kv[1][2]):
        print(f"  {k}: {x[0]} videos, {x[1]} views, +{x[2]} -{x[3]}, {1000 * x[2] / max(1, x[1]):.1f} per 1,000, {x[4]:.1f} h")
    for t in sorted(top, reverse=True):
        print("    sub from:", t)

S = {s.video_id: s for s in shorts}


def grp(label, sel):
    sel = list(sel)
    n = len(sel); lv = sum(s.public_views for s in sel); av = sum(s.views for s in sel); g = sum(s.subs for s in sel)
    print(f"  {label}: {n} Shorts, live views {lv} ({lv / max(1, n):.0f} each), Analytics views {av}, subs {g}, {1000 * g / max(1, av):.1f} per 1,000, watched {sum(s.avg_view_pct for s in sel) / max(1, n):.0f}%")


def in_(s, a, b):
    d = datetime.fromisoformat(s.posted.replace("Z", "+00:00"))
    d = d if d.tzinfo else d.replace(tzinfo=timezone.utc)
    return a <= d.astimezone(CT).date() <= b


print("\n== TEST 37 fly-into Dec 20-26 CT, posted ==")
w = [s for s in shorts if in_(s, D(2026, 12, 20), D(2026, 12, 26))]
grp("fly-into", (s for s in w if s.fly)); grp("regular hook+calm", (s for s in w if not s.own_kind and not s.imagined)); grp("imagined", (s for s in w if s.imagined and not s.own_kind))
print("\n== TEST 40 Part 2 Dec 19-26 CT ==")
w = [s for s in shorts if in_(s, D(2026, 12, 19), D(2026, 12, 26))]
grp("Part 1", (s for s in w if s.part == 1)); grp("Part 2", (s for s in w if s.part == 2)); grp("both", (s for s in w if s.part)); grp("usual (hook, calm, imagined)", (s for s in w if not s.own_kind))
for s in w:
    if s.part:
        print("   ", s.part, s.posted, s.public_views, s.title)
print("\n== TEST 44 refresh Dec 22 on ==")
w = [s for s in shorts if in_(s, D(2026, 12, 22), today) and not s.own_kind]
grp("imagined", (s for s in w if s.imagined)); grp("realism", (s for s in w if not s.imagined)); grp("new release", (s for s in w if s.news)); grp("older", (s for s in w if not s.news))
grp("before: hook Dec 8-21 (Puck voice)", (s for s in shorts if in_(s, D(2026, 12, 8), D(2026, 12, 21)) and not s.own_kind and s.style == "hook"))
grp("before: hook Dec 14-21", (s for s in shorts if in_(s, D(2026, 12, 14), D(2026, 12, 21)) and not s.own_kind and s.style == "hook"))
print("\n== TESTS 41, 42 Dec 20 on ==")
w = [s for s in shorts if in_(s, D(2026, 12, 20), today) and not s.own_kind]
grp("reason line", (s for s in w if s.reason_sub)); grp("usual line", (s for s in w if not s.reason_sub)); grp("emoji", (s for s in w if s.emoji_title)); grp("plain", (s for s in w if not s.emoji_title))
print("\n== TEST 43 fly reason Dec 21-27 ==")
w = [s for s in shorts if in_(s, D(2026, 12, 21), D(2026, 12, 27)) and s.fly]
grp("reason plate", (s for s in w if s.fly_reason)); grp("usual plate", (s for s in w if not s.fly_reason))
print("\n== KINDS BY POSTING DATE Dec 12-26 ==")
w = [s for s in shorts if in_(s, D(2026, 12, 12), D(2026, 12, 26))]
for k in sorted({KIND[s.video_id] for s in w}):
    grp(k, (s for s in w if KIND[s.video_id] == k))
print("\n== BY POSTING HOUR CT (real publish time), Shorts Dec 12-26 ==")
for lab, lo, hi in (("5-11pm", 17, 23), ("11pm-6am", 23, 30), ("6am-5pm", 6, 17)):
    for k in (None, "fly-into"):
        def ok(s):
            h = V[s.video_id]["t"].hour if s.video_id in V else -9
            return (lo <= h < hi or lo <= h + 24 < hi) and (k is None or KIND[s.video_id] == k)
        grp(f"{lab} {k or 'all'}", (s for s in w if ok(s)))
print("\n== LONG VIDEOS POSTED Dec 1 on: live views and subs ==")
got = {}
longs = [k for k, v in V.items() if v["secs"] > 1800 and not v["live"] and v["t"].date() >= D(2026, 12, 1)]
for r in _query(yta, D(2026, 12, 1), LAST, "views,subscribersGained,estimatedMinutesWatched", dimensions="video", filters="video==" + ",".join(longs[:200])):
    got[r["video"]] = r
for k in sorted(longs, key=lambda k: V[k]["t"]):
    r = got.get(k, {})
    print(f"  {V[k]['t']:%m-%d %H:%M} CT {V[k]['secs'] // 3600}h live views {V[k]['views']} subs {r.get('subscribersGained', 0)} hours {float(r.get('estimatedMinutesWatched', 0)) / 60:.1f} | {V[k]['title'][:70]}")

print("\n== TRAFFIC SOURCES for long videos, last 14 complete days ==")
try:
    for r in _query(yta, LAST - timedelta(days=13), LAST, "views,estimatedMinutesWatched", dimensions="insightTrafficSourceType", filters="creatorContentType==videoOnDemand"):
        print("  ", r)
except Exception as e:
    print("not available:", str(e)[:200])

print("\n== SUBSCRIBER COUNT again, 6 minutes of re-reads ==")
for _ in range(4):
    subs_read("mine=True", mine=True)
    time.sleep(110)
