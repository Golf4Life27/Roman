"""Command line entry point.

  romanfeed run config/channels/deep-space-ambient.yaml            # full daily run
  romanfeed run config/... --images 6 --seconds 8 --dry-run        # quick local proof
  romanfeed fetch config/...                                        # list candidate images
  romanfeed supply config/...                                       # days of long videos the unused images cover
  romanfeed ledger                                                  # what has been rendered/published
  romanfeed auth                                                    # mint the YouTube OAuth token (one time, local)
  romanfeed music add track.m4a --licence generated --genre ambient # register a track (licence required)
  romanfeed fix-metadata --video ID --video ID                      # decode bytes-repr chapters on live videos
  romanfeed schedule --video ID --at 2026-09-20T02:00:00Z           # let YouTube publish a private video itself
  romanfeed thumbnails VIDEO_ID image.jpg --length "8 HOURS"        # custom thumbnail on a video already up
  romanfeed shorts config/... [--count 1] [--dry-run]                # vertical Shorts cut from published videos
  romanfeed retitle --all [--dry-run]                               # sleep-search titles on videos already up
  romanfeed stats [--email] [--dry-run]                             # weekly subscriber / watch-hour report
  romanfeed compose piece.m4a --seconds 120 --seed foo              # compose one original ambient piece
  romanfeed journey config/... [--minutes 1 --image x.jpg --dry-run] # fly-into journey (uploads only when journey.enabled)
  romanfeed live sync|plan|start [--dry-run]                        # nightly 10 h live stream (server only)
  romanfeed live lane ID [--dry-run]                                # one ~11.5 h session of a live lane (server)
"""
from __future__ import annotations

import argparse
import json
import logging
import sys
import os
from pathlib import Path

from romanfeed.config import load_config


def _cmd_run(args) -> int:
    from romanfeed.pipeline import RunOptions, run

    cfg = load_config(args.config)
    res = run(cfg, RunOptions(
        images=args.images, seconds_per_image=args.seconds, dry_run=True if args.dry_run else None,
        seed=args.seed, data_dir=Path(args.data_dir), output_dir=Path(args.output_dir), keep_work=args.keep_work,
        private_test=args.private_test,
    ))
    print(f"video:    {res.video_path}")
    print(f"metadata: {res.metadata_path}")
    print(f"duration: {res.duration_s:.1f}s across {res.n_images} images")
    print(f"youtube:  {res.youtube_id or '(dry run, not uploaded)'}")
    return 0


def _cmd_due(args) -> int:
    """Print the day whose long videos are still to be made, nothing when none are."""
    from romanfeed.pipeline import due_day
    from romanfeed.state import Ledger

    cfg = load_config(args.config)
    with Ledger(Path(args.data_dir) / "state.db") as ledger:
        print(due_day(cfg, ledger) or "")
    return 0


def _cmd_fetch(args) -> int:
    from romanfeed.sources import build_source

    cfg = load_config(args.config)
    for s in cfg.enabled_sources:
        src = build_source(s)
        assets = src.fetch()
        print(f"== {src.name}: {len(assets)} candidates")
        for a in assets[: args.limit]:
            print(f"  {a.asset_id:28} {a.date:10} {a.title[:70]}")
    return 0


def _cmd_supply(args) -> int:
    from datetime import date, timedelta

    from romanfeed.sources import build_source
    from romanfeed.state import Ledger
    from romanfeed.supply import measure, report_lines

    cfg = load_config(args.config)
    candidates, per_source = [], []
    for s in cfg.enabled_sources:
        src = build_source(s)
        got = src.fetch()
        candidates.extend(got)
        per_source.append(f"{src.name} ({s.options.get('label') or s.options.get('subject') or s.type}): {len(got):,}")
        if args.why and getattr(src, "per_category", None):
            cats = ", ".join(f"{c} {k}/{n}" for c, (k, n) in src.per_category.items())
            per_source.append(f"  {src.name} kept/read by category: {cats}; {src.too_small} too small")
    with Ledger(Path(args.data_dir) / "state.db") as ledger:
        if cfg.channel.subject != "space":
            from romanfeed.supply import single_subject_lines

            for line in single_subject_lines(cfg, candidates, ledger, date.today() + timedelta(days=1)):
                print(line)
            print("Fetched per source: " + "; ".join(per_source))
            return 0
        supply = measure(cfg, candidates, ledger)
    for line in report_lines(cfg, supply, date.today() + timedelta(days=1)):
        print(line)
    print("Fetched per source: " + "; ".join(per_source))
    if args.why:
        from romanfeed.supply import earth_rejections

        for line in earth_rejections(candidates):
            print(line)
    return 0


def _cmd_siblings(args) -> int:
    """The Monday report's section for every channel beyond Space Screens."""
    from datetime import date

    from romanfeed.publish import stats as st
    from romanfeed.publish.youtube import api_key, public_client
    from romanfeed.state import Ledger

    key = api_key()
    yt = public_client(key) if key else None
    with Ledger(Path(args.data_dir) / "state.db") as ledger:
        for path in sorted(Path("config/channels").glob("*.yaml")):
            cfg = load_config(path)
            if cfg.channel.subject == "space":
                continue
            for line in st.sibling_lines(cfg, ledger=ledger, today=date.today(), yt_public=yt):
                print(line)
    return 0


def _cmd_ledger(args) -> int:
    from romanfeed.state import Ledger

    with Ledger(Path(args.data_dir) / "state.db") as ledger:
        vids = ledger.videos()
        if not vids:
            print("no videos recorded yet")
        for v in vids:
            state = f"youtube:{v.youtube_id}" if v.youtube_id else "not published"
            print(f"{v.rendered_at}  {v.video_slug:40} {v.duration_s:8.0f}s  {state}")
    return 0


