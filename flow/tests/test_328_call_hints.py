"""Brief 328: a resource hint before each heavy tool call and the actuals after it (flow/call_hints.py).
No model, no Vivado: fake /proc and cgroup trees, a small samples file, and real short subprocesses."""
from __future__ import annotations

import dataclasses
import json
import os
import re
import subprocess
import sys
from pathlib import Path

import pytest

from flow import call_hints as ch

ROOT = Path(__file__).resolve().parents[2]

# the fields of CallHint and CallActuals in a partner project's resource-hints module at commit 6d52cac: (name, default)
PARTNER_HINT = [("tool", None), ("key", None), ("peak_mem_mb", None), ("cores", 1.0), ("wall_s", None), ("overhead_factor", 1.0), ("bytes_up", 0),
            ("bytes_down", 0), ("can_wait_s", 3600.0), ("quantile", 0.9), ("source", "declared"), ("n_history", 0)]
PARTNER_ACT = [("tool", None), ("key", None), ("peak_mem_mb", None), ("wall_s", None), ("cpu_pct", None), ("utime_s", None), ("stime_s", None),
           ("majflt", None), ("read_bytes", None), ("write_bytes", None), ("psi_mem_stall_us_before", None), ("psi_mem_stall_us_after", None),
           ("psi_cpu_stall_us_before", None), ("psi_cpu_stall_us_after", None), ("queue_wait_s", None), ("startup_s", None), ("transfer_s", None),
           ("transfer_bytes", None), ("computing_s", None), ("busy_at_start", None), ("bytes_up", 0), ("bytes_down", 0)]


def _fields(cls):
    return [(f.name, None if f.default is dataclasses.MISSING else f.default) for f in dataclasses.fields(cls)]


def act(key="k", peak=1000.0, wall=100.0, **kw):
    return ch.CallActuals(tool="vivado", key=key, peak_mem_mb=peak, wall_s=wall, **kw)


# ---- the fields mirror the partner project's ------------------------------------------------------------------------------------------------
def test_hint_fields_mirror_partner():
    assert _fields(ch.CallHint) == PARTNER_HINT


def test_actuals_fields_mirror_partner_plus_slot_wait():
    assert _fields(ch.CallActuals) == PARTNER_ACT + [("slot_wait_s", None)]


def test_no_dependency_on_partner():
    src = (ROOT / "flow" / "call_hints.py").read_text()
    names = {m.split(".")[0] for m in re.findall(r"^\s*(?:from|import)\s+([\w.]+)", src, re.M)}
    assert names <= set(sys.stdlib_module_names) | {"__future__", "flow"}  # the standard library and this repository


def test_validation_like_partner():
    with pytest.raises(ValueError):
        ch.CallHint(tool="t", key="k", peak_mem_mb=0, wall_s=1)
    with pytest.raises(ValueError):
        ch.CallHint(tool="t", key="k", peak_mem_mb=1, wall_s=1, quantile=1.5)
    with pytest.raises(ValueError):
        ch.CallHint(tool="t", key="k", peak_mem_mb=1, wall_s=1, source="guess")


def test_derived_methods():
    a = act(computing_s=60.0, psi_mem_stall_us_before=10, psi_mem_stall_us_after=2_000_010)
    assert a.computing_or_wall() == 60.0 and a.overhead_s() == 40.0
    assert a.memory_stall_s() == 2.0 and a.cpu_stall_s() is None          # unknown stays None, never 0


# ---- hint_for ---------------------------------------------------------------------------------------------------------------
def test_hint_no_history_is_default_and_labelled():
    h = ch.hint_for("vivado", "vivado:designs/x:base:bitstream", history=[])
    assert (h.source, h.n_history, h.peak_mem_mb, h.wall_s) == ("default", 0, ch.DEFAULT_PEAK_MB, ch.DEFAULT_WALL_S)


def test_hint_few_runs_is_1_2_times_largest():
    hist = [act("k", 1000, 100), act("k", 1500, 50)]
    h = ch.hint_for("vivado", "k", history=hist)
    assert h.source == "few_runs" and h.n_history == 2
    assert h.peak_mem_mb == pytest.approx(1800) and h.wall_s == pytest.approx(120)


