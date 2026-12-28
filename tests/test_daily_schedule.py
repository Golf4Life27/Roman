"""Test 47: the long videos go public at 8pm Central, whenever GitHub starts the render."""
from pathlib import Path

import yaml

from romanfeed.config import load_config

ROOT = Path(__file__).resolve().parents[1]


def test_the_render_starts_early_enough_for_the_evening():
    wf = yaml.safe_load((ROOT / ".github/workflows/daily.yml").read_text())
    on = wf.get("on") or wf.get(True)          # PyYAML reads the bare key `on` as True
    crons = [s["cron"] for s in on["schedule"]]
    assert crons == ["17 5 * * *"]
    # 05:17 UTC plus a 12-hour GitHub delay plus a 2-hour render is 19:17 UTC,
    # before 01:00 UTC (8pm in summer, 7pm in winter); same UTC date throughout.
    minute, hour = (int(x) for x in crons[0].split()[:2])
    assert minute != 0 and hour + 12 + 2 < 24
    cfg = load_config(ROOT / "config/channels/deep-space-ambient.yaml")
    assert cfg.publish.publish_at == "20:00"
