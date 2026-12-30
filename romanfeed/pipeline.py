"""The daily job: fetch -> curate -> render -> score -> publish -> record.

Every step writes to disk so a failed run can be inspected, and the ledger
is only updated after a successful render so a crash never burns images."""
from __future__ import annotations

import logging
import math
import shutil
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from pathlib import Path

from romanfeed.audio import build_soundtrack
from romanfeed.audio.composer import open_library
from romanfeed.config import ChannelConfig
from romanfeed.curation import select_assets
from romanfeed.publish import build_metadata, publish, schedule
from romanfeed.publish.metadata import length_text
from romanfeed.render import render_video_with_clips
from romanfeed.render.compose import concat_clips, mux_audio, render_dark_clip, repeat_order, sleep_cut_sequence
from romanfeed.render.ffmpeg import probe_duration
from romanfeed.render.thumbnail import make_thumbnail
from romanfeed.sources import build_source
from romanfeed.state import Ledger, VideoRecord
from romanfeed.telescopes import prefer_known_lead

log = logging.getLogger(__name__)


def log_disk_free(path: Path, where: str) -> None:
    """Log free space on the filesystem holding `path`.

    An 8h cut is ~13 GB and a CI runner has ~14 GB free, so a run that dies
    without a traceback is as likely to be a full disk as anything else. These
    lines turn that guess into a measurement in the job log."""
    try:
        free = shutil.disk_usage(path).free
    except OSError:  # pragma: no cover - path vanished under us
        return
    log.info("disk free: %.1f GB (%s)", free / (1024 ** 3), where)


SLEEP_THUMB_LINE = "DEEP SLEEP · DARK SCREEN"


def build_thumbnail(assets, seconds: float, out_path: Path, *, subject: str | None = None,
                    plate_rgb: tuple[int, int, int] | None = None) -> Path | None:
    """Thumbnail from the cut's first image -- the one its {lead} title names --
    with the cut's length as the headline. A failure here costs the custom
    thumbnail, not the video, so it is logged and the upload goes ahead."""
    lead = assets[0] if assets else None
    if lead is None or lead.local_path is None:
        log.warning("no lead image on disk for %s; uploading without a custom thumbnail", out_path.name)
        return None
    try:
        extra = {"plate_rgb": plate_rgb} if plate_rgb else {}
        if subject:
            return make_thumbnail(lead.local_path, out_path, length_label=length_text(seconds), subject=subject, **extra)
        return make_thumbnail(lead.local_path, out_path, length_label=length_text(seconds), **extra)
    except Exception as exc:  # Pillow on a corrupt file, disk full
        log.warning("thumbnail failed for %s: %s", out_path.name, exc)
        return None


@dataclass
class RunOptions:
    images: int | None = None
    seconds_per_image: float | None = None
    dry_run: bool | None = None  # None -> use config
    seed: str | None = None
    data_dir: Path = Path("data")
    output_dir: Path = Path("output")
    keep_work: bool = False
    # Smoke-test the upload chain: forces privacy=private, prefixes the title
    # with [TEST], and permits the in-house placeholder drone as audio.
    private_test: bool = False


@dataclass
class RunResult:
    video_path: Path
    metadata_path: Path
    duration_s: float
    n_images: int
    youtube_id: str | None
    # One entry per extra-length cut: (hours, path, youtube id or None)
    extra_cuts: list[tuple[float, Path, str | None]] = field(default_factory=list)


