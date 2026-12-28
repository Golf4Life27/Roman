"""Exact publish times: uploads whenever GitHub runs, public on the minute."""
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

import pytest

from romanfeed import shorts
from romanfeed.config import load_config
from romanfeed.publish import schedule
from romanfeed.publish.metadata import VideoMetadata
from romanfeed.publish.shorts_styles import collect
from romanfeed.publish.youtube import request_body
from romanfeed.state import Ledger

CFG = Path(__file__).resolve().parents[1] / "config/channels/deep-space-ambient.yaml"
CT = schedule.CENTRAL


def ct(day, hour, minute=0, month=12, year=2026):
    return datetime(year, month, day, hour, minute, tzinfo=CT).astimezone(timezone.utc)


@pytest.fixture
def cfg():
    return load_config(CFG)


def test_config_has_eight_slots_and_two_kept_for_fly_into(cfg):
    assert len(cfg.shorts.publish_slots) == cfg.shorts.test_per_day == 8
    assert cfg.shorts.fly_into_publish_slots == ["18:40", "20:40"]


def test_a_scheduled_upload_is_private_until_publish_at_and_others_are_unchanged():
    md = VideoMetadata(title="t", description="d", privacy="public")
    assert request_body(md)["status"]["privacyStatus"] == "public"
    assert "publishAt" not in request_body(md)["status"]
    md.publish_at = "2026-12-29T02:00:00Z"
    st = request_body(md)["status"]
    assert (st["privacyStatus"], st["publishAt"]) == ("private", "2026-12-29T02:00:00Z")
    md.privacy = "private"      # a private test video never gets a publish time
    assert "publishAt" not in request_body(md)["status"]


def test_slots_fill_in_order_and_leave_the_kept_ones(cfg):
    s, taken, now, got = cfg.shorts, set(), ct(28, 9, 30), []
    for _ in range(7):
        at = schedule.choose(s.publish_slots, taken, now, reserved=s.fly_into_publish_slots)
        taken.add(at)
        got.append(at.astimezone(CT).strftime("%H:%M"))
    # six open slots, then (nothing else within 24 hours) the first kept one
    assert got == ["10:10", "16:10", "17:10", "19:40", "21:40", "22:40", "18:40"]
    fly = schedule.choose(s.publish_slots, taken, now, reserved=s.fly_into_publish_slots, use_reserved=True)
    assert fly == ct(28, 20, 40)


def test_a_fly_into_short_waits_for_its_own_slot(cfg):
    s = cfg.shorts
    pick = lambda taken: schedule.choose(s.publish_slots, taken, ct(28, 1, 20), reserved=s.fly_into_publish_slots,
                                         use_reserved=True)
    assert pick(set()) == ct(28, 18, 40)
    assert pick({ct(28, 18, 40), ct(28, 20, 40)}) == ct(29, 18, 40)


def test_a_slot_too_close_is_skipped_and_two_full_days_give_none(cfg):
    slots = cfg.shorts.publish_slots
    assert schedule.choose(slots, set(), ct(28, 10, 0)) == ct(28, 16, 10)
    every = {at for at, _ in schedule.upcoming(slots, ct(28, 9))}
    assert len(every) == 16
    assert schedule.choose(slots, every, ct(28, 9)) is None


def test_the_daily_time_is_today_ahead_at_once_when_just_missed_else_tomorrow():
    assert schedule.daily_time("20:00", ct(28, 3, 20)) == ct(28, 20)
    assert schedule.daily_time("20:00", ct(28, 21)) is None
    assert schedule.daily_time("20:00", ct(28, 19, 50)) is None          # too close to book: at once
    assert schedule.daily_time("20:00", ct(29, 0, 30)) == ct(29, 20)     # over 4 hours late
    assert schedule.daily_time("", ct(28, 3)) is None
    assert schedule.daily_time("20:00", ct(1, 9, month=7, year=2027)).hour == 1   # summer time


def test_publish_books_a_slot_and_remembers_it(cfg, tmp_path, monkeypatch):
    sent = []
    monkeypatch.setattr(shorts, "publish", lambda path, md, mode: sent.append(md.publish_at) or (f"V{len(sent)}" if mode == "upload" else None))
    with Ledger(tmp_path / "state.db") as led:
        for kind in ("", "", "fly-into"):
            shorts._publish(cfg, led, Path("x.mp4"), VideoMetadata("t", "d", privacy="public"), mode="upload", kind=kind)
        assert len(set(sent)) == 3 and all(sent)
        assert led.publish_times("deep-space-ambient") == {f"V{i + 1}": t for i, t in enumerate(sent)}
        assert len(shorts.queued(led, "deep-space-ambient")) == 3
        fly = datetime.fromisoformat(sent[2].replace("Z", "+00:00")).astimezone(CT)
        assert fly.strftime("%H:%M") in cfg.shorts.fly_into_publish_slots
        # a dry run books nothing
        shorts._publish(cfg, led, Path("x.mp4"), VideoMetadata("t", "d", privacy="public"), mode="dry-run")
        assert len(shorts.queued(led, "deep-space-ambient")) == 3
        cfg.shorts.publish_slots = []
        shorts._publish(cfg, led, Path("x.mp4"), VideoMetadata("t", "d", privacy="public"), mode="upload")
        assert sent[-1] == ""


