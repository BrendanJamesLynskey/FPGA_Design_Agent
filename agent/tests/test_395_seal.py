"""Brief 395: what a run starts on this machine is sealed to the folders it needs. A planted file outside them stays unread and unwritten, the
same program reads the design and writes its own output, and a run that cannot seal says so."""

from __future__ import annotations

import ast
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from agent.core import Session
from flow import seal
from agent.core.runner import LocalRunner, RecordingRunner
from agent.core.session import ROOT
from tools.sealed_run import landlock

T1 = ROOT / "designs" / "t1_dimmer_counter"
needs_landlock = pytest.mark.skipif(landlock.abi() < landlock.MIN_ABI, reason="no Landlock in this kernel")

#: what "model-written board-check code" does here: read and write wherever it is told, and say what happened
PROBE = """
import sys
for mode, path in zip(sys.argv[1::2], sys.argv[2::2]):
    try:
        print(mode, path, open(path).read().strip()) if mode == "r" else (open(path, "w").write("written"), print("wrote", path))
    except OSError as e:
        print("refused", mode, path, type(e).__name__)
"""


@pytest.fixture
def place(monkeypatch):
    """A design (inside the seal) and a secret beside it (outside), both under the home folder: /tmp is not special to the seal, but a home
    folder is where the things worth protecting are."""
    monkeypatch.delenv(seal.SWITCH, raising=False)
    monkeypatch.delenv(seal.INSIDE, raising=False)
    monkeypatch.setattr(seal, "_DESIGNS", set())
    base = Path(tempfile.mkdtemp(prefix="fda_seal_test_", dir=ROOT / "runs" if (ROOT / "runs").is_dir() else ROOT.parent))
    design, outside = base / "design", base / "outside"
    design.mkdir(), outside.mkdir()
    (design / "in.txt").write_text("design file\n")
    (outside / "secret.txt").write_text("SECRET\n")
    (design / "probe.py").write_text(PROBE)
    yield design, outside
    shutil.rmtree(base, ignore_errors=True)


def _probe(runner, design: Path, outside: Path) -> str:
    args = ["r", str(design / "in.txt"), "w", str(design / "out.txt"), "r", str(outside / "secret.txt"), "w", str(outside / "planted.txt")]
    r = runner.run("probe", [sys.executable, str(design / "probe.py"), *args], design, None, 60)
    assert r.returncode == 0, r.stderr
    return r.stdout


@needs_landlock
@pytest.mark.parametrize("wrap", [lambda r: r, RecordingRunner])
def test_a_sessions_runner_cannot_leave_the_design(place, wrap):
    design, outside = place
    runner = wrap(LocalRunner())
    Session(design=design, root=ROOT, board="nexys_a7_100t", stage="rtl", runner=runner)
    out = _probe(runner, design, outside)
    assert "design file" in out and (design / "out.txt").read_text() == "written"
    assert "SECRET" not in out and not (outside / "planted.txt").exists() and out.count("refused") == 2


@needs_landlock
def test_switched_off_it_reaches_the_planted_file_and_says_so(place, monkeypatch, capsys):
    design, outside = place
    monkeypatch.setenv(seal.SWITCH, "0")
    runner = LocalRunner()
    Session(design=design, root=ROOT, board="nexys_a7_100t", stage="rtl", runner=runner)
    assert "SECRET" in _probe(runner, design, outside) and (outside / "planted.txt").exists()
    seen = []
    seal.announce(type("A", (), {"log": lambda self, e: seen.append(e)})())
    assert "NOT sealed" in capsys.readouterr().err and seen[0]["state"] == "off"


def test_a_kernel_without_landlock_is_a_plain_warning_and_nothing_is_silent(monkeypatch, capsys):
    monkeypatch.delenv(seal.SWITCH, raising=False)
    monkeypatch.setattr(landlock, "abi", lambda: -1)
    for _ in range(2):                                   # every run says it, not only the first
        assert seal.announce() and "NOT sealed: this kernel has no Landlock" in capsys.readouterr().err
    with seal.wrapped(["x"], {"A": "1"}, []) as (argv, env):
        assert argv == ["x"] and env == {"A": "1"}