def todays_subject(cfg: ChannelConfig, candidates, ledger, count: int, *, day: date | None = None) -> str:
    """"earth" on cfg.earth.weekdays while enough fresh Earth photos remain,
    else "space". Falling back keeps the run going and keeps an Earth shortage
    from resetting the whole channel's used-image ledger."""
    from romanfeed.config import WEEKDAYS
    from romanfeed.curation.selector import looks_unsuitable

    day = day or date.today()
    if cfg.channel.subject != "space":
        return cfg.channel.subject
    if WEEKDAYS[day.weekday()] not in cfg.earth.weekdays:
        return "space"
    used = ledger.used_asset_ids(cfg.channel.slug)
    fresh = [a for a in candidates if a.asset_id not in used and not looks_unsuitable(a, "earth")]
    # Some fail the size check after download; ask for headroom before committing.
    if len(fresh) < count * 1.5:
        log.warning("EARTH SUPPLY: %d fresh Earth photos for a %d-image video; making a deep-space video "
                    "today instead. Add earth queries to the subject: earth source.", len(fresh), count)
        return "space"
    log.info("today is an Earth day: %d fresh Earth photos", len(fresh))
    return "earth"


def due_day(cfg: ChannelConfig, ledger, now: datetime | None = None) -> date | None:
    """The Central day whose long videos are still to be made, None when they
    are uploaded already. The video's name carries that day, so any number of
    runs may ask (daily.yml starts several in case GitHub skips one)."""
    up = {v.video_slug for v in ledger.videos(cfg.channel.slug) if v.youtube_id}
    return schedule.due_day(cfg.publish.publish_at, now or datetime.now(timezone.utc),
                            lambda d: f"{cfg.channel.slug}-{d.isoformat()}" in up)


