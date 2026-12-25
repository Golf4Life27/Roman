"""Tonight only: say why the elves' broadcast is not live, and move it to live."""
import sys
import time

sys.path.insert(0, ".")
from romanfeed.config import load_config  # noqa: E402
from romanfeed.live import farewell as fw  # noqa: E402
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
if b["status"]["lifeCycleStatus"] in ("created", "ready") and not to("live", b["id"]):
    if to("testing", b["id"]):
        for _ in range(12):
            time.sleep(5)
            if fw.ours(yt)[0]["status"]["lifeCycleStatus"] == "testing":
                break
        to("live", b["id"])
time.sleep(15)
show()
