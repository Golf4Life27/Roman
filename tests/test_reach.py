""""How long would it take to reach it?" Shorts (test 22, romanfeed/reach.py)."""
import re
from datetime import datetime, timezone
from pathlib import Path

import numpy as np

from romanfeed import fly_into, reach, scale, sky_events
from romanfeed.config import load_config
from romanfeed.publish import shorts_styles as st
from romanfeed.publish.shorts_styles import ShortNumbers
from romanfeed.shorts import end_card_due

ROOT = Path(__file__).resolve().parents[1]
DURING = datetime(2026, 11, 25, 18, tzinfo=timezone.utc)


def _cfg():
    return load_config(ROOT / "config/channels/deep-space-ambient.yaml")


def _round1(s):
    """The settings test 22 ran with (Nov 23-Dec 6, slots 8 and 12, round 1,
    no ask); the channel's file has moved on to round 2 (test 39)."""
    from dataclasses import replace
    return replace(s, reach_from="2026-11-23", reach_until="2026-12-06", reach_slots=[8, 12],
                   reach_round=1, reach_ask=False, fly_more_from="", fly_more_until="")


def test_slots_are_calm_and_no_other_test_uses_them():
    s = _round1(_cfg().shorts)
    on = [n for n in range(32) if reach.slot_due(s, n, 0, DURING)]
    assert on == [8, 12, 24, 28]
    for n in on:
        assert not end_card_due(s, n, DURING)
        assert not sky_events.slot_due(s, n, DURING)
        assert not fly_into.slot_due(s, n, DURING)


def test_you_are_here_goes_first_while_it_has_one_left():
    s = _round1(_cfg().shorts)
    # run_shorts checks scale first; with 2 of 3 posted on Nov 24 it still owns slot 8
    nov24 = datetime(2026, 11, 24, 18, tzinfo=timezone.utc)
    assert scale.slot_due(s, 8, 2, nov24) and reach.slot_due(s, 8, 0, nov24)
    assert not scale.slot_due(s, 8, 3, nov24)                      # then reach has it


def test_all_targets_once_and_only_inside_the_window():
    s = _round1(_cfg().shorts)
    assert not reach.slot_due(s, 8, len(reach.TARGETS), DURING)
    assert not reach.slot_due(s, 8, 0, datetime(2026, 11, 22, 18, tzinfo=timezone.utc))
    assert not reach.slot_due(s, 8, 0, datetime(2026, 12, 7, 18, tzinfo=timezone.utc))
    assert reach.next_target([]).id == "moon"
    assert reach.next_target([reach.asset_id(t) for t in reach.TARGETS]) is None
    assert len({t.id for t in reach.TARGETS}) == len(reach.TARGETS)


def test_every_distance_comes_from_a_nasa_page_read_on_nov_23():
    for src in [t.source for t in reach.TARGETS] + [reach.VOYAGER]:
        assert src.org == "NASA" and src.url.startswith("https://science.nasa.gov/")
        assert src.read.startswith("read Nov 23, 2026") and src.quote
    assert "17.0 km/second" in reach.VOYAGER.quote and reach.VOYAGER_KM_S == 17.0
    for t in reach.TARGETS:
        figure = re.match(r"[\d.,]+( million)?", t.shown).group(0)
        assert figure in t.source.quote, t.id                      # what's shown is what NASA says
        n = float(figure.split()[0].replace(",", "")) * (1e6 if "million" in figure else 1)
        km = n * reach.KM_PER_LY if "light-year" in t.shown else n
        assert abs(km - t.km) / t.km < 1e-9, t.id