def _cmd_auth(args) -> int:
    from romanfeed.publish.youtube import MANAGE_SCOPES, mint_token

    path = mint_token(MANAGE_SCOPES if args.scope == "manage" else None)
    print(f"token written to {path}")
    print("Store its contents as the YOUTUBE_TOKEN_JSON GitHub secret to let the daily workflow upload.")
    return 0


def _cmd_channel_link(args) -> int:
    from romanfeed.publish import channel_token as ct
    from romanfeed.publish.youtube import MANAGE_SCOPES, SCOPES

    url = ct.consent_url(Path(args.main_token), args.slug, SCOPES if args.scope == "upload" else MANAGE_SCOPES)
    print(url)
    return 0


def _cmd_channel_finish(args) -> int:
    from romanfeed.publish import channel_token as ct

    token = ct.exchange(Path(args.main_token), args.slug, args.address)
    try:
        cid, title = ct.channel_of(token)
    except SystemExit:
        raise
    except Exception as exc:  # an upload-only token cannot read its channel
        print(f"token cannot read its channel ({exc.__class__.__name__}); checking with a private test upload")
        cid, title = ct.channel_by_test_upload(token, Path(args.work))
    return _check_and_store(ct, token, cid, title, args)


def _check_and_store(ct, token: dict, cid: str, title: str, args) -> int:
    print(f"token uploads to channel {title!r} ({cid})")
    if not cid:
        print("refusing: could not tell which channel the token uploads to")
        return 2
    if args.expect and cid != args.expect:
        print(f"refusing: expected channel {args.expect}")
        return 2
    if args.not_channel and cid == args.not_channel:
        print("refusing: that is the main channel; pick the new channel when Google asks which one")
        return 2
    if getattr(args, "expect_title", "") and title.strip().lower() != args.expect_title.strip().lower():
        print(f"refusing: expected a channel named {args.expect_title!r}")
        return 2
    Path(args.out).write_bytes(ct.encrypt(token, Path(args.main_token), args.slug))
    if args.channel_out:
        Path(args.channel_out).write_text(cid + "\n")
    print(f"encrypted token written to {args.out}")
    return 0


def _cmd_channel_device_start(args) -> int:
    from romanfeed.publish import channel_token as ct

    start = ct.device_start(Path(args.client))
    Path(args.state).write_text(json.dumps(start))
    # Only the short code and where to type it are printed; the device code stays in the state file.
    Path(args.code_out).write_text(f"{start['user_code']}\n{start.get('verification_url') or 'https://www.google.com/device'}\n")
    print(f"code ready, valid {int(start.get('expires_in', 1800)) // 60} minutes")
    return 0


def _cmd_channel_device_finish(args) -> int:
    from romanfeed.publish import channel_token as ct

    start = json.loads(Path(args.state).read_text())
    token = ct.device_finish(Path(args.client), start)
    cid, title = ct.channel_of(token)
    return _check_and_store(ct, token, cid, title, args)


def _cmd_channel_token(args) -> int:
    from romanfeed.publish import channel_token as ct

    token = ct.decrypt(Path(args.blob).read_bytes(), Path(args.main_token), args.slug)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(token))
    print(f"token for {args.slug} written to {out}")
    return 0


def _split_ids(values: list[str] | None) -> list[str]:
    """Accept --video A --video B and --video A,B; the workflow passes a list."""
    return [v.strip() for value in (values or []) for v in value.split(",") if v.strip()]


def _cmd_fix_metadata(args) -> int:
    from romanfeed.publish.fixup import fix_descriptions

    ids = _split_ids(args.video)
    if not ids:
        print("no video ids given")
        return 1
    return fix_descriptions(ids, dry_run=args.dry_run)


def _cmd_schedule(args) -> int:
    from romanfeed.publish.fixup import schedule_videos

    ids = _split_ids(args.video)
    if not ids:
        print("no video ids given")
        return 1
    try:
        return schedule_videos(ids, _split_ids(args.at), dry_run=args.dry_run)
    except ValueError as exc:
        print(f"ERROR: {exc}")
        return 1


def _cmd_thumbnails(args) -> int:
    from romanfeed.publish.retrofit import retrofit_thumbnail

    return retrofit_thumbnail(
        args.video_id, args.image, length=args.length, subject=args.subject,
        out_dir=Path(args.out_dir), dry_run=args.dry_run,
    )


def _cmd_shorts(args) -> int:
    from romanfeed.shorts import run_shorts

    cfg = load_config(args.config)
    res = run_shorts(cfg, count=args.count, dry_run=args.dry_run, data_dir=Path(args.data_dir), output_dir=Path(args.output_dir),
                     extra=args.extra, style=args.style, catch_up=args.catch_up,
                     backup=args.backup)
    if not cfg.shorts.enabled:
        print("shorts.enabled is false in the channel config: rendered only, nothing uploaded")
    for r in res:
        print(f"{r.asset_id:32} from {r.parent_slug:34} {r.youtube_id or '(not uploaded)':14} {r.title}")
    if not res:
        print("no Shorts made (daily cap reached, or nothing left to cut from)")
    return 0


def _cmd_story_footage(args) -> int:
    """Test 45: NASA library video candidates for each true story, with the
    provenance verdict, so footage is picked by a person and pinned."""
    from romanfeed import stories as st

    for story in st.STORIES:
        if args.story and story.id != args.story:
            continue
        print(f"\n#### {story.id}: {story.title}")
        for q in story.queries:
            print(f"-- search: {q}")
            try:
                for c in st.search_footage(q, limit=args.limit, media=args.media):
                    mark = "NASA" if c["nasa_own"] else "SKIP"
                    print(f"  [{mark}] {c['nasa_id']} | {c['date']} | {c['center']} | {c['title']}")
                    print(f"         {c['why']}; {c['description'][:300]}")
            except Exception as exc:
                print(f"  search failed: {exc}")
    return 0


