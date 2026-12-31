"""Read-only (Dec 31 daily run): channel numbers and what is booked Dec 30-Jan 1. Uploads nothing."""
import re
from datetime import date, datetime, timedelta, timezone

from romanfeed.publish.stats import FORMAT_LABELS, _query, analytics_client
from romanfeed.publish.youtube import client

CT = timezone(timedelta(hours=-6))
yt, yta = client(), analytics_client()
today = date.today()
st = yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
print(f"subscribers {st.get('subscriberCount')} at {datetime.now(timezone.utc):%Y-%m-%d %H:%M:%S} UTC")
end = today - timedelta(days=2)
yr = _query(yta, today - timedelta(days=365), end, "estimatedMinutesWatched")
print(f"watch hours 12 months to {end}: {float(yr[0]['estimatedMinutesWatched']) / 60:,.1f}")
for r in _query(yta, today - timedelta(days=365), end, "estimatedMinutesWatched", dimensions="creatorContentType"):
    print("  ", FORMAT_LABELS.get(r["creatorContentType"], r["creatorContentType"]), f"{float(r['estimatedMinutesWatched']) / 60:,.1f}")
for r in _query(yta, date(2026, 12, 24), today, "views,subscribersGained,subscribersLost", dimensions="day", sort="day"):
    print(r["day"], "views", r["views"], "+%s -%s" % (r["subscribersGained"], r["subscribersLost"]))
pl = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
items, tok = [], None
for _ in range(2):
    resp = yt.playlistItems().list(part="contentDetails", playlistId=pl, maxResults=50, pageToken=tok).execute()
    items += resp.get("items", [])
    tok = resp.get("nextPageToken")
    if not tok:
        break
ids = [it["contentDetails"]["videoId"] for it in items]
rows = []
for i in range(0, len(ids), 50):
    for v in yt.videos().list(part="snippet,contentDetails,status,statistics", id=",".join(ids[i:i + 50])).execute().get("items", []):
        pub = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00")).astimezone(CT)
        pa = v["status"].get("publishAt")
        pa = datetime.fromisoformat(pa.replace("Z", "+00:00")).astimezone(CT) if pa else None
        m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", v["contentDetails"]["duration"])
        secs = sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1)))
        rows.append((pa or pub, pub, pa, secs, v["status"]["privacyStatus"], v["statistics"].get("viewCount", "0"), v["id"], v["snippet"]["title"][:60]))
for t, pub, pa, secs, priv, views, vid, title in sorted(rows):
    if t.date() >= date(2026, 12, 30):
        kind = "Short" if 0 < secs <= 180 else "long " if secs else "live?"
        print(f"{kind} {vid} {priv:8} uploaded {pub:%m-%d %H:%M} CT  publishAt {pa:%m-%d %H:%M} CT  views {views} | {title}" if pa else
              f"{kind} {vid} {priv:8} uploaded {pub:%m-%d %H:%M} CT  (no publishAt) views {views} | {title}")