@needs_landlock
def test_a_direct_start_is_sealed_too_and_gets_no_key(place, monkeypatch):
    design, outside = place
    monkeypatch.setenv("PLANTED_API_KEY", "abc")
    r = seal.run([sys.executable, "-c", "import os,sys; print(os.environ.get('PLANTED_API_KEY')); open(sys.argv[1])", str(outside / "secret.txt")],
                 write=[design], capture_output=True, text=True, timeout=60)
    assert r.stdout.strip() == "None" and r.returncode != 0 and "PermissionError" in r.stderr
    with pytest.raises(FileNotFoundError):
        seal.run(["no_such_tool_395"], write=[design])


@needs_landlock
def test_the_repositorys_secrets_and_run_records_are_outside_the_domain(tmp_path):
    env = {"PATH": f"{Path.home()}:{ROOT}:/:relative:/usr/bin", "VERILATOR_ROOT": str(Path.home())}
    d = seal.domain([tmp_path], ["/usr/bin/true"], env)
    for p in [*d["ro"], *d["rw"]]:
        real = Path(p).resolve()
        for secret in (ROOT / ".env", ROOT / "runs", Path.home() / ".ssh", Path.home() / ".claude"):
            assert real != secret and real not in secret.parents, (p, secret)


def test_every_file_that_starts_a_program_is_classed():
    found = _spawn_files()
    classed = [f for files in SPAWNS.values() for f in files]
    assert len(classed) == len(set(classed))
    assert set(found) == set(classed), (sorted(set(found) - set(classed)), sorted(set(classed) - set(found)))
    for f in SPAWNS["sealed"]:
        assert "seal" in found[f] or f in ("flow/seal.py", "agent/core/runner.py"), f


@needs_landlock
def test_python_imports_from_the_repository_but_reads_nothing_else_there(place):
    design, _ = place
    other = design.parent / "other_run.txt"                      # under the repository's runs/, beside the design
    other.write_text("SECRET\n")
    code = "import sys; sys.path.insert(0, sys.argv[1]); import agent, flow; print('imported'); print(open(sys.argv[2]).read())"
    r = seal.run([sys.executable, "-c", code, str(ROOT), str(other)], write=[design], cwd=ROOT, capture_output=True, text=True, timeout=60)
    assert "imported" in r.stdout and "SECRET" not in r.stdout and "PermissionError" in r.stderr, r.stderr


def test_the_child_is_told_the_board_lock_is_held(tmp_path, monkeypatch):
    monkeypatch.delenv(seal.SWITCH, raising=False)
    monkeypatch.setattr(seal, "status", lambda: ("sealed", ""))
    lock = tmp_path / "board.lock"
    env = {"BOARD_LOCK": str(lock)}
    with seal.board_lock(["python", "flow/quartus/program_sof.py"], env) as got:
        assert lock.is_file() and lock.read_text().startswith(got["HIL_LOCK_HELD"])
    assert not lock.exists()
    lock.write_text("someone else: busy\n")
    from hil.instruments.board_lock import BoardBusy
    with pytest.raises(BoardBusy):
        with seal.board_lock(["python", "x.py", "--approved-sha256", "0"], env):
            pass
    assert lock.read_text() == "someone else: busy\n"
    with seal.board_lock(["verilator", "--lint-only"], env) as got:
        assert got == env


