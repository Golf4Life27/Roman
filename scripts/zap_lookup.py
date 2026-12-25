"""Read-only: find the Zap Facts channel and print its public About text (Dec 25)."""
import re
from romanfeed.publish.youtube import client
yt = client()
r = yt.search().list(part="snippet", q="Zap Facts", type="channel", maxResults=5).execute()
ids = [it["snippet"]["channelId"] for it in r.get("items", [])]
for it in yt.channels().list(part="snippet,statistics", id=",".join(ids)).execute().get("items", []):
    sn, st = it["snippet"], it["statistics"]
    d = sn.get("description", "")
    print("==", sn["title"], it["id"], sn.get("customUrl"), "subs", st.get("subscriberCount"), "videos", st.get("videoCount"))
    print("emails in description:", re.findall(r"[\w.+-]+@[\w-]+\.[\w.]+", d))
    print(d[:600].replace("\n", " | "))
