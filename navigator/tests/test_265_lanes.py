"""Brief 265: the Navigator's two-lane view of a run with concurrent roles (read-only; a fake run directory in tmp)."""

from __future__ import annotations

import json

from agent.graph import bus as B
from agent.graph import lanes as L
from navigator.tests.test_103_navigator import make_app
from navigator.tests.test_182_navigator_s3 import fake_run

RTL = "module top(input clk, output reg q);\n  always @(posedge clk) q <= ~q & secret_internal_enable_flag;\nendmodule\n"


def test_lanes_view_shows_both_lanes_and_the_notes(tmp_path):
    runs = tmp_path / "runs"
    rd = fake_run(runs, finished=True)
    d = rd / "t1"
    (d / "rtl").mkdir(parents=True)
    (d / "spec.yaml").write_text("name: t\nports:\n  - {name: clk, dir: in}\n")
    (d / "rtl" / "top.sv").write_text(RTL)
    bus = B.Bus(d)
    snap = bus.post_snapshot("designer", "written", ["clk", "q"], 1)
    bus.post("verifier", "tests_ready", {"tests_hash": "abcd1234", "count": 4})
    bus.post("designer", "note", {"text": "is R2 synchronous?"}, to="verifier")
    bus.post("flow", "results", {"passes": ["R1"], "fails": [], "all_pass": True}, snapshot=snap)
    L.record(d, "stage2_visit1", {"verification": {"start": 0.0, "end": 10.0, "wall_s": 10.0, "result": None, "error": None},
                                  "design": {"start": 2.0, "end": 8.0, "wall_s": 6.0, "result": None, "error": None}})
    app, _ = make_app(tmp_path, runs=runs)
    st, _ct, body, _h = app.api("/api/live/lanes", {"id": [rd.name]})
    v = json.loads(body)
    assert st == 200 and v["enabled"] and v["overlap_s"] == 6.0 and v["current_snapshot"] == snap
    lanes = {r["kind"]: r["lane"] for r in v["checkpoints"]}
    assert lanes["tests_ready"] == "verification" and lanes["rtl_snapshot"] == "design" and lanes["results"] == "flow"
    note = [r for r in v["checkpoints"] if r["kind"] == "note"][0]
    assert note["note"] == "is R2 synchronous?" and note["to"] == "verifier"
    assert v["summary"]["wall_breaches"] == 0 and v["matrix"]["kinds"]["tests_compile_stub"]["designer"] == "none"
    assert "secret_internal" not in body.decode()                       # no RTL text anywhere on the page's data


def test_a_run_without_checkpoints_says_so(tmp_path):
    runs = tmp_path / "runs"
    rd = fake_run(runs, finished=True)
    (rd / "t1").mkdir(exist_ok=True)
    (rd / "t1" / "spec.yaml").write_text("name: t\n")
    app, _ = make_app(tmp_path, runs=runs)
    st, _ct, body, _h = app.api("/api/live/lanes", {"id": [rd.name]})
    assert st == 200 and json.loads(body)["enabled"] is False
    assert app.api("/api/live/lanes", {"id": ["nope"]})[0] == 404
