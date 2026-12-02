"""Brief 265: the checkpoint bus (agent/graph/bus.py), no model: the walls, waits, snapshot versioning, supersession, bitstream acceptance."""

from __future__ import annotations

import json
import threading
from pathlib import Path

import pytest

from agent.core.security import PathJail
from agent.graph import bus as B
from agent.graph.roles import ROLES, RoleJail

RTL = "module top(input clk, output reg q);\n  always @(posedge clk) q <= ~q & secret_internal_enable_flag;\nendmodule\n"
BENCH = "async def test_toggle_after_reset_checks_internal_alias(dut):\n    assert dut.q.value == expected_from_the_golden_model_x\n"
MODEL = "def golden_step(state, stimulus):\n    return state ^ stimulus_mask_from_spec_table\n"


@pytest.fixture()
def design(tmp_path: Path) -> Path:
    d = tmp_path / "d"
    (d / "rtl").mkdir(parents=True)
    (d / "tests").mkdir()
    (d / "spec.yaml").write_text("name: t\nports:\n  - {name: clk, dir: in}\n  - {name: q, dir: out}\nrequirements:\n  - {id: R1, text: toggles}\n")
    (d / "rtl" / "top.sv").write_text(RTL)
    (d / "tests" / "test_top_rtl.py").write_text(BENCH)
    (d / "model.py").write_text(MODEL)
    return d


def test_matrix_is_generated_from_the_read_lists():
    m = B.matrix()
    # the same data as the jail: the Verifier's read list has no RTL and no reports, the Designer's has everything
    assert not B.can_read("verifier", "rtl") and not B.can_read("modeller", "tests") and B.can_read("designer", "tests") and B.can_read("verifier", "model")
    for kind, row in m.items():
        for actor, vis in row.items():
            if actor in B.KINDS[kind].readers:
                content = [f for f in B.KINDS[kind].fields.values() if f.level == "content"]
                assert (vis == "full") == all(B.can_read(actor, f.source) for f in content)
            else:
                assert vis == "none"
    # the wall the brief names: the Designer never gets the bench's own problem text; the Verifier is never in a position to see RTL content
    assert m["tests_compile_stub"]["designer"] == "none" and m["tests_compile_stub"]["verifier"] == "full"
    assert m["results"]["verifier"] == "meta" and m["results"]["designer"] == "full"       # the replay is cut for the Verifier


def test_matrix_agrees_with_real_jail(design: Path):
    """The read list the bus uses is the one RoleJail enforces: for each lane and artefact, can_read == the jail resolves the representative path."""
    from agent.core.security import SecurityError
    base = PathJail(design, ())
    for lane in B.LANES:
        j = RoleJail(base, B.BUS_ROLE[lane])
        for art, rel in B.ARTEFACT_PATH.items():
            try:
                j.resolve(rel)
                ok = True
            except SecurityError:
                ok = False
            assert ok == B.can_read(lane, art), (lane, art)


def test_post_and_read_are_filtered(design: Path):
    b = B.Bus(design)
    snap = b.post_snapshot("designer", "written", ["clk", "q"], 1)
    b.post("verifier", "tests_ready", {"tests_hash": "abcd1234", "count": 3})
    b.post("verifier", "tests_compile_stub", {"ok": False, "problems": "the stub has no port named reset_n"})
    rows = {r["kind"] for r in b.read("designer")}
    assert "rtl_snapshot" in rows and "tests_ready" in rows and "tests_compile_stub" not in rows
    assert {r["kind"] for r in b.read("verifier")} >= {"rtl_snapshot", "tests_ready", "tests_compile_stub"}
    got = [r for r in b.read("verifier") if r["kind"] == "rtl_snapshot"][0]
    assert got["snapshot"] == snap and got["fields"]["ports"] == ["clk", "q"] and "secret" not in json.dumps(got)


