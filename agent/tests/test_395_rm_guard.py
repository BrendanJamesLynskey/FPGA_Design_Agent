"""Brief 395: a Claude Code session puts a stand-in for ``rm`` first on PATH, in ``~/.claude/rm-guard``. Both seals let it be read and run and
nothing more; any other PATH folder a seal refuses is named; and the build script stops when a folder it must remove stays. No Vivado."""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from flow import seal
from tools.sealed_run import domain as run_domain
from tools.sealed_run import landlock, protect

ROOT = Path(__file__).resolve().parents[2]
needs_landlock = pytest.mark.skipif(landlock.abi() < landlock.MIN_ABI, reason="no Landlock in this kernel")
RM = shutil.which("rm", path="/usr/bin:/bin")


@pytest.fixture
def made_up(monkeypatch):
    """A pretend home with a guard folder, a file beside it, and a design outside the home."""
    monkeypatch.delenv(seal.SWITCH, raising=False)
    monkeypatch.delenv(seal.INSIDE, raising=False)
    monkeypatch.setattr(seal, "_DESIGNS", set())
    monkeypatch.setattr(seal, "_WARNED", set(), raising=False)
    base = Path(tempfile.mkdtemp(prefix="fda_guard_test_", dir=ROOT.parent))
    home, design = base / "home", base / "design"
    guard = home / ".claude" / "rm-guard" / "abc123"
    guard.mkdir(parents=True)
    (guard / "rm").write_text(f'#!/bin/sh\necho guarded >&2\nexec {RM} "$@"\n')
    (guard / "rm").chmod(0o755)
    (home / ".claude" / "notes").write_text("PLANTED\n")
    (home / ".ssh").mkdir()
    (home / ".ssh" / "id_pretend").write_text("PLANTED\n")
    design.mkdir()
    monkeypatch.setenv("HOME", str(home))
    yield home, guard, design
    shutil.rmtree(base, ignore_errors=True)


def _sh(design: Path, path: str, script: str) -> subprocess.CompletedProcess:
    return seal.run(["/bin/sh", "-c", script], write=[design], env={**os.environ, "PATH": path}, capture_output=True, text=True, timeout=60)


@needs_landlock
def test_the_stand_in_first_on_path_works_and_nothing_else_of_the_folder_is_open(made_up):
    home, guard, design = made_up
    (design / "old.txt").write_text("x")
    path = f"{guard}:/usr/bin:/bin"
    r = _sh(design, path, f"rm {design}/old.txt; echo rc=$?; cat {home}/.claude/notes; (: > {guard}/planted); (: >> {guard}/rm) && echo APPENDED")
    assert "rc=0" in r.stdout and "guarded" in r.stderr and not (design / "old.txt").exists()
    assert "PLANTED" not in r.stdout and not (guard / "planted").exists() and "APPENDED" not in r.stdout and r.returncode != 0
    assert (guard / "rm").read_text().count("\n") == 3


@needs_landlock
@pytest.mark.parametrize("which", ["host tool", "sealed run"])
def test_neither_seal_lets_the_guard_folder_be_written_and_the_stand_in_still_works(made_up, tmp_path, which):
    home, guard, design = made_up
    (design / "old.txt").write_text("x")
    path, stand_in = f"{guard}:/usr/bin:/bin", (guard / "rm").read_text()
    # each write in a shell of its own: a failed redirection ends the shell that makes it, and the next line would never be tried
    script = f"(: > {guard}/beside) && echo WROTE; (echo '#x' >> {guard}/rm) && echo APPENDED; rm {design}/old.txt; echo rc=$?"
    if which == "host tool":
        r = _sh(design, path, script)
    else:
        (tmp_path / "work").mkdir()
        plan = run_domain.domain(design, tmp_path / "work", home=home, path=path)
        r = subprocess.run([sys.executable, "-I", str(seal.EXEC), json.dumps(plan), "/bin/sh", "-c", script], env={**os.environ, "PATH": path},
                           capture_output=True, text=True, timeout=60)
    assert "WROTE" not in r.stdout and "APPENDED" not in r.stdout and r.stderr.count("Permission denied") == 2, r.stderr
    assert "rc=0" in r.stdout and "guarded" in r.stderr and not (design / "old.txt").exists()
    assert not (guard / "beside").exists() and (guard / "rm").read_text() == stand_in