def _cmd_story_candidates(args) -> int:
    """Test 45: contact sheets of candidate NASA pictures and videos per story."""
    import json

    from romanfeed import story_footage as sf

    plan = json.loads(Path(args.queries).read_text())
    for story_id, queries in plan.items():
        if args.story and story_id not in args.story.split(","):
            continue
        for ln in sf.sheets(story_id, queries, Path(args.out), Path(args.data_dir) / "work" / "story-cands",
                            limit=args.limit):
            print(f"{story_id}: {ln}")
    return 0


def _cmd_story_preview(args) -> int:
    """Test 45: render true stories to a folder and upload nothing (a preview).
    With --frames, also a contact sheet of frames every 2 s per story."""
    from romanfeed import narration, stories as st
    from romanfeed.audio import MusicLibrary
    from romanfeed.render import ffmpeg
    from romanfeed.shorts import _story_short
    from romanfeed.state import Ledger

    cfg = load_config(args.config)
    key = narration.api_key()
    if not key:
        print("GOOGLE_TTS_API_KEY is not set")
        return 1
    out = Path(args.out)
    out.mkdir(parents=True, exist_ok=True)
    work = Path(args.data_dir) / "work" / "story-preview"
    work.mkdir(parents=True, exist_ok=True)
    rc = 0
    with Ledger(work / "preview.db") as ledger:
        for story in st.STORIES:
            if args.story and story.id not in args.story.split(","):
                continue
            try:
                done, why = _story_short(cfg, ledger, None, work=work, out_dir=out,
                                         cache=Path(args.data_dir) / "cache" / "images", mode="dry-run",
                                         upload=False, manifest=MusicLibrary(cfg.audio.library), key=key,
                                         done_ids=[], story=story)
            except Exception as exc:
                done, why = None, f"failed: {exc}"
            if not done:
                print(f"{story.id}: not made ({why})")
                rc = 1
                continue
            print(f"{story.id}: {done.path} ({ffmpeg.probe_duration(str(done.path)):.1f}s) {done.title}")
            if args.frames:
                ffmpeg.run(["-i", str(done.path), "-vf", "fps=1/2,scale=270:-1,tile=6x4", "-frames:v", "1",
                            str(out / f"{story.id}.sheet.jpg")])
    return rc


def _cmd_shorts_styles(args) -> int:
    from datetime import date, timedelta

    from romanfeed.publish import shorts_styles as ss
    from romanfeed.publish.stats import analytics_client
    from romanfeed.publish.youtube import client
    from romanfeed.state import Ledger

    cfg = load_config(args.config)
    today = date.today()
    since = date.fromisoformat(args.since) if args.since else today - timedelta(days=7)
    yt = client()
    with Ledger(Path(args.data_dir) / "state.db") as ledger:
        rows = ss.collect(yt, analytics_client(), ledger, cfg.channel.slug, since, today)
    print("\n".join(ss.report_lines(rows, since, today)))
    probe = [v for v in (args.probe or "").split(",") if v.strip()]
    probe += [r.video_id for r in rows if r.rhyme and r.video_id not in probe]
    if probe:
        print("\n".join(ss.status_lines(yt, probe)))
    return 0


def _smtp_settings() -> tuple[dict | None, list[str]]:
    """SMTP settings from the environment, and the names of any missing ones."""
    env = {k: os.environ.get(k, "").strip() for k in ("STATS_EMAIL_TO", "SMTP_USER", "SMTP_PASSWORD")}
    missing = [k for k, v in env.items() if not v]
    if missing:
        return None, missing
    port = os.environ.get("SMTP_PORT", "").strip() or "465"
    return {
        "to": env["STATS_EMAIL_TO"], "user": env["SMTP_USER"], "password": env["SMTP_PASSWORD"],
        "smtp_host": os.environ.get("SMTP_HOST", "").strip() or "smtp.gmail.com", "smtp_port": int(port),
    }, []


def _cmd_stats(args) -> int:
    """Print the weekly report; with --email, also mail it.

    SMTP settings are checked before any API call, so a misconfigured run
    fails in a second with the names of what is missing rather than after
    the report has been built.
    """
    from datetime import date

    from romanfeed.publish import stats as st
    from romanfeed.publish.fixup import _is_scope_error

    smtp = None
    if args.email and not args.dry_run:
        smtp, missing = _smtp_settings()
        if missing:
            print(f"ERROR: --email needs {', '.join(missing)} set in the environment "
                  "(SMTP_HOST/SMTP_PORT default to smtp.gmail.com:465) -- see docs/STATS_EMAIL.md")
            return 2

    today = date.today()
    from romanfeed.publish.youtube import api_key, public_client

    key = api_key()
    try:
        data = st.fetch_stats(today)
    except Exception as exc:  # googleapiclient's HttpError, not imported (see fixup.py)
        if key:
            # No Analytics permission: report the public numbers instead.
            from romanfeed.config import load_config
            from romanfeed.state import Ledger

            # stderr: stdout is the report itself, and its first line becomes
            # the GitHub issue's title.
            print(f"(analytics unavailable: {str(exc)[:120]}; using public numbers)", file=sys.stderr)
            handle = load_config(args.config).channel.handle or "@SpaceScreens"
            with Ledger(Path(args.data_dir) / "state.db") as ledger:
                data = st.fetch_public_stats(today, yt_public=public_client(key), ledger=ledger, handle=handle)
                data.title_test = st.title_test_rows(public_client(key), ledger, today)
            subject, text, html = st.report(data, today)
            print(f"Subject: {subject}\n")
            print(text)
            if smtp:
                st.send_email(subject, text, html, **smtp)
                print("email sent")
            return 0
        blob = str(exc).lower()
        if "accessnotconfigured" in blob or "has not been used in project" in blob:
            print(f"ERROR: {st.API_DISABLED_HELP}")
            return 2
        if _is_scope_error(exc):
            print(f"ERROR: {st.SCOPE_HELP}")
            return 2
        raise

    if key:
        from romanfeed.state import Ledger

        with Ledger(Path(args.data_dir) / "state.db") as ledger:
            data.title_test = st.title_test_rows(public_client(key), ledger, today)
    subject, text, html = st.report(data, today)
    print(f"Subject: {subject}\n")
    print(text)
    if args.email and args.dry_run:
        print("(dry run: no email sent)")
    elif smtp:
        st.send_email(subject, text, html, **smtp)
        print("email sent")
    return 0


