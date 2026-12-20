""""Part 2" pairs (test 40, romanfeed/part2.py)."""
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import numpy as np

from romanfeed import fly_into, part2, reach, sky_events
from romanfeed.config import load_config
from romanfeed.publish import shorts_styles as st
from romanfeed.publish.shorts_styles import ShortNumbers
from romanfeed.shorts import part2_count, part_rows
from romanfeed.state import Ledger

ROOT = Path(__file__).resolve().parents[1]
NOON = datetime(2026, 12, 21, 18, tzinfo=timezone.utc)      # Dec 21, noon Central
EVENING = datetime(2026, 12, 21, 23, 30, tzinfo=timezone.utc)  # 5:30pm Central


def _cfg():
    return load_config(ROOT / "config/channels/deep-space-ambient.yaml")


def test_part_one_takes_slots_1_and_7_that_no_running_test_holds():
    s = _cfg().shorts
    on = [n for n in range(32) if part2.slot_due(s, n, 0, NOON)]
    assert on == [1, 7, 17, 23]
    for n in on:
        assert not sky_events.slot_due(s, n, NOON) and not fly_into.slot_due(s, n, NOON)
        assert n % 16 not in set(s.reach_slots)


def test_part_one_only_early_enough_for_part_two_the_same_day_and_inside_the_window():
    s = _cfg().shorts
    assert not part2.slot_due(s, 1, 0, EVENING)
    assert not part2.slot_due(s, 1, 0, datetime(2026, 12, 18, 18, tzinfo=timezone.utc))
    assert part2.slot_due(s, 1, 0, datetime(2026, 12, 19, 18, tzinfo=timezone.utc))
    assert not part2.slot_due(s, 1, 0, datetime(2026, 12, 27, 18, tzinfo=timezone.utc))
    assert not part2.slot_due(s, 1, len(part2.TARGETS), NOON)


def test_targets_are_new_and_every_distance_is_nasa_s_own_words():
    old = {t.id for t in reach.TARGETS} | {t.id for t in getattr(reach, "ROUND_2", ())} | {
        "sirius", "trappist1", "pleiades", "betelgeuse", "ring", "lmc", "sombrero"}
    ids = [t.id for t in part2.TARGETS]
    assert len(set(ids)) == len(ids) == 7 and not set(ids) & old
    for t in part2.TARGETS:
        assert t.source.org == "NASA" and t.source.url.startswith("https://science.nasa.gov/")
        assert t.source.read.startswith("read Dec 18, 2026") and t.source.quote
        figure = re.match(r"[\d.,]+( million)?", t.shown).group(0)
        assert figure in t.source.quote, t.id
        n = float(figure.split()[0].replace(",", "")) * (1e6 if "million" in figure else 1)
        assert abs(n * reach.KM_PER_LY - t.km) / t.km < 1e-9, t.id


def test_the_answers():
    want = {"triangulum": ("53 billion years", "3 million years"), "hercules": ("440 million years", "25,000 years"),
            "lagoon": ("92 million years", "5,200 years"), "cigar": ("210 billion years", "12 million years"),
            "trifid": ("88 million years", "5,000 years"), "pinwheel": ("440 billion years", "25 million years"),
            "m87": ("950 billion years", "54 million years")}
    for t in part2.TARGETS:
        assert (reach.fmt(*reach.probe_time(t)), reach.fmt(*reach.light_time(t))) == want[t.id], t.id


def test_part_one_stops_short_and_part_two_finishes_from_the_same_point():
    assert part2.share(1, 0.0) == 0.0
    assert abs(part2.share(1, part2.P1_TRAVEL[1]) - part2.STOP) < 1e-9
    assert part2.share(1, 9.0) == part2.share(1, part2.P1_TRAVEL[1])        # held, never arrives
    assert part2.share(2, 0.0) == part2.STOP                                 # picks up where it stopped
    assert part2.share(2, part2.P2_TRAVEL[1]) == 1.0
    assert part2.share(2, part2.P2_LIGHT) == 1.0                             # arrived before "Light takes"
    for p in (0.0, 0.3, part2.STOP, 1.0):
        assert abs(reach.progress(part2._vt(p)) - p) < 1e-9
    t = part2.TARGETS[0]
    a = part2.frame(t, 1, part2.P1_TRAVEL[1], 270, 480)
    b = part2.frame(t, 2, 0.0, 270, 480)
    assert a.shape == (480, 270, 3) and np.array_equal(a, b)              # Part 2 opens on Part 1's last frame