def test_the_answers_are_worked_out_right():
    want = {"moon": ("6.3 hours", "1.3 seconds"), "sun": ("100 days", "8.3 minutes"),
            "proxima": ("74,000 years", "4.2 years"), "orion": ("26 million years", "1,500 years"),
            "andromeda": ("44 billion years", "2.5 million years"), "crab": ("110 million years", "6,500 years"),
            "center": ("460 million years", "26,000 years"), "pillars": ("110 million years", "6,500 years"),
            "whirlpool": ("550 billion years", "31 million years")}
    for t in reach.TARGETS:
        assert (reach.fmt(*reach.probe_time(t)), reach.fmt(*reach.light_time(t))) == want[t.id]
        # and independently: km / 17 km/s, in the unit shown, within rounding to 2 figures
        secs = t.km / 17.0
        v, _, unit = reach.probe_time(t)
        size = {"hours": 3600, "days": 86400, "years": reach.YEAR_S, "million years": reach.YEAR_S * 1e6,
                "billion years": reach.YEAR_S * 1e9}[unit]
        assert abs(secs / size - v) / v < 0.05, t.id


def test_the_frame_draws_the_trip():
    t = reach.TARGETS[2]
    w, h = 270, 480
    start, end = reach.frame(t, 0.0, w, h), reach.frame(t, reach.TRAVEL_TO, w, h)
    assert start.shape == (h, w, 3) and start.dtype == np.uint8
    assert reach.progress(0.0) == 0.0 and reach.progress(reach.TRAVEL_TO) == 1.0
    assert reach.progress(2.0) > (2.0 - reach.TRAVEL_FROM) / (reach.TRAVEL_TO - reach.TRAVEL_FROM)  # quick start
    assert not np.array_equal(start, end)


def test_cards_render(tmp_path):
    t = reach.TARGETS[0]
    for card in (reach.question_card(t, 270, 480), reach.counter_card(t, 3.0, 270, 480),
                 reach.light_card(t, 270, 480), reach.source_card(t, 270, 480)):
        assert card.size == (270, 480) and card.getbbox() is not None


def test_metadata_names_the_sources_and_the_question():
    md = reach.metadata(_cfg(), reach.TARGETS[2], link_id="VID8h", link_label="8-hour", tracks=[])
    assert md.title == "How Long Would It Take to Reach the Orion Nebula? 🚀"
    assert md.description.startswith("Full 8-hour sleep video: https://youtu.be/VID8h")
    assert reach.TARGETS[2].source.url in md.description and reach.VOYAGER.url in md.description
    assert "26 million years" in md.description and "1,500 years" in md.description
    assert reach.REACH_TAG in md.tags and len(md.title) <= 100


def _row(vid, posted, *, reach_=False, views=1000, subs=2, live=500, scale_=False):
    return ShortNumbers(video_id=vid, posted=posted, title=vid, style="calm", earth=False, public_views=live,
                        views=views, subs=subs, reach=reach_, scale=scale_)


def test_report_compares_against_the_usual_shorts_of_the_same_days():
    rows = [_row("a", "2026-11-23T10:00"), _row("r1", "2026-11-24T10:00", reach_=True, subs=6, live=3000),
            _row("b", "2026-11-24T12:00"), _row("s", "2026-11-24T13:00", scale_=True)]
    lines = st.reach_lines(rows)
    assert lines[0].startswith("How long would it take vs the usual Shorts")
    assert "how long: 1 Shorts, 3,000 live views each" in lines[1] and "6.0 per 1,000" in lines[1]
    assert "usual: 1 Shorts" in lines[2]
    assert st.reach_lines([_row("a", "2026-11-23T10:00")]) == []
    assert not any(ln.startswith("You are here") and "r1" in ln for ln in st.scale_lines(rows))


# --- round 2 (test 39) -----------------------------------------------------------

DEC20 = datetime(2026, 12, 20, 18, tzinfo=timezone.utc)


