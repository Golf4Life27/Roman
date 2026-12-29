"""Uploads finished episodes of The Stick Figure Dad Show, and nothing else.

Order of checks, all before a byte is sent: the owner's switches, the sealed
file's checksum, then the channel. The access token must belong to the exact
channel id AND name in the show file; Space Screens and every other known
channel are refused by id. Each upload carries a private marker tag, so a job
that runs twice, or a second machine, finds the episode already there.

An episode is uploaded once, ahead of its public time, and never touched again:
too close to that time or after it nothing goes up, and what the owner changes
by hand on the channel (hidden, deleted, moved to another time) stays changed.
"""
from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta, timezone
from pathlib import Path

import yaml

log = logging.getLogger(__name__)

# Space Screens, Deep Blue Screens, Night Flight Screens.
NEVER = {"UCUlw1snmaUDAKL965drudgQ", "UCUh3n-A6a9nd5LimxB44OZw", "UCM_tNacYcoVwZ5HBCuwjkSA"}

# An episode this close to its public time, or past it, is not uploaded.
LEAD = timedelta(minutes=30)
# A missed episode fails the job for this long after its time, then is left alone.
MISSED_FAILS = timedelta(days=2)


class Missed(SystemExit):
    """An approved episode never went up and its public time is gone."""


@dataclass
class Episode:
    id: str
    sha256: str = ""
    publish_at: str = ""
    approved: bool = False

    @property
    def when(self) -> datetime | None:
        if not self.publish_at:
            return None
        at = datetime.fromisoformat(str(self.publish_at).replace("Z", "+00:00"))
        if at.tzinfo is None:
            raise ValueError(f"{self.id}: publish_at needs a time zone, e.g. 2027-01-05T21:00:00Z")
        return at.astimezone(timezone.utc)

    @property
    def marker(self) -> str:
        return f"sfdshow-{self.id}"


@dataclass
class Show:
    slug: str
    name: str
    channel_id: str
    made_for_kids: bool | None
    public: bool
    ai_label: bool
    category_id: str
    days_ahead: int
    episodes: list[Episode] = field(default_factory=list)


def load_show(path: str | Path) -> Show:
    raw = yaml.safe_load(Path(path).read_text())
    ch = raw["channel"]
    mfk = raw.get("made_for_kids")
    if mfk not in (True, False, None) or not isinstance(raw.get("public", False), bool):
        raise ValueError("made_for_kids must be true, false or null; public must be true or false")
    eps = [Episode(**e) for e in raw.get("episodes") or []]
    if len({e.id for e in eps}) != len(eps):
        raise ValueError("two episodes share an id")
    for e in eps:
        e.when
    if ch["id"] in NEVER:
        raise ValueError("the show file names another channel's id")
    return Show(ch["slug"], ch["name"], ch["id"], mfk, raw.get("public", False), bool(raw.get("ai_label", False)),
                str(raw.get("category_id", "1")), int(raw.get("upload_days_ahead", 5)), eps)


def approved(show: Show) -> list[Episode]:
    """Episodes the owner has cleared, earliest public time first."""
    if show.made_for_kids is None:
        return []
    return sorted((e for e in show.episodes if e.approved and e.sha256 and e.when), key=lambda e: e.when)


def due(show: Show, now: datetime) -> list[Episode]:
    """Approved episodes to upload now: the public time is near but at least LEAD away."""
    return [e for e in approved(show) if LEAD <= e.when - now <= timedelta(days=show.days_ahead)]


def late(show: Show, now: datetime) -> list[Episode]:
    """Approved episodes whose public time is too close or lately gone."""
    return [e for e in approved(show) if -MISSED_FAILS < e.when - now < LEAD]


def verify_channel(yt, show: Show) -> str:
    """The channel's uploads playlist, or a stop if this is not the Dad show."""
    items = yt.channels().list(part="snippet,contentDetails", mine=True).execute().get("items") or []
    if len(items) != 1:
        raise SystemExit("this access has no single YouTube channel; nothing uploaded")
    cid, name = items[0]["id"], items[0]["snippet"]["title"].strip()
    if cid in NEVER or cid != show.channel_id or name != show.name:
        raise SystemExit(f"this access belongs to {name} ({cid}), not {show.name} ({show.channel_id}); nothing uploaded")
    return items[0]["contentDetails"]["relatedPlaylists"]["uploads"]


