"""Read-only (Dec 27 daily run): channel numbers, Dec 26-27 uploads. Uploads nothing."""
import re
from datetime import date, datetime, timedelta, timezone

from romanfeed.publish.stats import FORMAT_LABELS, _query, analytics_client
from romanfeed.publish.youtube import client

CT = timezone(timedelta(hours=-6))
yt, yta = client(), analytics_client()
today = date.today()
print(f"read at {datetime.now(timezone.utc):%Y-%m-%d %H:%M} UTC")
st = yt.channels().list(part="statistics", mine=True).execute()["items"][0]["statistics"]
print("subscribers:", st.get("subscriberCount"), "videos:", st.get("videoCount"), "views:", st.get("viewCount"))
end = today - timedelta(days=2)
yr = _query(yta, today - timedelta(days=365), end, "estimatedMinutesWatched")
print(f"watch hours 12 months to {end}: {float(yr[0]['estimatedMinutesWatched']) / 60:,.1f}")
for r in _query(yta, today - timedelta(days=365), end, "estimatedMinutesWatched", dimensions="creatorContentType"):
    print("  ", FORMAT_LABELS.get(r["creatorContentType"], r["creatorContentType"]), f"{float(r['estimatedMinutesWatched']) / 60:,.1f}")
for r in _query(yta, date(2026, 12, 20), today, "views,subscribersGained,subscribersLost", dimensions="day", sort="day"):
    print(r["day"], "views", r["views"], "+%s -%s" % (r["subscribersGained"], r["subscribersLost"]))

pl = yt.channels().list(part="contentDetails", mine=True).execute()["items"][0]["contentDetails"]["relatedPlaylists"]["uploads"]
items, tok = [], None
for _ in range(3):
    resp = yt.playlistItems().list(part="contentDetails", playlistId=pl, maxResults=50, pageToken=tok).execute()
    items += resp.get("items", [])
    tok = resp.get("nextPageToken")
    if not tok:
        break
ids = [it["contentDetails"]["videoId"] for it in items]
rows = []
for i in range(0, len(ids), 50):
    for v in yt.videos().list(part="snippet,contentDetails,status,statistics", id=",".join(ids[i:i + 50])).execute().get("items", []):
        t = datetime.fromisoformat(v["snippet"]["publishedAt"].replace("Z", "+00:00")).astimezone(CT)
        m = re.match(r"P(?:(\d+)D)?T?(?:(\d+)H)?(?:(\d+)M)?(?:(\d+)S)?", v["contentDetails"]["duration"])
        secs = sum(int(x or 0) * k for x, k in zip(m.groups(), (86400, 3600, 60, 1)))
        rows.append((t, secs, v["status"]["privacyStatus"], v["statistics"].get("viewCount", "0"), v["snippet"]["title"][:70]))
for day in (date(2026, 12, 26), date(2026, 12, 27)):
    d = sorted(r for r in rows if r[0].date() == day)
    print(f"\n== uploads {day} CT: {sum(1 for r in d if r[1] <= 180)} Shorts, {sum(1 for r in d if r[1] > 180)} longer ==")
    for t, secs, priv, views, title in d:
        print(f"  {t:%H:%M} CT {secs}s {priv} views {views} | {title}")
