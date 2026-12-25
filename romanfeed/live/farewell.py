"""One night only: the elves climb down, pack up and go home with Santa.

Alex, Dec 24 2026: "Put up one last Santa themed live for the rest of the
night... make it about all the elves on shelves leaving the house for the
season". The pictures are romanfeed/farewell; this puts them on air once.

  server  the nightly service (deploy/live/romanfeed-live.timer, 21:00 local)
          pulls the latest code and runs `romanfeed live start`. On the
          farewell's night that streams the reel on the nightly key (free: the
          nightly stream is paused) until the end, then exits. The 24/7 cozy
          stream is another process on another key and is never touched.
  GitHub  ensure(), called by live/schedule.py: one public broadcast, made for
          kids, auto-start and auto-stop, made once the switch is on main. After
          the end the same job sets the recording to unlisted. Nothing is
          deleted, and no second change is needed to end it.

The workshop stays off (live.workshop.enabled false): no daily sessions, no
kids Shorts, and its old videos stay unlisted. This stream's description
carries its own MARK, so the workshop's unlisting never matches it.
"""
from __future__ import annotations

import logging
import os
import time
from datetime import date, datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

from romanfeed.config import ChannelConfig, FarewellSettings

log = logging.getLogger(__name__)

REEL = "farewell-reel.mp4"
MARK = "It is Christmas Eve, and the elves are heading home for the season."
TITLE = "The Elves Climb Down & Go Home with Santa 🎅 Christmas Eve LIVE for Kids"
DESCRIPTION = MARK + """

The house is asleep. One by one the little helpers climb down from the bookcase, the mantel and the kitchen cupboards, pack their tiny suitcases, wave goodbye and tiptoe out to Santa's sleigh. Then it is up, up and away across the moon, until next Christmas.

Three cozy houses, four elves in each, playing all night long with cheerful original music. Leave it on while the little ones hang their stockings and get ready for bed.

Animated by Space Screens with our own original characters and original music.

Merry Christmas from Space Screens!

#christmaseve #santa #elves #christmasforkids
"""
TAGS = ["christmas eve", "christmas eve live", "santa", "elves", "santa's elves", "elves going home",
        "christmas for kids", "christmas cartoon", "santa sleigh", "reindeer", "christmas live stream",
        "christmas music for kids", "bedtime christmas", "cozy christmas", "christmas animation"]
CATEGORY = "1"                         # Film & Animation
LATE_LIMIT = timedelta(minutes=30)     # this close to the end: no new broadcast
SETTLE = timedelta(minutes=5)          # after the end, auto-stop has done its work
LOOK_AFTER = timedelta(days=7)         # how long the job checks that the recording is unlisted
ASSET_RETRY_S = 20
_sleep = time.sleep


def settings(cfg: ChannelConfig) -> FarewellSettings | None:
    fw = cfg.live.farewell
    return fw if fw and fw.enabled and fw.night else None


def window(cfg: ChannelConfig) -> tuple[datetime, datetime] | None:
    fw = settings(cfg)
    if fw is None:
        return None
    if not 0 < fw.hours <= 11.5:
        raise ValueError("live.farewell.hours must stay within 11.5")
    hh, mm = (int(x) for x in cfg.live.start_local.split(":"))
    d = date.fromisoformat(fw.night)
    start = datetime(d.year, d.month, d.day, hh, mm, tzinfo=ZoneInfo(cfg.live.timezone))
    return start, start + timedelta(hours=fw.hours)


def on_now(cfg: ChannelConfig, now: datetime) -> bool:
    w = window(cfg)
    return bool(w and w[0] - timedelta(minutes=5) <= now < w[1] - timedelta(minutes=10))


# --- the server side -----------------------------------------------------------------------------------

def fetch(cfg: ChannelConfig, lib: Path) -> tuple[Path, Path]:
    from romanfeed.live import workshop

    fw = settings(cfg)
    folder = lib / "farewell"
    out = []
    for tag, name in ((fw.release_tag, REEL), (fw.music_tag, fw.music_file)):
        path = folder / name
        if not (path.exists() and path.stat().st_size > 0):
            workshop._get(workshop.release_url(cfg.cozy.repo, tag, name), path)
        out.append(path)
    return out[0], out[1]