def _tagged(yt, ids: list[str], out: dict[str, str]) -> None:
    if ids:
        for v in yt.videos().list(part="snippet", id=",".join(ids)).execute().get("items", []):
            for tag in v["snippet"].get("tags", []):
                if tag.startswith("sfdshow-"):
                    out[tag] = v["id"]


def uploaded(yt, playlist: str) -> dict[str, str]:
    """marker tag -> video id, from the channel's uploads list, private included.

    That list can leave videos out, and a channel with no uploads has none at
    all (404). So a missing episode here proves nothing: run() also asks
    searched() and the job's own record before it sends one."""
    from googleapiclient.errors import HttpError

    out, page = {}, None
    while True:
        try:
            resp = yt.playlistItems().list(part="contentDetails", playlistId=playlist, maxResults=50, pageToken=page).execute()
        except HttpError as exc:
            if exc.resp.status == 404 and page is None:
                return out
            raise
        _tagged(yt, [i["contentDetails"]["videoId"] for i in resp.get("items", [])], out)
        page = resp.get("nextPageToken")
        if not page:
            return out


def searched(yt) -> dict[str, str]:
    """The same from a second place, YouTube's search of the owner's own videos.
    Any error stops the run. Costs 100 quota units a page, so only before a send."""
    out, page = {}, None
    while True:
        resp = yt.search().list(part="snippet", forMine=True, type="video", maxResults=50, pageToken=page).execute()
        if "items" not in resp:
            raise SystemExit("YouTube did not say what is already on the channel; nothing uploaded")
        _tagged(yt, [i["id"]["videoId"] for i in resp["items"]], out)
        page = resp.get("nextPageToken")
        if not page:
            return out


def read_record(path: Path | None) -> dict[str, str]:
    """marker tag -> video id for every upload this job has made."""
    return json.loads(path.read_text()) if path and path.exists() else {}


def status_for(show: Show, ep: Episode) -> dict:
    """Always private. With the owner's public switch on, YouTube makes it public itself at its time."""
    st = {"privacyStatus": "private", "selfDeclaredMadeForKids": show.made_for_kids, "license": "youtube",
          "embeddable": True, "containsSyntheticMedia": show.ai_label}
    if show.public:
        st["publishAt"] = ep.when.strftime("%Y-%m-%dT%H:%M:%SZ")
    return st


