"""Test 47: the daily long-video render runs in the Central evening."""
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def test_daily_render_runs_in_the_evening_after_midnight_utc():
    wf = yaml.safe_load((ROOT / ".github/workflows/daily.yml").read_text())
    on = wf.get("on") or wf.get(True)          # PyYAML reads the bare key `on` as True
    crons = [s["cron"] for s in on["schedule"]]
    assert crons == ["37 0 * * *"]
    minute, hour = (int(x) for x in crons[0].split()[:2])
    # After 00:00 UTC, so a run never shares a date (the video's name) with
    # a morning run of the old schedule; before 01:00 UTC, so with the usual
    # start delay and render time the videos land in the Central evening.
    assert hour == 0 and minute != 0
