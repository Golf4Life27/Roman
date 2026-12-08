from pathlib import Path

import pytest
from PIL import Image

from romanfeed import roman_first as rf


def test_data_file_is_complete_and_from_nasa():
    cat = rf.load()
    assert cat.base.startswith("https://assets.science.nasa.gov/")
    assert cat.news.startswith("https://www.nasa.gov/")
    assert len(cat.shorts) == 7
    ids = [e.id for e in cat.shorts]
    assert len(set(ids)) == len(ids)
    hooks = [e.hook.lower() for e in cat.shorts]
    assert len(set(hooks)) == len(hooks), "every Short gets its own hook"
    for e in cat.shorts:
        assert e.page.startswith("https://science.nasa.gov/missions/roman-space-telescope/")
        assert e.credit.startswith("NASA")
        assert e.file and not e.file.startswith("http")
        t = rf.short_title(e)
        assert len(t) <= 100
        assert e.target.lower().split()[0] in t.lower() or e.target.lower() in t.lower()
    assert len(cat.long) >= 20
    for im in cat.long:
        assert cat.entry_for(im.target) is not None, im.target


def test_every_short_title_carries_the_series():
    for e in rf.load().shorts:
        assert "Roman" in rf.short_title(e)


def test_pending_keeps_file_order():
    cat = rf.load()
    first = cat.shorts[0]
    assert rf.pending(cat, set())[0].id == first.id
    assert rf.pending(cat, {rf.asset_id(first.file)})[0].id == cat.shorts[1].id
    assert rf.pending(cat, {rf.asset_id(e.file) for e in cat.shorts}) == []


def test_asset_ids_are_stable_and_distinct():
    cat = rf.load()
    ids = {rf.asset_id(e.file) for e in cat.shorts}
    assert len(ids) == len(cat.shorts)
    assert all(i.startswith("roman-first:") and "%" not in i for i in ids)


def test_script_opens_on_the_hook():
    for e in rf.load().shorts:
        s = rf.script(e)
        assert s.split()[0].lower() == e.hook.split()[0].lower()


def test_cards_render():
    e = rf.load().shorts[0]
    for layer in (rf.hook_card(e, 1080, 1920), rf.name_layer(e, 1080, 1920)):
        assert layer.size == (1080, 1920) and layer.mode == "RGBA"
        assert layer.getbbox() is not None


def test_long_title_is_searchable():
    assert rf.LONG_TITLE.startswith("Roman Space Telescope First Images | 8 Hours")
    assert len(rf.LONG_TITLE) <= 100


def test_fetch_cuts_big_images_down(tmp_path, monkeypatch):
    big = tmp_path / "src.jpg"
    Image.new("RGB", (rf.MAX_EDGE * 2 + 400, 3000), (10, 20, 30)).save(big, "JPEG")
    data = big.read_bytes()

    class Resp:
        def __init__(self):
            pass

        def __enter__(self):
            return self

        def __exit__(self, *a):
            return False

        def raise_for_status(self):
            pass

        def iter_content(self, n):
            for i in range(0, len(data), n):
                yield data[i:i + n]

    monkeypatch.setattr(rf.requests, "get", lambda *a, **k: Resp())
    cat = rf.load()
    a = rf.fetch(cat, "releases/x/STScI-TEST.jpg", "Test Target", tmp_path)
    assert max(a.width, a.height) <= rf.MAX_EDGE
    assert a.local_path.exists() and a.asset_id == "roman-first:STScI-TEST"
    assert "roman space telescope" in a.keywords


def test_trim_edges_cuts_ragged_sides_only():
    from PIL import Image, ImageDraw

    from romanfeed.roman_first import trim_edges

    im = Image.new("RGB", (2000, 3000), (90, 70, 50))
    d = ImageDraw.Draw(im)
    for y in range(0, 3000, 200):
        d.rectangle((0, y, 40 + (y % 400) // 4, y + 100), fill=0)
        d.rectangle((1950, y + 50, 2000, y + 150), fill=0)
    out = trim_edges(im)
    assert out.height == 3000 and 1800 < out.width < 1910
    dark = Image.new("RGB", (1000, 800), 0)  # a coronagraph's dark field stays whole
    assert trim_edges(dark).size == (1000, 800)