def _cmd_roman_first(args) -> int:
    from romanfeed.roman_first import run_long

    cfg = load_config(args.config)
    vid = run_long(cfg, output_dir=Path(args.output_dir), dry_run=args.dry_run, hours=args.hours,
                   seconds_per_image=args.seconds, limit=args.limit)
    print(f"roman-first: {'uploaded https://youtu.be/' + vid if vid else 'not uploaded'}")
    return 0


def _cmd_journey(args) -> int:
    from romanfeed.journey.run import JourneyOptions, publish_gate, run_journey

    cfg = load_config(args.config)
    if args.gate:
        ok, why = publish_gate(cfg)
        print(json.dumps({"publish": ok, "why": why}))
        return 0
    res = run_journey(cfg, JourneyOptions(
        minutes=args.minutes, image=Path(args.image) if args.image else None, title=args.title, credit=args.credit,
        source_label=args.source_label, dry_run=args.dry_run, cuts=not args.no_cuts, short=not args.no_short,
        seed=args.seed, data_dir=Path(args.data_dir), output_dir=Path(args.output_dir), keep_work=args.keep_work,
        workers=args.workers, depth=args.depth,
    ))
    print(json.dumps({
        "video": str(res.video_path), "title": res.title, "image": res.asset.title, "depth": res.depth_source,
        "passes": len(res.legs), "render_seconds": round(res.render_seconds, 1), "youtube_id": res.youtube_id,
        "short": str(res.short_path) if res.short_path else None,
        "extra_cuts": [{"hours": h, "path": str(p), "youtube_id": i} for h, p, i in res.extra_cuts],
    }, indent=2))
    return 0


def _cmd_compose(args) -> int:
    import secrets

    from romanfeed.audio.composer import compose_piece, measure_loudness
    from romanfeed.render.ffmpeg import probe_duration

    seed = args.seed or secrets.token_hex(4)
    track = compose_piece(Path(args.out), seconds=args.seconds, seed=seed)
    print(f"title:    {track.title}")
    print(f"seed:     {seed}")
    print(f"duration: {probe_duration(str(track.path)):.1f}s")
    print(f"loudness: {measure_loudness(track.path):.1f} LUFS")
    print(f"file:     {track.path}")
    return 0


def _cmd_live(args) -> int:
    from romanfeed.live import run as live

    cfg = load_config(args.config)
    lib = live.library_dir(cfg, args.library_dir)
    if args.live_cmd == "sync":
        return live.cmd_sync(cfg, lib)
    if args.live_cmd == "doctor":
        from romanfeed.live import doctor

        return doctor.run(lib)
    if args.live_cmd == "schedule":
        import os

        from romanfeed.live import schedule
        from romanfeed.publish import youtube

        key = os.environ.get("YOUTUBE_STREAM_KEY", "").strip()
        if not key:
            print("ERROR: YOUTUBE_STREAM_KEY is not set (the repo secret holding Studio's stream key)")
            return 2
        lane_keys = {x.id: os.environ.get(x.key_env, "").strip() for x in cfg.live.lanes}
        print(schedule.run(cfg, youtube.client(), key=key, dry_run=args.dry_run, lane_keys=lane_keys))
        return 0
    if args.live_cmd == "workshop-report":
        from romanfeed.live import workshop
        from romanfeed.publish import youtube

        yt = youtube.client()
        print(workshop.report(cfg, yt))
        print("\n".join(workshop.wind_down(cfg, yt, dry_run=True)) or "workshop off: nothing to do (still enabled)")
        return 0
    if args.live_cmd == "lane":
        return live.cmd_lane(cfg, lib, args.lane, dry_run=args.dry_run)
    if args.live_cmd == "always":
        from romanfeed.live import always

        return always.cmd_always(cfg, lib, args.stream, dry_run=args.dry_run)
    try:
        if args.live_cmd == "plan":
            return live.cmd_plan(cfg, lib)
        return live.cmd_start(cfg, lib, dry_run=args.dry_run)
    except ValueError as exc:  # empty library, bad length
        print(f"ERROR: {exc}")
        return 1


def _cmd_retitle(args) -> int:
    from romanfeed.publish.retitle import retitle

    cfg = load_config(args.config)
    ids = _split_ids(args.video)
    if not ids and not args.all:
        print("give --video ID (repeatable) or --all")
        return 1
    return retitle(cfg, ids or None, dry_run=args.dry_run)


def _cmd_ledger_merge(args) -> int:
    from romanfeed.state import Ledger

    with Ledger(Path(args.into)) as ledger:
        added = ledger.merge_from(Path(args.other))
    print("merged: " + ", ".join(f"{t} +{n}" for t, n in added.items()))
    return 0


