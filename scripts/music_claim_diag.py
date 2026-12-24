"""Read-only: music claim check (Dec 24). Lists every upload's soundtrack
(from its description), privacy, blocks, and watch time. Uploads nothing,
changes nothing."""
import json
import re
import sqlite3
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from romanfeed.publish.stats import _query, analytics_client
from romanfeed.publish.youtube import client

LIB = {"Drift", "Nebula Light", "Low Orbit", "Starfield", "Cold Dawn", "Long Exposure",
       "Ion Wind", "Deep Field", "Signal", "Sleeping Giant"}
yt, yta = client(), analytics_client()
print(f"read at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")

ch = yt.channels().list(part="contentDetails,snippet", mine=True).execute()["items"][0]
print("channel:", ch["snippet"]["title"], ch["id"])
uploads = ch["contentDetails"]["relatedPlaylists"]["uploads"]
vids, token = [], None
while True:
    resp = yt.playlistItems().list(part="contentDetails", playlistId=uploads, maxResults=50, pageToken=token).execute()
    vids += [it["contentDetails"]["videoId"] for it in resp.get("items", [])]
    token = resp.get("nextPageToken")
    if not token:
        break
print("uploads in playlist:", len(vids))


def secs(d):
    m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", d or "")
    if not m:
        return 0
    dd, h, mi, s = (int(x or 0) for x in m.groups())
    return dd * 86400 + h * 3600 + mi * 60 + s


def music_of(desc):
    lines = desc.splitlines()
    out = []
    for i, ln in enumerate(lines):
        if ln.strip().upper() == "MUSIC":
            for nxt in lines[i + 1:]:
                if not nxt.strip():
                    break
                out.append(nxt.strip().lstrip("- ").strip())
        elif ln.startswith("Music:"):
            out.append(ln[6:].strip())
    return out


meta = {}
for i in range(0, len(vids), 50):
    r = yt.videos().list(part="snippet,contentDetails,status,liveStreamingDetails", id=",".join(vids[i:i + 50])).execute()
    for it in r.get("items", []):
        cd, st, sn = it["contentDetails"], it["status"], it["snippet"]
        meta[it["id"]] = dict(
            title=sn["title"], pub=sn["publishedAt"], secs=secs(cd.get("duration")),
            privacy=st["privacyStatus"], upload_status=st.get("uploadStatus"),
            region=cd.get("regionRestriction"), licensed=cd.get("licensedContent"),
            live=bool(it.get("liveStreamingDetails")), music=music_of(sn.get("description", "")),
            desc_head=sn.get("description", "")[:0],
        )

# ledger
led = {}
db = Path("data/state.db")
if db.exists():
    con = sqlite3.connect(db)
    for row in con.execute("select video_slug, youtube_id, rendered_at, published_at, duration_s, title from videos"):
        if row[1]:
            led[row[1]] = row
    print("ledger rows with a youtube id:", len(led))
else:
    print("ledger: not restored")

# analytics per video: lifetime and last 365 days
today = date.today()
per_life, per_12 = {}, {}
for store, start in ((per_life, date(2026, 9, 1)), (per_12, today - timedelta(days=365))):
    for i in range(0, len(vids), 200):
        chunk = vids[i:i + 200]
        try:
            rows = _query(yta, start, today, "views,estimatedMinutesWatched", dimensions="video",
                          filters="video==" + ",".join(chunk), maxResults=200)
            for rr in rows:
                store[rr["video"]] = (int(rr["views"]), float(rr["estimatedMinutesWatched"]) / 60)
        except Exception as exc:
            print("analytics failed:", str(exc)[:200])

target = "MoaAY1XbNZg"
print("\n== CLAIMED VIDEO ==")
print(json.dumps({**meta.get(target, {"missing": True}), "ledger": led.get(target), "life": per_life.get(target),
                  "12mo": per_12.get(target)}, default=str, indent=1))

print("\n== ALL NON-SHORT UPLOADS (secs > 180) ==")
print("id | published | secs | privacy | live | blocked | licensed | lifetime views/hrs | 12mo hrs | music | title")
for vid, m in sorted(meta.items(), key=lambda kv: kv[1]["pub"]):
    if m["secs"] <= 180:
        continue
    lib = [x for x in m["music"] if any(x.split(" — ")[0].strip() == t for t in LIB)]
    bl = (m["region"] or {}).get("blocked")
    lv, lh = per_life.get(vid, (0, 0))
    print(f"{vid} | {m['pub'][:16]} | {m['secs']} | {m['privacy']} | {int(m['live'])} | {bl} | {m['licensed']} | "
          f"{lv}/{lh:.1f} | {per_12.get(vid, (0, 0))[1]:.1f} | {'LIB:' + ','.join(lib) if lib else ''} "
          f"{'; '.join(m['music'])[:300]} | {m['title'][:90]}")

print("\n== SHORTS WITH LIBRARY MUSIC OR ANY BLOCK ==")
for vid, m in sorted(meta.items(), key=lambda kv: kv[1]["pub"]):
    if m["secs"] > 180:
        continue
    lib = [x for x in m["music"] if any(t in x for t in LIB)]
    bl = (m["region"] or {}).get("blocked")
    if lib or bl or m["pub"] < "2026-10-02":
        print(f"{vid} | {m['pub'][:16]} | {m['secs']} | {m['privacy']} | blocked={bl} | {'; '.join(m['music'])[:200]} | {m['title'][:80]}")

print("\n== ANY VIDEO WITH A REGION RESTRICTION ==")
for vid, m in meta.items():
    if m["region"]:
        print(vid, m["pub"][:10], m["region"], m["title"][:80])
