import re
import subprocess
from datetime import datetime, timezone

from romanfeed import stories
from romanfeed.config import AudioSettings, ChannelConfig, ChannelInfo, PublishSettings, ShortsSettings, VideoSettings
from romanfeed.render.ffmpeg import ffmpeg_path, probe_duration


def _cfg(**kw) -> ChannelConfig:
    return ChannelConfig(
        channel=ChannelInfo(slug="chan", name="Space Screens", handle="@SpaceScreens"),
        video=VideoSettings(), sources=[], audio=AudioSettings(allow_placeholder=True),
        publish=PublishSettings(mode="upload", privacy="public"), shorts=ShortsSettings(**kw),
    )


_NUM = re.compile(r"\d[\d,.]*")


def test_six_separately_written_stories():
    assert len(stories.STORIES) == 6
    assert len({s.id for s in stories.STORIES}) == 6
    openers = [s.opener for s in stories.STORIES]
    assert len(set(openers)) == 6
    # not one template with the names swapped: no two openers share their first four words
    assert len({" ".join(o.split()[:4]).lower() for o in openers}) == 6
    for s in stories.STORIES:
        assert s.sources and all(src.url.startswith("https://") and "nasa.gov" in src.url for src in s.sources)
        assert 60 <= len(s.text().split()) <= 125, s.id
        assert len(s.title) <= 100
    # six stories, six voices (Alex Dec 21: "the same monotone voice every single video")
    assert len({s.voice for s in stories.STORIES}) == 6
    from romanfeed.config import load_config
    voices = load_config("config/channels/deep-space-ambient.yaml").shorts.refresh_voices
    assert all(s.voice in voices for s in stories.STORIES)


def test_every_number_spoken_is_on_a_nasa_page():
    """Each figure in a script appears in the notes from its NASA pages; the
    numbers said as words are checked by hand against the same notes."""
    for s in stories.STORIES:
        facts = " ".join(src.facts for src in s.sources).replace(",", "")
        for n in _NUM.findall(" ".join(s.script)):
            assert n.rstrip(".,").replace(",", "") in facts, (s.id, n)
    words = {"ingenuity": ("72 flights", "five"), "newhorizons": ("9-hour",), "opportunity": ("eight-month",)}
    for sid, needles in words.items():
        facts = " ".join(src.facts for src in stories.by_id(sid).sources)
        assert all(x in facts for x in needles), sid


def test_provenance_keeps_nasa_and_turns_away_others():
    ok, _ = stories.provenance({"AVAIL:Center": "JPL", "AVAIL:Description": "Credit: NASA/JPL-Caltech"})
    assert ok
    assert not stories.provenance({"AVAIL:Center": "", "AVAIL:Description": "x"})[0]
    assert not stories.provenance({"AVAIL:Center": "GSFC", "AVAIL:Description": "Video courtesy of ESA"})[0]
    assert not stories.provenance({"center": "HQ", "description": "Animation courtesy of SpaceX"})[0]
    assert stories.provenance({"center": "HQ", "description": "Video courtesy of NASA"})[0]


def test_one_story_a_day_from_five_pm_central_in_the_window():
    s = ShortsSettings(story_from="2026-12-28", story_until="2027-01-02", story_hour=17)
    evening = datetime(2026, 12, 28, 23, 30, tzinfo=timezone.utc)    # 5:30pm CT
    morning = datetime(2026, 12, 28, 15, 0, tzinfo=timezone.utc)     # 9am CT
    assert stories.slot_due(s, 0, 0, evening)
    assert not stories.slot_due(s, 0, 0, morning)
    assert not stories.slot_due(s, 0, 1, evening)                    # already one today
    assert not stories.slot_due(s, 6, 0, evening)                    # all six up
    assert not stories.slot_due(s, 0, 0, datetime(2026, 12, 27, 23, 30, tzinfo=timezone.utc))
    assert not stories.slot_due(s, 0, 0, datetime(2027, 1, 3, 23, 30, tzinfo=timezone.utc))
    assert not stories.slot_due(ShortsSettings(), 0, 0, evening)


def test_next_story_needs_pinned_footage():
    pinned = [s for s in stories.STORIES if s.shots]
    nxt = stories.next_story([])
    assert (nxt is None) == (not pinned)
    if pinned:
        assert stories.next_story([stories.asset_id(p) for p in pinned]) is None


