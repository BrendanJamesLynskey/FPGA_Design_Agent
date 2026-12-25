"""Brief 396: the parts of the independent check that need no simulator. Every check has a planted fault it catches and a clean twin it passes."""

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from agent.core import cocotb_lint
from agent.graph import independent, omission, repair, requirement_record as rr, stage0_wait, stages, switches

CFG = SimpleNamespace(checks_off=())


def write(root: Path, rel: str, text: str) -> Path:
    p = root / rel
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(text)
    return p


def ledger(design: Path, *texts: str, answers: int = 0) -> None:
    entries = [{"id": f"CUST-{i:02d}", "kind": "requirement", "source": "request", "text": t} for i, t in enumerate(texts, 1)]
    write(design, "build/trace/customer_ledger.json", json.dumps({"entries": entries}))


def test_switches_parse():
    assert switches.parse(["record"]) == ("record",) and switches.parse("('omission',)") == ("omission",) and switches.parse(None) == ()
    assert switches.on(CFG, "record") and not switches.on(SimpleNamespace(checks_off=("record",)), "record")
    with pytest.raises(ValueError):
        switches.parse(["nothing"])


# --- item 5: a bench that cannot fail -------------------------------------------------------------------------------
BENCH = "import cocotb\n@cocotb.test()\nasync def test_a(dut):\n    await cocotb.triggers.Timer(1, 'ns')\n    {}\n"


@pytest.mark.parametrize("line", ["dut._log.info('ok')", "assert True", "print(int(dut.q.value))"])
def test_bench_that_cannot_fail_is_caught(tmp_path, line):
    write(tmp_path, "tests/test_x.py", BENCH.format(line))
    write(tmp_path, "tests/test_judge_a.py", BENCH.format("assert dut.q.value == 1"))   # the judge's test is not the agent's bench
    assert cocotb_lint.bench_cannot_fail(tmp_path) == ["tests/test_x.py"]
    lines, gates = independent.stage2_fails({"vacuous_bench": ["tests/test_x.py"]})
    assert gates == ["vacuous_bench"] and stages.classify(stages.MACHINE[2], lines) == "rtl"
    owners, _ = repair.stage2_owners({"vacuous_bench": ["tests/test_x.py"], "lint": {"ok": True}, "contract": {"ok": True},
                                      "simulate": {"ok": True}, "verif": {"reached": "V3"}})
    assert list(owners) == ["tests"]


@pytest.mark.parametrize("files", [
    {"tests/test_x.py": BENCH.format("assert int(dut.q.value) == 1")},
    {"tests/test_x.py": "from tests.helpers import check\n" + BENCH.format("check(dut)"), "tests/helpers.py": "def check(d):\n    assert d.q.value == 1\n"},
    {"tests/test_x.py": BENCH.format("pass"), "verif/assert.sv": "module a; initial assert (1'b1) else $error(\"x\"); endmodule\n"},
    {"tests/test_x.py": "from vendorlib import scoreboard\n" + BENCH.format("scoreboard(dut)")},      # unread helper: nobody is accused
])
def test_bench_that_can_fail_passes(tmp_path, files):
    for rel, text in files.items():
        write(tmp_path, rel, text)
    assert cocotb_lint.bench_cannot_fail(tmp_path) == []


# --- item 2: what a must-have statement names exists -----------------------------------------------------------------
def test_register_named_by_an_answer_must_be_in_the_map(tmp_path):
    ledger(tmp_path, "CTRL: offset 0x00, RW, reset 0: [0] go STATUS: offset 0x04, RO, reset 0: [0] busy")
    spec = {"registers": {"map": [{"name": "CTRL", "offset": 0}]}}
    bad = omission.spec_errors(tmp_path, spec)
    assert len(bad) == 1 and "STATUS at offset 0x04" in bad[0]
    spec["registers"]["map"].append({"name": "STATUS", "offset": 4})
    assert omission.spec_errors(tmp_path, spec) == []


def test_nice_to_have_register_is_not_required(tmp_path):
    ledger(tmp_path, "Ideally 0x008 PEAK RO the peak value.")
    assert omission.spec_errors(tmp_path, {"registers": {"map": []}}) == []


