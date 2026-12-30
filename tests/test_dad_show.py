import hashlib
import json
from datetime import datetime, timedelta, timezone

import pytest

pytest.importorskip("cryptography")

from romanfeed.config import load_config
from romanfeed.show import bundle, upload

NOW = datetime(2027, 1, 4, 14, 20, tzinfo=timezone.utc)
DAD = "UCdf7tzEpczpr9OoMrG8OHTg"
SPACE = "UCUlw1snmaUDAKL965drudgQ"


def show(**kw):
    base = dict(slug="stick-figure-dad", name="The Stick Figure Dad Show", channel_id=DAD, made_for_kids=True, public=True,
                ai_label=False, category_id="1", days_ahead=5,
                episodes=[upload.Episode("ep01", "x", "2027-01-05T21:00:00Z", True), upload.Episode("ep02", "y", "2027-01-08T21:00:00Z", True)])
    return upload.Show(**{**base, **kw})


class Call:
    def __init__(self, value): self.value = value
    def execute(self): return self.value
    def next_chunk(self): return None, self.value


class YT:
    """Records what would reach YouTube. `listed`: what the uploads list shows
    (default everything; an HTTP status = that error). `found`: the same for search."""
    def __init__(self, cid=DAD, name="The Stick Figure Dad Show", videos=(), answer=None, listed=None, found=None):
        self.cid, self.name, self.vids, self.sent, self.updated, self.answer = cid, name, list(videos), [], [], answer or cid
        self.listed, self.found = listed, found
    def shown(self, what):
        if isinstance(what, int):
            from googleapiclient.errors import HttpError
            raise HttpError(type("R", (dict,), {"status": what, "reason": "x"})(), b"{}")
        return self.vids if what is None else what
    def search(self): return _Search(self)
    def channels(self): return self
    def playlistItems(self): return _Items(self)
    def videos(self): return _Videos(self)
    def thumbnails(self): return self
    def set(self, **kw): return Call({})
    def list(self, **kw):
        assert kw.get("mine") is True
        return Call({"items": [{"id": self.cid, "snippet": {"title": self.name}, "contentDetails": {"relatedPlaylists": {"uploads": "UU"}}}]})


class _Items:
    def __init__(self, yt): self.yt = yt
    def list(self, **kw): return Call({"items": [{"contentDetails": {"videoId": v["id"]}} for v in self.yt.shown(self.yt.listed)]})


class _Search:
    def __init__(self, yt): self.yt = yt
    def list(self, **kw):
        assert kw["forMine"] is True and kw["type"] == "video"
        return Call({"items": [{"id": {"videoId": v["id"]}} for v in self.yt.shown(self.yt.found)]})


class _Videos:
    def __init__(self, yt): self.yt = yt
    def list(self, **kw): return Call({"items": [v for v in self.yt.vids if v["id"] in kw["id"].split(",")]})
    def insert(self, **kw):
        self.yt.sent.append(kw["body"])
        return Call({"id": "new", "snippet": {"channelId": self.yt.answer}})
    def update(self, **kw):
        self.yt.updated.append(kw["body"])
        return Call({})


@pytest.fixture
def fetch(tmp_path):
    pytest.importorskip("googleapiclient")
    (tmp_path / "f.mp4").write_bytes(b"film"); (tmp_path / "c.jpg").write_bytes(b"jpg")
    return lambda ep: (tmp_path / "f.mp4", tmp_path / "c.jpg", {"title": "T", "description": "D", "tags": ["a"]})


def test_shipped_file_starts_with_every_switch_off_and_matches_the_channel_config():
    s = upload.load_show("config/shows/stick-figure-dad.yaml")
    cfg = load_config("config/channels/stick-figure-dad.yaml")
    assert (cfg.channel.name, cfg.channel.channel_id, cfg.channel.slug) == (s.name, s.channel_id, s.slug)
    assert s.channel_id not in upload.NEVER


def test_unanswered_kids_question_stops_everything(fetch):
    yt = YT()
    assert "not answered" in upload.run(show(made_for_kids=None), yt, fetch, NOW)[0]
    assert not yt.sent