def test_hint_own_history_is_the_quantile_and_median_is_reported():
    hist = [act("k", 1000 + 100 * i, 10.0 * (i + 1)) for i in range(10)]
    h = ch.hint_for("vivado", "k", history=hist)
    assert h.source == "own_history" and h.n_history == 10 and h.quantile == 0.9
    assert h.peak_mem_mb == 1800 and h.wall_s == 90.0                     # nearest rank at 0.9 of 10 values: the 9th
    s = ch.wall_summary(hist, "k")
    assert s == {"n": 10, "median_s": 55.0, "q_s": 90.0, "quantile": 0.9}


def test_hint_pooled_from_same_tool_other_keys():
    hist = [act("a", 2000, 300), act("b", 3000, 500), act("c", 1000, 100)]
    h = ch.hint_for("vivado", "new", history=hist)
    assert h.source == "pooled" and h.n_history == 0 and h.peak_mem_mb == 3000


def test_hint_declared_peak_when_nothing_else():
    h = ch.hint_for("vivado", "new", history=[], declared_peak_mb=2457.6)
    assert h.source == "declared" and h.peak_mem_mb == pytest.approx(2457.6)


def test_history_ignores_failed_calls(tmp_path):
    f = tmp_path / "h.jsonl"
    c1 = ch.begin_call("icarus", "k", path=f)
    ch.finish_call(c1, exit_code=0, wall_s=10, peak_mem_mb=500, path=f)
    c2 = ch.begin_call("icarus", "k", path=f)
    ch.finish_call(c2, exit_code=1, wall_s=1, peak_mem_mb=50, path=f)
    hist = ch.load_history(f, tool="icarus")
    assert [h.wall_s for h in hist] == [10]


# ---- what Linux gives -------------------------------------------------------------------------------------------------------
def _fake_proc(tmp_path, pid=42, utime=300, stime=100, cutime=50, cstime=10, majflt=7, cmajflt=3):
    d = tmp_path / "proc"
    (d / str(pid)).mkdir(parents=True)
    # pid (comm with spaces) state ppid pgrp session tty tpgid flags minflt cminflt majflt cmajflt utime stime cutime cstime ... rss at field 24
    fields = ["S", "1", str(pid), "0", "0", "0", "0", "0", "0", str(majflt), str(cmajflt), str(utime), str(stime), str(cutime), str(cstime),
              "20", "0", "1", "0", "0", "0", str(2560)]
    (d / str(pid) / "stat").write_text(f"{pid} (my tool) " + " ".join(fields) + " 0 0\n")
    (d / str(pid) / "io").write_text("rchar: 1\nwchar: 2\nread_bytes: 4096\nwrite_bytes: 8192\n")
    (d / "pressure").mkdir()
    (d / "pressure" / "memory").write_text("some avg10=0.00 avg60=0.00 avg300=0.00 total=1500000\nfull avg10=0 avg60=0 avg300=0 total=9\n")
    (d / "pressure" / "cpu").write_text("some avg10=0.00 avg60=0.00 avg300=0.00 total=5000000\n")
    return d


def test_proc_readers(tmp_path):
    d = _fake_proc(tmp_path)
    st = ch.read_proc_stat(42, proc=d)
    tick = os.sysconf("SC_CLK_TCK")
    assert st["utime_s"] == pytest.approx(300 / tick) and st["majflt"] == 7 and st["cutime_s"] == pytest.approx(50 / tick)
    assert ch.read_proc_io(42, proc=d) == {"read_bytes": 4096, "write_bytes": 8192}
    assert ch.read_psi("memory", proc=d) == 1_500_000 and ch.read_psi("cpu", proc=d) == 5_000_000