def test_cards_render():
    for card in (part2.badge_card(1, 270, 480), part2.tease_card(270, 480)):
        assert card.size == (270, 480) and card.getbbox() is not None


def test_titles_and_words():
    cfg, t = _cfg(), part2.TARGETS[1]
    one = part2.metadata(cfg, t, 1, link_id="VID8h", link_label="8-hour", tracks=[])
    two = part2.metadata(cfg, t, 2, link_id="VID8h", link_label="8-hour", tracks=[], part1_video="P1VID")
    assert one.title == "How Long Would It Take to Reach the Hercules Cluster? Part 1 🚀"
    assert two.title.startswith("Part 2: ") and len(two.title) <= 100
    assert "440 million years" not in one.description and "Part 2" in one.description   # no spoiler in Part 1
    assert two.description.startswith("Part 1: https://youtu.be/P1VID")
    assert "440 million years" in two.description and "25,000 years" in two.description
    assert one.tags[:2] == [part2.PART_TAG, part2.PART1_TAG] and two.tags[:2] == [part2.PART_TAG, part2.PART2_TAG]
    assert reach.REACH_TAG not in one.tags + two.tags                       # test 39's numbers stay clean


def _at(h):
    return (NOON - timedelta(hours=h)).isoformat(timespec="seconds")


def test_part_two_is_owed_after_the_gap_oldest_first():
    t0, t1 = part2.TARGETS[0], part2.TARGETS[1]
    assert part2.pending([("part1:triangulum", "A", _at(2))], gap_hours=3, now=NOON) is None
    p = part2.pending([("part1:triangulum", "A", _at(3.5))], gap_hours=3, now=NOON)
    assert p.target == t0 and p.part1_video == "A"
    done = [("part1:triangulum", "A", _at(9)), ("part2:triangulum", "B", _at(5)), ("part1:hercules", "C", _at(4))]
    assert part2.pending(done, gap_hours=3, now=NOON).target == t1
    assert part2.next_target([a for a, _, _ in done]).id == "lagoon"


def test_part_twos_hold_no_slot(tmp_path):
    with Ledger(tmp_path / "state.db") as led:
        led.record_short("deep-space-ambient", "a1", "some-video", "V1")
        led.record_short("deep-space-ambient", "part1:triangulum", part2.PART_PARENT, "P1")
        led.record_short("deep-space-ambient", "part2:triangulum", part2.PART_PARENT, "P2")
        assert [r[0] for r in part_rows(led, "deep-space-ambient")] == ["part1:triangulum", "part2:triangulum"]
        assert part2_count(led, "deep-space-ambient") == 1


def _row(vid, posted, *, part=0, live=500, views=1000, subs=2):
    return ShortNumbers(video_id=vid, posted=posted, title=vid, style="hook", earth=False, public_views=live,
                        views=views, subs=subs, part=part)


def test_report():
    rows = [_row("u0", "2026-12-18T10:00"), _row("p1", "2026-12-19T15:00", part=1, live=400, subs=3),
            _row("u1", "2026-12-19T16:00"), _row("p2", "2026-12-19T19:00", part=2, live=100, subs=2)]
    lines = st.part_lines(rows)
    assert lines[0].startswith("Part 2 pairs vs the usual Shorts")
    assert "both parts: 2 Shorts" in lines[1] and "2.5 per 1,000" in lines[1]
    assert "usual: 1 Shorts" in lines[4]
    assert lines[5].endswith("25% (1 of 1 pairs finished)")
    assert st.part_lines([_row("u0", "2026-12-18T10:00")]) == []
    assert all(r.own_kind for r in rows if r.part)


def test_part1_waits_for_part2_first_hour():
    from datetime import datetime, timezone
    from romanfeed import part2
    from romanfeed.config import ShortsSettings
    s = ShortsSettings(part2_from="2026-12-19", part2_until="2026-12-26", part2_first_hour=6)
    night = datetime(2026, 12, 19, 6, 58, tzinfo=timezone.utc)     # 12:58 am CT
    morning = datetime(2026, 12, 19, 13, 0, tzinfo=timezone.utc)   # 7 am CT
    assert not part2.slot_due(s, 7, 0, night)
    assert part2.slot_due(s, 7, 0, morning)
