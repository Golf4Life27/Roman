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


def _book(led, slug, name, at, parent="p"):
    led.record_short(slug, name, parent, name)
    led.record_publish_time(slug, name, schedule.rfc3339(at))


def _times(free):
    return [f"{at.astimezone(CT):%-d %H:%M}{' ' + k if k else ''}" for at, k in free]


def test_the_next_24_hours_are_open_soonest_first_and_the_slot_says_the_kind(cfg, tmp_path):
    with Ledger(tmp_path / "state.db") as led:
        assert _times(shorts.open_slots(cfg, led, ct(10, 9, 30, month=1, year=2027))) == [
            "10 10:10", "10 16:10", "10 17:10", "10 18:40 fly-into", "10 19:40", "10 20:40 fly-into", "10 21:40",
            "10 22:40"]
        # 10:10 is under 20 minutes away: today's is gone, tomorrow's is in reach
        assert _times(shorts.open_slots(cfg, led, ct(10, 10, 15, month=1, year=2027)))[-1] == "11 10:10"


def test_dec_28_uploads_in_the_last_day_no_longer_empty_the_evening(cfg, tmp_path):
    """8 uploads in 24 hours, but only 4 go public on Dec 28: both fly-into
    slots and two more are open, which makes the day's 8."""
    slug = cfg.channel.slug
    with Ledger(tmp_path / "state.db") as led:
        for name, at in (("a", ct(27, 20, 8)), ("b", ct(27, 20, 13)), ("c", ct(27, 20, 53)), ("d", ct(28, 1, 23)),
                         ("e", ct(28, 2, 56)), ("f", ct(28, 6, 25))):
            _book(led, slug, name, at)
        _book(led, slug, "s1", ct(28, 17, 10), shorts.story_mod.STORY_PARENT)
        _book(led, slug, "s2", ct(29, 17, 10), shorts.story_mod.STORY_PARENT)
        got = _times(shorts.open_slots(cfg, led, ct(28, 17, 15)))
    assert got == ["28 18:40 fly-into", "28 19:40", "28 20:40 fly-into", "28 21:40", "29 10:10", "29 16:10"]


def test_a_day_with_its_eight_takes_no_more(cfg, tmp_path):
    with Ledger(tmp_path / "state.db") as led:
        for i in range(8):
            _book(led, cfg.channel.slug, f"x{i}", ct(10, 1, i, month=1, year=2027))
        assert _times(shorts.open_slots(cfg, led, ct(10, 9, month=1, year=2027))) == []


def test_one_story_a_day_in_the_first_free_evening_slot(cfg, tmp_path):
    slug, parent = cfg.channel.slug, shorts.story_mod.STORY_PARENT
    with Ledger(tmp_path / "state.db") as led:
        assert "29 17:10 story" in _times(shorts.open_slots(cfg, led, ct(29, 9)))
        _book(led, slug, "s1", ct(29, 17, 10), parent)
        got = _times(shorts.open_slots(cfg, led, ct(29, 9)))
        assert not [t for t in got if "story" in t]              # this day has its story
        _book(led, slug, "r", ct(30, 17, 10))
        assert "30 19:40 story" in _times(shorts.open_slots(cfg, led, ct(30, 9)))   # its usual time is taken
        assert not [t for t in _times(shorts.open_slots(cfg, led, ct(3, 9, month=1, year=2027))) if "story" in t]


def test_a_short_books_its_own_kind_of_slot_or_the_soonest_open_one(cfg, tmp_path):
    now = ct(10, 18, 0, month=1, year=2027)
    with Ledger(tmp_path / "state.db") as led:
        assert shorts.next_slot(cfg, led, "fly-into", now) == ct(10, 18, 40, month=1, year=2027)
        # a fly-into that failed hands its slot to the normal Short made instead
        assert shorts.next_slot(cfg, led, "", now) == ct(10, 18, 40, month=1, year=2027)
        _book(led, cfg.channel.slug, "f", ct(10, 18, 40, month=1, year=2027))
        assert shorts.next_slot(cfg, led, "", now) == ct(10, 19, 40, month=1, year=2027)
        assert shorts.next_slot(cfg, led, "fly-into", now) == ct(10, 20, 40, month=1, year=2027)


def test_after_dec_28_every_day_gets_eight_with_its_fly_into_slots_even_when_runs_are_missed(cfg, tmp_path):
    """Three starts a day, hours apart, at the wrong times: the plan still holds."""
    slug = cfg.channel.slug
    with Ledger(tmp_path / "state.db") as led:
        k = 0
        for day in range(10, 14):
            for hour, minute in ((1, 20), (7, 40), (15, 30)):
                now = ct(day, hour, minute, month=1, year=2027)
                for _ in range(min(len(shorts.open_slots(cfg, led, now)), shorts.BOOK_PER_RUN)):
                    at, kind = shorts.open_slots(cfg, led, now)[0]
                    k += 1
                    _book(led, slug, f"{kind or 'n'}{k}", shorts.next_slot(cfg, led, kind, now))
        per = shorts._public_days(led, slug)
        for day in (11, 12, 13):
            assert per[date(2027, 1, day)] == 8
        booked = {t: v for v, t in led.publish_times(slug).items()}
        for day in (11, 12, 13):
            for hh in (18, 20):
                assert booked[schedule.rfc3339(ct(day, hh, 40, month=1, year=2027))].startswith("fly-into")


def test_a_run_with_every_slot_booked_makes_nothing(cfg, tmp_path, monkeypatch):
    monkeypatch.setattr(shorts, "_snapshot", lambda *a: None)
    monkeypatch.setattr(shorts, "open_slots", lambda *a, **k: [])
    monkeypatch.setattr(shorts, "plan", lambda *a, **k: pytest.fail("nothing should be made"))
    assert shorts.run_shorts(cfg, count=1, catch_up=True, data_dir=tmp_path, output_dir=tmp_path / "o") == []


def test_four_slots_feed_the_social_queue(cfg):
    s = cfg.shorts
    assert len(s.social_publish_slots) == len(cfg.crosspost.slots) == 4
    assert not set(s.social_publish_slots) & set(s.fly_into_publish_slots)


def test_the_long_videos_are_due_until_the_day_has_them():
    from datetime import date

    def due(now, *done):
        return schedule.due_day("20:00", now, lambda d: d in done)

    d28, d29, d30 = (date(2026, 12, x) for x in (28, 29, 30))
    assert due(ct(29, 7), d28) == d29                    # a late start makes tonight's
    assert due(ct(29, 7), d28, d29) is None              # made already: tomorrow's is over a day ahead
    assert due(ct(29, 20, 30), d28, d29) == d30          # from 8pm on the next evening's
    assert due(ct(29, 21), d28) == d29                   # missed by little: still tonight
    assert due(ct(29, 23, 17), d28) == d30               # too late to finish by midnight
    assert due(ct(29, 23, 17), d28, d29, d30) is None
