from datetime import date

import pytest
from pathlib import Path

from romanfeed.audio.library import Track
from romanfeed.config import load_config
from romanfeed.publish.metadata import build_metadata, pick_subject
from romanfeed.publish.youtube import request_body
from romanfeed.sources.base import ImageAsset

ROOT = Path(__file__).resolve().parents[1]


def _asset(i, title, kw=()):
    return ImageAsset(asset_id=f"nasa:{i}", title=title, url="", source="NASA Image Library", credit="NASA/ESA/CSA/STScI", keywords=list(kw))


def test_subject_and_title():
    cfg = load_config(ROOT / "config/channels/deep-space-ambient.yaml")
    assets = [_asset(i, f"Carina Nebula {i}", ["nebula"]) for i in range(80)]
    meta = build_metadata(cfg, assets, [Track("t", Path("t.m4a"), "ambient", "owned", title="Drift")], seconds_per_image=45, when=date(2026, 9, 5))
    assert meta.title == "Carina Nebula 0 by Webb | Nebulae | 1 Hour Relaxing Space Video for Sleep | Telescope Screensaver"
    assert "ABOUT SPACE SCREENS" in meta.description
    assert "Not affiliated" in meta.description
    assert "0:00 Carina Nebula 0" in meta.description
    assert "45:00 Carina Nebula 60" in meta.description
    assert "NASA/ESA/CSA/STScI" in meta.description
    assert "Drift" in meta.description
    assert meta.privacy == "public" and meta.made_for_kids is False
    body = request_body(meta)
    assert body["status"]["privacyStatus"] == "public"
    assert body["snippet"]["categoryId"] == "28"


def test_length_text():
    from romanfeed.publish.metadata import length_text

    assert length_text(48) == "1 Minute"
    assert length_text(600) == "10 Minutes"
    assert length_text(3600) == "1 Hour"
    assert length_text(8 * 3600 + 30) == "8 Hours"


def test_pick_subject_roman_wins():
    assets = [_asset(1, "x", ["roman"]), _asset(2, "Whirlpool galaxy")]
    assert pick_subject(assets) == "Roman Telescope Images"
    assert pick_subject([_asset(3, "Something")]) == "Deep Space"


def test_private_test_forces_private_and_permits_placeholder(tmp_path, monkeypatch):
    """The private_test path must never produce a public upload."""
    import romanfeed.pipeline as pl
    from romanfeed.audio.library import Track
    from romanfeed.config import load_config

    cfg = load_config(ROOT / "config/channels/deep-space-ambient.yaml")
    cfg.publish.privacy = "public"
    captured = {}

    class FakeSrc:
        name = "fake"
        def fetch(self):
            return [_asset(i, f"Nebula {i}", ["nebula"]) for i in range(3)]

    monkeypatch.setattr(pl, "build_source", lambda s: FakeSrc())
    monkeypatch.setattr(pl, "select_assets", lambda cands, **kw: cands[:2])
    monkeypatch.setattr(pl, "build_soundtrack", lambda *a, **kw: (tmp_path / "s.m4a", [Track("p", tmp_path / "p.m4a", "ambient", "placeholder")]))
    monkeypatch.setattr(pl, "render_video_with_clips", lambda *a, **kw: (kw["out_path"].write_bytes(b"x"), []) and (kw["out_path"], [], None))
    monkeypatch.setattr(pl, "probe_duration", lambda p: 12.0)
    def fake_publish(video_path, meta, *, mode, thumbnail=None):
        captured["mode"], captured["privacy"], captured["title"] = mode, meta.privacy, meta.title
        return "vid123"
    monkeypatch.setattr(pl, "publish", fake_publish)

    res = pl.run(cfg, pl.RunOptions(images=2, seconds_per_image=6, data_dir=tmp_path / "d", output_dir=tmp_path / "o", private_test=True))
    assert captured == {"mode": "upload", "privacy": "private", "title": captured["title"]}
    assert captured["title"].startswith("[TEST] ")
    assert res.youtube_id == "vid123"

    # Without private_test, placeholder audio must block a real upload.
    cfg.publish.mode = "upload"
    with pytest.raises(RuntimeError, match="non-publishable"):
        pl.run(cfg, pl.RunOptions(images=2, seconds_per_image=6, data_dir=tmp_path / "d2", output_dir=tmp_path / "o2"))