def test_round_2_runs_dec_17_to_26_in_slots_10_and_12_clear_of_every_other_test():
    s = _cfg().shorts
    assert s.reach_round == 2 and s.reach_ask and reach.targets(s) == reach.ROUND_2
    for when in (datetime(2026, 12, 17, 18, tzinfo=timezone.utc), DEC20, datetime(2026, 12, 26, 18, tzinfo=timezone.utc)):
        on = [n for n in range(32) if reach.slot_due(s, n, 0, when)]
        assert on == [10, 12, 26, 28], when
        for n in on:
            assert not sky_events.slot_due(s, n, when) and not fly_into.slot_due(s, n, when)
    assert not reach.slot_due(s, 10, 0, datetime(2026, 12, 16, 18, tzinfo=timezone.utc))
    assert not reach.slot_due(s, 10, 0, datetime(2026, 12, 27, 18, tzinfo=timezone.utc))
    assert not reach.slot_due(s, 10, len(reach.ROUND_2), DEC20)


def test_round_2_counts_only_its_own_targets_and_never_repeats_round_1():
    s = _cfg().shorts
    round1 = [reach.asset_id(t) for t in reach.TARGETS]
    assert reach.posted_in_round(s, round1) == 0
    assert reach.next_target(round1, s).id == "sirius"
    done = round1 + [reach.asset_id(t) for t in reach.ROUND_2[:3]]
    assert reach.posted_in_round(s, done) == 3 and reach.next_target(done, s).id == "betelgeuse"
    assert reach.next_target(round1 + [reach.asset_id(t) for t in reach.ROUND_2], s) is None
    ids = [t.id for t in reach.TARGETS + reach.ROUND_2]
    assert len(set(ids)) == len(ids)


def test_round_2_distances_are_what_the_nasa_pages_say():
    said = {"sirius": ("8.6", 8.6), "trappist1": ("Forty", 40), "pleiades": ("445", 445),
            "betelgeuse": ("700", 700), "ring": ("2,000", 2_000), "lmc": ("160,000", 160_000),
            "sombrero": ("28 million", 28e6)}
    for t in reach.ROUND_2:
        words, ly = said[t.id]
        assert t.source.org == "NASA" and t.source.url.startswith("https://science.nasa.gov/")
        assert t.source.read.startswith("read Dec 16, 2026") and f"{words} light-years" in t.source.quote, t.id
        assert abs(t.km - ly * reach.KM_PER_LY) / t.km < 1e-9, t.id


def test_round_2_answers():
    want = {"sirius": ("150,000 years", "8.6 years"), "trappist1": ("710,000 years", "40 years"),
            "pleiades": ("7.8 million years", "445 years"), "betelgeuse": ("12 million years", "700 years"),
            "ring": ("35 million years", "2,000 years"), "lmc": ("2.8 billion years", "160,000 years"),
            "sombrero": ("490 billion years", "28 million years")}
    for t in reach.ROUND_2:
        assert (reach.fmt(*reach.probe_time(t)), reach.fmt(*reach.light_time(t))) == want[t.id], t.id


def test_round_2_shows_the_subscribe_line_early_and_tags_it():
    cfg = _cfg()
    t = reach.ROUND_2[0]
    card = reach.ask_card("Subscribe to travel through time.", 270, 480)
    assert card.size == (270, 480) and card.getbbox() is not None
    top, bottom = card.getbbox()[1], card.getbbox()[3]
    assert 0.6 * 480 < top and bottom < reach.EARTH_Y * 480      # between the counter and Earth
    assert reach.ASK_TO < reach.LIGHT_AT                            # gone before "Light takes"
    md = reach.metadata(cfg, t, link_id=None, link_label="8-hour", tracks=[])
    assert md.tags[0] == reach.REACH_ASK_TAG and reach.REACH_TAG in md.tags
    assert md.title == "How Long Would It Take to Reach Sirius? 🚀"
    w, h = cfg.shorts.width, cfg.shorts.height
    over = reach.overlay(cfg, t, seconds=reach.SECONDS, link_label="8-hour")
    blank = np.zeros((h, w, 3), np.uint8)
    early, later = over(2.0, blank.copy()), over(6.0, blank.copy())
    band = slice(int(0.66 * h), int(0.80 * h))
    assert early[band].sum() > later[band].sum()                    # the line is up at 2 s, gone by 6 s