def test_creates_must_be_named_once_used(tmp_path):
    ledger(tmp_path, "Blink an LED.", "Count the presses.")
    row = lambda i, c: {"id": f"REQ-{i}", "text": "x", "source": f"CUST-0{i}", **({"creates": c} if c else {})}
    one = {"requirements": [row(1, [{"port": "led"}]), row(2, None)]}
    assert any("REQ-2" in e or "CUST-02" in e for e in omission.spec_errors(tmp_path, one))
    both = {"requirements": [row(1, [{"port": "led"}]), row(2, [{"signal": "count"}])]}
    assert omission.spec_errors(tmp_path, both) == []


def elaborating(run_argv):
    pytest.importorskip("cocotb")
    import shutil
    if not shutil.which("iverilog"):
        pytest.skip("iverilog")


@pytest.mark.parametrize("ports, problems", [("input clk, output reg q", 1), ("input clk, output reg q, output sfp_tx_disable", 0)])
def test_port_named_by_a_statement_exists_in_the_elaborated_design(tmp_path, ports, problems):
    import shutil
    import subprocess
    if not shutil.which("iverilog"):
        pytest.skip("iverilog")
    ledger(tmp_path, "Hold `sfp_tx_disable` at 1 at all times.")
    write(tmp_path, "rtl/top.sv", f"module top({ports});\n  always @(posedge clk) q <= ~q;\nendmodule\n")
    write(tmp_path, "spec.yaml", "top: top\nports: [{name: SFP_UNUSED}]\n")
    root = tmp_path / "root"
    write(root, "boards/b/b.xdc", "set_property PACKAGE_PIN A1 [get_ports sfp_tx_disable]\n")

    def run(argv):
        r = subprocess.run(argv, capture_output=True, text=True, timeout=60)
        return r.returncode, r.stdout + r.stderr
    got = omission.design_check(tmp_path, root, "b", "top", run)
    assert got["checked"] == 1 and len(got["problems"]) == problems, got
    if problems:
        lines, gates = independent.stage2_fails({"omission": got})
        assert gates == ["omission"] and stages.classify(stages.MACHINE[2], lines) == "rtl"


# --- item 3: waiting for answers is not a failed visit ---------------------------------------------------------------
def test_visit_that_only_waits_on_fresh_answers_is_not_charged():
    lines = ["customer requirement CUST-07 has no spec requirement and is not declined"]
    total, free, why = stage0_wait.charge(CFG, 0, 0, fails=lines, seen={"CUST-01"}, stopped=False)
    assert (total, free) == (1, 1) and why and stage0_wait.charged(0, 2, total) == 1 and stage0_wait.charged(2, 2, total) == 2
    # twin: a fault in a statement the Clarifier was shown is charged, so is any other failing line
    for fails in (["customer requirement CUST-01 has no spec requirement and is not declined"], lines + ["REQ-3 is compound"], []):
        assert stage0_wait.charge(CFG, 0, 0, fails=fails, seen={"CUST-01"}, stopped=False) == (0, 0, "")
    # and it does not run for ever
    assert stage0_wait.charge(CFG, 2, stage0_wait.MAX_FREE_IN_A_ROW, fails=lines, seen={"CUST-01"}, stopped=False)[2] == ""
    assert stage0_wait.charge(SimpleNamespace(checks_off=("answers_free",)), 0, 0, fails=lines, seen={"CUST-01"}, stopped=False)[2] == ""


def test_a_run_that_stops_for_an_answer_is_not_charged():
    assert stage0_wait.charge(CFG, 0, 0, fails=["x"], seen=set(), stopped=True) == (1, 1, stage0_wait.WAITING)