def _cmd_music_add(args) -> int:
    from romanfeed.audio.library import register_track

    entry = register_track(
        Path(args.manifest), Path(args.file), licence=args.licence, genre=args.genre,
        title=args.title, artist=args.artist, notes=args.notes, tags=args.tag or [],
    )
    print(f"registered {entry['id']} ({entry['licence']}) in {args.manifest}")
    return 0


def _cmd_music_list(args) -> int:
    from romanfeed.audio.library import MusicLibrary

    lib = MusicLibrary(args.manifest)
    if not lib.tracks:
        print("no tracks registered")
    for t in lib.tracks:
        flag = "ok " if t.publishable and t.path.exists() else ("NO-FILE" if not t.path.exists() else "UNPUBLISHABLE")
        print(f"{flag:13} {t.genre:10} {t.licence:10} {t.id:24} {t.title}")
    return 0


def _cmd_cozy(args: argparse.Namespace) -> int:
    from datetime import date

    from romanfeed.config import load_config

    cfg = load_config(args.config)
    day = date.fromisoformat(args.date) if getattr(args, "date", None) else date.today()
    if args.cozy_cmd == "themes":
        from datetime import timedelta

        from romanfeed.cozy.calendar import fetch_launches, themes_for

        launches = fetch_launches()
        for i in range(args.days):
            d = day + timedelta(days=i)
            ts = themes_for(d, launches=launches)
            print(d.isoformat(), " > ".join(t.label + ("*" if t.peak else "") for t in ts))
        return 0
    if args.cozy_cmd == "generate":
        from romanfeed.cozy.generate import generate

        release = None
        if not args.dry_run:
            from romanfeed.cozy.release import Release

            release = Release(cfg.cozy.repo, cfg.cozy.release_tag)
        generate(cfg, today=day, dry_run=args.dry_run, release=release, max_scenes=args.max)
        return 0
    if args.cozy_cmd == "import":
        from romanfeed.cozy.generate import import_scenes, load_items
        from romanfeed.cozy.release import Release

        text = sys.stdin.read() if args.items == "-" else Path(args.items).read_text()
        import_scenes(cfg, load_items(text), release=Release(cfg.cozy.repo, cfg.cozy.release_tag), today=day)
        return 0
    if args.cozy_cmd == "clip":
        from romanfeed.cozy.clip import run as run_clip

        run_clip(cfg, today=day, output_dir=Path(args.output_dir))
        return 0
    if args.cozy_cmd == "video":
        from romanfeed.cozy.video import run

        run(cfg, today=day, data_dir=Path(args.data_dir), output_dir=Path(args.output_dir),
            dry_run=args.dry_run, hours=args.hours)
        return 0
    return 2


def _cmd_crosspost(args: argparse.Namespace) -> int:
    """Read back through the relay; exit 1 when something needs the owner."""
    from romanfeed import crosspost as cp
    from romanfeed.config import load_config

    cfg = load_config(args.config)
    relay = cp.relay_url()
    if not relay:
        print(f"ERROR: the {cp.RELAY_ENV} secret is not set")
        return 2
    lines, problems = cp.check(cfg, relay, hours=args.hours)
    print("\n".join(lines))
    if problems:
        print("\nNEEDS ATTENTION:")
        for p in problems:
            print(f"- {p}")
            cp.annotate("error", p)
        return 1
    print("\nall good")
    return 0


def _cmd_history(args) -> int:
    from datetime import date

    from romanfeed.history.run import run

    cfg = load_config(args.config)
    made = run(cfg, day=date.fromisoformat(args.date) if args.date else None,
               output_dir=Path(args.output_dir), post=not args.no_post)
    print(f"{len(made)} videos")
    return 0 if made else 1


def _cmd_playlists(args) -> int:
    from romanfeed.publish import playlists, youtube

    for line in playlists.sync(youtube.client(), max_inserts=args.max_inserts, dry_run=args.dry_run):
        print(line)
    return 0


