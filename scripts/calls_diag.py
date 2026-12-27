"""Read-only (Dec 27, run 2): how many pictures the fly-into Shorts have left. Uploads nothing."""
from romanfeed.config import load_config
from romanfeed.shorts import fly_into_pool
from romanfeed.state import Ledger

cfg = load_config("config/channels/deep-space-ambient.yaml")
with Ledger("data/state.db") as led:
    pool = fly_into_pool(led, cfg)
print("fly-into pictures left:", len(pool))
for p, a in pool[:15]:
    print(" ", a.title[:80])
