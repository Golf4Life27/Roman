"""Test 47: the long videos go public at 8pm Central, whenever GitHub starts the render."""
from pathlib import Path

import yaml

from romanfeed.config import load_config

ROOT = Path(__file__).resolve().parents[1]
WF = yaml.safe_load((ROOT / ".github/workflows/daily.yml").read_text())
ON = WF.get("on") or WF.get(True)          # PyYAML reads the bare key `on` as True


def test_several_starts_leave_room_for_a_late_or_skipped_one():
    crons = [s["cron"] for s in ON["schedule"]]
    hours = [int(c.split()[1]) for c in crons]
    assert hours == [5, 9, 13, 17, 21] and all(int(c.split()[0]) for c in crons)
    # Each leaves 2 hours to render before 01:00 UTC (8pm in summer, 7pm in winter).
    assert max(hours) + 2 < 24
    assert "Live broadcast" in ON["workflow_run"]["workflows"]
    # A chain back to itself would never end, and Shorts must not follow it.
    assert "Shorts" not in ON["workflow_run"]["workflows"]
    shorts = yaml.safe_load((ROOT / ".github/workflows/shorts.yml").read_text())
    assert WF["name"] not in (shorts.get("on") or shorts.get(True))["workflow_run"]["workflows"]
    cfg = load_config(ROOT / "config/channels/deep-space-ambient.yaml")
    assert cfg.publish.publish_at == "20:00"


def test_only_one_start_makes_the_videos():
    assert WF["concurrency"]["cancel-in-progress"] is False
    due, render = WF["jobs"]["due"], WF["jobs"]["render"]
    assert render["needs"] == "due" and "needs.due.outputs.day != ''" in render["if"]
    # The check only reads the ledger; the render saves it even when it fails.
    assert all(s.get("uses") != "actions/cache@v4" for j in (due, render) for s in j["steps"])
    save = next(s for s in render["steps"] if s.get("name") == "Save ledger")
    assert save["if"] == "always()" and save["with"]["key"].startswith("ledger-")


def test_the_due_command_prints_the_day_or_nothing(tmp_path, monkeypatch, capsys):
    from datetime import date

    from romanfeed import cli, pipeline

    cmd = ["--data-dir", str(tmp_path), "due", str(ROOT / "config/channels/deep-space-ambient.yaml")]
    monkeypatch.setattr(pipeline, "due_day", lambda cfg, ledger: date(2026, 12, 29))
    assert cli.main(cmd) == 0 and capsys.readouterr().out == "2026-12-29\n"
    monkeypatch.setattr(pipeline, "due_day", lambda cfg, ledger: None)
    assert cli.main(cmd) == 0 and capsys.readouterr().out.strip() == ""
