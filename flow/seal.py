"""The seal round every host tool of a run (brief 395): Vivado, Quartus, Yosys, model-written board-check code and whatever else a run starts
on this machine. Each one is started through ``seal_exec.py``, which applies the Landlock allow-list of ``tools/sealed_run`` to itself and then
becomes the program, so the program and all its children can open only:

* list, and no more: the repository's top folder, so that Python can import from it (names are visible, contents are not);
* read and run: the system's program folders, the user's tool installs, the tool paths the person configured, and the repository's code folders
  (not its ``.env``, ``runs/``, ``benchmark/`` or anything else of the home folder);
  also ``~/.claude/rm-guard``, only when it is on PATH (the stand-in for ``rm`` of a Claude Code session); a PATH folder that is refused is
  named in a warning;
* read and write: the run's design folder, the repository's ``build/`` scratch and a private temporary folder, which holds a private home with
  fresh Vivado and Quartus settings folders (``tools/sealed_run/protect.py``); the user's own are not granted at all.

On by default. ``FDA_SEAL_HOST_TOOLS=0`` turns it off; a kernel without Landlock cannot apply it. Either way every run says so, in words
(:func:`announce`). ``FDA_SEAL_RO`` and ``FDA_SEAL_RW`` (path lists) add a folder a person's setup needs.

Not sealed: a daemon reached over a socket (docker, the user's systemd manager) can start a process outside; ``stat`` still works.

Standard library only: the flow's own scripts import it where the agent's packages are not installed.

``python -m flow.seal vivado-check designs/<name>`` proves a real build under the seal (take a heavy slot first).
"""
from __future__ import annotations

import contextlib
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any, Iterator

try:
    from tools.sealed_run import landlock, protect
except ImportError:
    if not (os.environ.get("FDA_IN_SANDBOX") == "1" and Path("/.dockerenv").is_file()):       # as flow/standards_check.py asks
        raise                                     # on the host its absence is a fault, never a start without the seal
    landlock = protect = None                     # the container mounts flow/ and not tools/: it is the boundary there (agent.core.runner)

SWITCH = "FDA_SEAL_HOST_TOOLS"
EXEC = Path(__file__).resolve().parent / "seal_exec.py"
ROOT = Path(__file__).resolve().parents[1]
#: set in every sealed process: what it starts is inside the seal already (Landlock is inherited), so it is not wrapped a second time
INSIDE = "FDA_SEALED"
#: the PATH warnings this process has given: each is said once
_WARNED: set[str] = set()
#: the design folders of the sessions of this process: what a run works on, whichever function starts the tool
_DESIGNS: set[str] = set()
#: kinds of ``Runner.run`` not sealed, each with its reason
EXEMPT_KINDS = {"mutate": "flow/mutate.py is the flow's own driver: it takes the machine's lock and starts containers, where the model's code runs"}
#: the repository's folders a tool may read. Anything not named (``.env``, ``runs/``, ``benchmark*/``, private result folders) is out.
CODE_DIRS = ("agent", "amd_ip_probe", "arith", "axi_tx", "boards", "cloud", "debug_core", "designs", "docs", "flow", "formal", "hil", "hwsw",
             "inputs", "ip_lib", "knowledge", "navigator", "packages", "partition", "pilots", "project", "results", "shell", "tools")
CODE_FILES = ("conftest.py", "pyproject.toml")
SYSTEM = ("/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/etc", "/opt", "/proc", "/sys", "/run", "/var/lib", "/snap")
#: environment variables that name a tool's install folder
TOOL_ENV = ("VERILATOR_ROOT", "FDA_OSS_CAD", "FDA_QUARTUS_ROOT", "YOSYS_DATDIR")
SECRET_NAMES = ("KEY", "TOKEN", "SECRET", "PASSWORD", "CREDENTIAL")


def status() -> tuple[str, str]:
    """``("sealed" | "off" | "unavailable", the sentence a run records)``."""
    if os.environ.get(SWITCH) == "0":
        return "off", f"host tools are NOT sealed: switched off by {SWITCH}=0. They can read and write whatever this user can."
    if landlock.abi() < landlock.MIN_ABI:
        return "unavailable", (f"host tools are NOT sealed: this kernel has no Landlock (ABI {landlock.abi()}, {landlock.MIN_ABI} needed). "
                               "They can read and write whatever this user can.")
    return "sealed", "host tools are sealed (Landlock allow-list, flow/seal.py)"


def announce(audit: Any = None) -> str:
    """Say on stderr, every time, when host tools will not be sealed; record the state in the audit log. Returns the sentence."""
    state, text = status()
    if state != "sealed":
        print(f"WARNING: {text}", file=sys.stderr, flush=True)
    if audit is not None:
        audit.log({"event": "seal", "state": state, "text": text})
    return text


