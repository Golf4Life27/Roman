"""The one-night farewell stream (romanfeed/live/farewell.py)."""
from __future__ import annotations

import types
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest

from romanfeed import shorts as shorts_mod
from romanfeed.config import load_config
from romanfeed.live import always, run, schedule
from romanfeed.live import farewell as fw
from romanfeed.live import workshop as ws
from romanfeed.workshop import shorts as kids

CT = ZoneInfo("America/Chicago")
ROOT = Path(__file__).resolve().parents[1]
AT = lambda d, h, m=0: datetime(2026, 12, d, h, m, tzinfo=CT)  # noqa: E731


@pytest.fixture
def cfg():
    return load_config(ROOT / "config/channels/deep-space-ambient.yaml")


class _Call:
    def __init__(self, r=None):
        self.r = r

    def execute(self):
        return self.r


class YT:
    def __init__(self, casts=(), vids=None, active=False):
        self.casts, self.vids, self.active, self.calls = list(casts), vids or {}, active, []

    def _f(self, name, r):
        return lambda **kw: self.calls.append((name, kw)) or _Call(r(kw) if callable(r) else r)

    def liveStreams(self):
        s = {"id": "sid", "status": {"streamStatus": "active" if self.active else "inactive"},
             "cdn": {"ingestionInfo": {"streamName": "k"}}}
        return types.SimpleNamespace(list=self._f("streams", {"items": [s]}))

    def liveBroadcasts(self):
        return types.SimpleNamespace(**{n: self._f(n, r) for n, r in (
            ("list", {"items": self.casts}), ("insert", {"id": "new"}), ("bind", {}), ("delete", {}),
            ("transition", {}), ("update", {}))})

    def videos(self):
        return types.SimpleNamespace(update=self._f("update", {}), list=self._f("videos", lambda kw: {
            "items": [{"id": i, "status": dict(self.vids[i])} for i in kw["id"].split(",") if i in self.vids]}))

    def thumbnails(self):
        return types.SimpleNamespace(set=self._f("thumb", {}))

    def did(self, name):
        return [kw for n, kw in self.calls if n == name]


def _b(state, bid="f1", desc=fw.DESCRIPTION):
    return {"id": bid, "snippet": {"title": fw.TITLE, "description": desc,
                                   "scheduledStartTime": "2026-12-25T03:00:00Z"},
            "status": {"lifeCycleStatus": state}}


def test_one_night_from_seven_to_seven(cfg):
    assert fw.window(cfg) == (AT(24, 19), AT(25, 7)) and fw.handoff(cfg) == AT(24, 21, 3)
    assert fw.on_now(cfg, AT(24, 21)) and fw.on_now(cfg, AT(25, 3))
    for t in (AT(24, 18), AT(25, 7), AT(25, 21), AT(23, 21)):
        assert not fw.on_now(cfg, t)


def test_the_workshop_stays_off_and_the_shorts_stay_at_full_count(cfg):
    assert ws.settings(cfg) is None and not cfg.live.workshop.enabled and cfg.live.workshop.unlist_when_off
    for d in (24, 25, 26):
        now = AT(d, 12)
        assert ws.sessions(cfg, now, now + timedelta(days=1)) == [] and kids.reserved(cfg, now) == 0
        assert shorts_mod.daily_target(cfg.shorts, now, reserved=kids.reserved(cfg, now)) == \
            shorts_mod.daily_target(cfg.shorts, now)


def test_no_other_job_takes_it_for_its_own(cfg):
    b = _b("live")
    assert not ws.is_ours(b) and not schedule.ours(fw.TITLE, fw.DESCRIPTION)
    assert not fw.DESCRIPTION.startswith(ws.SHORT_MARK)
    assert len(fw.TITLE) <= 100


def test_no_brand_words_anywhere(cfg):
    words = " ".join([fw.TITLE, fw.DESCRIPTION, *fw.TAGS]).lower()
    assert "shelf" not in words and "shelves" not in words and "elf on" not in words


def test_makes_one_public_broadcast_for_kids(cfg, tmp_path):
    yt = YT()
    out = fw.ensure(cfg, yt, "k", AT(24, 18), tmp_path)
    (ins,) = yt.did("insert")
    assert ins["body"]["status"] == {"privacyStatus": "public", "selfDeclaredMadeForKids": True}
    assert ins["body"]["snippet"]["scheduledStartTime"] == "2026-12-25T01:00:00Z"
    assert ins["body"]["contentDetails"]["enableAutoStart"] and not ins["body"]["contentDetails"]["enableAutoStop"]
    assert yt.did("bind")[0]["streamId"] == "sid" and "created" in out[0]


def test_leaves_the_one_it_has_and_helps_it_live(cfg, tmp_path):
    yt = YT([_b("ready"), _b("live", "santa", ws.MARK)], active=True)
    fw.ensure(cfg, yt, "k", AT(24, 18), tmp_path)
    assert not yt.did("insert") and not yt.did("transition")
    fw.ensure(cfg, yt, "k", AT(24, 21, 10), tmp_path)
    assert [t["id"] for t in yt.did("transition")] == ["f1"]
    ended = YT([_b("complete")])
    fw.ensure(cfg, ended, "k", AT(25, 1), tmp_path)
    assert not ended.did("insert") and not ended.did("update")           # stopped by hand: stays stopped


