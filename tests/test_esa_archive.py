"""The record shapes here are copied from live ESA/Hubble archive responses."""
from __future__ import annotations

import pytest
import requests

from romanfeed.config import SourceSettings
from romanfeed.curation.selector import looks_unsuitable
from romanfeed.sources.esa_archive import EsaArchive, _best_resource, _credit, _keywords, _text


def _record(image_id="heic2017a", title="Hubble's View of Jupiter", **over):
    """A trimmed copy of a real record, keeping the fields the source reads."""
    rec = {
        "ID": image_id,
        "Title": title,
        "Credit": "ESA/Hubble & NASA, A. Simon",
        "Description": "This latest image of the Tarantula Nebula was taken in 2020.",
        "Date": "2020-09-17T19:00:00",
        "Type": "Collection",
        "Subject.Category": ["Nebulae > Star Formation"],
        "Subject.Name": ["Tarantula Nebula"],
        "formats_url": {
            "large": "https://cdn.esahubble.org/archives/images/large/heic2017a.jpg",
            "original": "https://esahubble.org/media/archives/images/original/heic2017a.tif",
        },
        "Resources": [
            {"ResourceType": "Original", "MediaType": "Image",
             "URL": "https://esahubble.org/media/archives/images/original/heic2017a.tif",
             "Dimensions": [4000, 3000]},
            {"ResourceType": "Large", "MediaType": "Image",
             "URL": "https://cdn.esahubble.org/archives/images/large/heic2017a.jpg",
             "Dimensions": [4000, 3000]},
            {"ResourceType": "Small", "MediaType": "Image",
             "URL": "https://cdn.esahubble.org/archives/images/screen/heic2017a.jpg",
             "Dimensions": [1280.0, 1059]},
        ],
    }
    rec.update(over)
    return rec


def _settings(**opts):
    return SourceSettings(type="esa_archive", min_width=1600, options=opts)


def _source(monkeypatch, pages, **opts):
    """Build a source whose category fetches return canned records."""
    src = EsaArchive(_settings(**opts))
    monkeypatch.setattr(EsaArchive, "_category", lambda self, cat: pages.get(cat, []))
    return src


def test_prefers_the_large_jpeg_over_the_tiff_original():
    """Same pixels either way; the TIFF is several times the bytes."""
    url, w, h = _best_resource(_record())
    assert url.endswith("large/heic2017a.jpg")
    assert (w, h) == (4000, 3000)


def test_takes_the_tiff_when_it_is_the_only_image():
    rec = _record()
    rec["Resources"] = [r for r in rec["Resources"] if r["ResourceType"] == "Original"]
    url, w, _ = _best_resource(rec)
    assert url.endswith(".tif")
    assert w == 4000


def test_falls_back_to_formats_url_without_a_resources_array():
    rec = _record()
    del rec["Resources"]
    url, w, h = _best_resource(rec)
    assert url.endswith("large/heic2017a.jpg")
    assert (w, h) == (0, 0)  # unknown, so the download-time check decides


def test_string_dimensions_are_handled():
    """Live records mix ints and strings like "1663.0"."""
    rec = _record()
    rec["Resources"] = [{"ResourceType": "Large", "MediaType": "Image",
                         "URL": "https://x/large.jpg", "Dimensions": ["1663.0", "1375"]}]
    _, w, h = _best_resource(rec)
    assert (w, h) == (1663, 1375)


def test_small_images_are_dropped_without_downloading(monkeypatch):
    """Dimensions arrive with the listing, so this costs no bandwidth."""
    small = _record("potw1234a", "A Small Nebula")
    small["Resources"] = [{"ResourceType": "Large", "MediaType": "Image",
                           "URL": "https://x/small.jpg", "Dimensions": [800, 600]}]
    src = _source(monkeypatch, {"nebulae": [_record(), small]}, categories=["nebulae"])
    assets = src.fetch()
    assert [a.asset_id for a in assets] == ["esa:heic2017a"]


def test_one_image_in_two_categories_is_returned_once(monkeypatch):
    src = _source(monkeypatch, {"nebulae": [_record()], "galaxies": [_record()]},
                  categories=["nebulae", "galaxies"])
    assert len(src.fetch()) == 1


