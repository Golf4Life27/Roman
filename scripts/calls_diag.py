"""Read-only (Dec 29): fly-into subs Dec 12-26 by end date, ledger videos. Uploads nothing."""
from datetime import date, datetime, timedelta, timezone

from romanfeed.publish.stats import _query, analytics_client
from romanfeed.publish.youtube import client
from romanfeed.state import Ledger

CT = timezone(timedelta(hours=-6))
yt, yta = client(), analytics_client()
D = date
with Ledger("data/state.db") as led:
    ids = [r[0] for r in led.conn.execute("SELECT youtube_id FROM shorts WHERE channel='deep-space-ambient' AND youtube_id IS NOT NULL AND created_at > '2026-12-11'")]
    for r in led.conn.execute("SELECT video_slug, youtube_id, rendered_at FROM videos WHERE channel='deep-space-ambient' ORDER BY rendered_at DESC LIMIT 6"):
        print(r)
V = {}
for i in range(0, len(ids), 50):
    for v in yt.videos().list(part="snippet,statistics", id=",".join(ids[i:i + 50])).execute()["items"]:
        V[v["id"]] = (datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00")).astimezone(CT), v["snippet"]["title"], v["statistics"].get("viewCount"))
fly = [k for k, v in V.items() if v[1].startswith("Flying into") and D(2026, 12, 12) <= v[0].date() <= D(2026, 12, 26)]
for end in (D(2026, 12, 25), D(2026, 12, 26), D(2026, 12, 28)):
    got = _query(yta, D(2026, 12, 11), end, "views,subscribersGained,subscribersLost", dimensions="video", filters="video==" + ",".join(fly))
    b = {}
    for r in got:
        h = V[r["video"]][0].hour
        k = "evening" if 17 <= h < 23 else "day" if 6 <= h < 17 else "overnight"
        x = b.setdefault(k, [0, 0, 0]); x[0] += 1; x[1] += int(r["views"]); x[2] += int(r["subscribersGained"])
        if int(r["subscribersGained"]):
            print("   ", end, V[r["video"]][0].strftime("%m-%d %H:%M"), V[r["video"]][1], r["views"], r["subscribersGained"], r["subscribersLost"])
    print(end, len(fly), b, "total", sum(x[1] for x in b.values()), sum(x[2] for x in b.values()))