def test_unlists_only_itself_and_only_after_the_end(cfg, tmp_path):
    vids = {"f1": {"privacyStatus": "public", "selfDeclaredMadeForKids": True, "embeddable": True}}
    live = YT([_b("live")], vids, active=True)
    fw.ensure(cfg, live, "k", AT(25, 5, 13), tmp_path)
    assert not live.did("update")
    yt = YT([_b("complete"), _b("complete", "santa", ws.MARK)], vids)
    fw.ensure(cfg, yt, "k", AT(25, 8, 13), tmp_path)
    assert [u["body"] for u in yt.did("update")] == [
        {"id": "f1", "status": {"privacyStatus": "unlisted", "selfDeclaredMadeForKids": True, "embeddable": True}}]
    assert not yt.did("delete") and not yt.did("insert")
    done = YT([_b("complete")], {"f1": {"privacyStatus": "unlisted"}})
    fw.ensure(cfg, done, "k", AT(26, 8), tmp_path)
    assert not done.did("update")
    assert fw.ensure(cfg, YT(), "k", datetime(2027, 1, 5, tzinfo=CT), tmp_path) == []


def test_the_workshop_wind_down_never_unlists_it(cfg):
    yt = YT([_b("live")], {"f1": {"privacyStatus": "public"}})
    yt.channels = lambda: types.SimpleNamespace(list=lambda **kw: _Call({"items": []}))
    ws.wind_down(cfg, yt)
    assert not yt.did("update")


def test_streams_to_the_end_and_waits_for_a_late_reel(cfg, tmp_path, monkeypatch):
    monkeypatch.setenv("YOUTUBE_STREAM_KEY", "k")
    tries, got = [], {}

    def fetch(cfg, lib):
        tries.append(1)
        if len(tries) < 3:
            raise OSError("404")
        return tmp_path / "r.mp4", tmp_path / "m.m4a"
    monkeypatch.setattr(fw, "fetch", fetch)
    slept = []
    monkeypatch.setattr(fw, "_sleep", slept.append)
    monkeypatch.setattr(always, "stream_forever", lambda make, s, **kw: got.update(s=s, cmd=make(s)) or 0)
    assert fw.stream(cfg, tmp_path, clock=lambda: AT(24, 21, 1)) == 0
    assert got["s"] == 10 * 3600 - 60 and len(tries) == 3 and "copy" in got["cmd"]
    assert slept[-1] == 123                                                # 21:03 and 3 s: after the GitHub job stops


def test_live_start_runs_it_without_touching_the_cozy_process(cfg, tmp_path, monkeypatch):
    class Now(datetime):
        t = AT(24, 21)

        @classmethod
        def now(cls, tz=None):
            return cls.t
    monkeypatch.setattr(run, "datetime", Now)
    monkeypatch.setattr(run.signal, "signal", lambda *a: None)
    monkeypatch.setattr(ws, "nudge", lambda *a: pytest.fail("touched the 24/7 process"))
    monkeypatch.setattr(fw, "stream", lambda cfg, lib: 0)
    assert run.cmd_start(cfg, tmp_path) == 0
    monkeypatch.setattr(ws, "nudge", lambda *a: "off")
    monkeypatch.setattr(fw, "stream", lambda cfg, lib: pytest.fail("streamed on another night"))
    Now.t = AT(25, 21)
    assert run.cmd_start(cfg, tmp_path) == 0                              # the nightly stream is paused
    off = replace(cfg.live.farewell, enabled=False)
    cfg.live.farewell = off
    Now.t = AT(24, 21)
    assert run.cmd_start(cfg, tmp_path) == 0


def _early(cfg, tmp_path, monkeypatch, yt, start=AT(24, 19, 10)):
    clock, runs = {"t": start}, []
    monkeypatch.setenv("YOUTUBE_STREAM_KEY", "k")
    monkeypatch.setattr(fw, "fetch", lambda c, w: (tmp_path / "r", tmp_path / "m"))
    monkeypatch.setattr(fw.threading, "Thread", lambda **kw: types.SimpleNamespace(start=lambda: None))

    def tick(s):
        clock["t"] += timedelta(seconds=s)

    def forever(make, s, **kw):
        runs.append((clock["t"], s, make(s)[-1]))
        tick(s)
        return 0
    monkeypatch.setattr(fw, "_sleep", tick)
    monkeypatch.setattr(always, "stream_forever", forever)
    assert fw.early(cfg, yt, tmp_path, clock=lambda: clock["t"]) == 0
    return runs


def test_the_early_job_stops_at_the_handoff_when_the_server_is_there(cfg, tmp_path, monkeypatch):
    runs = _early(cfg, tmp_path, monkeypatch, YT([_b("ready")], active=True))
    assert [(r[0] + timedelta(seconds=r[1])) for r in runs] == [AT(24, 21, 3)]
    assert runs[0][2].startswith("rtmps://")
    assert _early(cfg, tmp_path, monkeypatch, YT(), start=AT(24, 21)) == []       # too late: the server has it


def test_the_early_job_goes_on_when_the_server_does_not_come(cfg, tmp_path, monkeypatch):
    runs = _early(cfg, tmp_path, monkeypatch, YT([_b("ready")], active=False))
    assert len(runs) == 2 and runs[1][0] + timedelta(seconds=runs[1][1]) == AT(25, 0, 50)


def test_auto_stop_goes_on_after_the_handoff(cfg, tmp_path):
    b = _b("live") | {"contentDetails": {"enableAutoStop": False, "enableDvr": True}}
    yt = YT([b], active=True)
    fw.ensure(cfg, yt, "k", AT(24, 21, 5), tmp_path)
    assert not yt.did("update")
    fw.ensure(cfg, yt, "k", AT(24, 21, 20), tmp_path)
    assert yt.did("update")[0]["body"]["contentDetails"] == {"enableAutoStop": True, "enableDvr": True}
