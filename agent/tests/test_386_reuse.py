"""Brief 386 without a simulator: the records, what a declaration may name, the copy, the frozen files and the switch. The scripted run and the
planted faults are in ``test_386_reuse_rtl.py``."""

from __future__ import annotations

import json
import shutil
from pathlib import Path
from types import SimpleNamespace

import pytest
import yaml

from agent.core.reuse_policy import policy as frozen_policy
from agent.core.security import PathJail, SecurityError
from agent.graph import reuse as route
from agent.graph.roles import RoleJail
from flow import reuse, verified

FOUR = ["ce_sync", "crc32_step", "fir", "pipe_reg"]
EX = Path(__file__).resolve().parent / "fixtures" / "386_stream"
W8 = {"entry": "pipe_reg", "version": "0.1.0", "parameters": {"W": 8, "N": 1}}


def test_four_entries_have_a_record_and_no_field_is_blank():
    assert reuse.recorded_entries() == FOUR

    def walk(v, path):
        assert v is not None and v != "" and v != [] and v != {}, f"blank field: {path}"
        for k, x in (v.items() if isinstance(v, dict) else enumerate(v) if isinstance(v, list) else []):
            walk(x, f"{path}.{k}")

    for e in FOUR:
        rec = reuse.library_record(e)
        assert rec and rec["current"] and rec["all_passed"] and reuse.stale_why(e, rec) is None, e
        assert rec == reuse.section(e), f"{e}: verified.json is not what the runs give"
        walk(rec, e)
        assert rec["faults"]["caught"] == rec["faults"]["planted"] > 0
        assert rec["repeatability"]["identical"] is True
        assert any(q["shown_by"] == reuse.NO_TEST for q in rec["requirements"]) or e == "pipe_reg"
        label = json.loads((reuse.IP / e / "verified.json").read_text())["label_kind"]
        assert label == "not_assessed", "a list of passing tests does not earn a label"


def test_the_other_entries_have_no_reuse_record():
    others = [d for d in verified.entries() if d.parent.name == "ip_lib" and d.name not in FOUR]
    assert len(others) >= 27
    for d in others:
        assert "reuse" not in json.loads((d / "verified.json").read_text()), d.name


@pytest.mark.parametrize("change, says", [
    ({"entry": "frame_crc"}, "no reuse record"),
    ({"entry": "../pipe_reg"}, "no reuse record"),
    ({"version": "0.2.0"}, "is not the library's"),
    ({"parameters": {"W": 24, "N": 1}}, "was not tested at"),
    ({"parameters": {"W": 8, "N": 3}}, "was not tested at"),
    ({"parameters": {"WIDTH": 8}}, "no parameter 'WIDTH'"),
    ({"parameters": {"W": "eight"}}, "whole number"),
    ({"extra": 1}, "no other key"),
])
def test_a_declaration_is_refused_with_the_reason(change, says):
    b, why = reuse.resolve({"block": "x", "reuse": {**W8, **change}})
    assert b is None and says in why, why


def test_a_stale_record_is_refused(monkeypatch):
    rec = json.loads(json.dumps(reuse.library_record("pipe_reg")))
    rec["files"]["ip_lib/pipe_reg/rtl/pipe_reg_slice.sv"] = "0" * 64        # the file is not the one the record was made from
    monkeypatch.setattr(reuse, "library_record", lambda e: rec)
    b, why = reuse.resolve({"block": "x", "reuse": W8})
    assert b is None and "stale" in why, why


def _design(tmp_path: Path, sources: str = "d/rtl/*.sv") -> Path:
    d = tmp_path / "d"
    shutil.copytree(EX, d, ignore=shutil.ignore_patterns("__pycache__", "build"))
    (d / "build.yaml").write_text((EX / "build.yaml").read_text().replace("{d}/rtl/*.sv", sources).replace("{d}", "d"))
    return d


def test_the_copy_is_frozen_for_every_role_and_no_manifest_is_written(tmp_path):
    d = _design(tmp_path)
    rec = reuse.apply(d, tmp_path)
    assert sorted(rec["files"]) == ["rtl/pipe_reg.sv", "rtl/pipe_reg_slice.sv"] and rec["build_yaml_added"] == []
    assert not (d / "project.yaml").exists()
    waived = reuse.lint_waivers(d)
    assert waived.startswith("`verilator_config") and "rtl/pipe_reg.sv" in waived and "rstream.sv" not in waived
    pol = frozen_policy(d)
    jail = PathJail(d)
    jail.policy = pol
    for who in (jail, RoleJail(jail, "rtl")):
        with pytest.raises(SecurityError, match="frozen"):
            who.resolve("rtl/pipe_reg.sv", write=True)
        who.resolve("rtl/rstream.sv", write=True)
    with pytest.raises(SecurityError):
        jail.resolve("build/reuse/reuse.json", write=True)
    with pytest.raises(SecurityError, match="second definition"):
        pol.check_content("rtl/mine.sv", "module pipe_slice_skid (input wire a); endmodule\n")
    pol.check_content("rtl/mine.sv", "module mine (input wire a); endmodule\n")


