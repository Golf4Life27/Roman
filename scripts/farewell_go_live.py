"""Read only: do these two videos still exist, and how are they set?"""
import sys

sys.path.insert(0, ".")
from romanfeed.publish import youtube  # noqa: E402

yt = youtube.client()
for v in yt.videos().list(part="status,snippet,statistics", id="M4tOj_sIZxU,So63rERgI3w,edm5fRT3Vco").execute()["items"]:
    print("VIDEO", v["id"], v["status"]["privacyStatus"], v["status"]["uploadStatus"], v["snippet"]["title"][:60])