def test_chapter_limit_keeps_description_under_the_cap():
    """An 8-hour cut has hundreds of chapters; unlimited, they'd eat the
    5000-character description and push the credits out of it."""
    from romanfeed.audio.library import Track
    from romanfeed.config import load_config
    from romanfeed.publish.metadata import build_metadata

    cfg = load_config(ROOT / "config/channels/deep-space-ambient.yaml")
    assets = [_asset(i, f"Nebula number {i}", ["nebula"]) for i in range(80)] * 8
    tracks = [Track("t", ROOT / "x.m4a", "ambient", "generated", title="Drift")]

    capped = build_metadata(cfg, assets, tracks, seconds_per_image=45, chapter_limit=80)
    assert len(capped.description) < 5000
    assert "IMAGE CREDITS" in capped.description      # credits survived
    assert "MUSIC" in capped.description
    assert capped.description.count("\n0:") + capped.description.count("\n1:") > 0
    assert "the sequence continues to" in capped.description
    assert "8 Hour" in capped.title or "Hour" in capped.title


def test_chapter_titles_cut_on_word_boundary():
    """Run #12 published '...interstellar material over 160,000 lig'."""
    from romanfeed.publish.metadata import _clip_title

    long = "Hubble views a spectacular supernova with interstellar material over 160,000 light-years away"
    out = _clip_title(long)
    assert len(out) <= 80
    assert out.endswith("…")
    assert not out.endswith("lig…")
    assert out.startswith("Hubble views a spectacular supernova")
    # Short titles pass through untouched, with whitespace tidied.
    assert _clip_title("  Soul   Nebula ") == "Soul Nebula"


def test_lead_name_strips_archive_furniture():
    """Archive titles carry instrument tags and subtitles that do not belong in
    a video title."""
    from romanfeed.publish.metadata import lead_name

    assert lead_name("NGC 3324 (NIRCam Image)") == "NGC 3324"
    assert lead_name("The Pillars of Creation (MIRI Image)") == "The Pillars of Creation"
    assert lead_name("Sombrero Galaxy (Wide Field Camera 3 Image)") == "Sombrero Galaxy"
    # A dash subtitle goes, including when a tag hides behind it.
    assert lead_name("Westerlund 2 - Hubble's 25th anniversary image") == "Westerlund 2"
    assert lead_name("NGC 3132 – the Southern Ring Nebula (NIRCam Image)") == "NGC 3132"
    # A hyphen inside a name is not a subtitle separator.
    assert lead_name("Herbig-Haro 46/47") == "Herbig-Haro 46/47"
    # Trailing ellipsis (an already-clipped title) and stray whitespace.
    assert lead_name("A galaxy far away…") == "A galaxy far away"
    assert lead_name("  Ring   Nebula  ") == "Ring Nebula"
    assert lead_name("") == ""


def test_lead_name_cuts_long_titles_at_a_word_boundary():
    from romanfeed.publish.metadata import lead_name

    lead = lead_name("Hubble Sees a Horsehead of a Different Color in Infrared Light")
    assert len(lead) <= 40
    assert lead == "Hubble Sees a Horsehead of a Different"
    assert not lead.endswith(" ")
    # A single unbroken word still gets cut to the limit.
    assert len(lead_name("N" * 60)) == 40


def test_title_stays_within_100_chars_with_a_very_long_lead():
    """Overflow comes out of the lead, not off the sleep phrase: the fixed
    "Telescope Screensaver" tail goes first, then the name is cut."""
    cfg = load_config(ROOT / "config/channels/deep-space-ambient.yaml")
    long_title = "Westerlund Two Bright Young Stars Flare in an Enormous Stellar Nursery"
    assets = [_asset(0, long_title, ["roman"])] + [_asset(i, f"Roman field {i}", ["roman"]) for i in range(1, 80)]
    meta = build_metadata(cfg, assets, [], seconds_per_image=45, when=date(2026, 9, 5))
    assert len(meta.title) <= 100
    assert meta.title.endswith(" | 1 Hour Relaxing Space Video for Sleep")
    assert "roman telescope images" in meta.tags
    lead = meta.title.split(" | ")[0].removesuffix(" by Webb")
    assert len(lead) >= 25  # the name keeps several words, not one
    assert lead.split()[-1] not in {"the", "of", "in", "and", "a"}
    assert lead and long_title.startswith(lead)  # shortened at a word boundary, not mid-word
    assert not lead.endswith(" ")


