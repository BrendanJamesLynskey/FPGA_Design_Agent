"""Brief 411: the messages of kept runs, rebuilt offline (tools/told_replay.py). Skipped without run folders: they are not in the repository.

``FDA_TOLD_REPLAY=<out.json>:<scratch dir>:<run folder>:... pytest agent/tests/test_411_replay.py`` writes the messages the code of this tree gives.
For another commit's messages, copy this file into a checkout of it and name the tool with ``FDA_TOLD_TOOL``."""
import importlib.util
import json
import os
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]


def _tool():
    spec = importlib.util.spec_from_file_location("told_replay", os.environ.get("FDA_TOLD_TOOL") or ROOT / "tools" / "told_replay.py")
    tool = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tool)
    return tool


@pytest.mark.skipif("FDA_TOLD_REPLAY" not in os.environ, reason="FDA_TOLD_REPLAY names no kept run folders")
def test_the_messages_of_kept_runs_can_be_rebuilt() -> None:
    out, scratch, *runs = map(Path, os.environ["FDA_TOLD_REPLAY"].split(":"))
    _tool().dump(ROOT, out, scratch, runs)
    assert json.loads(out.read_text())


def test_the_comparison_counts_what_no_message_holds() -> None:
    row = {"run": "r", "stage": 2, "fail_stage": 2, "visit": 2, "fails": ["lint not passing", "standards STD-A-01: a.sv:3: m"], "bench": ["t.py line 3: x (y)"], "events": []}
    before, after = {**row, "messages": {"rtl": "[lint] e"}}, {**row, "messages": {"rtl": "[lint] e\n[design standards] standards STD-A-01: a.sv:3: m", "tests": "t.py line 3: x (y)"}}
    got = _tool().compare([before], [after])
    assert (got["before"]["failing_lines_lost"], got["before"]["bench_findings_lost"]) == (1, 1)
    assert got["after"]["visits_that_lost_something"] == 0 and got["runs"] == 1