@pytest.mark.parametrize("cid,name", [(SPACE, "Space Screens"), ("UCother", "KeyLedger Templates"),
                                      ("UCother", "The Stick Figure Dad Show"), (DAD, "Something else")])
def test_any_other_channel_is_refused_before_upload(fetch, cid, name):
    yt = YT(cid, name)
    with pytest.raises(SystemExit, match="nothing uploaded"):
        upload.run(show(), yt, fetch, NOW)
    assert not yt.sent and not yt.updated


def test_uploads_one_episode_private_with_its_public_time(fetch):
    yt = YT()
    upload.run(show(), yt, fetch, NOW)
    assert len(yt.sent) == 1
    st = yt.sent[0]["status"]
    assert st["privacyStatus"] == "private" and st["publishAt"] == "2027-01-05T21:00:00Z" and st["selfDeclaredMadeForKids"] is True
    assert "sfdshow-ep01" in yt.sent[0]["snippet"]["tags"]


def test_public_switch_off_keeps_it_private(fetch):
    yt = YT()
    upload.run(show(public=False), yt, fetch, NOW)
    assert yt.sent[0]["status"]["privacyStatus"] == "private" and "publishAt" not in yt.sent[0]["status"]


def test_unapproved_or_far_off_episodes_wait(fetch):
    s = show(episodes=[upload.Episode("ep01", "x", "2027-01-05T21:00:00Z", False), upload.Episode("ep02", "y", "2027-02-05T21:00:00Z", True)])
    yt = YT()
    assert upload.run(s, yt, fetch, NOW) == ["nothing due"] and not yt.sent


AIR = datetime(2027, 1, 5, 21, 0, tzinfo=timezone.utc)


def one(): return show(episodes=show().episodes[:1])


def video(**status): return {"id": "v1", "snippet": {"tags": ["sfdshow-ep01"]}, "status": status}


@pytest.mark.parametrize("status", [
    {"privacyStatus": "private", "publishAt": "2027-01-05T21:00:00Z"}, {"privacyStatus": "public"}, {"privacyStatus": "unlisted"},
    {"privacyStatus": "private"},                                         # hidden by hand
    {"privacyStatus": "private", "publishAt": "2027-01-09T21:00:00Z"}])   # moved by hand
@pytest.mark.parametrize("now", [NOW, AIR - timedelta(minutes=5), AIR + timedelta(hours=17), AIR + timedelta(days=30)])
def test_an_episode_on_the_channel_is_never_sent_again_or_changed(fetch, status, now):
    yt = YT(videos=[video(**status)])
    assert upload.run(one(), yt, fetch, now) == ["nothing due"]
    assert not yt.sent and not yt.updated


@pytest.mark.parametrize("ahead,goes", [(31, True), (30, True), (29, False), (0, False), (-60, False), (-60 * 47, False)])
def test_nothing_goes_up_near_or_after_its_public_time(fetch, ahead, goes):
    yt, now = YT(), AIR - timedelta(minutes=ahead)
    if goes:
        upload.run(one(), yt, fetch, now)
        assert yt.sent[0]["status"]["privacyStatus"] == "private" and yt.sent[0]["status"]["publishAt"] == "2027-01-05T21:00:00Z"
    else:
        with pytest.raises(upload.Missed, match="ep01: not uploaded.*2027-01-05T21:00:00Z"):
            upload.run(one(), yt, fetch, now)
        assert not yt.sent and not yt.updated


def test_a_missed_episode_does_not_hold_up_the_next_one(fetch):
    yt, said = YT(), []
    with pytest.raises(upload.Missed, match="ep01"):
        upload.run(show(), yt, fetch, AIR + timedelta(hours=1), say=said.append)
    assert [b["status"]["publishAt"] for b in yt.sent] == ["2027-01-08T21:00:00Z"] and len(said) == 2


def test_long_past_episodes_are_left_alone(fetch):
    yt = YT(found=403)   # and cost no search
    assert upload.run(one(), yt, fetch, AIR + timedelta(days=3)) == ["nothing due"] and not yt.sent


