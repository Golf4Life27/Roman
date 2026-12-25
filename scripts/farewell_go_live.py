"""Read only: the elves' broadcast after its end, and every workshop video with its state."""
import sys

sys.path.insert(0, ".")
from romanfeed.config import load_config  # noqa: E402
from romanfeed.live import farewell as fw  # noqa: E402
from romanfeed.live import workshop as ws  # noqa: E402
from romanfeed.publish import youtube  # noqa: E402

cfg = load_config("config/channels/deep-space-ambient.yaml")
yt = youtube.client()
for b in fw.ours(yt):
    v = yt.videos().list(part="status,statistics,liveStreamingDetails,contentDetails", id=b["id"]).execute()["items"][0]
    print("ELVES", b["id"], b["status"]["lifeCycleStatus"], v["status"]["privacyStatus"], v["status"]["uploadStatus"],
          v["statistics"], v["liveStreamingDetails"], v["contentDetails"].get("duration"))
print(ws.report(cfg, yt))
