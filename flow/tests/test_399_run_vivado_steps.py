"""Brief 399: flow/run_vivado.sh stops when a step of its own flow fails. ``run_variant`` runs where ``set -e`` is off, so a failed preparation,
manifest or cache decision used to be passed over. Vivado is a stand-in; ``PYTHON`` is a stand-in that fails one named step and runs the rest."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import uuid
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[2]

needs_runner = pytest.mark.skipif(shutil.which("systemd-run") is None, reason="needs systemd-run")


def _systemd_user() -> bool:
    return bool(shutil.which("systemd-run")) and subprocess.run(["systemd-run", "--user", "--scope", "--quiet", "true"], capture_output=True).returncode == 0


def _script(path: Path, text: str) -> Path:
    path.write_text("#!/bin/sh\n" + text)
    path.chmod(0o755)
    return path


@pytest.fixture
def design():
    """A copy of a design with no build. It lies inside the repository because flow/prepare.py names files relative to it."""
    top = ROOT / "runs" / f"_pytest_399_{uuid.uuid4().hex[:8]}"
    shutil.copytree(ROOT / "designs" / "t1_dimmer_counter", top / "d", ignore=shutil.ignore_patterns("build", "__pycache__"))
    yield top / "d"
    shutil.rmtree(top)


def _run(design: Path, tmp_path: Path, broken: str = "", tool: str = "python"):
    calls, vivado_calls = tmp_path / "steps.txt", tmp_path / "vivado.txt"
    vivado = _script(tmp_path / "vivado", f'echo run >>"{vivado_calls}"\nexit 1\n')
    fail = f'case "$*" in *"{broken}"*) echo "stand-in: {broken} failed" >&2; exit 3 ;; esac\n' if broken and tool == "python" else ""
    py = _script(tmp_path / "py", f'echo "$*" >>"{calls}"\n{fail}exec "{sys.executable}" "$@"\n')
    env = {**os.environ, "VIVADO": str(vivado), "PYTHON": str(py), "FDA_VIVADO_THREADS": "1", "MIN_AVAIL_GB": "0",
           "FDA_TEST_VIVADO_RUNNING": "0", "FDA_STOP_AFTER": "synth"}
    env.pop("FDA_BUILD_CACHE", None)
    if tool == "awk":                                   # an awk that cannot read the memory figure
        bin_ = tmp_path / "bin"
        bin_.mkdir()
        _script(bin_ / "awk", f'case "$*" in */proc/meminfo*) exit 2 ;; esac\nexec "{shutil.which("awk")}" "$@"\n')
        env["PATH"] = f"{bin_}:{env['PATH']}"
    r = subprocess.run([str(ROOT / "flow" / "run_vivado.sh"), str(design), "base"], cwd=ROOT, env=env, capture_output=True, text=True, timeout=180)
    return r, (calls.read_text() if calls.exists() else ""), vivado_calls.exists()


# each planted step: what the message must say, and a later step that must not have been started
PLANTED = [("flow/prepare.py", "preparing the build", "manifest.py pre"),
           ("flow/manifest.py pre", "the build manifest", "build_cache.py"),
           ("flow/build_cache.py", "the build cache decision", "json.loads(sys.argv[1])")]


@needs_runner
@pytest.mark.parametrize("broken,said,later", PLANTED, ids=["prepare", "manifest_pre", "build_cache"])
def test_a_failed_step_stops_the_script(design, tmp_path, broken, said, later):
    r, steps, vivado_ran = _run(design, tmp_path, broken)
    assert r.returncode == 1 and f"run_vivado: {said}" in r.stderr and "so the build stopped: Vivado was not run" in r.stderr, r.stdout + r.stderr
    assert later not in steps and "flow/gates.py" not in steps and not vivado_ran and "PASS" not in r.stdout
    assert not (design / "build" / "base" / "cache.json").exists()


@needs_runner
def test_an_unreadable_memory_figure_refuses(design, tmp_path):
    r, _, vivado_ran = _run(design, tmp_path, tool="awk")
    assert r.returncode == 1 and "cannot read MemAvailable" in r.stderr and not vivado_ran, r.stdout + r.stderr


@pytest.mark.skipif(not _systemd_user(), reason="needs systemd-run --user (the build PC)")
def test_twin_a_normal_build_reaches_vivado(design, tmp_path):
    r, _, vivado_ran = _run(design, tmp_path)
    assert "preflight ok" in r.stdout and "build cache: fresh" in r.stdout and vivado_ran, r.stdout + r.stderr
    assert "so the build stopped" not in r.stderr and "cannot read MemAvailable" not in r.stderr
    assert (design / "build" / "base" / "run.json").is_file() and (design / "build" / "base" / "cache.json").is_file()