def main(argv: list[str] | None = None) -> int:
    p = argparse.ArgumentParser(prog="romanfeed", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("-v", "--verbose", action="store_true")
    p.add_argument("--data-dir", default="data")
    sub = p.add_subparsers(dest="cmd", required=True)

    r = sub.add_parser("run", help="render (and optionally upload) today's video")
    r.add_argument("config")
    r.add_argument("--images", type=int, help="override images_per_video")
    r.add_argument("--seconds", type=float, help="override seconds_per_image")
    r.add_argument("--dry-run", action="store_true", help="never upload, allow placeholder audio")
    r.add_argument("--seed", help="deterministic selection seed (default: today's date)")
    r.add_argument("--output-dir", default="output")
    r.add_argument("--keep-work", action="store_true", help="keep intermediate clips/frames")
    r.add_argument("--private-test", action="store_true", help="upload a PRIVATE [TEST] video to verify the chain; placeholder audio allowed")
    r.set_defaults(fn=_cmd_run)

    du = sub.add_parser("due", help="the day whose long videos are still to be made (blank: none)")
    du.add_argument("config")
    du.set_defaults(fn=_cmd_due)

    f = sub.add_parser("fetch", help="list candidate images from each source")
    f.add_argument("config")
    f.add_argument("--limit", type=int, default=20)
    f.set_defaults(fn=_cmd_fetch)

    su = sub.add_parser("supply", help="how many days of long videos the unused images still cover")
    su.add_argument("config")
    su.add_argument("--why", action="store_true", help="also say why Earth photos were turned away, with examples")
    su.set_defaults(fn=_cmd_supply)

    sb = sub.add_parser("siblings", help="weekly numbers for every channel beyond Space Screens")
    sb.set_defaults(fn=_cmd_siblings)

    l = sub.add_parser("ledger", help="show rendered/published videos")
    l.set_defaults(fn=_cmd_ledger)

    a = sub.add_parser("auth", help="run the one-time YouTube OAuth flow and save the token")
    a.add_argument("--scope", choices=["upload", "manage"], default="upload",
                   help="manage also grants youtube.force-ssl (read/edit metadata on videos already up) "
                        "and yt-analytics.readonly (the weekly stats email)")
    a.set_defaults(fn=_cmd_auth)

    cl = sub.add_parser("channel-link", help="consent address that gives a sibling channel upload access")
    cl.add_argument("slug")
    cl.add_argument("--main-token", default="secrets/youtube.token.json")
    # upload by default: it is the scope Space Screens itself runs on, and the
    # wider ones send a production app to Google's review.
    cl.add_argument("--scope", choices=["upload", "manage"], default="upload")
    cl.set_defaults(fn=_cmd_channel_link)
    cf = sub.add_parser("channel-finish", help="trade the consent code for an encrypted sibling-channel token")
    cf.add_argument("slug")
    cf.add_argument("address", help="the localhost address the browser landed on, or the bare code")
    cf.add_argument("--main-token", default="secrets/youtube.token.json")
    cf.add_argument("--out", required=True)
    cf.add_argument("--expect", default="", help="channel id it must upload to")
    cf.add_argument("--not-channel", default="", help="channel id it must NOT upload to (the main one)")
    cf.add_argument("--channel-out", default="", help="write the confirmed channel id here")
    cf.add_argument("--work", default="work/channel-check")
    cf.set_defaults(fn=_cmd_channel_finish)
    ds = sub.add_parser("channel-device-start", help="short code the owner types at google.com/device")
    ds.add_argument("slug")
    ds.add_argument("--client", required=True, help="the TVs-and-limited-input OAuth client JSON")
    ds.add_argument("--state", required=True, help="where to keep the private device code")
    ds.add_argument("--code-out", required=True, help="where to write the short code and the address")
    ds.set_defaults(fn=_cmd_channel_device_start)
    df = sub.add_parser("channel-device-finish", help="wait for the code to be entered, check the channel, store the token")
    df.add_argument("slug")
    df.add_argument("--client", required=True)
    df.add_argument("--state", required=True)
    df.add_argument("--main-token", default="secrets/youtube.token.json")
    df.add_argument("--out", required=True)
    df.add_argument("--channel-out", default="")
    df.add_argument("--expect", default="")
    df.add_argument("--expect-title", default="", help="the channel's name; anything else is refused")
    df.add_argument("--not-channel", default="")
    df.set_defaults(fn=_cmd_channel_device_finish)
    ctk = sub.add_parser("channel-token", help="decrypt a sibling channel's stored token")
    ctk.add_argument("slug")
    ctk.add_argument("blob")
    ctk.add_argument("--main-token", default="secrets/youtube.token.json")
    ctk.add_argument("--out", required=True)
    ctk.set_defaults(fn=_cmd_channel_token)

    fm = sub.add_parser("fix-metadata", help="re-decode bytes-repr text in the descriptions of videos already uploaded")
    fm.add_argument("--video", action="append", required=True, help="YouTube video id (repeat, or comma-separate)")
    fm.add_argument("--dry-run", action="store_true", help="print before/after and write nothing")
    fm.set_defaults(fn=_cmd_fix_metadata)

    sc = sub.add_parser("schedule", help="set publishAt on a private video so YouTube makes it public itself")
    sc.add_argument("--video", action="append", required=True, help="YouTube video id (repeat, or comma-separate)")
    sc.add_argument("--at", action="append",
                    help="RFC3339 publish time in UTC, e.g. 2026-09-20T02:00:00Z (one value, or one per --video; "
                         "omitted uses the recorded Saturday 21:00/21:05 CDT slots)")
    sc.add_argument("--dry-run", action="store_true", help="print the status body and write nothing")
    sc.set_defaults(fn=_cmd_schedule)


    t = sub.add_parser("thumbnails", help="build a custom thumbnail and set it on a video already uploaded")
    t.add_argument("video_id")
    t.add_argument("image", help="lead image: a local path or an http(s) URL")
    t.add_argument("--length", required=True, help='headline, e.g. "8 HOURS" or "1 HOUR"')
    t.add_argument("--subject", help='small line under the headline (default "SPACE FOR SLEEP")')
    t.add_argument("--out-dir", default="output/thumbnails")
    t.add_argument("--dry-run", action="store_true", help="build the jpg and send nothing")
    t.set_defaults(fn=_cmd_thumbnails)

    sh = sub.add_parser("shorts", help="cut vertical Shorts from published videos (uploads only when shorts.enabled)")
    sh.add_argument("config")
    sh.add_argument("--count", type=int, help="at most this many (default: what the 24-hour cap leaves)")
    sh.add_argument("--dry-run", action="store_true", help="render and write metadata, upload nothing")
    sh.add_argument("--extra", action="store_true", help="a test-only slot: posts only while the Shorts test runs")
    sh.add_argument("--style", choices=["auto", "calm", "hook", "fly-into", "you-are-here", "how-long-reach", "space-rhyme", "roman-first", "part-pair", "true-story"], default="auto",
                    help="auto alternates per shorts.hook_every; calm or hook forces one; fly-into makes the "
                         "first Short a fly-into Short whatever the slot (for a preview); you-are-here the same for a "
                         "you-are-here scale Short")
    sh.add_argument("--catch-up", action="store_true",
                    help="a scheduled run: post one extra Short when an earlier slot in the last 24 hours never ran")
    sh.add_argument("--backup", action="store_true",
                    help="a backup slot: posts only when an earlier slot in the last 24 hours never ran")
    sh.add_argument("--output-dir", default="output")
    sh.set_defaults(fn=_cmd_shorts)

    sf = sub.add_parser("story-footage", help="test 45: NASA library video candidates for each true story")
    sf.add_argument("--story", default="")
    sf.add_argument("--limit", type=int, default=12)
    sf.add_argument("--media", choices=["video", "image"], default="video")
    sf.set_defaults(fn=_cmd_story_footage)
    sc2 = sub.add_parser("story-candidates", help="test 45: contact sheets of NASA footage candidates per story")
    sc2.add_argument("queries", help="JSON file: story id -> list of searches")
    sc2.add_argument("--story", default="")
    sc2.add_argument("--limit", type=int, default=10)
    sc2.add_argument("--out", default="output/story-candidates")
    sc2.set_defaults(fn=_cmd_story_candidates)
    sp = sub.add_parser("story-preview", help="test 45: render true stories to a folder, upload nothing")
    sp.add_argument("config")
    sp.add_argument("--story", default="", help="comma-separated story ids (blank = all with footage pinned)")
    sp.add_argument("--out", default="output/story-preview")
    sp.add_argument("--frames", action="store_true", help="also a contact sheet per story")
    sp.set_defaults(fn=_cmd_story_preview)

    rf = sub.add_parser("roman-first", help="the 8-hour Roman Space Telescope first-images video (uploads per publish.mode)")
    rf.add_argument("config")
    rf.add_argument("--dry-run", action="store_true", help="render and write metadata, upload nothing")
    rf.add_argument("--hours", type=float, default=8.0)
    rf.add_argument("--seconds", type=float, default=40.0, help="seconds per image")
    rf.add_argument("--limit", type=int, help="only the first N images (a quick preview)")
    rf.add_argument("--output-dir", default="output")
    rf.set_defaults(fn=_cmd_roman_first)

    ss = sub.add_parser("shorts-styles", help="hook-style against calm Shorts: views, view length, subscribers")
    ss.add_argument("--config", default="config/channels/deep-space-ambient.yaml")
    ss.add_argument("--since", help="first day to count, YYYY-MM-DD (default: 7 days ago)")
    ss.add_argument("--probe", default="", help="comma-separated video ids: print their upload, privacy and kids state")
    ss.set_defaults(fn=_cmd_shorts_styles)

    st = sub.add_parser("stats", help="weekly subscriber / watch-hour report against the YPP goal")
    st.add_argument("--config", default="config/channels/deep-space-ambient.yaml")
    st.add_argument("--email", action="store_true",
                    help="also email it (env STATS_EMAIL_TO, SMTP_USER, SMTP_PASSWORD; SMTP_HOST, SMTP_PORT optional)")
    st.add_argument("--dry-run", action="store_true", help="print the report and send nothing")
    st.set_defaults(fn=_cmd_stats)

    jo = sub.add_parser("journey", help="fly-into journey from one image (uploads only when journey.enabled)")
    jo.add_argument("config")
    jo.add_argument("--minutes", type=float, default=None, help="main cut length (default journey.hours)")
    jo.add_argument("--image", default=None, help="a local image instead of fetching one")
    jo.add_argument("--title", default="", help="with --image: the object's name")
    jo.add_argument("--credit", default="", help="with --image: the credit line")
    jo.add_argument("--source-label", default="Local file")
    jo.add_argument("--dry-run", action="store_true", help="never upload, whatever the config says")
    jo.add_argument("--no-cuts", action="store_true", help="skip the extra-length cuts")
    jo.add_argument("--no-short", action="store_true", help="skip the vertical Short")
    jo.add_argument("--gate", action="store_true", help="only print whether today's run may upload")
    jo.add_argument("--depth", choices=["auto", "model", "brightness"], default=None)
    jo.add_argument("--workers", type=int, default=None)
    jo.add_argument("--seed", default=None)
    jo.add_argument("--output-dir", default="output")
    jo.add_argument("--keep-work", action="store_true")
    jo.set_defaults(fn=_cmd_journey)

    co = sub.add_parser("compose", help="compose one original ambient piece (licence: owned)")
    co.add_argument("out", help="output .m4a")
    co.add_argument("--seconds", type=float, default=120.0)
    co.add_argument("--seed", help="same seed, same piece (default: random, printed)")
    co.set_defaults(fn=_cmd_compose)

    lv = sub.add_parser("live", help="nightly ~10 h live stream from the rendered library (always ends < 12 h)")
    lsub = lv.add_subparsers(dest="live_cmd", required=True)
    for name, text in [("sync", "pull new render artifacts from GitHub and make stream-ready copies"),
                       ("plan", "print tonight's playlist; nothing is sent"),
                       ("start", "run tonight's broadcast (refuses unless live.enabled is true)"),
                       ("doctor", "check every library file shares one format (a regular night joins them)"),
                       ("schedule", "create tonight's and the lanes' broadcasts (GitHub runs this each morning)"),
                       ("lane", "run one session of a live lane, ~11.5 h (the server's lane timers run this)"),
                       ("always", "run the never-ending 24/7 stream until its room changes (systemd restarts it)"),
                       ("workshop-report", "read only: Santa's workshop broadcasts and kids Shorts with views, "
                                           "and what switching it off would unlist")]:
        lp = lsub.add_parser(name, help=text)
        lp.add_argument("--config", default="config/channels/deep-space-ambient.yaml")
        lp.add_argument("--library-dir", help="override live.library_dir (the server uses /var/lib/romanfeed/live)")
        if name == "start":
            lp.add_argument("--dry-run", action="store_true",
                            help="print the plan, broadcast body and ffmpeg command (key masked); send nothing")
        if name == "schedule":
            lp.add_argument("--dry-run", action="store_true", help="print what would be created; change nothing")
        if name == "lane":
            lp.add_argument("lane", help="the lane id from live.lanes in the channel config")
            lp.add_argument("--dry-run", action="store_true",
                            help="print the session, scene, title and ffmpeg command (key masked); send nothing")
        if name == "always":
            lp.add_argument("stream", help="the stream id from live.always in the channel config")
            lp.add_argument("--dry-run", action="store_true",
                            help="print the room, title, segment and ffmpeg command (key masked); send nothing")
    lv.set_defaults(fn=_cmd_live)

    cz = sub.add_parser("cozy", help="cozy animated scenes: calendar, monthly generator, weekly video")
    csub = cz.add_subparsers(dest="cozy_cmd", required=True)
    for name, text in [("themes", "print what each coming day is about (theme order, * = peak night)"),
                       ("generate", "make new scenes for the coming themes, within cozy.monthly_credits"),
                       ("import", "add loops made elsewhere: a JSON list of {id, url, title, themes}"),
                       ("video", "build this week's cozy video; uploads only when cozy.enabled"),
                       ("clip", "render the weekly cozy clip for TikTok/Instagram; posts per crosspost.mode")]:
        cp = csub.add_parser(name, help=text)
        cp.add_argument("--config", default="config/channels/deep-space-ambient.yaml")
        cp.add_argument("--date", help="act as if today were YYYY-MM-DD")
        if name == "themes":
            cp.add_argument("--days", type=int, default=14)
        if name == "generate":
            cp.add_argument("--dry-run", action="store_true", help="print what would be made; spend nothing")
            cp.add_argument("--max", type=int, help="at most this many scenes this run")
        if name == "import":
            cp.add_argument("items", help="JSON file, or - for stdin")
        if name == "video":
            cp.add_argument("--dry-run", action="store_true", help="render, upload nothing")
            cp.add_argument("--hours", type=float, help="override cozy.hours")
            cp.add_argument("--output-dir", default="output")
        if name == "clip":
            cp.add_argument("--output-dir", default="output")
    cz.set_defaults(fn=_cmd_cozy)

    xp = sub.add_parser("crosspost", help="TikTok/Instagram cross-posting")
    xsub = xp.add_subparsers(dest="crosspost_cmd", required=True)
    xc = xsub.add_parser("check", help="account health, failed or stuck posts, empty queue (exit 1 if any)")
    xc.add_argument("--config", default="config/channels/deep-space-ambient.yaml")
    xc.add_argument("--hours", type=int, default=26, help="look back this far for failed posts")
    xp.set_defaults(fn=_cmd_crosspost)

    hi = sub.add_parser("history", help="today's history-channel videos (posts per crosspost.mode)")
    hi.add_argument("--config", default="config/channels/this-day-in-history.yaml")
    hi.add_argument("--date", help="make the videos for YYYY-MM-DD instead of today (Central)")
    hi.add_argument("--no-post", action="store_true", help="render only, post nothing")
    hi.add_argument("--output-dir", default="output")
    hi.set_defaults(fn=_cmd_history)

    pl = sub.add_parser("playlists", help="create the channel playlists and add what each is missing (needs --scope manage token)")
    pl.add_argument("--max-inserts", type=int, default=30, help="at most this many additions (50 quota units each)")
    pl.add_argument("--dry-run", action="store_true", help="print what would change; change nothing")
    pl.set_defaults(fn=_cmd_playlists)

    rt = sub.add_parser("retitle", help="sleep-search titles/descriptions on videos already up (needs --scope manage token)")
    rt.add_argument("--config", default="config/channels/deep-space-ambient.yaml")
    rt.add_argument("--video", action="append", help="YouTube video id (repeat, or comma-separate)")
    rt.add_argument("--all", action="store_true", help="every upload on the channel (Shorts are skipped)")
    rt.add_argument("--dry-run", action="store_true", help="print before/after and write nothing")
    rt.set_defaults(fn=_cmd_retitle)

    lm = sub.add_parser("ledger-merge", help="union another ledger copy into this one (parallel jobs)")
    lm.add_argument("other")
    lm.add_argument("--into", default="data/state.db")
    lm.set_defaults(fn=_cmd_ledger_merge)

    m = sub.add_parser("music", help="manage the licensed music manifest")
    msub = m.add_subparsers(dest="music_cmd", required=True)
    ma = msub.add_parser("add", help="copy a track into assets/music/<genre>/ and register it")
    ma.add_argument("file")
    ma.add_argument("--licence", required=True, choices=["owned", "generated", "licensed", "cc0"])
    ma.add_argument("--genre", default="ambient")
    ma.add_argument("--title", default="")
    ma.add_argument("--artist", default="")
    ma.add_argument("--notes", default="", help="provider/plan/licence id; where the receipt lives")
    ma.add_argument("--tag", action="append")
    ma.add_argument("--manifest", default="assets/music/manifest.yaml")
    ma.set_defaults(fn=_cmd_music_add)
    ml = msub.add_parser("list", help="show registered tracks and whether they are publishable")
    ml.add_argument("--manifest", default="assets/music/manifest.yaml")
    ml.set_defaults(fn=_cmd_music_list)

    args = p.parse_args(argv)
    logging.basicConfig(level=logging.DEBUG if args.verbose else logging.INFO, format="%(levelname)s %(name)s: %(message)s")
    return args.fn(args)


if __name__ == "__main__":
    sys.exit(main())