def test_different_first_assets_give_different_titles():
    """Identical titles run after run are what read as bulk uploads."""
    cfg = load_config(ROOT / "config/channels/deep-space-ambient.yaml")
    rest = [_asset(i, f"Carina Nebula {i}", ["nebula"]) for i in range(1, 80)]
    first = build_metadata(cfg, [_asset(0, "Ring Nebula (NIRCam Image)", ["nebula"])] + rest, [], seconds_per_image=45, when=date(2026, 9, 5))
    second = build_metadata(cfg, [_asset(0, "Helix Nebula (MIRI Image)", ["nebula"])] + rest, [], seconds_per_image=45, when=date(2026, 9, 5))
    assert first.title != second.title
    assert first.title.startswith("Ring Nebula") and second.title.startswith("Helix Nebula")
    # Same subject and length -- only the lead differs.
    assert first.title.replace("Ring", "X") == second.title.replace("Helix", "X")


def test_sleep_cut_title_and_dark_screen_chapter():
    from romanfeed.config import load_config
    from romanfeed.publish.metadata import build_metadata
    from romanfeed.sources.base import ImageAsset

    cfg = load_config("config/channels/deep-space-ambient.yaml")
    long_title = "Cosmic Cliffs in the Carina Nebula (NIRCam and MIRI Composite Image)"
    assets = [ImageAsset(asset_id=f"esawebb:{i}", title=f"{long_title} {i}", url="", source="ESA/Webb",
                         credit="NASA, ESA, CSA, STScI") for i in range(60)]
    meta = build_metadata(cfg, assets, [], seconds_per_image=45, chapter_limit=80,
                          total_seconds=28800, sleep=True, dark_after=2700)
    assert meta.title.startswith("Cosmic Cliffs") and "| 8 Hours Relaxing Space Video for Sleep" in meta.title
    assert "Dark Screen" not in meta.title and len(meta.title) <= 100  # the description says it
    assert " the | " not in meta.title  # a shrunk lead ends on a content word
    assert meta.description.startswith("8 Hours of deep sleep music")
    assert "45:00 Screen fades to black, music continues to 8:00:00" in meta.description
    # long chapter titles give way so the CC BY credits and hashtags survive
    assert len(meta.description) <= 5000
    assert "IMAGE CREDITS" in meta.description and meta.description.rstrip().endswith("#deepsleep")


def test_a_set_with_ground_pictures_does_not_claim_space_telescopes_only():
    from romanfeed.config import load_config
    from romanfeed.publish.metadata import build_metadata
    from romanfeed.sources.base import ImageAsset

    cfg = load_config("config/channels/deep-space-ambient.yaml")

    def pic(i, source, credit):
        return ImageAsset(asset_id=f"x:{i}", title=f"NGC {1000 + i} Nebula", url="", source=source, credit=credit)

    space = [pic(1, "ESA/Hubble", "ESA/Hubble & NASA"), pic(2, "ESA/Webb", "NASA, ESA, CSA")]
    ground = [pic(3, "NOIRLab", "KPNO/NOIRLab/NSF/AURA"), pic(4, "ESO", "ESO")]
    only_space = build_metadata(cfg, space, [], seconds_per_image=45).description
    assert "Hubble and Webb space telescope images" in only_space and "Real space telescope imagery" in only_space
    for sleep in (False, True):
        mixed = build_metadata(cfg, space + ground, [], seconds_per_image=45, sleep=sleep).description
        assert "Hubble, Webb and ground-based telescope images" in mixed
        assert "space telescope images" not in mixed and "Real space telescope" not in mixed
        assert "(NASA, ESA, NOIRLab, ESO)" in mixed and "- KPNO/NOIRLab/NSF/AURA" in mixed
    alone = build_metadata(cfg, ground, [], seconds_per_image=45).description
    assert "2 real ground-based telescope images" in alone


def test_long_credits_are_not_cut_in_the_middle():
    from romanfeed.config import load_config
    from romanfeed.publish.metadata import build_metadata
    from romanfeed.sources.base import ImageAsset

    cfg = load_config("config/channels/deep-space-ambient.yaml")
    pics = [ImageAsset(asset_id=f"x:{i}", title=f"NGC {i}", url="", source="NOIRLab", credit=f"Observer {i} " + "x" * 90) for i in range(80)]
    d = build_metadata(cfg, pics, [], seconds_per_image=45).description
    assert len(d) <= 5000 and "each credited on screen with its picture" in d and "#sleepmusic" in d


