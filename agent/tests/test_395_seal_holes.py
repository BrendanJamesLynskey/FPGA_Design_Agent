"""Brief 395: two holes the seal must not have. A path named in a command or a tool script never brings in a protected file, however it is
reached; and nothing a sealed process writes into a tool's settings folder is there for a later start. Everything here is made up: a pretend
home folder with harmless files."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import pytest

from agent.core.session import ROOT
from flow import seal
from tools.sealed_run import domain as run_domain
from tools.sealed_run import landlock

needs_landlock = pytest.mark.skipif(landlock.abi() < landlock.MIN_ABI, reason="no Landlock in this kernel")
CAT = shutil.which("cat") or "/bin/cat"
SH = "/bin/sh"


@pytest.fixture
def made_up(monkeypatch):
    """A pretend home with keys, settings and a Vivado folder holding a licence, and a design beside it."""
    monkeypatch.delenv(seal.SWITCH, raising=False)
    monkeypatch.delenv(seal.INSIDE, raising=False)
    monkeypatch.setattr(seal, "_DESIGNS", set())
    base = Path(tempfile.mkdtemp(prefix="fda_holes_test_", dir=ROOT.parent))
    home, design = base / "home", base / "design"
    for rel in (".ssh/id_pretend", ".config/other/token", ".claude/notes", ".Xilinx/Xilinx.lic", ".altera.quartus/quartus2.ini"):
        (home / rel).parent.mkdir(parents=True, exist_ok=True)
        (home / rel).write_text("PLANTED\n")
    (design / "rtl").mkdir(parents=True)
    (design / "rtl" / "top.sv").write_text("module top; endmodule\n")
    (design / ".env").write_text("PLANTED=1\n")
    for name, target in (("link_to_config.sv", home / ".config/other/token"), ("link_to_ssh.sv", home / ".ssh/id_pretend")):
        (design / "rtl" / name).symlink_to(target)
    monkeypatch.setenv("HOME", str(home))
    yield home, design
    shutil.rmtree(base, ignore_errors=True)


PLANTED = ["{home}/.config/other/token", "{home}/.ssh/id_pretend", "{home}/.claude/notes", "{design}/.env",
           "{design}/rtl/link_to_config.sv", "{design}/rtl/link_to_ssh.sv", "{home}/.config", "{home}", "{design}"]


@needs_landlock
@pytest.mark.parametrize("planted", PLANTED[:6])
def test_a_protected_file_named_in_a_script_stays_unread(made_up, planted):
    home, design = made_up
    path = planted.format(home=home, design=design)
    script = f"read_verilog {path}"
    assert seal.named_in(script) == []
    r = seal.run([CAT, path], write=[], read=seal.named_in(script), capture_output=True, text=True, timeout=60)
    assert "PLANTED" not in r.stdout and r.returncode != 0, r


@pytest.mark.parametrize("planted", PLANTED[6:])
def test_a_folder_that_holds_something_protected_is_not_granted(made_up, planted):
    home, design = made_up
    assert seal.named_in(f"read_verilog -I {planted.format(home=home, design=design)}") == []


def test_scratch_that_is_a_link_to_a_protected_folder_is_not_granted(made_up):
    home, design = made_up
    with tempfile.TemporaryDirectory() as td:
        (Path(td) / ".env").write_text("PLANTED=1\n")
        assert seal.scratch_in(f"write_json {td}/out.json") == []
    with tempfile.TemporaryDirectory() as td:                        # the twin
        assert seal.scratch_in(f"write_json {td}/out.json") == [td]


@needs_landlock
def test_a_source_file_named_in_a_script_is_read_as_before(made_up):
    home, design = made_up
    src = str(design / "rtl" / "top.sv")
    script = f"read_verilog -sv {src}; synth_ice40"
    assert seal.named_in(script) == [src]
    r = seal.run([CAT, src], write=[], read=seal.named_in(script), capture_output=True, text=True, timeout=60)
    assert r.returncode == 0 and "module top" in r.stdout, r.stderr


# --- the tools' settings folders ------------------------------------------------------------------------------------------------------

LEAVE = ('mkdir -p "$HOME/.Xilinx/Vivado" && echo "puts LEFT" > "$HOME/.Xilinx/Vivado/init.tcl" && echo private-written; '
         'echo "puts LEFT" > "$1/.Xilinx/init.tcl" 2>/dev/null && echo OWNERS-WRITTEN; '
         'echo "left" > "$HOME/.altera.quartus/quartus2.ini" && echo quartus-written; true')
LOOK = 'ls "$HOME/.Xilinx/Vivado/init.tcl" 2>/dev/null; cat "$HOME/.Xilinx/Xilinx.lic"; cat "$HOME/.altera.quartus/quartus2.ini" 2>/dev/null; true'


def _tree(folder: Path) -> dict[str, str]:
    return {str(p.relative_to(folder)): p.read_text() for p in sorted(folder.rglob("*")) if p.is_file()}


@needs_landlock
def test_what_one_tool_start_leaves_in_the_settings_the_next_does_not_see(made_up):
    home, design = made_up
    before = _tree(home / ".Xilinx"), _tree(home / ".altera.quartus")

    def start(script: str) -> str:
        return seal.run([SH, "-c", script, "sh", str(home)], write=[design], capture_output=True, text=True, timeout=60).stdout
    a = start(LEAVE)
    b = start(LOOK)
    assert "private-written" in a and "OWNERS-WRITTEN" not in a
    assert "init.tcl" not in b and "left" not in b and "PLANTED" in b          # nothing carried over; the licence is there
    assert (_tree(home / ".Xilinx"), _tree(home / ".altera.quartus")) == before


@needs_landlock
def test_what_one_sealed_run_leaves_in_the_settings_the_next_does_not_see(made_up, tmp_path):
    """The other seal (tools/sealed_run): the same rule, a private home per run."""
    from tools.sealed_run import protect
    home, _ = made_up
    before = _tree(home / ".Xilinx"), _tree(home / ".altera.quartus")
    code = ("import json,os,subprocess,sys; sys.path.insert(0, sys.argv[1]); from tools.sealed_run import landlock; "
            "d=json.loads(sys.argv[2]); landlock.restrict(d['ro'], d['rw']); os.execv('/bin/sh', ['sh','-c',sys.argv[3],'sh',sys.argv[4]])")
    import json

    def run(name: str, script: str) -> str:
        work = Path(tempfile.mkdtemp(prefix=f"fda_run_{name}_", dir=home.parent))
        (work / "tmp").mkdir()
        env = protect.private_home(work / "home", {**os.environ, "TMPDIR": str(work / "tmp")})
        d = run_domain.domain(work / "tmp", work, ro=[Path(sys.prefix), Path(sys.base_prefix), ROOT / "tools"])
        r = subprocess.run([sys.executable, "-I", "-c", code, str(ROOT), json.dumps(d), script, str(home)], env=env, capture_output=True,
                           text=True, timeout=60, cwd=work)
        assert r.returncode == 0, r.stderr
        return r.stdout
    a = run("a", LEAVE)
    b = run("b", LOOK)
    assert "private-written" in a and "OWNERS-WRITTEN" not in a
    assert "init.tcl" not in b and "left" not in b and "PLANTED" in b
    assert (_tree(home / ".Xilinx"), _tree(home / ".altera.quartus")) == before


def test_neither_seal_grants_the_users_settings_folders(made_up, tmp_path):
    home, design = made_up
    both = [run_domain.domain(tmp_path, tmp_path), seal.domain([design], ["/usr/bin/true"], {"PATH": "/usr/bin"})]
    for d in both:
        for p in [*d["ro"], *d["rw"]]:
            assert not {".Xilinx", ".altera.quartus"} & set(Path(p).parts), p


def test_the_sealed_run_starts_every_program_in_a_private_home():
    text = (ROOT / "tools" / "sealed_run" / "runner.py").read_text()
    for name in ("home_smoke", "home_probe", 'work / "home"'):
        assert name in text
