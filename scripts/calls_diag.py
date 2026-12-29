"""Read-only (Dec 29): last night's publish times, bookings, evening vs daytime Shorts, test 43. Uploads nothing."""
import re
from collections import defaultdict
from datetime import date, datetime, timedelta, timezone

from romanfeed.publish import shorts_styles as ss
from romanfeed.publish.stats import _query, analytics_client
from romanfeed.publish.youtube import client
from romanfeed.state import Ledger

CT = timezone(timedelta(hours=-6))
yt, yta = client(), analytics_client()
today = date.today()
D = date
ch = yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
print(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC live subs {ch['subscriberCount']} views {ch['viewCount']}")
days = _query(yta, D(2026, 12, 1), today, "views,subscribersGained,subscribersLost", dimensions="day", sort="day")
for r in days[-12:]:
    print(" ", r["day"], "views", r["views"], "+", r["subscribersGained"], "-", r["subscribersLost"])
LAST = D(2026, 12, 26)

# all uploads
pl = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids, tok = [], None
while True:
    resp = yt.playlistItems().list(part="contentDetails", playlistId=pl, maxResults=50, pageToken=tok).execute()
    ids += [it["contentDetails"]["videoId"] for it in resp.get("items", [])]
    tok = resp.get("nextPageToken")
    if not tok:
        break
PLAYLIST = set(ids)
with Ledger("data/state.db") as led:
    extra = [r[0] for r in led.conn.execute("SELECT youtube_id FROM shorts WHERE channel='deep-space-ambient' AND youtube_id IS NOT NULL")]
ids += [x for x in dict.fromkeys(extra) if x not in PLAYLIST]
print("uploads list", len(PLAYLIST), "added from the ledger", len(ids) - len(PLAYLIST))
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




MISS = []


def k2(k):
    if k in KIND:
        return KIND[k]
    MISS.append(k)
    t = V[k]["title"]
    return "fly-into" if t.startswith("Flying into") else "sky event" if "This Week in the Sky" in t else "regular (not matched)"


print("last-night views", [(k, V[k]["views"], V[k]["title"][:40]) for k in ("sMKNVgfkOys", "_gJx1LfIjls", "LZj9SaedLl0", "LioX9XTFM50", "howefcCzCGw")])
for a, b in ((D(2026, 12, 12), D(2026, 12, 24)), (D(2026, 11, 24), D(2026, 12, 24))):
    w = [k for k, v in V.items() if v["secs"] <= 180 and v["secs"] > 0 and not v["live"] and v["priv"] == "public" and a <= v["t"].date() <= b]
    got = {}
    for i in range(0, len(w), 100):
        for r in _query(yta, a, LAST, "views,subscribersGained,subscribersLost", dimensions="video", filters="video==" + ",".join(w[i:i + 100])):
            got[r["video"]] = (int(r["views"]), int(r["subscribersGained"]), int(r["subscribersLost"]))
    print(f"== public {a}..{b} CT, Analytics {a}..{LAST}, {len(w)} Shorts ==")
    for lab, lo, hi in (("evening 5pm-10:59pm", 17, 23), ("daytime 6am-4:59pm", 6, 17), ("overnight 11pm-5:59am", 23, 30)):
        x = [k for k in w if lo <= V[k]["t"].hour < hi or lo <= V[k]["t"].hour + 24 < hi]
        g = {}
        for k in x:
            r = got.get(k, (0, 0, 0)); q = k2(k)
            for z in ("ALL", "ALL but fly-into" if q != "fly-into" else "fly-into", "  " + q):
                y = g.setdefault(z, [0, 0, 0, 0]); y[0] += 1; y[1] += r[0]; y[2] += r[1]; y[3] += r[2]
        print(lab)
        for z, y in sorted(g.items(), key=lambda t: -t[1][1]):
            print(f"    {z}: {y[0]} Shorts, {y[1]} views ({y[1] / y[0]:.0f} each), +{y[2]} -{y[3]}, {1000 * y[2] / max(1, y[1]):.2f} per 1,000")
print("only in the ledger:", [(V[k]["t"].strftime("%m-%d %H:%M"), k, V[k]["priv"], V[k]["secs"], V[k]["title"][:40]) for k in V if k not in PLAYLIST])
print("not matched by the style list:", [(V[k]["t"].strftime("%m-%d %H:%M"), V[k]["title"][:50]) for k in sorted(set(MISS), key=lambda k: V[k]["t"])])
w = [k for k, v in V.items() if v["title"].startswith("Flying into") and v["secs"] <= 180 and v["priv"] == "public" and D(2026, 12, 21) <= v["t"].date() <= D(2026, 12, 27)]
print("== TEST 43, tags straight from YouTube ==")
for lab, x in (("reason", [k for k in w if "fly-reason" in V[k]["tags"]]), ("usual", [k for k in w if "fly-reason" not in V[k]["tags"]])):
    r = _query(yta, D(2026, 12, 20), LAST, "views,subscribersGained", dimensions="video", filters="video==" + ",".join(x))
    print(lab, len(x), "Shorts, live views", sum(V[k]["views"] for k in x), "analytics", sum(int(q["views"]) for q in r), "subs", sum(int(q["subscribersGained"]) for q in r), [V[k]["title"][12:] for k in x])