def body_for(show: Show, ep: Episode, words: dict) -> dict:
    return {"snippet": {"title": words["title"], "description": words["description"], "categoryId": show.category_id,
                        "tags": [*words.get("tags", []), ep.marker], "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": status_for(show, ep)}


def send(yt, film: Path, cover: Path, body: dict, show: Show, remember=lambda vid: None) -> str:
    from googleapiclient.http import MediaFileUpload

    from romanfeed.publish.youtube import set_thumbnail

    req = yt.videos().insert(part="snippet,status", body=body, notifySubscribers=False,
                             media_body=MediaFileUpload(str(film), chunksize=8 * 1024 * 1024, resumable=True, mimetype="video/mp4"))
    resp = None
    while resp is None:
        _, resp = req.next_chunk()
    vid, got = resp["id"], (resp.get("snippet") or {}).get("channelId", "")
    if got != show.channel_id:
        raise SystemExit(f"upload {vid} answered from channel {got}, expected {show.channel_id}; stopping")
    remember(vid)
    try:
        set_thumbnail(yt, vid, cover)
    except Exception as exc:  # the film is up; a missing cover can be set later
        log.warning("cover not set on %s: %s", vid, exc)
    return vid


def run(show: Show, yt, fetch, now: datetime, *, limit: int = 1, record: Path | None = None, say=lambda line: None) -> list[str]:
    """fetch(ep) -> (film, cover, words). One new upload a run, so a mistake is one video.

    `record` is the job's own list of what it has uploaded, kept between runs.
    `say` gets each line as it happens. Raises Missed, after everything else is
    done, when an approved episode never went up and its time is gone."""
    lines = []

    def tell(line: str) -> None:
        lines.append(line)
        say(line)

    if show.made_for_kids is None:
        tell("waiting: the made-for-kids question is not answered, so nothing is uploaded")
        return lines
    playlist = verify_channel(yt, show)
    done = read_record(record)
    there = {**uploaded(yt, playlist), **done}
    new = [e for e in due(show, now) if e.marker not in there]
    gone = [e for e in late(show, now) if e.marker not in there]
    if new or gone:
        there.update(searched(yt))
    for ep in [e for e in new if e.marker not in there][:limit]:
        film, cover, words = fetch(ep)
        body = body_for(show, ep, words)
        vid = send(yt, film, cover, body, show, lambda v: _remember(record, done, ep, v))
        tell(f"{ep.id}: uploaded https://youtu.be/{vid} ({body['status'].get('publishAt') or 'private'})")
    missed = [f"{e.id}: not uploaded, its public time {e.publish_at} is under 30 minutes away or past; "
              "set a new publish_at to air it" for e in gone if e.marker not in there]
    for line in missed:
        tell(line)
    if missed:
        raise Missed("; ".join(missed))
    if not lines:
        tell("nothing due")
    return lines


def read_back(yt, show: Show, words_for, now: datetime, record: Path | None = None) -> list[str]:
    """What YouTube itself shows for each approved episode near its time. Reads only.

    words_for(ep) -> the approved title and description, to compare; the line
    says same or differs and never prints them, since the log is public."""
    playlist = verify_channel(yt, show)
    ids = set(read_record(record).values())
    for part, call in (("contentDetails", lambda page: yt.playlistItems().list(part="contentDetails", playlistId=playlist, maxResults=50, pageToken=page)),
                       ("id", lambda page: yt.search().list(part="snippet", forMine=True, type="video", maxResults=50, pageToken=page))):
        ids |= _ids(call, part)
    ids, vids = sorted(ids), []
    for i in range(0, len(ids), 50):
        vids += yt.videos().list(part="snippet,status,contentDetails", id=",".join(ids[i:i + 50])).execute().get("items", [])
    lines = []
    for ep in approved(show):
        if not -timedelta(days=2) < ep.when - now <= timedelta(days=show.days_ahead):
            continue
        copies = [v for v in vids if ep.marker in v["snippet"].get("tags", [])]
        if not copies:
            lines.append(f"{ep.id}: not on the channel")
        for v in copies:
            sn, st, words = v["snippet"], v.get("status", {}), words_for(ep)
            same = lambda key: "same" if sn.get(key, "").strip() == words[key].strip() else "differs"
            lines.append(f"{ep.id}: https://youtu.be/{v['id']} on {sn.get('channelTitle', '?')} ({sn.get('channelId', '?')}); "
                         f"{st.get('privacyStatus')}, public at {st.get('publishAt', 'no set time')}, planned {ep.publish_at}; "
                         f"made for kids: {st.get('madeForKids')}; {st.get('uploadStatus')}; title {same('title')}, "
                         f"description {same('description')}; own cover: {v.get('contentDetails', {}).get('hasCustomThumbnail')}; "
                         f"copies: {len(copies)}")
    return lines or ["no episode near its time"]


def _ids(call, part: str) -> set[str]:
    """Video ids from a paged list. A channel with no uploads list yet answers 404: none."""
    from googleapiclient.errors import HttpError

    out, page = set(), None
    while True:
        try:
            resp = call(page).execute()
        except HttpError as exc:
            if exc.resp.status == 404 and page is None and part == "contentDetails":
                return out
            raise
        out |= {i[part]["videoId"] for i in resp.get("items", [])}
        page = resp.get("nextPageToken")
        if not page:
            return out


def _remember(record: Path | None, done: dict[str, str], ep: Episode, vid: str) -> None:
    if record:
        done[ep.marker] = vid
        record.parent.mkdir(parents=True, exist_ok=True)
        record.write_text(json.dumps(done))


def check_sum(blob: bytes, ep: Episode) -> None:
    got = hashlib.sha256(blob).hexdigest()
    if got != ep.sha256:
        raise SystemExit(f"{ep.id}: the sealed file is not the one that was approved")


def client(token_file: Path):
    from google.auth.transport.requests import Request
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build

    creds = Credentials.from_authorized_user_info(json.loads(token_file.read_text()))
    if not creds.valid:
        creds.refresh(Request())
    return build("youtube", "v3", credentials=creds, cache_discovery=False)