def test_metadata_credits_nasa_discloses_the_voice_and_tags_the_story():
    s = stories.STORIES[0]
    md = stories.metadata(_cfg(), s, link_id="VID8h", link_label="8-hour", tracks=[], voice="en-US-Chirp3-HD-Kore")
    assert md.synthetic
    assert "NASA does not endorse" in md.description
    assert all(src.url in md.description for src in s.sources)
    assert {stories.STORY_TAG, "voice-kore"} <= set(md.tags)
    assert md.title == s.title


def _clip(path, seconds=6):
    subprocess.run([ffmpeg_path(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"testsrc=size=640x360:rate=24:duration={seconds}", "-c:v", "libx264", "-pix_fmt", "yuv420p",
                    str(path)], check=True)
    return path


def _tone(path, seconds):
    subprocess.run([ffmpeg_path(), "-y", "-loglevel", "error", "-f", "lavfi", "-i",
                    f"sine=frequency=330:duration={seconds}", str(path)], check=True)
    return path


def test_render_fills_the_screen_shot_by_shot(tmp_path, monkeypatch):
    from PIL import Image
    clip = _clip(tmp_path / "c.mp4")
    still = tmp_path / "s.img"
    Image.new("RGB", (1600, 1000), (40, 60, 120)).save(still, "JPEG")
    monkeypatch.setattr(stories, "fetch_shot", lambda shot, cache: clip if shot.kind != "image" else still)
    S = stories.Shot
    story = stories.Story("t", "Test Probe", "Test", ("A test opener.", "It worked."),
                          (stories.Source("https://science.nasa.gov/x", "read", "facts"),), ("q",),
                          shots=((S("a"), S("a", cx=0.2, zoom=1.6, move="right")),
                                 (S("v", kind="video", label="NASA animation"),), (S("a", move="out"),)))
    cfg = _cfg(width=270, height=480, fps=12)
    out = stories.render(story, tmp_path / "s.mp4", cfg=cfg, voice_wav=_tone(tmp_path / "v.wav", 4), voice_secs=4.0,
                         music=_tone(tmp_path / "m.wav", 9), link_label="8-hour", work=tmp_path / "w",
                         cache=tmp_path / "cache")
    assert abs(probe_duration(str(out)) - (4.0 + stories.LEAD_IN + stories.TAIL)) < 0.3


def test_every_crop_fills_the_frame_inside_the_picture():
    S = stories.Shot
    for shot in (S("a"), S("a", cx=0.0, cy=1.0, zoom=2.5, move="left"), S("a", move="out", zoom=1.0),
                 S("a", move="up", cy=0.05)):
        for sw, sh in ((4000, 2000), (1000, 3000), (1080, 1920)):
            for u in (0.0, 0.5, 1.0):
                x0, y0, x1, y1 = stories.crop_rect(sw, sh, shot, u, 1080, 1920)
                assert -1e-6 <= x0 and -1e-6 <= y0 and x1 <= sw + 1e-6 and y1 <= sh + 1e-6
                assert abs((x1 - x0) / (y1 - y0) - 1080 / 1920) < 1e-3


def test_shots_change_every_few_seconds_and_there_are_many():
    for s in stories.STORIES:
        if not s.shots:
            continue
        plan = stories.timeline(s, 36.0, 36.0 + stories.LEAD_IN + stories.TAIL)
        lengths = [b - a for a, b, _ in plan]
        assert max(lengths[:-1]) <= 4.0, (s.id, max(lengths))
        assert len(plan) >= 12, s.id


def test_story_report_keeps_stories_apart_and_says_not_readable():
    from romanfeed.publish import shorts_styles as ss

    def row(i, **kw):
        base = dict(video_id=f"v{i}", posted=f"2026-12-28T2{i % 10}:00:00", title="t", style="calm", earth=False,
                    public_views=100, views=100, subs=0)
        base.update(kw)
        return ss.ShortNumbers(**base)

    rows = [row(0, story=True, subs=1), row(1), row(2, style="hook", imagined=True)]
    assert rows[0].own_kind and not rows[1].own_kind
    lines = ss.story_lines(rows)
    assert "not readable" in lines[3] and lines[-1].endswith(": 1")
    # the refresh's imagined/realism split never counts a story
    assert all("true story" not in ln for ln in ss.refresh_lines(rows))
    big = [row(i, story=True, views=1000, subs=5) for i in range(6)] + [row(9)]
    assert "WIN" in ss.story_lines(big)[3]
