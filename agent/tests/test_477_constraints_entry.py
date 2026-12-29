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
    "Tighten the timing constraints: add 0.3 ns of clock uncertainty for setup on the 100 MHz clock, so that timing keeps some margin. Do not change the RTL.",
    "Move the LED pins: led0 to H17 and led1 to K15",
    "Set the slew rate of uart_tx to slow",
    "Move the LEDs in the XDC: led[0] to H17, led[1] to K15",
    "Set the output delay of uart_tx to 1.5 ns",
    "Put the tx pin on D4 and the rx pin on C4",
    "Add a multicycle path constraint on the data bus",
    "Remove the false path on the reset button",
    "Set the drive strength of led0 to 8 mA",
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
    # a constraint is named, but the design changes: found by the reviewer of PR 569
    "Change the reset pin to be active high",
    "Change the input pin polarity",
    "Widen led to 8 pins",
    "Change the xdc so the LED on H17 is brighter",
    "Change the clock period constraint to 20 ns",
    "Change the clock constraint to 50 MHz",
    "Change the pin constraints and the clock frequency to 50 MHz",
    "Move the reset to pin C12 and make it active low",
    # written before the mend, none of them tried on it while it was written
    "Change the timing constraint to 8 ns",
    "Tighten the clock constraint",
    "Set the XDC clock to 125 MHz",
    "Add a clock constraint of 20 ns and 0.3 ns of clock uncertainty",
    "Change the LED pins so they show the count in binary",
    "Change the pin constraints, so the LEDs are off at start",
    "Invert the button pins",
    "Swap the pins and double the blink rate",
    "Change the data bus to 16 pins",
    "Change the LED on pin H17 to the switch on J15",
    "Put a pull-up in the XDC and debounce the button pin",
    "Reduce the pins of the data bus",
    "Change the pin constraints to use the 50 MHz clock",
    "Use the pins of the second display for the seconds",
    "Add a hold margin of 1 ns by delaying the data pin",
    "Set the I/O standard to LVDS and drive both halves of the pair",
    "Remove port tx and its pin constraint",
    "Change the input delay, and sample the data on the falling edge",
    # a second batch, tried only after the mend
    "Change the pin of the LED so it lights when the button is up",
    "Set the input delay to 2 ns and register the input",
    "Set the pin constraints for a 50 MHz clock",
    "Change the constraint for the 50 MHz clock constraint",
    "Set the clock uncertainty for a 25 MHz clock",
    "Change the pins of the switches to the pins of the buttons",
    "Move the LEDs in the XDC to 4 pins",
    "Relax the timing constraint by 2 ns",
    "Change the constraints: 20 ns clock",
    "Change the clock constraint: 50 MHz",
    "Tighten the clock constraint: 8 ns",
    "Add output pins for the uart",
    "Change the pin constraints and the reset",
    "Change the drive strength and the pattern of the LEDs",
    "Change the pins: led0 on H17, led1 off",
    "Set the output delay to half a period",
    "Change the I/O standard and swap tx and rx",
    "Move the clock to pin E3 and divide it by two",
    "Change the output pin to open drain",
    "Swap the data pins MSB first",
    "Set the pins to 0 at reset",
    "Change the output delay so the data changes later",
    "Change the pin constraint of the display to 4 digits",
    "Remove the display pins",
    "Change the clock pin to 50 MHz",
    "Add 2 ns of delay to the output pin",
    "Use the xdc of the Arty board",
    "Change the input delay to 2 ns, 50 MHz clock",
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
