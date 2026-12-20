from datetime import date

from romanfeed.publish import shorts_styles as ss
from romanfeed.state import Ledger


class _Exec:
    def __init__(self, val):
        self.val = val

    def execute(self):
        return self.val


class _YT:
    def __init__(self, items):
        self.items = items

    def videos(self):
        return self

    def list(self, part, id):
        want = id.split(",")
        return _Exec({"items": [i for i in self.items if i["id"] in want]})


class _YTA:
    def __init__(self, rows):
        self.rows = rows

    def reports(self):
        return self

    def query(self, **kw):
        assert kw["dimensions"] == "video"
        return _Exec({"columnHeaders": [{"name": n} for n in ("video", "views", "averageViewDuration", "subscribersGained")],
                      "rows": self.rows})


def _item(vid, hook, views):
    return {"id": vid, "snippet": {"title": f"T {vid}", "tags": ["space", "Hook-Style"] if hook else ["space"]},
            "statistics": {"viewCount": str(views)}}


def test_collect_splits_by_tag_and_reads_analytics(tmp_path):
    with Ledger(tmp_path / "state.db") as led:
        for n, vid in enumerate(["H1", "C1", "H2", "GONE"]):
            led.record_short("chan", f"nasa:A{n}", "p", vid)
        led.record_short("chan", "nasa:A9", "p", None)  # a dry run: not counted
        yt = _YT([_item("H1", True, 900), _item("C1", False, 300), _item("H2", True, 100)])
        yta = _YTA([["H1", 800, 12, 3], ["C1", 250, 20, 1]])
        rows = ss.collect(yt, yta, led, "chan", date(2026, 1, 1), date(2026, 12, 31))
    by = {r.video_id: r for r in rows}
    assert set(by) == {"H1", "C1", "H2"}  # deleted or private ones drop out
    assert by["H1"].style == "hook" and by["C1"].style == "calm"
    assert (by["H1"].views, by["H1"].subs, by["H2"].views) == (800, 3, 0)
    hook = ss.totals(rows, "hook")
    assert (hook.shorts, hook.public_views, hook.subs) == (2, 1000, 3)
    lines = ss.report_lines(rows, date(2026, 1, 1), date(2026, 12, 31))
    assert any("Reading: too early" in line for line in lines)


def _t(style, shorts, views, subs):
    return ss.StyleTotals(style, shorts, views, views, subs, 10.0)


def test_verdict_waits_for_enough_shorts_and_subscribers():
    assert ss.verdict(_t("hook", 5, 5000, 20), _t("calm", 9, 5000, 2)).startswith("too early")
    assert ss.verdict(_t("hook", 9, 5000, 5), _t("calm", 9, 5000, 3)).startswith("inside noise")
    assert ss.verdict(_t("hook", 9, 5000, 12), _t("calm", 9, 5000, 6)).startswith("hook wins")
    assert ss.verdict(_t("hook", 9, 5000, 6), _t("calm", 9, 5000, 12)).startswith("calm wins")
    assert ss.verdict(_t("hook", 9, 5000, 6), _t("calm", 9, 5000, 7)).startswith("inside noise")


def test_the_why_test_is_split_by_style_and_subject():
    rows = [
        ss.ShortNumbers("a", "2026-11-07", "Why does X glow red?", "calm", False, 300, subs=2, why=True, subject="nebula"),
        ss.ShortNumbers("b", "2026-11-07", "Why do Y glow?", "hook", False, 100, subs=0, why=True, subject="galaxy"),
        ss.ShortNumbers("c", "2026-11-07", "Z | Calm", "calm", False, 200, subs=1, subject="nebula"),
    ]
    lines = ss.why_lines(rows)
    assert lines[0].startswith("Why vs standard")
    assert "  why: 2 Shorts, 200 live views each, 2 subs (1.00 per Short)" in lines
    assert "  standard: 1 Shorts, 200 live views each, 1 subs (1.00 per Short)" in lines
    assert any(l.startswith("  nebula why: 1 Shorts") for l in lines)
    assert ss.why_lines([rows[2]]) == []


def test_the_opening_test_compares_punch_in_with_plain_from_its_start():
    rows = [
        ss.ShortNumbers("old", "2026-11-12T10:00", "Old", "calm", False, 900, views=900, subs=9),
        ss.ShortNumbers("p1", "2026-11-13T20:00", "P1", "hook", False, 200, views=200, subs=2, punch=True,
                        avg_view_pct=80),
        ss.ShortNumbers("q1", "2026-11-13T21:00", "Q1", "calm", False, 100, views=100, subs=0, avg_view_pct=50),
    ]
    lines = ss.opening_lines(rows)
    assert lines[1] == "  punch-in: 1 Shorts, 200 live views each, 80% watched, 2 subs (10.0 per 1,000 views)"
    assert lines[2] == "  plain: 1 Shorts, 100 live views each, 50% watched, 0 subs (0.0 per 1,000 views)"
    assert ss.opening_lines(rows[:1]) == []