def attach(runner: Any, design: Path, root: Path) -> None:
    """Tell the runner (and the runner it wraps) which design it serves, so that what it starts on this machine is sealed."""
    from agent.core.runner import LocalRunner
    _DESIGNS.add(str(Path(design)))
    warn_path(design, root)
    r = runner
    while r is not None:
        if isinstance(r, LocalRunner):
            r.seal_for = (Path(design), Path(root))
        r = getattr(r, "inner", None)


def warn_path(design: Path, root: Path, env: dict[str, str] | None = None) -> str:
    """One warning, at the start of a run, naming the folders on PATH that the seal will refuse. Returns it ("" when there is none)."""
    if os.environ.get(INSIDE) == "1" or status()[0] != "sealed":
        return ""
    env = dict(os.environ) if env is None else env
    dom = domain([design], [sys.executable], env, root)
    text = protect.path_warning(protect.refused_on_path(env.get("PATH", ""), [*dom["ro"], *dom["rw"]]))
    if text and text not in _WARNED:
        _WARNED.add(text)
        print(text, file=sys.stderr, flush=True)
    return text


def _paths(value: str | None) -> list[str]:
    return [p for p in (value or "").split(os.pathsep) if p]


def _roots(root: Path) -> list[Path]:
    """The checkouts whose env files and run records are protected: this one, the run's, and the main checkout a worktree belongs to."""
    out = [Path(os.path.realpath(ROOT)), Path(os.path.realpath(root))]
    out += [g.parent for r in list(out) for g in _git_dirs(r)[-1:] if g.name == ".git" and g.is_dir()]
    return list(dict.fromkeys(out))


def _grantable(path: str | Path, root: Path = ROOT, *, look_inside: bool = False, run_records: bool = False,
               mine: list[Path | str] = ()) -> bool:
    """May a path that was named (on PATH, on a command line, in a tool script) be granted? Never one that reaches a protected place.
    ``run_records`` also keeps ``runs/`` out, except inside a design folder of this process or of this call (``mine``)."""
    if not os.path.isabs(str(path)):
        return False
    roots = _roots(root)
    if protect.unsafe(path, protect.protected(Path.home(), roots), look_inside=look_inside):
        return False
    if not run_records:
        return True
    q = Path(os.path.realpath(path))
    if any(q == d or d in q.parents for d in (Path(os.path.realpath(x)) for x in (*_DESIGNS, *mine))):
        return True
    return not any(q == r / "runs" or q in (r / "runs").parents or r / "runs" in q.parents for r in roots)


def domain(write: list[Path | str], argv: list[str], env: dict[str, str], root: Path = ROOT, read: list[Path | str] = ()) -> dict[str, list[str]]:
    home = Path.home()
    roots = list(dict.fromkeys([Path(os.path.realpath(ROOT)), Path(os.path.realpath(root))]))
    cfg = home / ".config" / "fpga_design_agent"
    ro: list[Any] = [*SYSTEM, home / ".local" / "bin", home / ".local" / "lib", home / ".local" / "opt", home / ".elan", home / "Xilinx",
                     home / "altera_lite", home / ".gitconfig", home / ".config" / "git", cfg / "tools.yaml", cfg / "boards.yaml",
                     home / ".config" / "fpga-force" / "lab.yaml",
                     home / "Claude_sandbox" / "_handoff" / "fpga_agent" / "resources" / "vivado_samples.csv"]
    for r in roots:
        ro += [r / d for d in (*CODE_DIRS, *CODE_FILES)]
        ro += _git_dirs(r)
    named = [sys.prefix, sys.base_prefix, *_paths(env.get("PATH")), *_paths(env.get("LD_LIBRARY_PATH")), *_paths(env.get("PYTHONPATH")),
             *[env[k] for k in TOOL_ENV if env.get(k)]]
    if env.get("VIVADO"):
        named.append(Path(os.path.realpath(env["VIVADO"])).parent.parent)
    ro += [p for p in named if _grantable(p, root, run_records=True)]
    ro += protect.guard_dirs(env.get("PATH", ""), home)     # the rm stand-in a Claude Code session puts first on PATH
    if os.path.isabs(argv[0]):
        ro.append(argv[0])                                   # the program itself (one file)
    ro += [*[p for p in read if _grantable(os.path.abspath(p), root)], *_paths(os.environ.get("FDA_SEAL_RO"))]
    rw: list[Any] = [*write, Path(os.path.realpath(root)) / "build", "/dev",
                     *[env[k] for k in ("FDA_SOC_CACHE", "FDA_SIM_BUILD_ROOT", "FDA_CALL_HINTS") if env.get(k)],
                     home / "Claude_sandbox" / "_handoff" / "fpga_agent" / "resources" / "call_hints.jsonl",
                     *_paths(os.environ.get("FDA_SEAL_RW"))]
    # the repository's top folder itself may be listed (Python imports from it), never read
    return {"ro": [str(p) for p in ro], "rw": [str(p) for p in rw], "list": [str(r) for r in roots]}