# --- item 4 and amendment 1.1: the requirements record ----------------------------------------------------------------
def test_record_keeps_nice_excluded_and_invented(tmp_path):
    ledger(tmp_path, "Count edges.", "Ideally show it on an LED.", "A UART is not required.", "Report the rate to within 100 ppm.")
    write(tmp_path, "spec.md", "Count edges. Report the rate to within 100 ppm.")
    write(tmp_path, "tests/test_x.py", "TOLERANCE_PCT = 2.5\nSLACK = 100\n")
    spec = rr.mark_invented({"resolved_questions": [{"question": "depth?", "answer": "16", "status": "defaulted"},
                                                    {"question": "width?", "answer": "8", "status": "answered"}]})
    rec = rr.build(tmp_path, spec)
    assert (rec["must"], rec["nice"], rec["excluded"]) == (["CUST-01", "CUST-04"], ["CUST-02"], ["CUST-03"])
    assert [q["question"] for q in rec["invented_defaults"]] == ["depth?"] and spec["resolved_questions"][0]["invented"]
    assert [t["name"] for t in rec["invented_tolerances"]] == ["TOLERANCE_PCT"]          # 100 is the customer's own number
    spec["resolved_questions"][0]["status"] = "waived"                                   # someone accepts it
    assert "invented" not in rr.mark_invented(spec)["resolved_questions"][0]


@pytest.mark.parametrize("said, settled", [("Find the highest and lowest reading.", False), ("Find the highest and lowest unsigned reading.", False),
                                           ("Find the highest and lowest reading; treat them as signed.", True)])
def test_a_chosen_reading_is_open_until_the_customer_says_it(tmp_path, said, settled):
    ledger(tmp_path, said)
    write(tmp_path, "rtl/top.sv", "// The golden model's reading: compare the values as signed.\nmodule top; endmodule\n")
    write(tmp_path, "model.py", "# compare as signed: our reading of highest\nX = 1\n")
    rows = rr.build(tmp_path, {})["readings"]
    assert rows and all(r["settled"] is settled for r in rows), rows          # RTL and model agreeing settles nothing
    words = " ".join([said])
    assert bool(rr.judge_file(tmp_path, words)) is (not settled)


def test_record_is_written_and_shown(tmp_path):
    design, run = tmp_path / "d", tmp_path / "run"
    ledger(design, "Blink.")
    write(design, "model.py", "# assumption: the period is 1 s, not stated\n")
    write(design, "spec.yaml", "name: d\n")
    rr.write(run, design, {})
    assert "1 reading(s)" in rr.section_html(run) and "not stated" in (run / "requirements" / "record.html").read_text()
    assert rr.section_html(tmp_path / "none") == ""


# --- amendment 2: the two judge rules, without a simulator -------------------------------------------------------------
def judged(monkeypatch, tmp_path, st):
    """A runtime with the judge on and its state held in ``st``."""
    from agent.graph import judge, judge_settle
    for name, value in (("on", lambda cfg: True), ("load_state", lambda rt: st), ("save_state", lambda rt, s: None), ("deliver_bench", lambda rt, o: o),
                        ("_log", lambda rt, *a, **k: None), ("_visits_left", lambda rt, s: False), ("folder", lambda rt: tmp_path / "judge"),
                        ("run_test", lambda rt, t: ("fail", {"message": ["assert 0 == 1"]}, ""))):
        monkeypatch.setattr(judge, name, value)
    return judge, judge_settle, SimpleNamespace(cfg=SimpleNamespace(checks_off=(), services=("verif",)), design=tmp_path / "d", run_dir=tmp_path)


def test_kept_and_cited_check_goes_to_ordinary_routing_after_one_visit(monkeypatch, tmp_path):
    st = {"bench": [{"kind": "beyond_request", "file": "tests/test_x.py", "line": 3, "what": "w", "reason": "r"}], "findings": []}
    _, js, rt = judged(monkeypatch, tmp_path, st)
    bench = "async def test_a(dut):\n    x = 1\n    assert x < 0.5\n"
    write(rt.design, "tests/test_x.py", bench)
    sim = {"ok": False, "first_failure": {"where": "tests/test_x.py:3"}, "text": ""}
    owners = {"rtl": ["[simulate] boom"]}
    assert list(js.route(rt, owners, sim)) == ["tests"]
    write(rt.design, "tests/test_x.py", bench.replace("assert x < 0.5", "assert x < 0.5   # CUST-04 asks for this"))
    assert js.route(rt, owners, sim) == owners
    # a check kept without a citation gets one more visit of the Verifier's, and no third
    st["bench"][0]["verifier_only"] = 1
    write(rt.design, "tests/test_x.py", bench)
    assert list(js.route(rt, owners, sim)) == ["tests"] and js.route(rt, owners, sim) == owners