def test_collect_reads_the_punch_in_tag(tmp_path):
    with Ledger(tmp_path / "state.db") as led:
        led.record_short("chan", "nasa:A0", "p", "P1")
        item = {"id": "P1", "snippet": {"title": "T", "tags": ["punch-in-open", "space"]},
                "statistics": {"viewCount": "5"}}
        rows = ss.collect(_YT([item]), _YTA([]), led, "chan", date(2026, 1, 1), date(2026, 12, 31))
    assert rows[0].punch is True


def test_the_anticipation_test_gets_its_own_section():
    rows = [
        ss.ShortNumbers("a1", "2026-11-21T20:00", "A1", "hook", False, 300, views=300, subs=3, antic=True,
                        avg_view_pct=90),
        ss.ShortNumbers("b1", "2026-11-21T22:00", "B1", "calm", False, 100, views=100, subs=0, avg_view_pct=60),
    ]
    lines = ss.opening_lines(rows)
    assert lines[0] == "Anticipation vs plain opening (Shorts since the first anticipation):"
    assert lines[1].startswith("  anticipation: 1 Shorts, 300 live views each, 90% watched, 3 subs")


def test_explainers_get_their_own_section_and_stay_out_of_the_opening_tests():
    rows = [
        ss.ShortNumbers("a1", "2026-11-21T16:00", "A1", "calm", False, 300, views=300, subs=3, antic=True,
                        avg_view_pct=90),
        ss.ShortNumbers("e1", "2026-11-21T17:00", "Why?", "calm", False, 500, views=500, subs=5, explainer=True,
                        avg_view_pct=50),
        ss.ShortNumbers("p1", "2026-11-21T18:00", "P1", "calm", False, 100, views=100, subs=0, avg_view_pct=70),
    ]
    opening = ss.opening_lines(rows)
    assert opening[2].startswith("  plain: 1 Shorts, 100 live views each")
    lines = ss.explainer_lines(rows)
    assert lines[0] == "Explainer vs regular Shorts (Shorts since the first explainer):"
    assert lines[1].startswith("  explainer: 1 Shorts, 500 live views each, 50% watched, 5 subs (10.0 per 1,000 views)")
    assert lines[2].startswith("  regular: 1 Shorts, 100 live views each")
    assert ss.explainer_lines(rows[:1]) == []


def test_the_plain_title_test_gets_its_own_section_without_question_titles():
    rows = [
        ss.ShortNumbers("u0", "2026-11-16T10:00", "U0 | Calm Space for Sleep", "calm", False, 900, views=900),
        ss.ShortNumbers("p1", "2026-11-16T18:00", "P1", "hook", False, 200, views=200, subs=2, plain_title=True,
                        avg_view_pct=80),
        ss.ShortNumbers("u1", "2026-11-16T20:00", "U1 | Calm Space for Sleep", "calm", False, 100, views=100,
                        avg_view_pct=60),
        ss.ShortNumbers("e1", "2026-11-21T17:00", "Why?", "calm", False, 500, views=500, explainer=True),
    ]
    lines = ss.title_lines(rows)
    assert lines[0] == "Plain vs usual title (Shorts since the first plain title):"
    assert lines[1].startswith("  plain title: 1 Shorts, 200 live views each, 80% watched, 2 subs (10.0 per 1,000 views)")
    assert lines[2].startswith("  usual title: 1 Shorts, 100 live views each")
    assert ss.title_lines(rows[:1]) == []


def test_short_hook_lines_compare_hooks_since_the_first_short_one():
    from romanfeed.publish.shorts_styles import ShortNumbers, short_hook_lines
    def row(i, posted, short_hook=False, style="hook", fly=False):
        return ShortNumbers(video_id=f"v{i}", posted=posted, title="t", style=style, earth=False,
                            public_views=100, views=100, subs=1, short_hook=short_hook, fly=fly)
    rows = [row(0, "2026-12-07"), row(1, "2026-12-08", short_hook=True), row(2, "2026-12-08"),
            row(3, "2026-12-09", fly=True), row(4, "2026-12-09", style="calm")]
    lines = short_hook_lines(rows)
    assert lines[0].startswith("Short hook vs full hook")
    assert "short hook" in lines[1] and "full hook" in lines[2]
    assert short_hook_lines([row(0, "2026-12-07")]) == []


def test_best_link_lines_compare_featured_and_own_links():
    from romanfeed.publish.shorts_styles import ShortNumbers, best_link_lines
    def row(i, posted, best_link=False, style="hook"):
        return ShortNumbers(video_id=f"v{i}", posted=posted, title="t", style=style, earth=False,
                            public_views=100, views=100, subs=1, best_link=best_link)
    rows = [row(0, "2026-12-08"), row(1, "2026-12-09", best_link=True), row(2, "2026-12-09"),
            row(3, "2026-12-10", style="calm")]
    lines = best_link_lines(rows)
    assert lines[0].startswith("Featured 8-hour link vs own 8-hour link")
    assert "featured link: 1 Shorts" in lines[1] and "own link: 1 Shorts" in lines[2]
    assert best_link_lines([row(0, "2026-12-08")]) == []


