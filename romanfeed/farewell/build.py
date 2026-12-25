"""`python -m romanfeed.farewell.build OUT`: render every shot of the elves'
way home and join them into one reel the server loops all night.

Run by .github/workflows/farewell-scenes.yml, which attaches the reel to the
release the server downloads from."""
from __future__ import annotations

import subprocess
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

REEL = "farewell-reel.mp4"


def render_shot(out: str, house: int, shot: int) -> str:
    import cairo

    from romanfeed.farewell import art
    from romanfeed.workshop import art as wa

    name, make, seconds = art.SHOTS[shot]
    dst = Path(out) / f"shot-{house}-{shot}-{name}.mp4"
    draw = make(art.HOUSES[house])
    proc = subprocess.Popen(wa.encode_command(dst), stdin=subprocess.PIPE)
    surf = cairo.ImageSurface(cairo.FORMAT_ARGB32, wa.W, wa.H)
    try:
        for i in range(seconds * wa.FPS):
            draw(cairo.Context(surf), i / wa.FPS)
            surf.flush()
            proc.stdin.write(bytes(surf.get_data()))
        proc.stdin.close()
    except BaseException:
        proc.kill()
        raise
    if proc.wait() != 0:
        raise RuntimeError(f"ffmpeg failed encoding {dst}")
    return dst.name


def build(out: Path, workers: int = 4) -> Path:
    from romanfeed.farewell import art

    out.mkdir(parents=True, exist_ok=True)
    jobs = [(h, s) for h in range(len(art.HOUSES)) for s in range(len(art.SHOTS))]
    with ProcessPoolExecutor(workers) as ex:
        names = list(ex.map(render_shot, [str(out)] * len(jobs), *zip(*jobs)))
    lst = out / "reel.txt"
    lst.write_text("".join(f"file '{(out / n).resolve().as_posix()}'\n" for n in names))
    subprocess.run(["ffmpeg", "-hide_banner", "-loglevel", "error", "-y", "-f", "concat", "-safe", "0",
                    "-i", str(lst), "-c", "copy", "-movflags", "+faststart", str(out / REEL)], check=True)
    lst.unlink()
    return out / REEL


if __name__ == "__main__":
    print(build(Path(sys.argv[1] if len(sys.argv) > 1 else "farewell-out")))