def test_a_failing_category_does_not_lose_the_others(monkeypatch):
    src = EsaArchive(_settings(categories=["nebulae", "galaxies"]))

    def flaky(self, category):
        if category == "nebulae":
            raise requests.RequestException("archive down")
        return [_record("potw9999a", "A Spiral Galaxy")]

    monkeypatch.setattr(EsaArchive, "_category", flaky)
    assets = src.fetch()
    assert [a.asset_id for a in assets] == ["esa:potw9999a"]


def test_credit_and_licence_come_straight_from_the_record(monkeypatch):
    """No scraping prose for a credit, unlike the NASA path."""
    src = _source(monkeypatch, {"nebulae": [_record()]}, categories=["nebulae"])
    a = src.fetch()[0]
    assert a.credit == "ESA/Hubble & NASA, A. Simon"
    assert a.licence == "cc-by"
    assert a.source == "ESA/Hubble"


def test_id_prefix_and_label_keep_two_archives_apart(monkeypatch):
    """Hubble and Webb are two source blocks; their ids must not collide."""
    src = _source(monkeypatch, {"nebulae": [_record()]}, categories=["nebulae"],
                  base_url="https://esawebb.org", id_prefix="esawebb", label="ESA/Webb")
    a = src.fetch()[0]
    assert a.asset_id == "esawebb:heic2017a"
    assert a.source == "ESA/Webb"


def test_category_keywords_survive_the_curation_filter(monkeypatch):
    """The filter needs a sky word or it rejects everything these return."""
    src = _source(monkeypatch, {"nebulae": [_record()]}, categories=["nebulae"])
    a = src.fetch()[0]
    assert "Nebulae" in a.keywords  # "Nebulae > Star Formation" split on ">"
    assert not looks_unsuitable(a)


def test_hardware_titles_are_still_rejected(monkeypatch):
    """Sky-only categories are requested, but the filter stays the backstop."""
    src = _source(monkeypatch, {"nebulae": [_record("opo0001a", "Hubble Servicing Mission 4")]},
                  categories=["nebulae"])
    assert looks_unsuitable(src.fetch()[0])


@pytest.mark.parametrize("field", ["ID", "Resources"])
def test_records_missing_essentials_are_skipped(monkeypatch, field):
    rec = _record()
    del rec[field]
    if field == "Resources":
        del rec["formats_url"]
    src = _source(monkeypatch, {"nebulae": [rec]}, categories=["nebulae"])
    assert src.fetch() == []


# --- bytes-repr decoding -----------------------------------------------
# Djangoplicity's JSON export serialises Python bytes, so live records arrive
# with text fields like "b'Galaxy NGC 2525'". Runs #16, #18 and #19 published
# those wrappers into on-screen captions and chapter lists.

def test_text_unwraps_a_bytes_repr():
    assert _text("b'Galaxy NGC 2525'") == "Galaxy NGC 2525"
    assert _text('b"Hubble\'s newest camera"') == "Hubble's newest camera"
    # Escaped UTF-8 must return the real character, not \xe2\x80\x99.
    assert _text(r"b'Abell\xe2\x80\x99s richest cluster'") == "Abell\u2019s richest cluster"
    assert _text(b"Sombrero galaxy") == "Sombrero galaxy"


def test_text_leaves_ordinary_strings_alone():
    assert _text("Galaxy NGC 2525") == "Galaxy NGC 2525"
    # A title that merely begins with b must survive untouched.
    assert _text("bright star cluster") == "bright star cluster"
    assert _text("b") == "b"
    # A malformed repr falls back rather than raising.
    assert _text("b'unterminated") == "b'unterminated"
    assert _text(None) == ""
    assert _text("") == ""


def test_asset_fields_are_decoded(monkeypatch):
    """Title, credit, description, date and keywords must all come out clean.

    Credit matters most: ESA imagery is CC BY 4.0, whose attribution term
    requires the credit be reproduced clearly and unaltered.
    """
    rec = _record(
        title="b'Galaxy NGC 2525'",
        Credit=r"b'ESA/Hubble & NASA, A. Riess and the SH0ES team'",
        Description=r"b'Pictured here is the captivating galaxy NGC 2525.'",
        Date="b'2020-10-01T06:00:00'",
        **{"Subject.Category": ["b'Galaxies > Spiral'"]},
    )
    src = _source(monkeypatch, {"galaxies": [rec]}, categories=["galaxies"])
    asset = src.fetch()[0]

    assert asset.title == "Galaxy NGC 2525"
    assert asset.credit == "ESA/Hubble & NASA, A. Riess and the SH0ES team"
    assert asset.description == "Pictured here is the captivating galaxy NGC 2525."
    assert asset.date == "2020-10-01"
    assert not any(k.startswith("b'") for k in asset.keywords), asset.keywords
    # The decoded keywords must still let the curation filter accept the image.
    assert not looks_unsuitable(asset)