def test_judge_test_is_not_set_aside_while_something_else_fails(monkeypatch, tmp_path):
    finding = {"id": "J1", "round": 1, "test": "tests/test_judge_j1_r1_rtl.py", "status": "its test fails", "at": 4}
    judge, js, rt = judged(monkeypatch, tmp_path, {"findings": [finding], "bench": []})
    finding["status"] = judge.FAILS
    held = write(rt.design, finding["test"], "x = 1\n")
    failing = {"ok": False, "sim": "cocotb"}
    monkeypatch.setattr(judge, "_visits_left", lambda rt, s: True)
    LATER = {"visits": {"2": 1}, "history": [{"n": n, "visit": 1} for n in (0, 1, 2, 3, 4)]}     # routed back: visit 1 again, place 5
    # at the gate that made the test nothing has been repaired yet, whatever the visit is numbered
    assert js.settle(rt, {"visits": {"2": 6}, "history": LATER["history"][:4]}, failing, lambda: {"ok": True, "sim": "cocotb"}) is failing
    assert js.settle(rt, LATER, failing, lambda: {"ok": False, "sim": "cocotb"}) is failing
    assert held.is_file() and finding["status"] == judge.FAILS
    # a failure that is not the judge's (its test passes alone and the run does not name it) sets nothing aside, even if a second run is green
    monkeypatch.setattr(judge, "run_test", lambda rt, t: ("pass", None, ""))
    assert js.settle(rt, LATER, failing, lambda: {"ok": True, "sim": "cocotb"}) is failing and finding["status"] == judge.FAILS
    monkeypatch.setattr(judge, "run_test", lambda rt, t: ("fail", {"message": ["assert 0 == 1"]}, ""))
    green = js.settle(rt, LATER, failing, lambda: {"ok": True, "sim": "cocotb"})
    assert green["ok"] and not held.exists() and finding["status"] == judge.OPEN_FAILS and judge.outcome_note(rt) == "own gates passed, 1 finding open"


# --- brief 394's typed reasons ---------------------------------------------------------------------------------------
def test_judge_and_invented_check_failures_are_not_unknown(monkeypatch, tmp_path):
    from flow import failure_kind as FK
    finding = {"id": "J1", "round": 1, "test": "tests/test_judge_j1_r1_rtl.py", "at": 2}
    judge, js, rt = judged(monkeypatch, tmp_path, {"findings": [finding], "bench": []})
    finding["status"] = judge.FAILS
    sim = {"ok": False, "first_failure": {"test": "test_judge_j1_r1_rtl.test_it"}, "text": ""}
    fails, state = ["simulate: 1 test failed"], {"history": [{}, {}, {}]}
    got = js.reasons(rt, state, sim, fails)
    assert FK.of_visit(fails, got)["kind"] == "missing_evidence" and FK.of_visit(fails)["kind"] == "unknown"
    invented = js.reasons(rt, state, {"ok": False, "invented_check": "test_x.py:3"}, fails)
    assert FK.of_visit(fails, invented)["kind"] == "agent_bench"
    # twins: before any repair; another test failing; another gate failing too (its wording must still be read)
    assert js.reasons(rt, {"history": [{}, {}]}, sim, fails) == []
    assert js.reasons(rt, state, {"ok": False, "first_failure": {"test": "test_x.test_a"}}, fails) == []
    assert js.reasons(rt, state, sim, fails + ["lint: not passing"]) == []


@pytest.mark.parametrize("line, kind", [("bench cannot fail: no test of tests/test_x.py can fail, whatever the design does", "agent_bench"),
                                        ("omission: CUST-31 names the port led, which the elaborated design does not have", "design"),
                                        ("omission: CUST-17 names the register STATUS at offset 0x04; spec.yaml registers.map has no such register", "unknown")])
def test_new_gate_lines_have_their_kind(line, kind):
    from flow import failure_kind as FK
    assert FK.of_visit([line])["kind"] == kind