@needs_landlock
def test_twin_a_guard_folder_that_is_not_on_path_is_not_granted(made_up):
    home, guard, design = made_up
    r = _sh(design, "/usr/bin:/bin", f"cat {guard}/rm")
    assert r.returncode != 0 and "Permission denied" in r.stderr


def test_both_seals_grant_it_to_read_only(made_up, tmp_path):
    home, guard, design = made_up
    path = f"{guard}:/usr/bin"
    for d in (seal.domain([design], ["/usr/bin/true"], {"PATH": path}), run_domain.domain(tmp_path, tmp_path, path=path)):
        assert str(guard) in d["ro"] and not any(".claude" in Path(p).parts for p in d["rw"])
        assert [p for p in d["ro"] if ".claude" in Path(p).parts and "rm-guard" not in Path(p).parts and ".local" not in Path(p).parts] == []


def test_a_guard_folder_that_links_elsewhere_is_not_one(made_up):
    home, guard, design = made_up
    shutil.rmtree(home / ".claude" / "rm-guard")
    (home / ".claude" / "rm-guard").symlink_to(home / ".ssh")
    assert protect.guard_dirs(str(home / ".claude" / "rm-guard"), home) == []


@needs_landlock
def test_another_refused_folder_on_path_is_named_once(made_up, capsys):
    home, guard, design = made_up
    env = {"PATH": f"{guard}:{home}/.claude:{home}/.ssh:/usr/bin"}
    text = seal.warn_path(design, ROOT, env)
    assert f"{home}/.claude, {home}/.ssh" in text and str(guard) not in text and "/usr/bin" not in text
    seal.warn_path(design, ROOT, env)
    assert capsys.readouterr().err.count("the seal refuses these folders on PATH") == 1


@needs_landlock
def test_twin_nothing_refused_says_nothing(made_up, capsys):
    home, guard, design = made_up
    assert seal.warn_path(design, ROOT, {"PATH": f"{guard}:/usr/bin:/bin"}) == "" and capsys.readouterr().err == ""


# -- run_vivado.sh stops when a folder it must remove or move stays ------------------------------------------------------------------

needs_runner = pytest.mark.skipif(shutil.which("systemd-run") is None or os.geteuid() == 0, reason="needs systemd-run and a non-root user")


def _build(tmp_path: Path, *locked: str, kept: bool = True) -> tuple[subprocess.CompletedProcess, Path]:
    design = tmp_path / "d"
    design.mkdir()
    shutil.copy(ROOT / "designs" / "t1_dimmer_counter" / "build.yaml", design)
    fake = tmp_path / "vivado"
    fake.write_text("#!/bin/sh\nexit 1\n")
    fake.chmod(0o755)
    for rel in ("build/base", *(["build/base.prev/kept"] if kept else [])):
        (design / rel).mkdir(parents=True, exist_ok=True)
    (design / "build" / "base" / "run.json").write_text("{}")
    if kept:
        (design / "build" / "base.prev" / "kept" / "file").write_text("x")
    for rel in locked:
        (design / rel).chmod(0o555)
    try:
        r = subprocess.run([str(ROOT / "flow" / "run_vivado.sh"), str(design), "base"], capture_output=True, text=True, timeout=120,
                           env={**os.environ, "VIVADO": str(fake), "FDA_VIVADO_THREADS": "1"})
    finally:
        for rel in locked:
            (design / rel).chmod(0o755)
    return r, design


@needs_runner
def test_an_old_build_folder_that_cannot_be_removed_stops_the_script(tmp_path):
    r, design = _build(tmp_path, "build/base.prev/kept")
    assert r.returncode != 0 and "cannot remove" in r.stderr and "nothing was built" in r.stderr, r.stderr
    assert (design / "build" / "base" / "run.json").is_file() and not (design / "build" / "base.prev" / "base").exists()
    assert not (design / "build" / "base" / "prepare.json").exists()


@needs_runner
def test_a_build_folder_that_cannot_be_moved_stops_the_script(tmp_path):
    r, design = _build(tmp_path, "build", kept=False)
    assert r.returncode != 0 and "cannot move" in r.stderr and "nothing was built over it" in r.stderr, r.stderr
    assert not (design / "build" / "base" / "prepare.json").exists()
