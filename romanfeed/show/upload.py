"""Uploads finished episodes of The Stick Figure Dad Show, and nothing else.

Order of checks, all before a byte is sent: the owner's switches, the sealed
file's checksum, then the channel. The access token must belong to the exact
channel id AND name in the show file; Space Screens and every other known
channel are refused by id. Each upload carries a private marker tag, so a job
that runs twice, or a second machine, finds the episode already there.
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


def due(show: Show, now: datetime) -> list[Episode]:
    """Approved episodes whose time is near or past, oldest first."""
    if show.made_for_kids is None:
        return []
    ready = [e for e in show.episodes if e.approved and e.sha256 and e.when and e.when - now <= timedelta(days=show.days_ahead)]
    return sorted(ready, key=lambda e: e.when)


def verify_channel(yt, show: Show) -> str:
    """The channel's uploads playlist, or a stop if this is not the Dad show."""
    items = yt.channels().list(part="snippet,contentDetails", mine=True).execute().get("items") or []
    if len(items) != 1:
        raise SystemExit("this access has no single YouTube channel; nothing uploaded")
    cid, name = items[0]["id"], items[0]["snippet"]["title"].strip()
    if cid in NEVER or cid != show.channel_id or name != show.name:
        raise SystemExit(f"this access belongs to {name} ({cid}), not {show.name} ({show.channel_id}); nothing uploaded")
    return items[0]["contentDetails"]["relatedPlaylists"]["uploads"]


def uploaded(yt, playlist: str) -> dict[str, dict]:
    """marker tag -> video, for everything already on the channel, private included."""
    from googleapiclient.errors import HttpError

    out, page = {}, None
    while True:
        try:
            resp = yt.playlistItems().list(part="contentDetails", playlistId=playlist, maxResults=50, pageToken=page).execute()
        except HttpError as exc:
            if exc.resp.status == 404:   # a channel with no uploads has no uploads playlist yet
                return out
            raise
        ids = [i["contentDetails"]["videoId"] for i in resp.get("items", [])]
        if ids:
            for v in yt.videos().list(part="snippet,status", id=",".join(ids)).execute().get("items", []):
                for tag in v["snippet"].get("tags", []):
                    if tag.startswith("sfdshow-"):
                        out[tag] = v
        page = resp.get("nextPageToken")
        if not page:
            return out


def status_for(show: Show, ep: Episode, now: datetime) -> dict:
    st = {"privacyStatus": "private", "selfDeclaredMadeForKids": show.made_for_kids, "license": "youtube",
          "embeddable": True, "containsSyntheticMedia": show.ai_label}
    if show.public:
        if ep.when > now + timedelta(minutes=30):
            st["publishAt"] = ep.when.strftime("%Y-%m-%dT%H:%M:%SZ")   # YouTube makes it public itself
        else:
            st["privacyStatus"] = "public"
    return st


def body_for(show: Show, ep: Episode, words: dict, now: datetime) -> dict:
    return {"snippet": {"title": words["title"], "description": words["description"], "categoryId": show.category_id,
                        "tags": [*words.get("tags", []), ep.marker], "defaultLanguage": "en", "defaultAudioLanguage": "en"},
            "status": status_for(show, ep, now)}


def send(yt, film: Path, cover: Path, body: dict, show: Show) -> str:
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
    try:
        set_thumbnail(yt, vid, cover)
    except Exception as exc:  # the film is up; a missing cover can be set later
        log.warning("cover not set on %s: %s", vid, exc)
    return vid


def release(yt, show: Show, ep: Episode, video: dict, now: datetime) -> bool:
    """Give a private upload its public time once the owner's switch is on."""
    st = video["status"]
    if not show.public or not ep.approved or st["privacyStatus"] != "private":
        return False
    want = status_for(show, ep, now)
    if st.get("publishAt") and want.get("publishAt") == st["publishAt"].replace(".000Z", "Z"):
        return False
    yt.videos().update(part="status", body={"id": video["id"], "status": want}).execute()
    return True


def run(show: Show, yt, fetch, now: datetime, *, limit: int = 1) -> list[str]:
    """fetch(ep) -> (film, cover, words). One new upload a run, so a mistake is one video."""
    lines = []
    if show.made_for_kids is None:
        return ["waiting: the made-for-kids question is not answered, so nothing is uploaded"]
    there = uploaded(yt, verify_channel(yt, show))
    for ep in show.episodes:
        if ep.marker in there and ep.when and release(yt, show, ep, there[ep.marker], now):
            lines.append(f"{ep.id}: set to go public at {ep.publish_at}")
    new = [e for e in due(show, now) if e.marker not in there][:limit]
    for ep in new:
        film, cover, words = fetch(ep)
        body = body_for(show, ep, words, now)
        vid = send(yt, film, cover, body, show)
        how = body["status"].get("publishAt") or body["status"]["privacyStatus"]
        lines.append(f"{ep.id}: uploaded https://youtu.be/{vid} ({how})")
    return lines or ["nothing due"]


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