def test_publish_times_survive_a_ledger_merge(tmp_path):
    with Ledger(tmp_path / "a.db") as a, Ledger(tmp_path / "b.db") as b:
        a.record_publish_time("c", "V1", "2026-12-29T00:40:00Z")
        b.record_publish_time("c", "V2", "2026-12-29T02:40:00Z")
    with Ledger(tmp_path / "a.db") as a:
        a.merge_from(tmp_path / "b.db")
        assert set(a.publish_times("c")) == {"V1", "V2"}


def test_one_story_a_day_in_the_evening_of_its_window(cfg, tmp_path):
    slug = cfg.channel.slug
    with Ledger(tmp_path / "state.db") as led:
        at = shorts.next_slot(cfg, led, "story", ct(28, 13))
        assert at == ct(28, 17, 10)
        led.record_short(slug, "story:1", shorts.story_mod.STORY_PARENT, "S1")
        led.record_publish_time(slug, "S1", schedule.rfc3339(at))
        assert shorts.next_slot(cfg, led, "story", ct(28, 14)) == ct(29, 17, 10)
        # nothing after the window's last evening
        assert shorts.next_slot(cfg, led, "story", ct(2, 23, month=1, year=2027)) is None


def test_a_run_makes_a_story_only_for_today(cfg, tmp_path):
    slug = cfg.channel.slug
    with Ledger(tmp_path / "state.db") as led:
        assert shorts.story_due_now(cfg, led, ct(28, 13))
        led.record_short(slug, "story:1", shorts.story_mod.STORY_PARENT, "S1")
        led.record_publish_time(slug, "S1", schedule.rfc3339(ct(28, 17, 10)))
        # Dec 28 3:37pm: today's story is booked, so the next Short is not
        # tomorrow's story, though tomorrow's evening is free
        assert shorts.next_slot(cfg, led, "story", ct(28, 15, 37)) == ct(29, 17, 10)
        assert not shorts.story_due_now(cfg, led, ct(28, 15, 37))
        assert not shorts.story_due_now(cfg, led, ct(28, 23))
        assert shorts.story_due_now(cfg, led, ct(29, 9))


def test_a_sky_event_over_by_its_slot_is_not_shown():
    from romanfeed import sky_events as sky
    cat = sky.load()
    now = ct(3, 23, month=1, year=2027)
    ok, _ = sky.choose(cat, [], now, set())
    assert [e.id for e in ok] == ["quadrantids-2027"]
    ok, why = sky.choose(cat, [], now, set(), shown_at=ct(4, 10, 10, month=1, year=2027))
    assert ok == [] and "over" in why


def test_the_report_counts_from_the_publish_time_and_skips_waiting_shorts(tmp_path):
    now = datetime.now(timezone.utc)
    past, ahead = schedule.rfc3339(now - timedelta(hours=1)), schedule.rfc3339(now + timedelta(hours=5))

    class Exec:
        def __init__(self, r): self.r = r
        def execute(self): return self.r

    class YT:
        def videos(self): return self
        def list(self, part, id):
            return Exec({"items": [{"id": v, "snippet": {"title": v, "tags": []}, "statistics": {"viewCount": "5"}} for v in id.split(",")]})

    class YTA:
        def reports(self): return self
        def query(self, **kw): return Exec({"columnHeaders": [], "rows": []})

    with Ledger(tmp_path / "state.db") as led:
        for a, v, t in (("a", "LIVE", past), ("b", "WAITS", ahead)):
            led.record_short("c", a, "p", v)
            led.record_publish_time("c", v, t)
        led.record_short("c", "z", "p", "OLD")       # uploaded before slots existed
        got = collect(YT(), YTA(), led, "c", date.today() - timedelta(days=2), date.today())
    assert sorted(s.video_id for s in got) == ["LIVE", "OLD"]
    assert next(s for s in got if s.video_id == "LIVE").posted == past.replace("Z", "+00:00")


def test_a_full_day_in_hand_stops_a_run(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(shorts, "_snapshot", lambda *a: None)
    monkeypatch.setattr(shorts, "plan", lambda *a, **k: pytest.fail("nothing should be made"))
    with Ledger(tmp_path / "state.db") as led:
        for i in range(8):
            led.record_publish_time(cfg.channel.slug, f"V{i}", schedule.rfc3339(datetime.now(timezone.utc) + timedelta(hours=i + 1)))
    assert shorts.run_shorts(cfg, count=1, data_dir=tmp_path, output_dir=tmp_path / "o") == []
