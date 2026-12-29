"""The disk-shape of a run: what the extra-length cuts leave behind.

An 8h cut is ~13 GB of stream-copied clips and its silent intermediate is
another ~13 GB. The run has to hand that space back before the next cut starts,
so these tests drive `run()` with ffmpeg and YouTube stubbed out and assert on
which files survive each stage."""
from __future__ import annotations

import types
from pathlib import Path

import pytest

from romanfeed import pipeline
from romanfeed.config import AudioSettings, ChannelConfig, ChannelInfo, PublishSettings, SourceSettings, VideoSettings


def _cfg(extra_hours: list[float]) -> ChannelConfig:
    return ChannelConfig(
        channel=ChannelInfo(slug="testchan", name="Test Channel"),
        video=VideoSettings(images_per_video=2, seconds_per_image=1, extra_lengths_hours=extra_hours),
        sources=[SourceSettings(type="nasa_images")],
        audio=AudioSettings(allow_placeholder=True),
        publish=PublishSettings(mode="dry-run"),
    )


@pytest.fixture
def stub_run(monkeypatch, sample_asset, tmp_path):
    """Everything expensive replaced by a file-touch, so the only real thing
    under test is which paths the pipeline creates and removes."""
    track = types.SimpleNamespace(publishable=True, title="t", id="t")

    def fake_soundtrack(_library, **kw):
        out = Path(kw["out_path"])
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(b"audio")
        return out, [track]

    def fake_render(assets, cfg, *, work_dir, audio_path, out_path, seconds_per_image=None, opener=False):
        clips_dir = Path(work_dir) / "clips"
        clips_dir.mkdir(parents=True, exist_ok=True)
        clips = []
        for i in range(len(assets)):
            c = clips_dir / f"{i:04d}.mp4"
            c.write_bytes(b"clip")
            clips.append(c)
        # what the real function does: stitch, mux, then drop the intermediate
        (Path(work_dir) / "silent.mp4").write_bytes(b"silent")
        Path(out_path).write_bytes(b"video")
        (Path(work_dir) / "silent.mp4").unlink()
        first = clips_dir / "opener.mp4"
        first.write_bytes(b"opener")
        return Path(out_path), clips, first

    def fake_concat(clips, out_path):
        Path(out_path).write_bytes(b"silent" * len(clips))
        return Path(out_path)

    muxed: list[bool] = []

    def fake_mux(video, audio, out_path, *, faststart=True):
        muxed.append(faststart)
        assert Path(video).exists(), "silent intermediate must still exist at mux time"
        Path(out_path).write_bytes(b"cut")
        return Path(out_path)

    monkeypatch.setattr(pipeline, "build_source", lambda s: types.SimpleNamespace(name="stub", fetch=lambda: [sample_asset]))
    monkeypatch.setattr(pipeline, "select_assets", lambda *a, **kw: [sample_asset, sample_asset])
    monkeypatch.setattr(pipeline, "open_library", lambda *a, **kw: object())
    monkeypatch.setattr(pipeline, "build_soundtrack", fake_soundtrack)
    monkeypatch.setattr(pipeline, "render_video_with_clips", fake_render)
    monkeypatch.setattr(pipeline, "concat_clips", fake_concat)
    monkeypatch.setattr(pipeline, "render_dark_clip", lambda cfg, work, seconds_per_image=None: (Path(work) / "clips" / "dark.mp4"))
    monkeypatch.setattr(pipeline, "mux_audio", fake_mux)
    monkeypatch.setattr(pipeline, "probe_duration", lambda p: 60.0)
    monkeypatch.setattr(pipeline, "build_metadata", lambda *a, **kw: types.SimpleNamespace(title="T", privacy="private"))
    monkeypatch.setattr(pipeline, "publish", lambda path, meta, mode, thumbnail=None: None)
    return muxed


def test_extra_cut_intermediate_is_deleted_before_the_next_one(stub_run, tmp_path):
    opts = pipeline.RunOptions(data_dir=tmp_path / "data", output_dir=tmp_path / "out", keep_work=True, seed="s")
    res = pipeline.run(_cfg([3, 8]), opts)

    work = tmp_path / "data" / "work" / Path(res.video_path).stem
    assert res.video_path.exists()
    assert [p.name for p in sorted(work.glob("silent*.mp4"))] == []   # no 13 GB leftovers
    assert (work / "clips").exists() and list((work / "clips").glob("*.mp4"))  # clips survive
    assert len(res.extra_cuts) == 2
    assert all(p.exists() for _, p, _ in res.extra_cuts)


def test_long_cuts_skip_faststart(stub_run, tmp_path):
    opts = pipeline.RunOptions(data_dir=tmp_path / "data", output_dir=tmp_path / "out", seed="s")
    pipeline.run(_cfg([8]), opts)
    # one mux per extra cut; the primary one happens inside the stubbed render
    assert stub_run == [False]


def test_disk_free_is_logged_around_each_cut(stub_run, tmp_path, caplog):
    caplog.set_level("INFO", logger="romanfeed.pipeline")
    opts = pipeline.RunOptions(data_dir=tmp_path / "data", output_dir=tmp_path / "out", seed="s")
    pipeline.run(_cfg([8]), opts)

    disk = [r.getMessage() for r in caplog.records if r.getMessage().startswith("disk free:")]
    assert any("before render" in m for m in disk)
    assert any("before 8h cut" in m for m in disk)
    assert any("after 8h upload" in m for m in disk)