def test_missing_proc_values_are_none_not_zero(tmp_path):
    d = tmp_path / "empty"
    d.mkdir()
    assert ch.read_psi("memory", proc=d) is None and ch.read_proc_io(99, proc=d) is None
    a = ch.actuals_from_scope("vivado", "k", wall_s=10.0, peak_mem_mb=None, proc=d, cgroup_root=d)
    assert a.peak_mem_mb is None or a.peak_mem_mb >= 0
    for f in ("cpu_pct", "utime_s", "stime_s", "majflt", "read_bytes", "write_bytes", "psi_mem_stall_us_after", "psi_cpu_stall_us_after",
              "slot_wait_s"):
        assert getattr(a, f) is None, f


def test_actuals_from_scope_reads_cgroup_and_time_file(tmp_path):
    cg = tmp_path / "cg" / "user.slice" / "fda.scope"
    cg.mkdir(parents=True)
    (cg / "cpu.stat").write_text("usage_usec 30000000\nuser_usec 25000000\nsystem_usec 5000000\n")
    (cg / "memory.peak").write_text(str(3 * 2**30) + "\n")
    (cg / "memory.stat").write_text("anon 1073741824\nfile 5\n")
    d = _fake_proc(tmp_path)
    a = ch.actuals_from_scope("vivado", "k", wall_s=60.0, cgroup=str(cg), cgroup_root=Path("/"), proc=d,
                              psi_before={"memory_us": 1_000_000, "cpu_us": 2_000_000})
    assert a.utime_s == 25.0 and a.stime_s == 5.0 and a.cpu_pct == pytest.approx(50.0)
    assert a.peak_mem_mb == 3072.0                                    # the scope's peak charged memory wins when the caller gave none
    assert a.psi_mem_stall_us_before == 1_000_000 and a.psi_mem_stall_us_after == 1_500_000
    assert a.cpu_stall_s() == pytest.approx(3.0)


TIME_V = """\tCommand being timed: "vivado"
\tUser time (seconds): 120.50
\tSystem time (seconds): 10.25
\tPercent of CPU this job got: 101%
\tMaximum resident set size (kbytes): 2097152
\tMajor (requiring I/O) page faults: 12
\tFile system inputs: 2048
\tFile system outputs: 4096
"""


def test_actuals_from_time_v_text():
    a = ch.actuals_from_scope("vivado", "k", wall_s=130.0, peak_mem_mb=2500.0, time_text=TIME_V, proc=Path("/nonexistent"), cgroup_root=Path("/nonexistent"))
    assert (a.utime_s, a.stime_s, a.majflt) == (120.5, 10.25, 12)
    assert a.read_bytes == 2048 * 512 and a.write_bytes == 4096 * 512 and a.cpu_pct == pytest.approx(100 * 130.75 / 130.0)
    assert a.peak_mem_mb == 2500.0


# ---- the heavy-slot wait ----------------------------------------------------------------------------------------------------
SAMPLES = """time,kind,pid,rss_mb,cpu_pct,elapsed_s,hint,mem_avail_mb,load1,swap_used_mb
2026-12-18T12:21:13,SLOT_WAIT,,,,,328 class 2 first_seen 1797596468,,,
2026-12-18T12:40:13,SLOT_WAIT_END,,,,,328,,,
2026-12-18T12:40:13,SLOT_TAKE,,,,,heavy_slot.lock: 328: p5 job; 12:40; expected end 13:00,,,
2026-12-18T13:00:00,SLOT_RELEASE,,,,,heavy_slot.lock: 328: p5 job; 12:40; expected end 13:00,,,
2026-12-18T13:10:00,SLOT_TAKE,,,,,heavy_slot.lock: 328: later job; 13:10; expected end 13:30,,,
"""


