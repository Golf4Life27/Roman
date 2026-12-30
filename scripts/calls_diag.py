"""Read-only (Dec 30): the public text of tonight's long pair. Uploads nothing."""
from romanfeed.publish.youtube import client
from romanfeed.state import Ledger
yt = client()
for v in yt.videos().list(part="snippet,status,processingDetails", id="0mcEsL-vC7w,02E8E5v518c").execute()["items"]:
    print("=====", v["id"], v["status"], v.get("processingDetails", {}).get("processingStatus"), "\n", v["snippet"]["title"], "\n", v["snippet"]["thumbnails"].get("maxres", {}).get("url"))
    d = v["snippet"]["description"]
    print(len(d), d[:1500] if v["id"].startswith("02") else d)
with Ledger("data/state.db") as led:
    a = {r[0] for r in led.conn.execute("SELECT asset_id FROM video_assets WHERE video_id='deep-space-ambient-2026-12-30'")}
    old = {r[0] for r in led.conn.execute("SELECT asset_id FROM video_assets WHERE video_id NOT LIKE 'deep-space-ambient-2026-12-30%' AND video_id LIKE 'deep-space-ambient-20%'")}
    print("tonight", len(a), "in any earlier long video", len(a & old))