def test_a_checkpoint_that_would_leak_rtl_text_to_the_verifier_is_refused(design: Path):
    b = B.Bus(design)
    # the replay can quote RTL: it is a content field, cut for every role that may not read the RTL, never delivered to the Verifier
    b.post("flow", "results", {"passes": [], "fails": ["R1"], "all_pass": False, "replay": "q <= ~q & secret_internal_enable_flag;"})
    assert "replay" not in b.read("verifier", kind="results")[0]["fields"] and "replay" in b.read("designer", kind="results")[0]["fields"]
    with pytest.raises(B.BusRefused, match="wall"):                      # a note from the Designer to the Verifier carrying an RTL line
        b.post("designer", "note", {"text": "look at: always @(posedge clk) q <= ~q & secret_internal_enable_flag;"}, to="verifier")
    # and the other direction: bench text to the Designer
    with pytest.raises(B.BusRefused, match="wall"):                      # a note quoting the bench to the Modeller
        b.post("verifier", "note", {"text": "assert dut.q.value == expected_from_the_golden_model_x"}, to="modeller")
    assert b.summary()["refused_posts"] == 2 and b.summary()["checkpoints"] == 1
    # the model text to the Designer in a note from the Verifier
    with pytest.raises(B.BusRefused):
        b.post("verifier", "note", {"text": "return state ^ stimulus_mask_from_spec_table"}, to="requirements")
    # a plain note passes, and only its addressee sees it
    b.post("designer", "note", {"text": "is the reset synchronous?"}, to="verifier")
    assert [r["fields"]["text"] for r in b.read("verifier", kind="note")] == ["is the reset synchronous?"]
    assert b.read("modeller", kind="note") == [] and b.read("user", kind="note")


def test_schema_and_posters_are_enforced(design: Path):
    b = B.Bus(design)
    with pytest.raises(B.BusRefused, match="may not post"):
        b.post("verifier", "rtl_snapshot", {"state": "written", "ports": [], "files": 0})
    with pytest.raises(B.BusRefused, match="no field"):
        b.post("verifier", "tests_ready", {"tests_hash": "abcd1234", "count": 1, "source": "def test(): ..."})
    with pytest.raises(B.BusRefused):
        b.post("verifier", "tests_ready", {"tests_hash": "not a hash", "count": 1})
    with pytest.raises(B.BusRefused, match="addressed"):
        b.post("verifier", "tests_ready", {"tests_hash": "abcd1234", "count": 1}, to="designer")


def test_wait_returns_when_the_checkpoint_arrives_and_times_out_otherwise(design: Path):
    b = B.Bus(design)
    ticks = {"n": 0}

    def sleep(_):
        ticks["n"] += 1
        if ticks["n"] == 3:
            b.post_snapshot("designer", "sim_ready", ["clk", "q"], 1)

    now = {"t": 0.0}
    got = b.wait("verifier", "rtl_snapshot", pred=lambda r: r["fields"]["state"] == "sim_ready", sleep=sleep, poll=1, timeout=30, clock=lambda: now["t"])
    assert got and got["fields"]["state"] == "sim_ready" and ticks["n"] == 3

    def sleep2(s):
        now["t"] += s

    assert b.wait("verifier", "bitstream", sleep=sleep2, poll=5, timeout=20, clock=lambda: now["t"]) is None
    assert b.wait("designer", "tests_compile_stub", sleep=sleep2, poll=5, timeout=10, clock=lambda: now["t"]) is None      # not a reader: never sees it


def test_wait_across_threads(design: Path):
    b = B.Bus(design)
    out = {}
    t = threading.Thread(target=lambda: out.update(r=b.wait("verifier", "rtl_snapshot", poll=0.01, timeout=5)))
    t.start()
    b.post_snapshot("designer", "sim_ready", ["clk", "q"], 1)
    t.join(6)
    assert out["r"]["kind"] == "rtl_snapshot"


def test_concurrent_posts_never_interleave(design: Path):
    b = B.Bus(design)
    def work(i):
        for k in range(40):
            b.post("verifier", "tests_ready", {"tests_hash": "abcd1234", "count": i * 100 + k})
    ts = [threading.Thread(target=work, args=(i,)) for i in range(4)]
    [t.start() for t in ts]
    [t.join() for t in ts]
    rows = b.read_all()
    assert len(rows) == 160 and len({r["id"] for r in rows}) <= 160
    assert all(isinstance(r["fields"]["count"], int) for r in rows)