def test_the_record_stops_a_second_copy_when_youtube_shows_nothing(fetch, tmp_path):
    rec = tmp_path / "record/uploaded.json"
    upload.run(one(), YT(), fetch, NOW, record=rec)
    assert json.loads(rec.read_text()) == {"sfdshow-ep01": "new"}
    for now in (NOW, AIR - timedelta(minutes=5), AIR + timedelta(hours=17)):   # deleted by hand reads the same
        for listed in ([], 404):
            yt = YT(listed=listed)
            assert upload.run(one(), yt, fetch, now, record=rec) == ["nothing due"] and not yt.sent


@pytest.mark.parametrize("listed", [[], 404])
def test_a_film_missing_from_the_uploads_list_is_found_by_search(fetch, listed):
    yt = YT(videos=[video(privacyStatus="private")], listed=listed)
    assert upload.run(one(), yt, fetch, NOW) == ["nothing due"] and not yt.sent


def test_a_channel_with_no_uploads_list_yet_takes_its_first_film_once_search_agrees(fetch):
    yt = YT(listed=404)
    upload.run(one(), yt, fetch, NOW)
    assert len(yt.sent) == 1


@pytest.mark.parametrize("kw", [{"listed": 403}, {"listed": 500}, {"listed": 404, "found": 403}, {"found": 404}, {"found": 500}])
def test_an_unreadable_channel_stops_the_run(fetch, kw):
    from googleapiclient.errors import HttpError
    yt = YT(**kw)
    with pytest.raises(HttpError):
        upload.run(one(), yt, fetch, NOW)
    assert not yt.sent


def test_read_back_reports_what_youtube_shows_and_changes_nothing():
    pytest.importorskip("googleapiclient")   # an optional install, like the uploads above
    v = {"id": "v1", "snippet": {"tags": ["sfdshow-ep01"], "title": "T", "description": "other", "channelId": DAD, "channelTitle": "Dad"},
         "status": {"privacyStatus": "private", "publishAt": "2027-01-05T21:00:00Z", "madeForKids": True, "uploadStatus": "processed"},
         "contentDetails": {"hasCustomThumbnail": True}}
    words = lambda ep: {"title": "T", "description": "D"}
    yt = YT(videos=[v, {**v, "id": "v2"}])
    a, b = upload.read_back(yt, one(), words, NOW)
    assert "private, public at 2027-01-05T21:00:00Z" in a and "title same, description differs" in a and "copies: 2" in a and "own cover: True" in a
    assert upload.read_back(YT(listed=404), one(), words, NOW) == ["ep01: not on the channel"]
    assert upload.read_back(YT(), one(), words, AIR + timedelta(days=9)) == ["no episode near its time"]
    assert not yt.sent and not yt.updated
    with pytest.raises(SystemExit):
        upload.read_back(YT(SPACE, "Space Screens"), one(), words, NOW)


def test_answer_from_another_channel_stops_the_run(fetch):
    with pytest.raises(SystemExit, match="stopping"):
        upload.run(show(), YT(answer=SPACE), fetch, NOW)


def test_seal_opens_only_with_the_right_secret(tmp_path):
    f = tmp_path / "ep"; f.mkdir()
    (f / "film.mp4").write_bytes(b"film" * 1000); (f / "cover.jpg").write_bytes(b"c")
    (f / "episode.json").write_text(json.dumps({"title": "Hat", "description": "d", "tags": ["x"]}))
    blob = bundle.seal(f, bundle.public_key("s3cret", "stick-figure-dad"), "stick-figure-dad")
    assert b"film" * 3 not in blob and b"Hat" not in blob
    assert bundle.open_sealed(blob, "s3cret", "stick-figure-dad", tmp_path / "o")["title"] == "Hat"
    assert (tmp_path / "o/film.mp4").read_bytes() == b"film" * 1000
    with pytest.raises(SystemExit):
        bundle.open_sealed(blob, "other", "stick-figure-dad", tmp_path / "p")
    with pytest.raises(SystemExit):
        upload.check_sum(blob + b"x", upload.Episode("ep01", hashlib.sha256(blob).hexdigest()))


def test_words_over_youtube_limits_are_refused():
    with pytest.raises(SystemExit):
        bundle.check_words({"title": "x" * 101, "description": ""})