def test_decoded_title_still_falls_back_to_the_id(monkeypatch):
    rec = _record(title="")
    src = _source(monkeypatch, {"galaxies": [rec]}, categories=["galaxies"])
    assert src.fetch()[0].title == "heic2017a"


def test_credit_separates_a_glued_acknowledgement():
    """ESA runs the acknowledgement straight onto the credit with no break."""
    assert _credit("b'ESA/Hubble & NASA, A. RiessAcknowledgment: Mahdi Zamani'") == (
        "ESA/Hubble & NASA, A. Riess \u2014 Acknowledgment: Mahdi Zamani")
    assert _credit("ESA/Hubble & NASA, J. LeeAcknowledgement: Leo Shatz") == (
        "ESA/Hubble & NASA, J. Lee \u2014 Acknowledgement: Leo Shatz")
    # Already separated, or absent: left alone.
    assert _credit("ESA/Hubble & NASA") == "ESA/Hubble & NASA"
    assert _credit("ESA/Hubble, A. Simon. Acknowledgment: X") == (
        "ESA/Hubble, A. Simon. Acknowledgment: X")


def _paged(monkeypatch, pages: dict[str, list[dict]]):
    src = EsaArchive(_settings())
    calls = []

    def get(self, url):
        calls.append(url)
        if url not in pages:
            raise requests.HTTPError("404")
        return pages[url]

    monkeypatch.setattr(EsaArchive, "_get", get)
    return src, calls


def test_category_reads_every_page(monkeypatch):
    base = "https://esahubble.org/images/archive/category/nebulae"
    src, calls = _paged(monkeypatch, {
        f"{base}/json/": [_record("a"), _record("b")],
        f"{base}/json/page/2/": [_record("c")],
    })
    assert [r["ID"] for r in src._category("nebulae")] == ["a", "b", "c"]
    assert calls[-1] == f"{base}/json/page/3/"   # stopped at the missing page


def test_a_site_that_ignores_the_page_number_is_read_once(monkeypatch):
    base = "https://esahubble.org/images/archive/category/nebulae"
    first = [_record("a"), _record("b")]
    src, calls = _paged(monkeypatch, {f"{base}/json/": first, f"{base}/json/page/2/": first,
                                      f"{base}/json/page/3/": first})
    assert [r["ID"] for r in src._category("nebulae")] == ["a", "b"]
    assert len(calls) == 2


def test_other_sort_orders_reach_more_of_a_site_that_serves_one_page(monkeypatch):
    base = "https://esahubble.org/images/archive/category/nebulae/json/"
    src, calls = _paged(monkeypatch, {base: [_record("a"), _record("b")], f"{base}page/2/": [_record("a")],
                                      f"{base}?sort=release_date": [_record("b"), _record("c")]})
    src.sorts = ["-release_date", "release_date"]   # the first one fails: the rest still count
    assert [r["ID"] for r in src._category("nebulae")] == ["a", "b", "c"]


def test_a_slow_page_is_tried_again_before_the_listing_stops(monkeypatch):
    import romanfeed.sources.esa_archive as mod
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    base = "https://esahubble.org/images/archive/category/galaxies"
    src = EsaArchive(_settings())
    tries = {"n": 0}

    def get(self, url):
        if url == f"{base}/json/":
            return [_record("a")]
        if url == f"{base}/json/page/2/":
            tries["n"] += 1
            if tries["n"] < 3:
                raise requests.Timeout("slow")
            return [_record("b")]
        raise requests.HTTPError("404")

    monkeypatch.setattr(EsaArchive, "_get", get)
    assert [r["ID"] for r in src._category("galaxies")] == ["a", "b"]
    assert tries["n"] == 3