def test_bitstream_with_no_passing_verification_of_its_own_snapshot_is_refused(design: Path):
    b = B.Bus(design)
    v1 = b.post_snapshot("designer", "sim_ready", ["clk", "q"], 1)
    with pytest.raises(B.BusRefused, match="verification is none"):
        b.accept_bitstream(v1)
    b.post("flow", "results", {"passes": [], "fails": ["R1"], "all_pass": False}, snapshot=v1)
    with pytest.raises(B.BusRefused, match="failed"):
        b.accept_bitstream(v1)
    b.post("flow", "results", {"passes": ["R1"], "fails": [], "all_pass": True}, snapshot=v1)
    row = b.accept_bitstream(v1)
    assert row["fields"]["verified_snapshot"] == v1 and b.verification(v1) == "passed"


def test_a_superseded_snapshots_results_are_not_credited(design: Path):
    b = B.Bus(design)
    v1 = b.post_snapshot("designer", "sim_ready", ["clk", "q"], 1)
    b.post("flow", "verification_started", {}, snapshot=v1)
    b.post("flow", "implementation_started", {"stage": "synthesis"}, snapshot=v1)
    (design / "rtl" / "top.sv").write_text(RTL + "// changed by a repair\n")          # a failure changed the RTL: a new snapshot
    v2 = b.post_snapshot("designer", "written", ["clk", "q"], 1)
    assert v2 != v1 and b.superseded() == {v1}
    sup = [r for r in b.read_all() if r["kind"] == "superseded"][0]
    assert sup["fields"]["old"] == v1 and sup["fields"]["new"] == v2 and sup["fields"]["inflight"] == ["implementation_started:synthesis", "verification_started"]
    late = b.post("flow", "results", {"passes": ["R1"], "fails": [], "all_pass": True}, snapshot=v1)         # the old verification finishes late
    assert not b.credited(late) and b.verification(v1) == "superseded"
    with pytest.raises(B.BusRefused):
        b.accept_bitstream(v1)
    with pytest.raises(B.BusRefused, match="none"):                 # nor does v1's pass carry over to v2
        b.accept_bitstream(v2)


def test_a_pass_for_rtl_that_changed_on_disk_without_a_snapshot_is_stale(design: Path):
    b = B.Bus(design)
    v1 = b.post_snapshot("designer", "sim_ready", ["clk", "q"], 1)
    b.post("flow", "results", {"passes": ["R1"], "fails": [], "all_pass": True}, snapshot=v1)
    (design / "rtl" / "top.sv").write_text(RTL + "// edited, never announced\n")
    assert b.verification(v1) == "stale"
    with pytest.raises(B.BusRefused, match="stale"):
        b.accept_bitstream(v1)


def test_summary_counts_and_audit_is_zero(design: Path):
    b = B.Bus(design)
    v1 = b.post_snapshot("designer", "sim_ready", ["clk", "q"], 1)
    b.post("flow", "results", {"passes": ["R1"], "fails": [], "all_pass": True}, snapshot=v1)
    s = b.summary()
    assert s["checkpoints"] == 2 and s["snapshots"] == 1 and s["wall_breaches"] == 0 and s["by_kind"]["results"] == 1
    # a tampered log (a line the bus would have refused) is counted by the audit
    with (design / "build" / "checkpoints" / "verifier.jsonl").open("a") as f:
        f.write(json.dumps({"id": "verifier-1", "ts": 9e9, "role": "verifier", "kind": "rtl_snapshot", "fields": {"state": "x", "ports": [], "files": 0}}) + "\n")
    assert b.summary()["wall_breaches"] == 1


def test_off_means_no_bus():
    class C:
        concurrency = "off"
    class R:
        cfg = C()
    assert B.for_runtime(R()) is None
