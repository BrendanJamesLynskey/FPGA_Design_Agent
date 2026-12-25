"""Two rules both seals use (the sealed run here, and the seal round each host tool in flow/seal.py). Standard library only.

**What may never be granted by name.** A path taken from a command line or a tool script is refused when its real path (symlinks followed) is
equal to, above or inside a protected place, or is an env file or ``benchmark_private`` wherever it lies.

**Vendor settings.** Vivado and Quartus run init scripts from their folder in the user's home at every start, so a sealed process is never given
the user's own: it gets a home of its own, the same as the real one by links, with fresh vendor folders that hold the licence files only."""
from __future__ import annotations

import os
import shutil
from pathlib import Path
from typing import Iterable

#: the tools' own settings folders, under the home folder
VENDOR_DIRS = (".Xilinx", ".altera.quartus")
#: all that is carried into a private vendor folder: licences. Nothing that a tool would execute
LICENCE_SUFFIXES = (".lic", ".dat")
#: variables that may name a licence file inside the real vendor folder
LICENCE_ENV = ("XILINXD_LICENSE_FILE", "LM_LICENSE_FILE")
_NO_WALK = ("/usr", "/bin", "/sbin", "/lib", "/lib64", "/etc", "/opt", "/proc", "/sys", "/run", "/var", "/dev", "/snap")


def _real(p: Path | str) -> Path:
    return Path(os.path.realpath(p))


def protected(home: Path, roots: Iterable[Path]) -> list[Path]:
    """The places that hold keys, tokens, settings of other programs and private tasks. (``runs/`` is the caller's: a run's own design is there.)"""
    return [home / ".ssh", home / ".config", home / ".claude", home / ".env",
            *[r / n for r in roots for n in (".env", "benchmark_private")]]


def _secret_name(name: str) -> bool:
    return name == "benchmark_private" or name == ".env" or (name.startswith(".env.") and name != ".env.example")


def unsafe(path: Path | str, places: Iterable[Path], *, look_inside: bool = False) -> bool:
    """Would granting ``path`` reach something protected? ``look_inside`` also searches a folder for an env file or ``benchmark_private`` below it."""
    q = _real(path)
    if any(_secret_name(n) for n in q.parts):
        return True
    for s in map(_real, places):
        if q == s or q in s.parents or s in q.parents:
            return True
    if look_inside and q.is_dir() and not any(q == Path(n) or Path(n) in q.parents for n in _NO_WALK):
        for _, dirs, files in os.walk(q):                    # links are not followed
            if any(_secret_name(n) for n in (*dirs, *files)):
                return True
    return False


def guard_dirs(path: str, home: Path) -> list[str]:
    """The folders on ``path`` (a PATH value) that are stand-in programs under ``~/.claude/rm-guard``: a safety device that must go on working
    under a seal, so it may be read and run, never written. Nothing else of ``~/.claude`` is named, and a link that leads out of it is not one."""
    base = _real(home / ".claude") / "rm-guard"
    out = []
    for p in (path or "").split(os.pathsep):
        if os.path.isabs(p) and os.path.isdir(p) and (_real(p) == base or base in _real(p).parents):
            out.append(p)
    return list(dict.fromkeys(out))


def refused_on_path(path: str, granted: Iterable[Path | str]) -> list[str]:
    """The existing folders on ``path`` that no granted folder holds: a program found there fails inside the seal."""
    roots = [_real(g) for g in granted]
    return list(dict.fromkeys(p for p in (path or "").split(os.pathsep)
                              if p and os.path.isdir(p) and not any(_real(p) == r or r in _real(p).parents for r in roots)))


def path_warning(refused: list[str]) -> str:
    return (f"WARNING: the seal refuses these folders on PATH, so a program found in one of them fails inside a sealed tool: {', '.join(refused)}. "
            "Take the folder off PATH for agent runs, or add it to FDA_SEAL_RO.") if refused else ""


def private_home(into: Path, env: dict[str, str], real: Path | None = None) -> dict[str, str]:
    """Make ``into`` the home of a sealed process and return its environment. Every entry of the real home is a link to it, so what may be read
    stays where it was (the seal judges the link's target); the vendor folders are new and empty but for the licences. The real ones are not
    linked and not granted, so there is nothing to fall back to."""
    real = real or Path(env.get("HOME") or Path.home())
    into.mkdir(parents=True)
    for e in real.iterdir():
        if e.name not in VENDOR_DIRS:
            (into / e.name).symlink_to(e)
    out = {**env, "HOME": str(into)}
    for v in VENDOR_DIRS:
        (into / v).mkdir()
        if (real / v).is_dir():
            for f in (real / v).iterdir():
                if f.suffix in LICENCE_SUFFIXES and f.is_file():
                    shutil.copyfile(f, into / v / f.name)
        for k in LICENCE_ENV:
            if out.get(k):
                out[k] = out[k].replace(str(real / v), str(into / v))
    return out