def test_every_cut_is_published_with_its_own_thumbnail(stub_run, monkeypatch, tmp_path):
    sent: list[tuple[str, Path | None]] = []
    monkeypatch.setattr(pipeline, "publish", lambda path, meta, mode, thumbnail=None: sent.append((Path(path).name, thumbnail)))
    labels: list[str] = []
    real = pipeline.make_thumbnail

    def spy(image, out, *, length_label, **kw):
        labels.append(length_label)
        return real(image, out, length_label=length_label, **kw)

    monkeypatch.setattr(pipeline, "make_thumbnail", spy)
    opts = pipeline.RunOptions(data_dir=tmp_path / "data", output_dir=tmp_path / "out", seed="s")
    res = pipeline.run(_cfg([8]), opts)

    assert [name for name, _ in sent] == [res.video_path.name, res.extra_cuts[0][1].name]
    for name, thumb in sent:
        assert thumb is not None and thumb.exists()
        assert thumb.name == name.replace(".mp4", ".thumb.jpg")
        assert thumb.parent == res.video_path.parent
    # 2 images x 1 s is the primary; the 8h cut repeats them to 8 hours
    assert labels == ["1 Minute", "8 Hours"]


def test_the_long_videos_are_booked_for_the_evening(stub_run, tmp_path, monkeypatch):
    from datetime import datetime, timedelta, timezone

    at = (datetime.now(timezone.utc) + timedelta(hours=9)).replace(second=0, microsecond=0)
    sent = []
    monkeypatch.setattr(pipeline.schedule, "daily_time", lambda hhmm, now: at)
    monkeypatch.setattr(pipeline, "publish", lambda path, meta, mode, thumbnail=None: sent.append(meta.publish_at))
    pipeline.run(_cfg([8]), pipeline.RunOptions(data_dir=tmp_path / "data", output_dir=tmp_path / "out", seed="s"))
    gap = timedelta(minutes=30)
    assert sent == [pipeline.schedule.rfc3339(at), pipeline.schedule.rfc3339(at + gap)]


def _upload_cfg(extra):
    cfg = _cfg(extra)
    cfg.publish.mode, cfg.publish.publish_at = "upload", "20:00"
    return cfg


def test_a_run_for_tomorrow_is_named_and_booked_for_tomorrow(stub_run, tmp_path, monkeypatch):
    """At 10pm, with today's pair made, daily_time would say "at once"."""
    from datetime import date, datetime, timezone

    from romanfeed.state import Ledger

    class Now(datetime):
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 30, 4, 0, tzinfo=timezone.utc)

    monkeypatch.setattr(pipeline, "datetime", Now)
    monkeypatch.setattr(pipeline.schedule, "due_day", lambda hhmm, now, done: None if done(date(2026, 12, 30)) else date(2026, 12, 30))
    sent = []
    monkeypatch.setattr(pipeline, "publish",
                        lambda path, meta, mode, thumbnail=None: sent.append((path.name, meta.publish_at)) or f"id{len(sent)}")
    cfg = _upload_cfg([8])
    pipeline.run(cfg, pipeline.RunOptions(data_dir=tmp_path / "data", output_dir=tmp_path / "out"))
    assert sent == [("testchan-2026-12-30.mp4", "2026-12-31T02:00:00Z"), ("testchan-2026-12-30-8h.mp4", "2026-12-31T02:30:00Z")]
    with Ledger(tmp_path / "data" / "state.db") as led:
        assert pipeline.due_day(cfg, led) is None


def test_a_failed_long_cut_still_leaves_the_first_video_on_record(stub_run, tmp_path, monkeypatch):
    from romanfeed.state import Ledger

    monkeypatch.setattr(pipeline, "publish", lambda path, meta, mode, thumbnail=None: "one")
    monkeypatch.setattr(pipeline, "mux_audio", lambda *a, **kw: (_ for _ in ()).throw(RuntimeError("disk full")))
    cfg = _upload_cfg([8])
    with pytest.raises(RuntimeError):
        pipeline.run(cfg, pipeline.RunOptions(data_dir=tmp_path / "data", output_dir=tmp_path / "out"))
    with Ledger(tmp_path / "data" / "state.db") as led:
        assert [v.youtube_id for v in led.videos("testchan")] == ["one"]


def test_a_test_upload_does_not_count_as_the_days_video(stub_run, tmp_path, monkeypatch):
    from romanfeed.state import Ledger

    monkeypatch.setattr(pipeline, "publish", lambda path, meta, mode, thumbnail=None: "t")
    cfg = _upload_cfg([])
    pipeline.run(cfg, pipeline.RunOptions(data_dir=tmp_path / "data", output_dir=tmp_path / "out", private_test=True))
    with Ledger(tmp_path / "data" / "state.db") as led:
        assert pipeline.due_day(cfg, led) is not None
        assert led.videos("testchan")[0].video_slug.endswith("-test")