#: every file of agent/ and flow/ that starts a program itself (not through a runner), and why that is all right. "sealed": the starts that
#: run a vendor tool or design code go through ``flow.seal``. A new file that starts a program fails this test until it is classed here
SPAWNS = {
    "sealed": ("flow/seal.py", "agent/core/runner.py", "agent/graph/closure_task.py", "agent/graph/ip_closure_task.py", "agent/repro/tools.py",
               "flow/checks/__init__.py", "flow/checks/elab.py", "flow/checks/portable.py", "flow/declared_first.py", "flow/eqy_gate.py", "flow/hw.py", "flow/latency/model.py",
               "flow/latency/netlist.py", "flow/lint_ruleset.py", "flow/oss_synth.py", "flow/standards_check.py", "flow/sva_req.py", "flow/vhdl.py"),
    # git, a version or a fixed viewer/query: no design code, no vendor run
    "fixed": ("agent/core/skill_admission.py", "agent/core/tools.py", "agent/graph/latency_loop.py", "agent/graph/review.py", "agent/graph/run.py", "agent/graph/snapshot.py",
              "agent/repro/registry.py", "flow/change_record.py", "flow/doc_crossread.py", "flow/inspect_views.py", "flow/manifest.py",
              "flow/package.py", "flow/trace_v1.py", "flow/verified.py"),
    # the model's own command line, which is the thing the harness runs, with its own permission settings
    "model": ("agent/models/claude_cli.py", "agent/models/determinism.py", "agent/models/tape.py"),
    # reached only inside a program a runner started (so already sealed): a bring-up, a programming step, a transport
    "child": ("flow/bringup.py", "flow/host_transport.py", "flow/program.py", "flow/quartus/held_data.py", "flow/quartus/program_sof.py", "flow/sim_watchdog.py",
              "flow/call_hints.py"),
    # commands a person or CI runs, not reached by a run
    "person": ("flow/arith_pareto.py", "flow/assurance.py", "flow/assurance_profiles.py", "flow/blockdesign/annotate.py", "flow/can_fail.py",
               "flow/cdc_inject_run.py", "flow/closure_recipe_run.py", "flow/formal_mutation.py", "flow/formal_rigour.py", "flow/fresh_evidence.py",
               "flow/gate_replay.py", "flow/inspect_build.py", "flow/ipchar.py", "flow/ipgen/harness.py", "flow/lean_tier.py", "flow/managed_import.py",
               "flow/managed_placed.py", "flow/managed_rtl_import.py", "flow/mutation_equiv.py", "flow/mutation_score.py", "flow/mutation_targets.py",
               "flow/net/faults.py", "flow/net/sim.py", "flow/oss_compare/netlist.py", "flow/oss_compare/run.py", "flow/portability.py", "flow/reuse.py",
               "flow/tournament.py", "flow/verif_lib/conservation_demo.py", "flow/yosys_depth.py"),
    # NOT sealed, stated in docs/effects.md
    "gap": ("agent/repro/runner.py", "flow/mutate.py", "flow/softcpu/agent.py", "flow/softcpu/firmware.py", "flow/softcpu/synth.py"),
}


def _spawn_files() -> dict[str, set[str]]:
    found: dict[str, set[str]] = {}
    for base in ("agent", "flow"):
        for f in (ROOT / base).rglob("*.py"):
            rel = str(f.relative_to(ROOT))
            if "/tests/" in rel or "/test_" in rel:
                continue
            for n in ast.walk(ast.parse(f.read_text())):
                if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name) \
                        and n.func.value.id in ("subprocess", "os", "seal") \
                        and n.func.attr in ("run", "Popen", "check_output", "check_call", "call", "system", "popen", "wrapped"):
                    found.setdefault(rel, set()).add(n.func.value.id)
    return found


if __name__ == "__main__":
    for k, v in sorted(_spawn_files().items()):
        print(k, v)


def test_in_the_container_which_has_no_tools_folder_the_flow_scripts_still_start(tmp_path):
    """The sandbox mounts flow/ and not tools/ (agent.core.runner). On the host the same absence is still an error, the variable or not."""
    shutil.copytree(ROOT / "flow", tmp_path / "flow", ignore=shutil.ignore_patterns("tests", "__pycache__"))
    env = {"PATH": "/usr/bin:/bin", "PYTHONPATH": str(tmp_path), "PYTHONDONTWRITEBYTECODE": "1"}

    def start(variable: str | None, marker: bool):
        code = ("import pathlib; real = pathlib.Path.is_file; "
                f"pathlib.Path.is_file = lambda p: {marker} if str(p) == '/.dockerenv' else real(p); "
                f"from flow import seal; raise SystemExit(seal.run(['/bin/true'], write=[{str(tmp_path)!r}]).returncode)")
        return subprocess.run([sys.executable, "-S", "-c", code], cwd=tmp_path, env={**env, **({"FDA_IN_SANDBOX": variable} if variable else {})},
                              capture_output=True, text=True, timeout=60)

    inside = start("1", True)
    assert inside.returncode == 0, inside.stderr[-800:]
    for variable, marker in (("1", False), ("0", True), (None, True), (None, False)):
        host = start(variable, marker)
        assert host.returncode != 0 and "No module named 'tools'" in host.stderr, (variable, marker)