def test_hook_title_lines_compare_hook_and_plain_titles():
    from romanfeed.publish.shorts_styles import ShortNumbers, hook_title_lines
    def row(i, posted, hook_title=False, style="hook"):
        return ShortNumbers(video_id=f"v{i}", posted=posted, title="t", style=style, earth=False,
                            public_views=100, views=100, subs=1, hook_title=hook_title)
    rows = [row(0, "2026-12-09"), row(1, "2026-12-10", hook_title=True), row(2, "2026-12-10"),
            row(3, "2026-12-11", style="calm")]
    lines = hook_title_lines(rows)
    assert lines[0].startswith("Hook title vs plain title")
    assert "hook title: 1 Shorts" in lines[1] and "plain title: 1 Shorts" in lines[2]
    assert hook_title_lines([row(0, "2026-12-09")]) == []


def test_hook_title_lines_split_number_and_general_hooks():
    from romanfeed.publish.shorts_styles import ShortNumbers, hook_title_lines
    def row(i, posted, hook_title=False, hook_general=False):
        return ShortNumbers(video_id=f"v{i}", posted=posted, title="t", style="hook", earth=False,
                            public_views=100, views=100, subs=1, hook_title=hook_title, hook_general=hook_general)
    rows = [row(1, "2026-12-10", hook_title=True), row(2, "2026-12-11", hook_title=True, hook_general=True),
            row(3, "2026-12-11"), row(4, "2026-12-12", hook_title=True, hook_general=True)]
    lines = hook_title_lines(rows)
    assert "hook title: 3 Shorts" in lines[1] and "plain title: 1 Shorts" in lines[2]
    assert "number hook: 1 Shorts" in lines[3] and "general hook: 2 Shorts" in lines[4]
    assert len(hook_title_lines(rows[:1] + rows[2:3])) == 3


def test_posting_time_lines_band_shorts_by_central_hour():
    from romanfeed.publish.shorts_styles import ShortNumbers, posting_time_lines
    def row(i, posted, style="hook"):
        return ShortNumbers(video_id=f"v{i}", posted=posted, title="t", style=style, earth=False,
                            public_views=100, views=100, subs=1)
    rows = [row(1, "2026-12-12T15:00:00"), row(2, "2026-12-12T18:00:00"),   # 9am, noon
            row(3, "2026-12-13T01:00:00"),                                     # 7pm
            row(4, "2026-12-13T07:00:00"), row(5, "2026-12-13T07:30:00", style="calm")]  # 1am
    lines = posting_time_lines(rows)
    assert "6am-5pm: 2 Shorts" in lines[1] and "5pm-11pm: 1 Shorts" in lines[2] and "11pm-6am: 1 Shorts" in lines[3]
    assert posting_time_lines([]) == []


def test_early_sub_lines_split_early_and_last_asks():
    from romanfeed.publish.shorts_styles import ShortNumbers, early_sub_lines
    def row(i, posted, early=False, style="hook"):
        return ShortNumbers(video_id=f"v{i}", posted=posted, title="t", style=style, earth=False,
                            public_views=100, views=100, subs=1, early_sub=early)
    rows = [row(1, "2026-12-12"), row(2, "2026-12-13", early=True), row(3, "2026-12-13"),
            row(4, "2026-12-14", early=True), row(5, "2026-12-14", style="calm")]
    lines = early_sub_lines(rows)
    assert "early ask: 2 Shorts" in lines[1] and "last ask: 1 Shorts" in lines[2]
    assert early_sub_lines(rows[:1]) == []


def test_reason_sub_lines_split_reason_and_usual_lines_deep_sky_only():
    from romanfeed.publish.shorts_styles import ShortNumbers, reason_sub_lines
    def row(i, posted, reason=False, earth=False):
        return ShortNumbers(video_id=f"v{i}", posted=posted, title="t", style="hook", earth=earth,
                            public_views=100, views=100, subs=1, reason_sub=reason)
    rows = [row(1, "2026-12-19"), row(2, "2026-12-20", reason=True), row(3, "2026-12-20"),
            row(4, "2026-12-21", reason=True), row(5, "2026-12-21", earth=True)]
    lines = reason_sub_lines(rows)
    assert lines[0].startswith("Subscribe line with a reason")
    assert "reason line: 2 Shorts" in lines[1] and "usual line: 1 Shorts" in lines[2]
    assert reason_sub_lines(rows[:1]) == []


def test_fly_reason_lines_split_reason_and_usual_plates():
    from romanfeed.publish.shorts_styles import ShortNumbers, fly_reason_lines
    def row(i, posted, reason=False, fly=True):
        return ShortNumbers(video_id=f"v{i}", posted=posted, title="t", style="fly" if fly else "hook", earth=False,
                            public_views=200, views=200, subs=1, fly=fly, fly_reason=reason)
    rows = [row(1, "2026-12-20"), row(2, "2026-12-21", reason=True), row(3, "2026-12-21"),
            row(4, "2026-12-22", reason=True), row(5, "2026-12-22", fly=False)]
    lines = fly_reason_lines(rows)
    assert lines[0].startswith("Fly-into plate with a reason")
    assert "reason plate: 2 Shorts" in lines[1] and "usual plate: 1 Shorts" in lines[2]
    assert fly_reason_lines(rows[:1]) == []