def run(cfg: ChannelConfig, opts: RunOptions | None = None) -> RunResult:
    opts = opts or RunOptions()
    n_images = opts.images or cfg.video.images_per_video
    spi = opts.seconds_per_image or cfg.video.seconds_per_image
    mode = "dry-run" if (opts.dry_run if opts.dry_run is not None else cfg.publish.mode == "dry-run") else "upload"
    if opts.private_test:
        mode = "upload"
    # With a set publish time the day is the one the videos go public on.
    due = None
    if cfg.publish.publish_at and mode == "upload" and not opts.private_test:
        with Ledger(opts.data_dir / "state.db") as ledger:
            due = due_day(cfg, ledger)
    day = due or date.today()
    today = day.isoformat()
    # A [TEST] upload must not pass for the day's video in the ledger.
    slug = f"{cfg.channel.slug}-{today}" + ("-test" if opts.private_test else "")
    out_dir = opts.output_dir / cfg.channel.slug
    out_dir.mkdir(parents=True, exist_ok=True)
    work = opts.data_dir / "work" / slug
    work.mkdir(parents=True, exist_ok=True)
    cache = opts.data_dir / "cache" / "images"

    with Ledger(opts.data_dir / "state.db") as ledger:
        # 1. fetch
        candidates = []
        for s in cfg.enabled_sources:
            src = build_source(s)
            got = src.fetch()
            log.info("%s -> %d candidates", src.name, len(got))
            candidates.extend(got)
        if not candidates:
            raise RuntimeError("no candidate images from any source")

        # 2. curate
        min_width = min((s.min_width for s in cfg.enabled_sources), default=1600)
        from romanfeed import winner as winner_mod

        plan = winner_mod.plan_for(cfg, day) if cfg.channel.subject == "space" else None
        pool = candidates
        if plan:
            # Winner format: deep space only, one subject (romanfeed/winner.py).
            subject = "space"
            used = ledger.used_asset_ids(cfg.channel.slug) | ledger.refused_asset_ids(cfg.channel.slug)
            themed = winner_mod.narrow(candidates, plan.theme, used, n_images)
            if themed is None and (alt := winner_mod.other_theme(plan)) is not None:
                alt_themed = winner_mod.narrow(candidates, alt.theme, used, n_images)
                if alt_themed is not None:
                    log.warning("WINNER FORMAT: too few never-shown %s pictures; %s instead today",
                                plan.theme, alt.theme)
                    plan, themed = alt, alt_themed
            if themed is None:
                log.warning("WINNER FORMAT: too few never-shown %s pictures for a whole video; "
                            "making the usual mixed video today", plan.theme)
                plan = None
            else:
                pool = themed
                log.info("winner format today: %s only (%d candidates)%s", plan.theme, len(themed),
                         f", titled {plan.lead!r}" if plan.lead else "")
        else:
            subject = todays_subject(cfg, candidates, ledger, n_images, day=day)
        assets = select_assets(
            pool, channel=cfg.channel.slug, ledger=ledger, count=n_images,
            min_width=min_width, cache_dir=str(cache), seed=opts.seed or today,
            # Night-side Earth photos have real black sky, not a mosaic hole.
            max_flat_black=cfg.video.max_flat_black if subject == "space" else 0,
            subject=subject, fills_frame=False,   # square and upright ones are shown whole
        )
        if not assets:
            raise RuntimeError("no usable images after curation")
        # The lead opens the video with the intro card, which names its telescope.
        # Photo channels (ocean, aviation) credit a photographer instead.
        if subject in ("space", "earth"):
            assets = prefer_known_lead(assets)

        # 3. soundtrack
        target = spi * len(assets)
        # audio.source picks the licensed manifest or freshly composed,
        # owned pieces (romanfeed.audio.composer); the 8h cut reuses it.
        library = open_library(cfg.audio, work_dir=work, seed=opts.seed or today, artist=cfg.channel.name)
        audio_path, tracks = build_soundtrack(
            library, genre=cfg.audio.genre, duration=target, out_path=work / "soundtrack.m4a",
            fade=cfg.audio.fade_seconds, crossfade=cfg.audio.crossfade_seconds, gain_db=cfg.audio.gain_db,
            allow_placeholder=cfg.audio.allow_placeholder or mode == "dry-run" or opts.private_test, seed=opts.seed or today,
        )

        # 4. render. Clips are rendered once and reused by every cut below;
        # stitching is a stream copy, so a longer cut is seconds, not another
        # full render.
        video_path = out_dir / f"{slug}.mp4"
        log_disk_free(out_dir, "before render")
        _, clips, opener = render_video_with_clips(
            assets, cfg, work_dir=work, audio_path=audio_path,
            out_path=video_path, seconds_per_image=spi, opener=True,
        )
        duration = probe_duration(str(video_path))

        # 5. metadata + publish guard
        meta = build_metadata(cfg, assets, tracks, seconds_per_image=spi, winner=plan)
        if opts.private_test:
            meta.privacy = "private"
            meta.title = ("[TEST] " + meta.title)[:100]
        elif mode == "upload" and any(not t.publishable for t in tracks):
            raise RuntimeError("refusing to upload: soundtrack contains non-publishable tracks")
        plate = tuple(cfg.video.thumbnail_plate[:3]) if len(cfg.video.thumbnail_plate) >= 3 else None
        thumb = build_thumbnail(assets, spi * len(assets), out_dir / f"{slug}.thumb.jpg",
                                subject=cfg.video.thumbnail_line or None, plate_rgb=plate)
        # The day's videos go public at a set time, not when the render ends.
        now = datetime.now(timezone.utc)
        if due:
            at = schedule.day_time(cfg.publish.publish_at, due)
            public_at = at if at >= now + schedule.LEAD else None   # past its time: at once
        else:
            public_at = None if opts.private_test else schedule.daily_time(cfg.publish.publish_at, now)
        if public_at:
            meta.publish_at = schedule.rfc3339(public_at)
        youtube_id = publish(video_path, meta, mode=mode, thumbnail=thumb)
        log_disk_free(out_dir, "after primary upload")

        # 6. record, before the long cuts: if one of them fails, the next run
        # must know this video is already on YouTube.
        ledger.mark_assets_used(cfg.channel.slug, [a.asset_id for a in assets], slug)
        ledger.record_video_assets(slug, assets)
        ledger.record_video(VideoRecord(
            video_slug=slug, channel=cfg.channel.slug, path=str(video_path), duration_s=duration,
            rendered_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
            youtube_id=youtube_id, published_at=None, title=meta.title,
        ))
        if youtube_id:
            ledger.mark_published(slug, youtube_id, meta.title)

        # 4b. extra-length cuts of the same asset set (skipped on smoke tests)
        extra_cuts: list[tuple[float, Path, str | None]] = []
        wanted = [] if opts.private_test else list(cfg.video.extra_lengths_hours)
        dark_after = cfg.video.sleep_dark_after_minutes * 60
        dark = render_dark_clip(cfg, work, seconds_per_image=spi) if wanted and dark_after > 0 else None
        for i_cut, hours in enumerate(wanted, start=1):
            base_len = spi * len(assets)
            passes = max(1, math.ceil((hours * 3600) / base_len))
            order = repeat_order(len(assets), passes, seed=opts.seed or today)
            seq, n_shown = sleep_cut_sequence(order, clips, opener=opener, dark=dark,
                                              seconds_per_image=spi, dark_after_s=dark_after)
            cut_assets = [assets[i] for i in order[:n_shown]]
            cut_total = spi * len(order)
            cut_slug = f"{slug}-{hours:g}h"
            log.info("cut %sh: %d clips (%d passes over %d images)", f"{hours:g}", len(order), passes, len(assets))
            log_disk_free(out_dir, f"before {hours:g}h cut")

            cut_audio, cut_tracks = build_soundtrack(
                library, genre=cfg.audio.genre, duration=spi * len(order),
                out_path=work / f"soundtrack-{hours:g}h.m4a",
                fade=cfg.audio.fade_seconds, crossfade=cfg.audio.crossfade_seconds, gain_db=cfg.audio.gain_db,
                allow_placeholder=cfg.audio.allow_placeholder or mode == "dry-run", seed=f"{opts.seed or today}-{hours:g}h",
            )
            if mode == "upload" and any(not t.publishable for t in cut_tracks):
                raise RuntimeError("refusing to upload: soundtrack contains non-publishable tracks")

            cut_path = out_dir / f"{cut_slug}.mp4"
            silent_cut = concat_clips(seq, work / f"silent-{hours:g}h.mp4")
            # No +faststart: it would make ffmpeg write a second full-size
            # temp copy of a ~13 GB file, and YouTube re-encodes on ingest.
            mux_audio(silent_cut, cut_audio, cut_path, faststart=False)
            silent_cut.unlink(missing_ok=True)  # freed before the next cut starts
            cut_meta = build_metadata(cfg, cut_assets, cut_tracks, seconds_per_image=spi, chapter_limit=len(assets),
                                      total_seconds=cut_total, sleep=True,
                                      dark_after=spi * n_shown if n_shown < len(order) else None,
                                      winner=plan)
            cut_thumb = build_thumbnail(cut_assets, cut_total, out_dir / f"{cut_slug}.thumb.jpg",
                                        subject=SLEEP_THUMB_LINE if n_shown < len(order) else (cfg.video.thumbnail_line or None),
                                        plate_rgb=plate)
            if public_at:
                at = public_at + timedelta(minutes=cfg.publish.publish_gap_minutes * i_cut)
                # Rendered past its own time: public at once rather than refused.
                cut_meta.publish_at = schedule.rfc3339(at) if at > datetime.now(timezone.utc) + timedelta(minutes=10) else ""
            cut_id = publish(cut_path, cut_meta, mode=mode, thumbnail=cut_thumb)
            log_disk_free(out_dir, f"after {hours:g}h upload")
            extra_cuts.append((hours, cut_path, cut_id))
            ledger.record_video(VideoRecord(
                video_slug=cut_slug, channel=cfg.channel.slug, path=str(cut_path),
                duration_s=probe_duration(str(cut_path)),
                rendered_at=datetime.now(timezone.utc).isoformat(timespec="seconds"),
                youtube_id=cut_id, published_at=None, title=cut_meta.title,
            ))
            if cut_id:
                ledger.mark_published(cut_slug, cut_id, cut_meta.title)

    if not opts.keep_work:
        shutil.rmtree(work, ignore_errors=True)
    return RunResult(video_path, video_path.with_suffix(".upload.json"), duration, len(assets), youtube_id, extra_cuts)