def test_a_ground_based_picture_on_the_hubble_archive_is_not_called_hubble():
    from romanfeed.telescopes import is_ground, telescope_short

    pic = ImageAsset(asset_id="esahubble:opo0820b", title="Ground-based image of Seyfert galaxy NGC 4395", url="",
                     source="ESA/Hubble", credit="NASA, ESA and Digitized Sky Survey 2", keywords=["Hubble"])
    assert telescope_short(pic) is None and is_ground(pic)
    # Most say "ESA/Hubble" in the credit line, for who processed them.
    for title, credit in (("Wide-field view of Messier 66 (ground-based image)", "NASA, ESA and Digitized Sky Survey 2. Acknowledgment: Davide De Martin (ESA/Hubble)"),
                          ("Wide-Field View of Arp 143", "ESA/Hubble, Digitized Sky Survey 2. Acknowledgement: D. De Martin")):
        pic = ImageAsset(asset_id="esa:y", title=title, url="", source="ESA/Hubble", credit=credit, keywords=["Hubble"])
        assert telescope_short(pic) is None and is_ground(pic)
    both = ImageAsset(asset_id="esa:z", title="Hubble sees a glittering globular cluster", url="", source="ESA/Hubble",
                      credit="NASA, ESA, ESO, Digitized Sky Survey, ESA/Hubble")
    assert telescope_short(both) == "Hubble"
    hubble = ImageAsset(asset_id="esahubble:x", title="Seyfert galaxy NGC 4395", url="", source="ESA/Hubble",
                        credit="NASA, ESA", keywords=["Hubble"])
    assert telescope_short(hubble) == "Hubble" and not is_ground(hubble)


def test_a_small_picture_does_not_lead_while_a_full_width_one_is_there():
    from romanfeed.telescopes import prefer_known_lead

    def pic(i, width, source="ESA/Hubble"):
        return ImageAsset(asset_id=f"x:{i}", title=f"NGC {i}", url="", source=source, width=width)

    small, ground, wide = pic(1, 1000), pic(2, 3000, "NOIRLab"), pic(3, 3000)
    assert prefer_known_lead([small, ground, wide])[0] is wide
    assert prefer_known_lead([small, ground])[0] is ground
    assert prefer_known_lead([ground, small]) == [ground, small]
    assert prefer_known_lead([small])[0] is small


def test_an_observatory_picture_is_never_credited_to_a_space_telescope_it_only_mentions():
    from romanfeed.telescopes import telescopes_for

    def named(title, credit, source="ESO"):
        return telescopes_for(ImageAsset(asset_id="x:1", title=title, url="", source=source, credit=credit))

    assert named("Centaurus A", "ESO/WFI (Optical); MPIfR/ESO/APEX/A.Weiss et al.") == []        # read as Roman's camera
    assert named("Messier 17", "ESO/INAF-VST/OmegaCAM. Acknowledgement: OmegaCen/Astro-WISE/Kapteyn Institute") == []
    assert named("The Horsehead Nebula", "T.A.Rector (NOIRLab/NSF/AURA) and Hubble Heritage Team", "NOIRLab") == []
    assert named("The Hubble Ultra Deep Field seen with MUSE", "ESO/MUSE HUDF collaboration") == []
    assert named("ALMA deep view of part of the Hubble Ultra Deep Field", "B. Saxton; ALMA (ESO/NAOJ/NRAO); NASA/ESA Hubble") == []
    assert named("Hubble image of NGC 6362", "ESA/Hubble & NASA") == ["hubble"]
    assert named("JWST Image of Galaxies", "NASA, ESA, CSA, and J. Lee (NOIRLab)", "NOIRLab") == ["webb"]


def test_a_ground_picture_whose_title_credits_hubble_is_left_out():
    from romanfeed.curation.selector import looks_unsuitable

    def pic(title):
        return ImageAsset(asset_id="esa:1", title=title, url="", source="ESA/Hubble", keywords=["Galaxies"])

    assert looks_unsuitable(pic("Hubble sees stars as numerous as grains of sand in nearby galaxy (ground-based image)"))
    assert not looks_unsuitable(pic("Arp 87 from the DSS (ground-based image)"))
