"""Read-only (Jan 1): what YouTube itself has booked. Makes and uploads nothing."""
import re
from datetime import datetime, timedelta, timezone
from romanfeed.publish.youtube import client
from romanfeed.state import Ledger
CT = timezone(timedelta(hours=-6)); yt = client()
with Ledger("data/state.db") as led:
    ids = [r[0] for r in led.conn.execute("SELECT youtube_id FROM shorts WHERE channel='deep-space-ambient' AND youtube_id IS NOT NULL ORDER BY created_at DESC LIMIT 14")]
    ids += [r[0] for r in led.conn.execute("SELECT youtube_id FROM videos WHERE channel='deep-space-ambient' AND youtube_id IS NOT NULL ORDER BY uploaded_at DESC LIMIT 4")] if "uploaded_at" in [c[1] for c in led.conn.execute("PRAGMA table_info(videos)")] else []
pl = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
ids = list(dict.fromkeys([i["contentDetails"]["videoId"] for i in yt.playlistItems().list(part="contentDetails", playlistId=pl, maxResults=30).execute()["items"]] + ids))
print(f"{datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC")
rows = []
for v in yt.videos().list(part="snippet,status,contentDetails", id=",".join(ids[:50])).execute()["items"]:
    at = v["status"].get("publishAt"); t = datetime.fromisoformat((at or v["snippet"]["publishedAt"]).replace("Z", "+00:00")).astimezone(CT)
    rows.append((t, "BOOKED" if at else "since", v["status"]["privacyStatus"], v["status"].get("uploadStatus"), v["id"], v["contentDetails"].get("duration"), v["snippet"]["title"], v["snippet"]["description"]))
for r in sorted(rows, key=lambda r: r[0]): print(f"{r[0]:%b %d %I:%M:%S%p}", *r[1:7])
for r in sorted(rows, key=lambda r: r[0]):
    if r[1] == "BOOKED": print("-----", r[4], "\n", r[7][:700])
