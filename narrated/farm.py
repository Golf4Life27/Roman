"""Share the shots named in render.txt out between machines, longest first."""
import subprocess, sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from .seven_skies.cut import SHOTS
part, of = int(sys.argv[1]), int(sys.argv[2]); want = Path(__file__).with_name("render.txt").read_text().split("#")[0].split()
ks = sorted(range(len(SHOTS)) if "all" in want else map(int, want), key=lambda k: SHOTS[k]["f0"]-SHOTS[k]["f1"]); load = [0]*of; mine = []
for k in ks: q = load.index(min(load)); load[q] += SHOTS[k]["f1"]-SHOTS[k]["f0"]+20; mine += [k] if q == part else []
print("shots", mine, "frames", load[part], flush=True)
def go(k): r = subprocess.run([sys.executable, "-m", "narrated.seven_skies.cut", "render", str(k)], capture_output=True, text=True); print(k, r.returncode, r.stderr[-800:], flush=True); return r.returncode
from .worlds import load
for w in ("K", "C", "Cn", "B", "R", "P", "T", "X", "Xn", "E"): load(w)
if mine: subprocess.run([sys.executable, "-m", "narrated.seven_skies.cut", "still", str(mine[0])], capture_output=True)  # compile once
with ThreadPoolExecutor(4) as ex: sys.exit(max(ex.map(go, mine), default=0))