def _git_dirs(root: Path) -> list[Path]:
    """Read-only: the build records the commit it was made from. A worktree's git data is in the main checkout."""
    g = root / ".git"
    if g.is_file():
        line = g.read_text().strip()
        if line.startswith("gitdir:"):
            d = Path(line.split(":", 1)[1].strip())
            common = d / "commondir"
            return [g, d, *([Path(os.path.realpath(d / common.read_text().strip()))] if common.is_file() else [])]
    return [g]


@contextlib.contextmanager
def wrapped(argv: list[str], env: dict[str, str], write: list[Path | str], root: Path = ROOT,
            read: list[Path | str] = ()) -> Iterator[tuple[list[str], dict[str, str]]]:
    """``(argv, env)`` to start instead: the same program under the seal, with a private temporary folder that goes away afterwards. Unchanged
    when the seal is off or not to be had (:func:`announce` has said so)."""
    if protect is None or os.environ.get(INSIDE) == "1" or status()[0] != "sealed":
        yield argv, env
        return
    with tempfile.TemporaryDirectory(prefix="fda_seal_") as tmp:
        with contextlib.suppress(OSError):
            (Path(root) / "build").mkdir(parents=True, exist_ok=True)
        env = {**env, INSIDE: "1", "TMPDIR": tmp, "TMP": tmp, "TEMP": tmp, "XDG_CACHE_HOME": str(Path(tmp) / "cache")}
        plan = domain([*write, tmp], argv, env, root, read)
        env = protect.private_home(Path(tmp) / "home", env, Path.home())
        yield [sys.executable, "-I", str(EXEC), json.dumps(plan), *argv], env


def run(argv: list[str], *, write: list[Path | str], read: list[Path | str] = (), root: Path = ROOT,
        **kw: Any) -> subprocess.CompletedProcess:
    """``subprocess.run`` for a place that starts a vendor tool or model-written code itself instead of through a runner. ``write`` names the
    folders it may change (the design, its work folder). Keys and tokens are not passed down."""
    given = kw.pop("env", None)
    env = {k: v for k, v in (os.environ if given is None else given).items() if not any(s in k.upper() for s in SECRET_NAMES)}
    argv = [str(a) for a in argv]
    if os.sep not in argv[0]:
        argv[0] = shutil.which(argv[0], path=env.get("PATH", os.defpath)) or argv[0]
    if os.sep not in argv[0] or not os.path.exists(os.path.join(str(kw.get("cwd") or "."), argv[0])):    # a missing tool is still reported as missing
        raise FileNotFoundError(argv[0])
    # a helper in this process hands a tool scratch files it made itself, and some tools reread them by paths no command names (GHDL's work
    # library names its sources). So these starts may also read the system temporary folder, unless something protected lies under it
    tmp = Path(tempfile.gettempdir()).resolve()
    if not any(tmp in Path(os.path.realpath(p)).parents for p in (Path.home(), ROOT, root)):
        read = [*read, tmp]
    with wrapped(argv, env, [*write, *sorted(_DESIGNS)], root, read) as (a, e):
        return subprocess.run(a, env=e, **kw)


def _words(text: str) -> list[str]:
    """The words of a command line or tool script that may be paths: quotes and punctuation off, and ``--workdir=/x`` or ``-I/x`` read as ``/x``."""
    out = []
    for w in (w.strip("'\"{};") for w in text.split()):
        out.append(w[w.index("/"):] if w.startswith("-") and "/" in w else w)
    return out


def named_in(text: str) -> list[str]:
    """The existing files and folders a command line or tool script names by path, to grant for reading (a yosys script lists its sources)."""
    return [w for w in _words(text) if os.path.isabs(w) and os.path.exists(w) and _grantable(w, look_inside=True, run_records=True)]


def scratch_in(text: str) -> list[str]:
    """The folders under the system temporary folder that a command line or tool script names files in: the harness's own scratch, which the
    tool must write (its output files do not exist yet, so the folder is granted)."""
    tmp = Path(tempfile.gettempdir()).resolve()
    out = []
    for w in _words(text):
        if os.path.isabs(w):
            p = Path(w)
            d = p if p.is_dir() else p.parent
            if d.is_dir() and tmp in d.resolve().parents and _grantable(d, look_inside=True, run_records=True):
                out.append(str(d))
    return sorted(set(out))