def stream(cfg: ChannelConfig, lib: Path, *, clock=lambda: datetime.now(ZoneInfo("UTC"))) -> int:
    """Stream until the end of the window, then return. The reel may still be
    on its way to the release when the night starts: wait for it."""
    from romanfeed.live import always, workshop
    from romanfeed.live.run import INGEST

    fw, (_, end) = settings(cfg), window(cfg)
    key = os.environ.get(fw.key_env, "").strip()
    if not key:
        print(f"farewell: no {fw.key_env} in the environment; not streaming")
        return 2
    while True:
        try:
            reel, music = fetch(cfg, lib)
            break
        except Exception as exc:
            if (end - clock()).total_seconds() < 600:
                print("farewell: the reel never arrived; not streaming")
                return 1
            log.warning("farewell: reel or music not there yet (%s); trying again in %d s", exc, ASSET_RETRY_S)
            _sleep(ASSET_RETRY_S)
    left = int((end - clock()).total_seconds())
    print(f"farewell: streaming until {end:%a %H:%M} ({left / 3600:.1f} h)", flush=True)
    rc = always.stream_forever(lambda s: workshop.stream_command(reel, music, s, f"{INGEST}/{key}"), left,
                               secret=key, label="farewell")
    log.info("farewell: over (ffmpeg exit %d)", rc)
    return 0 if rc == 0 else 1


# --- the GitHub side -----------------------------------------------------------------------------------

def body(cfg: ChannelConfig, start: datetime) -> dict:
    from romanfeed.live import broadcast as bc

    b = bc.broadcast_body(title=TITLE, description=DESCRIPTION, start=start)
    b["status"]["selfDeclaredMadeForKids"] = bool(settings(cfg).made_for_kids)
    return b


def ours(yt) -> list[dict]:
    """The farewell's broadcast, in any state."""
    out, token = [], None
    while True:
        resp = yt.liveBroadcasts().list(part="id,snippet,status", mine=True, broadcastType="event",
                                        maxResults=50, **({"pageToken": token} if token else {})).execute()
        out += [b for b in resp.get("items", []) if MARK in b.get("snippet", {}).get("description", "")]
        token = resp.get("nextPageToken")
        if not token:
            return out


def _stream(yt, stream_id: str) -> dict:
    return (yt.liveStreams().list(part="id,status", id=stream_id).execute().get("items") or [{}])[0]


def ensure(cfg: ChannelConfig, yt, key: str, now: datetime, work: Path, *, dry_run: bool = False) -> list[str]:
    """Lines on what was done: before and during the night, one broadcast (made
    once; one that ended is not made again); after it, the recording unlisted."""
    from romanfeed.live import always, workshop
    from romanfeed.live import broadcast as bc

    w = window(cfg)
    if w is None or now >= w[1] + LOOK_AFTER or now < w[0] - timedelta(days=1):
        return []
    start, end = w
    have = ours(yt)
    if now < end:
        if have:
            b = have[0]
            state = b.get("status", {}).get("lifeCycleStatus", "?")
            line = f"farewell: {state} https://youtu.be/{b['id']}"
            feed = _stream(yt, bc.find_stream_id(yt, key, work / "farewell-stream.json"))
            if state in ("created", "ready") and now >= start and not dry_run:
                line += "; " + always.go_live(yt, b["id"], feed)
            return [f"{line}; {always.feed(feed)}"]
        if end - now < LATE_LIMIT:
            return ["farewell: too close to its end for a broadcast"]
        if dry_run:
            return [f"farewell: would create '{TITLE}' for {max(start, now):%a %H:%M}"]
        stream_id = bc.find_stream_id(yt, key, work / "farewell-stream.json")
        b = body(cfg, max(start, now + timedelta(minutes=2)))
        bid = bc.create_broadcast(yt, b)
        try:
            bc.bind(yt, bid, stream_id)
        except Exception:
            yt.liveBroadcasts().delete(id=bid).execute()
            raise
        thumb = Path(settings(cfg).thumbnail)
        notes = bc.dress(yt, bid, b["snippet"], bc.Extras(
            bc.fit_tags(TAGS), category_id=CATEGORY, thumbnail=lambda: thumb if thumb.exists() else None))
        if now >= start:
            notes.append(always.go_live(yt, bid, _stream(yt, stream_id)))
        return [f"farewell: created https://youtu.be/{bid} for {start:%a %H:%M} ({', '.join(notes)})"]
    if now < end + SETTLE:
        return ["farewell: just over; the next run unlists the recording"]
    lines = []
    vids = workshop.videos(yt, [b["id"] for b in have])
    for b in have:
        if b.get("status", {}).get("lifeCycleStatus") == "live" and not dry_run:
            bc.complete(yt, b["id"])                  # auto-stop did not fire
        v = vids.get(b["id"])
        if v and v.get("status", {}).get("privacyStatus") == "public":
            if not dry_run:
                yt.videos().update(part="status", body=workshop._status_body(v, "unlisted")).execute()
            lines.append(f"farewell: over; {'would set' if dry_run else 'set'} {b['id']} unlisted")
        else:
            lines.append(f"farewell: over; {b['id']} is not public")
    return lines
