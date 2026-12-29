"""python -m romanfeed.show key|seal|check|upload|readback  (docs/DAD_SHOW.md)"""
from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
from datetime import datetime, timezone
from pathlib import Path

from romanfeed.show import bundle, upload

SHOW = "config/shows/stick-figure-dad.yaml"


def _secret(path: str) -> str:
    return json.loads(Path(path).read_text())["client_secret"]


def _probe(film: Path) -> str:
    out = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format=duration:stream=codec_name,width,height",
                          "-of", "json", str(film)], check=True, capture_output=True, text=True).stdout
    data = json.loads(out)
    v = next(s for s in data["streams"] if s.get("width"))
    if not any(not s.get("width") for s in data["streams"]):
        raise SystemExit("the film has no sound")
    return f"{v['width']}x{v['height']}, {float(data['format']['duration']):.1f}s"


def main() -> int:
    ap = argparse.ArgumentParser(prog="romanfeed.show")
    ap.add_argument("step", choices=["key", "seal", "check", "upload", "readback"])
    ap.add_argument("--show", default=SHOW)
    ap.add_argument("--main-token", default="secrets/youtube.token.json")
    ap.add_argument("--token", default="secrets/stick-figure-dad.token.json")
    ap.add_argument("--sealed", default="sealed", help="folder with <id>.sealed files")
    ap.add_argument("--work", default="work/show")
    ap.add_argument("--record", default="", help="the job's own list of what it has uploaded")
    ap.add_argument("--public-key", default="")
    ap.add_argument("--folder", default="")
    ap.add_argument("--out", default="")
    a = ap.parse_args()
    show = upload.load_show(a.show)

    if a.step == "key":
        print(bundle.public_key(_secret(a.main_token), show.slug))
        return 0
    if a.step == "seal":
        blob = bundle.seal(Path(a.folder), a.public_key, show.slug)
        Path(a.out).write_bytes(blob)
        print(hashlib.sha256(blob).hexdigest())
        return 0

    secret = _secret(a.main_token)

    def fetch(ep):
        blob = (Path(a.sealed) / f"{ep.id}.sealed").read_bytes()
        upload.check_sum(blob, ep)
        folder = Path(a.work) / ep.id
        words = bundle.open_sealed(blob, secret, show.slug, folder)
        print(f"{ep.id}: opened, {_probe(folder / 'film.mp4')}, cover {(folder / 'cover.jpg').stat().st_size // 1024} KB, "
              f"title {len(words['title'])} characters, {len(words.get('tags', []))} tags")
        return folder / "film.mp4", folder / "cover.jpg", words

    now = datetime.now(timezone.utc)
    if a.step == "check":
        # The whole chain except YouTube: open every sealed episode and build its request.
        n = 0
        for ep in show.episodes:
            if ep.sha256:
                _, _, words = fetch(ep)
                if ep.when:
                    upload.body_for(show, ep, words)
                n += 1
        print(f"{n} sealed episode(s) open cleanly; due now: {[e.id for e in upload.due(show, now)] or 'none'}; "
              f"made for kids: {show.made_for_kids}; public: {show.public}")
        return 0
    if a.step == "readback":
        # Looks only: what YouTube shows for the episodes near their time.
        for line in upload.read_back(upload.client(Path(a.token)), show, lambda ep: fetch(ep)[2], now, Path(a.record) if a.record else None):
            print(f"YouTube shows {line}", flush=True)
        return 0
    upload.run(show, upload.client(Path(a.token)), fetch, now, record=Path(a.record) if a.record else None,
               say=lambda line: print(line, flush=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
