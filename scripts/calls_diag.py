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




def loc(t):
    return f"{datetime.fromisoformat(t.replace('Z', '+00:00')).astimezone(CT):%m-%d %H:%M:%S}" if t else "-"


print("\n== UPLOADS SINCE DEC 27 CT ==")
for k, v in sorted(V.items(), key=lambda kv: kv[1]["pub_at"] or kv[1]["t"].isoformat()):
    if v["t"].date() >= D(2026, 12, 27) or v["pub_at"]:
        print(f"  {k} {v['priv']} published/uploaded {v['t']:%m-%d %H:%M:%S} CT publishAt {loc(v['pub_at'])} {v['secs']}s views {v['views']} [{kind(k)}] {v['title'][:80]}")


def grp(label, sel):
    sel = list(sel)
    n = len(sel); lv = sum(s.public_views for s in sel); av = sum(s.views for s in sel); g = sum(s.subs for s in sel)
    print(f"  {label}: {n} Shorts, live views {lv} ({lv / max(1, n):.0f} each), Analytics views {av}, subs {g}, {1000 * g / max(1, av):.2f} per 1,000")


BUCK = (("evening 5pm-10:59pm", 17, 23), ("daytime 6am-4:59pm", 6, 17), ("overnight 11pm-5:59am", 23, 30))
for a, b in ((D(2026, 12, 12), D(2026, 12, 24)), (D(2026, 11, 24), D(2026, 12, 24)), (D(2026, 12, 12), D(2026, 12, 26))):
    w = [s for s in shorts if s.video_id in V and a <= V[s.video_id]["t"].date() <= b]
    print(f"\n== EVENING vs DAYTIME, Shorts public {a}..{b} CT, Analytics views and subs through {LAST} ==")
    for lab, lo, hi in BUCK:
        x = [s for s in w if lo <= V[s.video_id]["t"].hour < hi or lo <= V[s.video_id]["t"].hour + 24 < hi]
        grp(lab + " ALL", x)
        for k in sorted({KIND[s.video_id] for s in x}):
            grp("    " + k, (s for s in x if KIND[s.video_id] == k))
        for s in sorted(x, key=lambda s: -s.subs):
            if s.subs and (b - a).days < 13:
                print("        +", s.subs, s.views, KIND[s.video_id], f"{V[s.video_id]['t']:%m-%d %H:%M}", s.title[:60])

print("\n== TEST 43 fly-into plate, public Dec 21-27 CT ==")
w = [s for s in shorts if s.fly and s.video_id in V and D(2026, 12, 21) <= V[s.video_id]["t"].date() <= D(2026, 12, 27)]
grp("reason plate", (s for s in w if s.fly_reason)); grp("usual plate", (s for s in w if not s.fly_reason))
for s in sorted(w, key=lambda s: V[s.video_id]["t"]):
    print("   ", "reason" if s.fly_reason else "usual ", f"{V[s.video_id]['t']:%m-%d %H:%M}", "live", s.public_views, "analytics", s.views, "subs", s.subs, s.title[:60])