def test_slot_wait_from_samples(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text(SAMPLES)
    t = lambda s: ch._epoch(s)   # noqa: E731
    assert ch.slot_wait_from_samples(f, "328", t("2026-12-18T12:41:00")) == 19 * 60       # wait row to its end row
    assert ch.slot_wait_from_samples(f, "328", t("2026-12-18T13:10:30")) == 0.0           # taken at once: no wait row before this take
    assert ch.slot_wait_from_samples(f, "nobody", t("2026-12-18T13:10:30")) is None       # never took a slot: unknown
    assert ch.slot_wait_from_samples(f, None, 0) is None


# ---- the journal lines ------------------------------------------------------------------------------------------------------
def test_begin_finish_join_by_call_id(tmp_path):
    f = tmp_path / "h.jsonl"
    c = ch.begin_call("verilator", "verilator:designs/x:simulate", path=f)
    ch.finish_call(c, exit_code=0, wall_s=12.5, peak_mem_mb=300.0, path=f)
    lines = [json.loads(l) for l in f.read_text().splitlines()]
    assert [l["event"] for l in lines] == ["hint", "actuals"] and lines[0]["call_id"] == lines[1]["call_id"] == c["call_id"]
    assert lines[0]["hint"]["source"] == "default" and "psi_before" in lines[0]
    assert lines[1]["actuals"]["wall_s"] == 12.5 and lines[1]["ok"] is True


def test_write_failure_never_raises(tmp_path):
    blocker = tmp_path / "file"
    blocker.write_text("x")
    bad = blocker / "sub" / "h.jsonl"                                  # the parent is a file: every write fails
    c = ch.begin_call("icarus", "k", path=bad)
    ch.finish_call(c, exit_code=0, wall_s=1, peak_mem_mb=1, path=bad)


def test_env_override(tmp_path, monkeypatch):
    f = tmp_path / "x.jsonl"
    monkeypatch.setenv("FDA_CALL_HINTS", str(f))
    assert ch.journal_path() == f
    c = ch.begin_call("icarus", "k")
    ch.finish_call(c, exit_code=0, wall_s=1, peak_mem_mb=1)
    assert len(f.read_text().splitlines()) == 2


def test_cli_begin_finish_with_time_file(tmp_path):
    f, state, tf = tmp_path / "h.jsonl", tmp_path / "state.json", tmp_path / "time.txt"
    tf.write_text(TIME_V)
    env = {**os.environ, "FDA_CALL_HINTS": str(f)}
    sh = lambda *a: subprocess.run([sys.executable, "-m", "flow.call_hints", *a], cwd=ROOT, env=env, capture_output=True, text=True)
    r = sh("begin", "--tool", "vivado", "--key", "vivado:designs/x:base:bitstream", "--state", str(state))
    assert r.returncode == 0 and json.loads(state.read_text())["call_id"]
    r = sh("finish", "--state", str(state), "--exit-code", "0", "--wall-s", "130", "--peak-mib", "2500", "--time-file", str(tf))
    assert r.returncode == 0, r.stderr
    last = json.loads(f.read_text().splitlines()[-1])
    assert last["actuals"]["majflt"] == 12 and last["actuals"]["peak_mem_mb"] == 2500
    # finishing without a state file, or on a bad path, exits 0 (a hint failure never fails the build)
    assert sh("finish", "--state", str(tmp_path / "nope.json"), "--exit-code", "0", "--wall-s", "1").returncode == 0


# ---- the sampler and the runner ---------------------------------------------------------------------------------------------
def test_sampler_sees_cpu_and_memory_of_a_real_child():
    p = subprocess.Popen([sys.executable, "-c", "x='x'*(60*2**20)\nimport time\nt=time.time()\nwhile time.time()-t<1.5: pass"], start_new_session=True)
    s = ch.ProcSampler(p.pid, interval=0.2).start()
    p.wait()
    r = s.stop()
    assert r["peak_rss_mb"] >= 50 and r["utime_s"] is not None and r["utime_s"] > 0.5


def test_local_runner_records_a_simulate_call(tmp_path, monkeypatch):
    from agent.core.runner import LocalRunner
    f = tmp_path / "h.jsonl"
    monkeypatch.setenv("FDA_CALL_HINTS", str(f))
    r = LocalRunner().run("simulate", [sys.executable, "-c", "print('designs/t1_dimmer_counter/tests/test_x_rtl.py')"], ROOT, {"SIM": "icarus"}, timeout=60)
    assert r.returncode == 0
    lines = [json.loads(l) for l in f.read_text().splitlines()]
    assert [l["event"] for l in lines] == ["hint", "actuals"]
    assert lines[0]["tool"] == "icarus" and lines[0]["key"].startswith("icarus:") and lines[1]["exit_code"] == 0


def test_local_runner_ignores_other_kinds_and_survives_a_bad_path(tmp_path, monkeypatch):
    from agent.core.runner import LocalRunner
    f = tmp_path / "h.jsonl"
    monkeypatch.setenv("FDA_CALL_HINTS", str(f))
    LocalRunner().run("lint", [sys.executable, "-c", "pass"], ROOT, None, timeout=60)
    assert not f.exists()
    monkeypatch.setenv("FDA_CALL_HINTS", str(tmp_path / "file" / "x" / "h.jsonl"))
    (tmp_path / "file").write_text("x")
    assert LocalRunner().run("simulate", [sys.executable, "-c", "pass"], ROOT, None, timeout=60).returncode == 0


# ---- the wiring -------------------------------------------------------------------------------------------------------------
def test_run_vivado_is_wired_and_still_valid_bash():
    sh = ROOT / "flow" / "run_vivado.sh"
    text = sh.read_text()
    assert "flow.call_hints begin" in text and "flow.call_hints finish" in text and "|| true" in text.split("flow.call_hints begin", 1)[1][:400]
    assert subprocess.run(["bash", "-n", str(sh)]).returncode == 0


def test_xsim_regression_script_is_wired():
    t = (ROOT / "designs" / "b96_kr260_10g" / "verif" / "uvm" / "scripts" / "run_regress.sh").read_text()
    assert "flow.call_hints run" in t
    assert subprocess.run(["bash", "-n", str(ROOT / "designs/b96_kr260_10g/verif/uvm/scripts/run_regress.sh")]).returncode == 0


def test_cli_run_wrapper_passes_exit_code_through(tmp_path):
    f = tmp_path / "h.jsonl"
    env = {**os.environ, "FDA_CALL_HINTS": str(f)}
    r = subprocess.run([sys.executable, "-m", "flow.call_hints", "run", "--tool", "xsim", "--key", "xsim:x:y", "--", sys.executable, "-c", "raise SystemExit(3)"],
                       cwd=ROOT, env=env, capture_output=True, text=True)
    assert r.returncode == 3
    last = json.loads(f.read_text().splitlines()[-1])
    assert last["exit_code"] == 3 and last["ok"] is False


# ---- the offline backfill ---------------------------------------------------------------------------------------------------
def _vivado_rows():
    rows = ["time,kind,pid,rss_mb,cpu_pct,elapsed_s,hint,mem_avail_mb,load1,swap_used_mb"]
    t = 0
    for run, (design, peak, wall) in enumerate([("a", 1000, 100), ("a", 1100, 120), ("a", 1200, 110), ("a", 1500, 400), ("b", 900, 50)]):
        pid = 1000 + run
        for el in (0, wall):
            ts = f"2026-11-0{run + 1}T10:{el // 60:02d}:{el % 60:02d}"
            rows.append(f"{ts},VIVADO,{pid},{peak if el else peak // 2},100,{el},/x/designs/{design}/build/base/vivado.log,,,")
    return "\n".join(rows) + "\n"


def test_history_from_samples_and_backfill(tmp_path):
    f = tmp_path / "s.csv"
    f.write_text(_vivado_rows())
    runs = ch.history_from_samples(f)
    assert [(r.key, r.peak_mem_mb, r.wall_s) for r in runs][:2] == [("vivado:designs/a:base", 1000.0, 100.0), ("vivado:designs/a:base", 1100.0, 120.0)]
    t = ch.backfill_table(runs)
    assert {k: t[k]["n"] for k in ("all", "own_history", "few_runs", "pooled", "default")} == {"all": 5, "own_history": 1, "few_runs": 2, "pooled": 1, "default": 1}
    assert 0.0 <= t["all"]["peak_over_share"] <= 1.0 and t["all"]["peak_median_ratio"] > 0
    assert "wall_over_share" in t["all"]