def test_a_passing_400_is_tried_again_and_a_missing_page_is_not(monkeypatch):
    import romanfeed.sources.esa_archive as mod
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    calls = []

    def get(self, url):
        calls.append(url)
        resp = requests.Response()
        if url.endswith("/page/2/"):
            resp.status_code = 404
        elif len(calls) == 1:
            resp.status_code = 400
        else:
            return [_record("a")]
        raise requests.HTTPError("x", response=resp)

    monkeypatch.setattr(EsaArchive, "_get", get)
    assert [r["ID"] for r in EsaArchive(_settings())._category("galaxies")] == ["a"]
    assert len(calls) == 3


def test_a_page_that_keeps_failing_stops_the_listing_with_a_warning(monkeypatch, caplog):
    import logging
    import romanfeed.sources.esa_archive as mod
    monkeypatch.setattr(mod.time, "sleep", lambda s: None)
    base = "https://esahubble.org/images/archive/category/galaxies"
    src = EsaArchive(_settings())
    calls = []

    def get(self, url):
        calls.append(url)
        if url == f"{base}/json/":
            return [_record("a")]
        raise requests.ConnectionError("dropped")

    monkeypatch.setattr(EsaArchive, "_get", get)
    with caplog.at_level(logging.WARNING):
        assert [r["ID"] for r in src._category("galaxies")] == ["a"]
    assert calls.count(f"{base}/json/page/2/") == mod.PAGE_TRIES
    assert "stopped at page 2" in caplog.text


def test_the_webb_categories_are_ones_the_site_has():
    from romanfeed.config import load_config
    cfg = load_config("config/channels/deep-space-ambient.yaml")
    webb = [s for s in cfg.sources if s.options.get("base_url") == "https://esawebb.org"]
    assert webb and set(webb[0].options["categories"]) <= {
        "nebulae", "galaxies", "stars", "quasarsblackholes", "exoplanets"}


def test_an_observatory_archive_keeps_only_free_observations(monkeypatch):
    from romanfeed.config import load_config
    cfg = load_config("config/channels/deep-space-ambient.yaml")
    src = next(EsaArchive(s) for s in cfg.sources if s.options.get("label") == "NOIRLab")
    src.categories = ["nebulae"]

    def rec(i, title="b'IC 417'", kind="Observation", rights="b'Creative Commons Attribution 4.0 International License'", dims=(3000, 2000)):
        return {"ID": i, "Title": title, "Type": kind, "Rights": rights, "Credit": "b'NOIRLab/NSF/AURA'", "Subject.Name": ["IC 417"],
                "Resources": [{"ResourceType": "Large", "MediaType": "Image", "URL": f"https://x/large/{i}.jpg", "Dimensions": list(dims)},
                              ], "formats_url": {"publicationjpg": f"https://x/publicationjpg/{i}.jpg"}}

    monkeypatch.setattr(EsaArchive, "_category", lambda self, c: [
        rec("ok"), rec("art", kind="Artwork"), rec("spectrum", title="b'The red IGRINS-2 spectrum (no labels)'"),
        rec("marked", title="b'IC 417 (annotated)'"), rec("plain", title="b'IC 417 (unannotated)'"),
        rec("other", rights="b'All rights reserved'"), rec("huge", dims=(55536, 30291)),
        rec("CG4_DSS_16b_BRI"), rec("wide", title="b'NGC 772 Wide-Field View'"),
        rec("field", title="b'Field around GRB 250702B'"), rec("sn", title="b'SN2002ic'"),
        rec("snhost", title="b'Supernova SN2011fe in M101'"),
        rec("imager", title="b'Wide Field Imager view of a spiral'")])
    got = {a.asset_id: a for a in src.fetch()}
    assert set(got) == {"noirlab:ok", "noirlab:plain", "noirlab:huge", "noirlab:imager", "noirlab:snhost"}
    assert got["noirlab:huge"].url.endswith("publicationjpg/huge.jpg") and got["noirlab:huge"].width == 4000
    assert "nebulae" in got["noirlab:ok"].keywords and got["noirlab:ok"].source == "NOIRLab"


def test_one_slow_category_does_not_hold_up_the_render(monkeypatch, caplog):
    import romanfeed.sources.esa_archive as mod
    clock = iter(range(0, 100000, 700))
    monkeypatch.setattr(mod.time, "monotonic", lambda: next(clock))
    src = EsaArchive(_settings())
    n = iter(range(1000))
    monkeypatch.setattr(EsaArchive, "_get", lambda self, url: [_record(f"r{next(n)}")])
    assert len(src._category("galaxies")) == 2
    assert "over 20 minutes" in caplog.text
