"""Brief 477: a request that names only constraints enters at the constraints stage. Two causes sent it back to the RTL: files that the handover does not
list (the package marker, supplied data files) counted as added, and any "add" or "change" counted as an RTL change. No model call, no Vivado."""
import json

import pytest

from agent.graph import pickup as P
from flow import handover as H

CONSTRAINTS = [
    "Change the pin constraints",
    "change the I/O standard of the LEDs to LVCMOS18",
    "Add an input delay of 2 ns on the data bus",
    "Tighten the clock constraint: add 0.5 ns of setup uncertainty",
    "Tighten the timing constraints: add 0.5 ns of clock uncertainty for setup, so that the design keeps some margin. Do not change the RTL.",
    "Change the pins of led0 and led1",
    "In the XDC, move led[0] to H17 and change led[1] to K15",
    "Add a false path constraint on the reset button",
    "Reduce the drive strength of the LED pins; leave the RTL and the tests as they are",
    "Add a pin constraint for the spare LED, no RTL change",
    "increase the output delay by 1 ns",
    "add an output delay of 1 ns on port tx",
]
STILL_RTL = [
    "add a pipeline stage to meet the input delay",
    "change the pin constraints and add a debounce counter",
    "add a register on the input pin",
    "add a pin for a second button",
    "remove the spare pin",
    "add a reset on the input pin",
    "remove the spare port and its pin constraint",
    "change the pins of the LEDs and make them blink",
    "change the pin constraints, then make the display count down",
    "insert a synchroniser on the button pins",
    "fix the bug in the counter and change the XDC",
]


@pytest.mark.parametrize("text", CONSTRAINTS)
def test_only_constraints_enters_at_constraints(text) -> None:
    kind, stage, words = P.classify_change(text)
    assert (kind, stage) == ("constraints", 3) and words


@pytest.mark.parametrize("text", STILL_RTL)
def test_a_request_that_also_changes_the_design_does_not(text) -> None:
    assert P.classify_change(text)[1] <= 2, P.classify_change(text)


def test_what_must_stay_is_not_a_change_but_the_rest_still_counts() -> None:
    assert P.classify_change("Do not change the RTL")[1] is None                              # nothing is asked: a question
    assert P.classify_change("Do not change the pins, but fix the bug in the counter")[1] == 2
    assert P.classify_change("Keep the pins as they are but add a register map field: a new register")[1] == 0
    assert P.classify_change("Leave the constraints alone. Change the protocol.")[1] == 0


@pytest.fixture
def finished(tmp_path, monkeypatch):
    """A finished run's folder: the handover lists the RTL, and the run also left files it does not list."""
    monkeypatch.setattr(H, "ROOT", tmp_path)
    d = tmp_path / "runs" / "r1" / "blink"
    for f, body in {"rtl/top.sv": "module top; endmodule\n", "data/init.hex": "00\n", "__init__.py": "", "handover.yaml": "x: 1\n", "AGENT.md": "a\n", "README.md": "r\n"}.items():
        (d / f).parent.mkdir(parents=True, exist_ok=True)
        (d / f).write_text(body)
    h = {"files": [{"path": "runs/r1/blink/rtl/top.sv", "what": "RTL"}], "state": {}}
    monkeypatch.setattr(H, "load", lambda _d: h)
    monkeypatch.setattr(H, "freshness", lambda _d, deep=False: {"design": "runs/r1/blink", "errors": [], "stale": [], "changed_files": []})

    def snapshot():
        m = {f: H.sha256(d / f) for f in ("rtl/top.sv", "data/init.hex", "__init__.py")}
        (d.parent / "snapshots.json").write_text(json.dumps([{"n": 0, "manifest": {}}, {"n": 8, "manifest": m}]))
    return d, snapshot


def test_files_the_run_left_are_not_added_files(finished) -> None:
    d, snapshot = finished
    snapshot()
    ld = P.load(d)
    assert ld["fresh"]["added_files"] == []
    assert P.entry_stage(ld["handover"], ld["fresh"], "Change the pin constraints")["stage"] == 3


def test_a_file_edited_or_added_after_the_run_still_counts(finished) -> None:
    d, snapshot = finished
    snapshot()
    (d / "data/init.hex").write_text("ff\n")
    (d / "rtl/extra.sv").write_text("module extra; endmodule\n")
    (d / "__init__.py").write_text("X = 1\n")
    ld = P.load(d)
    assert [f.split("blink/")[1] for f in ld["fresh"]["added_files"]] == ["__init__.py", "data/init.hex", "rtl/extra.sv"]
    assert P.entry_stage(ld["handover"], ld["fresh"], "Change the pin constraints")["stage"] == 2


def test_without_a_snapshot_only_the_empty_package_marker_is_let_through(finished) -> None:
    d, _ = finished
    assert [f.split("blink/")[1] for f in P.load(d)["fresh"]["added_files"]] == ["data/init.hex"]


def test_a_later_stage_chosen_by_hand_says_what_it_skips() -> None:
    fresh = {"design": "runs/r1/blink", "ddir": "runs/r1/blink", "changed_files": ["runs/r1/blink/rtl/top.sv"]}
    e = P.entry_stage({"state": {}}, fresh, "Change the pin constraints", from_stage=3)
    assert e["stage"] == 3 and "top.sv" in e["notes"][0]
