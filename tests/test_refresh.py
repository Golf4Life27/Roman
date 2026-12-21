from datetime import datetime, timezone

from romanfeed import narration, refresh, shorts
from romanfeed.config import AudioSettings, ChannelConfig, ChannelInfo, PublishSettings, ShortsSettings, VideoSettings
from romanfeed.sources.base import ImageAsset


def _a(**kw):
    base = dict(asset_id="esa:heic0001a", title="Spiral galaxy NGC 1300", url="", source="ESA/Hubble",
                description="NGC 1300 is a barred spiral galaxy. It lies about 61 million light-years away "
                            "in the constellation of Eridanus.", date="2026-12-10")
    base.update(kw)
    return ImageAsset(**base)


def test_window_voices_and_imagine_half():
    s = ShortsSettings(refresh_from="2026-12-22", refresh_until="2027-01-04",
                       refresh_voices=["en-US-Chirp3-HD-Puck", "en-US-Chirp3-HD-Kore"])
    on = datetime(2026, 12, 23, 18, tzinfo=timezone.utc)
    assert refresh.in_window(s, on) and not refresh.in_window(s, datetime(2027, 1, 6, 18, tzinfo=timezone.utc))
    assert refresh.voice_for(s, "x") == refresh.voice_for(s, "x")
    assert {refresh.voice_for(s, f"id{i}") for i in range(20)} == set(s.refresh_voices)
    assert [n for n in range(8) if refresh.imagine_due(s, n, on)] == [2, 3, 6, 7]
    assert refresh.voice_tag("en-US-Chirp3-HD-Kore") == "voice-kore"


def test_news_opener_only_for_recent_pictures():
    now = datetime(2026, 12, 23, 18, tzinfo=timezone.utc)
    assert refresh.news_opener(_a(), now) == ("This picture came out on December 10. "
                                              "You're one of the first people to ever see it.")
    assert refresh.news_opener(_a(date="2026-10-01"), now) is None
    assert refresh.news_opener(_a(date=""), now) is None


def test_imagined_script_keeps_the_facts_and_labels_the_rest():
    a = _a()
    lines = refresh.imagine_lines(a)
    assert lines[0] == refresh.IMAGINE_MARK and "comments" in lines[-1]
    script = narration.hook_script(a, full_label="8-hour", imagine=lines)
    assert "61 million" in script and refresh.IMAGINE_MARK in script
    # the real fact comes before the imagined part, and captions keep both
    assert script.index("61 million") < script.index(refresh.IMAGINE_MARK) < script.index(" The full ")
    plain = narration.hook_script(a, full_label="8-hour")
    assert refresh.IMAGINE_MARK not in plain


def _cfg() -> ChannelConfig:
    return ChannelConfig(
        channel=ChannelInfo(slug="chan", name="Space Screens", handle="@SpaceScreens"),
        video=VideoSettings(), sources=[], audio=AudioSettings(allow_placeholder=True),
        publish=PublishSettings(mode="upload", privacy="public"), shorts=ShortsSettings(),
    )


def test_metadata_labels_imagined_and_new():
    a = _a()
    md = shorts.short_metadata(_cfg(), a, shorts.Parent("p", "VID8h", 28800, ""), [], hook=True,
                               script="x", imagined=True, news=True, voice="en-US-Chirp3-HD-Kore")
    assert md.title.startswith("NEW: ") and "What Might Live There?" in md.title
    assert refresh.IMAGINED_NOTE in md.description
    assert {refresh.IMAGINED_TAG, refresh.NEWS_TAG, "voice-kore"} <= set(md.tags)
