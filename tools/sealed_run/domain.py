"""What a sealed run may read and write, and the check that nothing that must stay out of its reach is inside it."""
from __future__ import annotations

import os
import subprocess
from pathlib import Path
from typing import Iterable

from tools.sealed_run import protect

#: never granted from a knowledge folder, whatever else is in it
KNOWLEDGE_DENY = ("benchmark_private", "eval1", "_eval1", "results_private", ".git")


def _real(p: Path | str) -> Path:
    return Path(os.path.realpath(p))


def domain(tree: Path, work: Path, *, home: Path | None = None, knowledge: Path | None = None, ro: Iterable[Path | str] = (),
           rw: Iterable[Path | str] = (), path: str = "") -> dict[str, list[str]]:
    """``{"ro": [...], "rw": [...]}``: the system's program folders, the user's tools, the CLI's token file, the run tree and the run's own
    scratch folder. Not the home folder, not /tmp, not the folder the worktrees are in."""
    h = home or Path.home()
    cfg = h / ".config" / "fpga_design_agent"
    read = ["/usr", "/bin", "/sbin", "/lib", "/lib32", "/lib64", "/etc", "/opt", "/proc", "/sys", "/run", "/var/lib",
            h / ".local" / "bin", h / ".local" / "lib", h / ".local" / "opt", h / ".local" / "share" / "claude", h / ".docker", h / ".gitconfig", h / ".config" / "git",   # git stops when it may not read its user files
            h / "Xilinx",                                  # the install behind /opt/Xilinx/<version>, a link on this machine
            cfg / "tools.yaml", cfg / "boards.yaml", cfg / "claude_code_oauth.env", *ro]
    read += protect.guard_dirs(path, h)                    # the rm stand-in a Claude Code session puts first on PATH: read and run only
    if knowledge:
        read += [c for c in sorted(Path(knowledge).iterdir()) if c.name not in KNOWLEDGE_DENY]
    write = [tree, work, "/dev", *rw]                 # no vendor settings folder of the user's: protect.private_home
    return {"ro": [str(p) for p in read], "rw": [str(p) for p in write]}


def inside(path: Path | str, roots: Iterable[str]) -> str | None:
    """The granted root that holds ``path``, or that ``path`` holds; None when the two do not overlap."""
    p = _real(path)
    for r in roots:
        q = _real(r)
        if p == q or q in p.parents or (os.path.exists(r) and p in q.parents):
            return r
    return None


def overlaps(dom: dict[str, list[str]], forbidden: Iterable[Path | str]) -> list[str]:
    """One line for each forbidden path the domain would reach. The run does not start when there is any."""
    out = []
    for f in forbidden:
        r = inside(f, dom["ro"] + dom["rw"])
        if r is not None:
            out.append(f"{f} is reachable through {r}")
    return out


def other_checkouts(repo: Path, tree: Path) -> list[Path]:
    """Every worktree of ``repo`` and its shared .git: none of them may be reached by a run in ``tree``."""
    def git(*a: str) -> str:
        return subprocess.run(["git", "-C", str(repo), *a], capture_output=True, text=True, check=True).stdout

    out = [Path(git("rev-parse", "--path-format=absolute", "--git-common-dir").strip())]
    out += [Path(line[len("worktree "):]) for line in git("worktree", "list", "--porcelain").splitlines() if line.startswith("worktree ")]
    return [p for p in out if _real(p) != _real(tree)]
