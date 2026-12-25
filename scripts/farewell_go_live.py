"""Tonight only: say why the elves' broadcast is not live, and move it to live."""
import sys
import time

sys.path.insert(0, ".")
from romanfeed.config import load_config  # noqa: E402
from romanfeed.live import farewell as fw  # noqa: E402
from romanfeed.live import workshop as ws  # noqa: E402
from romanfeed.publish import youtube  # noqa: E402

cfg = load_config("config/channels/deep-space-ambient.yaml")
yt = youtube.client()


def say(*a):
    print("::notice::" + " ".join(str(x) for x in a), flush=True)


def show():
    b = fw.ours(yt)[0]
    cd = b["contentDetails"]
    say("status", b["status"])
    say("details", {k: v for k, v in cd.items() if k != "monitorStream"}, "monitor",
        cd.get("monitorStream", {}).get("enableMonitorStream"), "scheduled", b["snippet"].get("scheduledStartTime"))
    s = yt.liveStreams().list(part="id,status,contentDetails", id=cd["boundStreamId"]).execute()["items"][0]
    say("stream", s["status"], "same" if s["id"] == cd["boundStreamId"] else "different")
    return b


def to(state, bid):
    try:
        r = yt.liveBroadcasts().transition(broadcastStatus=state, id=bid, part="status").execute()
        say("moved to", state, r["status"]["lifeCycleStatus"])
        return True
    except Exception as exc:
        say("not", state, str(exc)[:400])
        return False


b = show()
sid = b["contentDetails"]["boundStreamId"]
# an older waiting broadcast on the same key takes the video first (auto-start)
from romanfeed.live import always  # noqa: E402

rivals = [x for x in always.bound_broadcasts(yt, sid) if x["id"] != b["id"]]
for x in rivals:
    st = x["status"]
    say("also on this key:", x["id"], st["lifeCycleStatus"], st["privacyStatus"], x["snippet"]["title"][:60],
        x["snippet"].get("scheduledStartTime"), x["snippet"].get("actualStartTime"))
    if not ws.is_ours(x):
        say("not a workshop broadcast; left alone")
        continue
    if st["lifeCycleStatus"] == "live":
        yt.liveBroadcasts().transition(broadcastStatus="complete", id=x["id"], part="status").execute()
        say("ended it (recording kept)")
    elif st["lifeCycleStatus"] in ("created", "ready"):
        yt.liveBroadcasts().bind(id=x["id"], part="id").execute()
        say("took it off the key")
if rivals:
    time.sleep(8)
for _ in range(6):
    if to("live", b["id"]):
        break
    time.sleep(10)
time.sleep(12)
show()