def test_copied_blocks_do_not_count_as_the_designs_own_rtl(tmp_path):
    pytest.importorskip("langgraph")
    from agent.graph import run as gr
    d = _design(tmp_path)
    (d / "rtl" / "rstream.sv").unlink()
    reuse.apply(d, tmp_path)
    plan = gr.stage2_plan(SimpleNamespace(design=d, cfg=SimpleNamespace()), {})
    assert "rtl" in plan and plan["rtl"] is None, "the Designer must still be asked to write the design"


def test_a_build_file_that_misses_the_copies_takes_them_in(tmp_path):
    d = _design(tmp_path, sources="d/rtl/rstream.sv")
    rec = reuse.apply(d, tmp_path)
    assert rec["build_yaml_added"] == ["d/rtl/pipe_reg.sv", "d/rtl/pipe_reg_slice.sv"]
    assert yaml.safe_load((d / "build.yaml").read_text())["sources"][-1] == "d/rtl/rstream.sv"


@pytest.mark.parametrize("how", ["edited", "removed", "another_version"])
def test_a_changed_copy_stops_the_run(tmp_path, how):
    d = _design(tmp_path)
    reuse.apply(d, tmp_path)
    f = d / "rtl" / "pipe_reg_slice.sv"
    if how == "removed":
        f.unlink()
    else:
        f.write_text(f.read_text() + "// changed\n" if how == "edited" else "module pipe_reg_slice; endmodule // 0.0.9\n")
    res = reuse.gate(d, root=tmp_path)
    assert res["fatal"] and [p["check"] for p in res["problems"]] == ["reuse-digest"], res


def test_the_standards_rules_leave_only_genuine_copies_unjudged(tmp_path):
    from unittest import mock

    from flow import standards_check as sc
    d = _design(tmp_path)

    def run():
        with mock.patch.object(sc.Check, "rule_latch_loop", lambda self: None):
            return sc.evaluate(d, reuse.ROOT, "base", ("rtl",))

    reuse.apply(d, tmp_path)
    res = run()
    assert res["pass"] and {f["file"] for f in res["library_copies_not_judged"]} == {"rtl/pipe_reg.sv"}, res
    f = d / "rtl" / "pipe_reg.sv"
    f.write_text(f.read_text() + "// edited\n")
    res = run()
    assert not res["pass"] and "library_copies_not_judged" not in res, "an edited copy is the design's own file again"


def test_a_declaration_changed_after_approval_stops_the_run(tmp_path):
    d = _design(tmp_path)
    reuse.apply(d, tmp_path)
    a = d / "architecture.yaml"
    a.write_text(a.read_text().replace("W: 16", "W: 32"))
    res = reuse.gate(d, root=tmp_path)
    assert res["fatal"] and "reuse-declaration" in [p["check"] for p in res["problems"]], res


def test_a_new_approval_removes_the_earlier_copies(tmp_path):
    d = _design(tmp_path)
    reuse.apply(d, tmp_path)
    a = d / "architecture.yaml"
    a.write_text("\n".join(l.split(", reuse:")[0] + ("}" if ", reuse:" in l else "") for l in a.read_text().splitlines()) + "\n")
    assert reuse.apply(d, tmp_path) == {}
    assert not (d / "rtl" / "pipe_reg.sv").exists() and frozen_policy(d) is None
    assert reuse.gate(d, root=tmp_path)["ok"]
    assert reuse.summary(d) == {"blocks": "none reused"}


def test_the_report_says_what_was_and_was_not_run_again(tmp_path):
    d = _design(tmp_path)
    reuse.apply(d, tmp_path)
    s = reuse.summary(d, {"retests": [{"entry": "pipe_reg", "parameters": reuse.full_params("pipe_reg", {"W": 8, "N": 1}),
                                       "passed": True, "runs": ["random_traffic"]}]})
    assert [b["block"] for b in s["blocks"]] == ["input_reg", "output_reg"]
    assert s["blocks"][0]["run_again"] == "random_traffic: passed" and s["blocks"][1]["run_again"] == "nothing"
    assert "full test suite" in reuse.summary_text(s)