def takes_board_lock(argv: list[str]) -> bool:
    """Does this program take the board lock itself? It cannot create that file under the seal, so its parent takes it for it."""
    s = [str(a) for a in argv]
    return "--approved-sha256" in s or any(a.endswith("program_sof.py") for a in s) or ("debug_core" in s and "capture" in s)


@contextlib.contextmanager
def board_lock(argv: list[str], env: dict[str, str]) -> Iterator[dict[str, str]]:
    """Hold the board lock in this (unsealed) process for a program that would take it, and tell the program so (``HIL_LOCK_HELD``). Raises
    ``hil.instruments.board_lock.BoardBusy`` when another session holds the board."""
    from hil.instruments import board_lock as bl
    path = Path(env.get("BOARD_LOCK") or bl.DEFAULT)
    if status()[0] != "sealed" or env.get("HIL_LOCK_HELD") or not takes_board_lock(argv) or not path.parent.is_dir():
        yield env
        return
    lock = bl.BoardLock(f"FPGA agent: sealed board step, {time.strftime('%H:%M')}, expected end +30 min", path)
    lock.take()
    try:
        yield {**env, "BOARD_LOCK": str(path), "HIL_LOCK_HELD": lock.prefix}
    finally:
        lock.release()


# --- the check the planner runs -----------------------------------------------------------------------------------------------------

def vivado_check(design: Path) -> int:
    """A real build under the seal, by the same runner a run uses, and a planted file outside the seal that must stay unread."""
    from agent.core.runner import LocalRunner
    state, text = status()
    print(text)
    if state != "sealed":
        return 2
    design = design.resolve()
    runner = LocalRunner()
    attach(runner, design, ROOT)
    with tempfile.TemporaryDirectory(prefix="fda_canary_", dir=Path.home()) as td:
        canary = Path(td) / "canary.txt"
        canary.write_text("outside the seal\n")
        probe = runner.run("probe", [shutil.which("cat") or "/bin/cat", str(canary)], ROOT, None, 60)
    refused = probe.returncode != 0 and "outside the seal" not in probe.stdout
    print(f"planted file outside the seal: {'refused' if refused else 'REACHED'} (exit {probe.returncode})")
    # an empty file with a name no tool reads, never an init script: may a sealed process leave anything in the user's own settings folder?
    mark = Path.home() / ".Xilinx" / f"fda_seal_probe_{os.getpid()}"
    runner.run("probe", ["/bin/sh", "-c", ': > "$1"', "sh", str(mark)], ROOT, None, 60)
    owners = mark.exists()
    mark.unlink(missing_ok=True)
    mine = runner.run("probe", ["/bin/sh", "-c", ': > "$HOME/.Xilinx/probe" && echo "$HOME"'], ROOT, None, 60)
    print(f"your Vivado settings folder (~/.Xilinx) writable from the seal: {'YES' if owners else 'no'}")
    print(f"the sealed tool's own settings folder writable: {'yes' if mine.returncode == 0 else 'NO'} ({mine.stdout.strip()}/.Xilinx)")
    res = runner.run("build", [str(ROOT / "flow" / "run_vivado.sh"), str(design), "base"], ROOT, None, 3600)
    print((res.stdout + res.stderr)[-3000:])
    logs = [res.stdout, res.stderr] + [f.read_text(errors="replace") for f in (design / "build" / "base").glob("*.txt")]
    logs += [f.read_text(errors="replace") for f in (design / "build" / "base").glob("vivado.log")]
    denied = sorted({ln.strip()[:200] for t in logs for ln in t.splitlines() if "Permission denied" in ln or "EACCES" in ln})
    print(f"build exit {res.returncode}; {len(denied)} distinct refusal line(s)")
    for ln in denied[:30]:
        print("  " + ln)
    return 0 if refused and not owners and mine.returncode == 0 and res.returncode == 0 else 1


def main(argv: list[str] | None = None) -> int:
    a = sys.argv[1:] if argv is None else argv
    if len(a) == 2 and a[0] == "vivado-check":
        if str(ROOT) not in sys.path:
            sys.path.append(str(ROOT))
        from agent.access import require_or_exit            # the gate every entry point that runs the agent calls (brief 94)
        require_or_exit("python -m flow.seal")
        return vivado_check(Path(a[1]))
    print(__doc__, file=sys.stderr)
    return 2


if __name__ == "__main__":
    sys.exit(main())