def _cfg(**kw):
    return SimpleNamespace(**{"reuse": "on", "hier": "off", "services": ("req", "design", "verif"), "hdl": "sv", **kw})


def test_the_switch_is_off_by_default_and_refused_where_it_must_be(monkeypatch):
    pytest.importorskip("langgraph")
    from agent.graph import run as gr
    monkeypatch.setattr(route, "_p", lambda name: "stub")
    assert gr.Config.__dataclass_fields__["reuse"].default == "off"
    assert route.refusals(_cfg(reuse="off"), True, "quartus") == []
    assert route.refusals(_cfg(), False, "vivado") == []
    for cfg, scored, vendor, says in [(_cfg(), True, "vivado", "scored"), (_cfg(hier="on"), False, "vivado", "--hier on"),
                                      (_cfg(hdl="vhdl"), False, "vivado", "SystemVerilog"), (_cfg(), False, "quartus", "AMD")]:
        assert says in " ".join(route.refusals(cfg, scored, vendor))


@pytest.mark.parametrize("cfg", [dict(spec_tests=True), dict(hidden_spec=Path("h.md")), dict(interview="oracle")])
def test_a_scored_run_cannot_switch_it_on(monkeypatch, tmp_path, cfg):
    pytest.importorskip("langgraph")
    from agent.graph import run as gr
    monkeypatch.setattr(route, "_p", lambda name: "stub")
    spec = tmp_path / "spec.md"
    spec.write_text("x")
    c = gr.Config(spec_md=spec, name="x", reuse="on", **cfg)
    assert not gr.ip_lookup_allowed(c)
    with pytest.raises(gr.ArmBlocked, match="scored"):
        gr.new_runtime(c, lambda *a, **k: None, run_id="_pytest_386_scored")
    assert not (gr.RUNS / "_pytest_386_scored").exists()


def test_a_library_trial_lifts_the_stand_in_customer_and_nothing_else(monkeypatch, tmp_path):
    """Brief 465: a run about the use of the library may have a stand-in customer; every other sign of a scored run still withholds the library."""
    pytest.importorskip("langgraph")
    from agent.graph import run as gr
    monkeypatch.setattr(route, "_p", lambda name: "stub")
    monkeypatch.delenv("FDA_SCORED_RUN", raising=False)
    spec = tmp_path / "spec.md"
    spec.write_text("x")
    kw = dict(spec_md=spec, name="x", interview="oracle", hidden_spec=tmp_path / "h.yaml")
    assert gr.Config.__dataclass_fields__["library_trial"].default is False
    assert gr.ip_lookup_allowed(gr.Config(**kw, reuse="on", library_trial=True))
    assert not gr.ip_lookup_allowed(gr.Config(**kw, reuse="on"))
    assert not gr.ip_lookup_allowed(gr.Config(**kw, library_trial=True)), "only beside --reuse on"
    assert not gr.ip_lookup_allowed(gr.Config(**kw, reuse="on", library_trial=True, spec_tests=True))
    b = tmp_path / "benchmark" / "spec.md"
    b.parent.mkdir()
    b.write_text("x")
    assert not gr.ip_lookup_allowed(gr.Config(**{**kw, "spec_md": b}, reuse="on", library_trial=True))
    monkeypatch.setenv("FDA_SCORED_RUN", "1")
    assert not gr.ip_lookup_allowed(gr.Config(**kw, reuse="on", library_trial=True))


def test_a_container_run_reads_the_library_entry_and_cannot_write_the_copies(tmp_path):
    """Brief 465: in the sandbox the re-test needs the entry's bench, and the standards scan its files; nothing else of the library is shown."""
    from agent.core.reuse_policy import policy
    from agent.core.runner import ContainerRunner
    d = _design(tmp_path)
    reuse.apply(d, tmp_path)
    r = ContainerRunner(d, reuse.ROOT)
    r.ro_paths = policy(d).mounts
    argv = r.container_argv(["python3", "x.py"], None)
    lib = [a for a in argv if "/ip_lib" in a]
    assert lib == [f"{reuse.IP / 'pipe_reg'}:{reuse.IP / 'pipe_reg'}:ro"]
    assert f"{d / 'rtl' / 'pipe_reg.sv'}:{d / 'rtl' / 'pipe_reg.sv'}:ro" in argv
