"""Brief 374: what every run's design may name, and where a run may run from.

Simulation, lint, formal and the standards checks run in a container that sees only the design, ``flow/``, ``shell/`` and ``boards/``.
Vivado, Quartus and the in-process Yosys checks run on the host, from the repository root, and print lines of what they read. So before
any tool runs on a design:

* ``sources`` entries of build.yaml are HDL files with plain names, outside the design's ``build/``;
* an ``include`` names a literal HDL file, and no string literal of an HDL file, nor a build.yaml generic, names a file that exists
  outside the design, ``flow/``, ``shell/`` and ``boards/``;
* no symbolic link of the design leads elsewhere in the tree.

These are static checks. A path that HDL builds at elaboration from parts is not seen by them: the defence for that is that a run does
not start in a tree that holds its task's graded folders (:func:`graded_reachable`). A ``--soc on`` run keeps the stricter rules of
``flow/softcpu/agent.py`` as well.
"""
from __future__ import annotations

import glob
import os
import re
from pathlib import Path
from typing import Any, Iterable

HDL_SUFFIXES = (".sv", ".v", ".svh", ".vh", ".vhd", ".vhdl")
_PLAIN = re.compile(r"^[A-Za-z0-9_+\-][A-Za-z0-9_.+\-]*$")
_SV_COMMENT = re.compile(r'("(?:\\.|[^"\\\n])*")|//[^\n]*|/\*.*?\*/', re.S)
_VHD_COMMENT = re.compile(r'("(?:""|[^"\n])*")|--[^\n]*|/\*.*?\*/', re.S)
_LITERAL = re.compile(r'"((?:\\.|[^"\\\n])*)"')
_INCLUDE = re.compile(r'`include\b[ \t]*(?:"([^"\n]*)"|(<[^>\n]*>)|([^\n]*))')
#: the folders beside a task's spec that hold what grades it
TASK_GRADED = ("hidden", "ref", "tests", "faults", "cheats")
GRADED_ENV, GRADED_OPT_OUT = "FDA_GRADED_PATHS", "FDA_ALLOW_GRADED_IN_TREE"


def _within(p: Path, top: Path) -> bool:
    return p == top or top in p.parents


def _allowed(real: Path, root: Path, design: Path) -> bool:
    """A file or folder a design may name: its own (not build/) and the trusted folders of the tree."""
    d = Path(os.path.realpath(design))
    if _within(real, d):
        return not _within(real, d / "build")
    return any(_within(real, Path(os.path.realpath(root / n))) for n in ("flow", "shell", "boards"))


def _leaves(name: str, root: Path, design: Path, bases: Iterable[Path]) -> bool:
    """Whether the string, read as a path from any of ``bases``, names something that exists and that a design may not name."""
    for base in bases:
        try:
            p = Path(name) if os.path.isabs(name) else base / name
            if not os.path.exists(p):
                continue
            if os.path.isdir(p) and "/" not in name and name != "..":
                continue                                    # a word that happens to be a folder's name ("tests", ".")
            if not _allowed(Path(os.path.realpath(p)), root, design):
                return True
        except (OSError, ValueError):
            continue
    return False


def hdl_refusals(rel: str, text: str, root: Path, design: Path) -> list[str]:
    """What in one HDL file of the design could make a tool on the host read a file that is not the design's."""
    suffix = Path(rel).suffix.lower()
    if suffix not in HDL_SUFFIXES:
        return []
    if not _PLAIN.match(Path(rel).name):                      # a tool script is built from the file names
        return [f"{rel}: an HDL file needs a plain name (letters, digits, _ . + -)"]
    vhdl = suffix in (".vhd", ".vhdl")
    code = (_VHD_COMMENT if vhdl else _SV_COMMENT).sub(lambda m: m.group(1) or " " + "\n" * m.group(0).count("\n"), text)
    bad: dict[int, str] = {}

    def note(pos: int, why: str) -> None:
        bad.setdefault(code.count("\n", 0, pos) + 1, why)

    if not vhdl:
        for m in _INCLUDE.finditer(code):
            if m.group(3) is not None:
                note(m.start(), "an include must name its file as a literal")
            elif m.group(1) is not None and Path(m.group(1)).suffix.lower() not in HDL_SUFFIXES:
                note(m.start(), "an include must name an HDL file")
    here = (Path(design) / rel).parent
    for m in _LITERAL.finditer(code):
        name = m.group(1)
        if not name or name == "/" or "\n" in name:
            continue
        # a relative path with ".." is read from the file's own folder, as the tools read it
        bases = (here,) if ".." in Path(name).parts else (here, Path(design), Path(root))
        if _leaves(name, Path(root), Path(design), bases):
            note(m.start(), "names a file or folder outside the design")
    lines = text.splitlines()
    return [f"{rel}:{n}: {why}: {lines[n - 1].strip()[:80]}" for n, why in sorted(bad.items())]


def source_refusals(cfg: dict[str, Any], root: Path, design: Path) -> list[str]:
    """build.yaml: ``sources`` entries and their matches are HDL files with plain names outside the design's build/; a generic names no file
    outside the design."""
    bad: list[str] = []
    build = Path(os.path.realpath(design / "build"))
    pats = cfg.get("sources")
    for pat in pats if isinstance(pats, list) else []:
        if not isinstance(pat, str) or Path(pat).suffix.lower() not in HDL_SUFFIXES:
            bad.append(f"sources entry {pat!r} must end in one of {', '.join(HDL_SUFFIXES)}")
            continue
        if pat.startswith("/") or ".." in Path(pat).parts:
            continue                                        # refused by load_build_cfg
        for h in glob.glob(str(root / pat)):
            real = Path(os.path.realpath(h))
            if real.suffix.lower() not in HDL_SUFFIXES or _within(real, build) or not _PLAIN.match(Path(h).name):
                bad.append(f"sources entry {pat!r} matches {Path(h).name!r}: not an HDL source with a plain name, outside build/")
                break
    gens = cfg.get("generics")
    for k, v in (gens.items() if isinstance(gens, dict) else []):
        name = str(v).strip("'")
        if name and _leaves(name, Path(root), Path(design), (Path(root), Path(design))):
            bad.append(f"generic {k} names a file outside the design")
    return bad


def link_refusals(root: Path, design: Path) -> list[str]:
    """A symbolic link of the design (a bench can make one) leads only to the design or a trusted folder; in build/, where tools make their own,
    it may also lead out of the tree."""
    bad: list[str] = []
    top, d = Path(os.path.realpath(root)), Path(os.path.realpath(design))
    for p in Path(design).rglob("*"):
        if not p.is_symlink():
            continue
        rel, real = p.relative_to(design), Path(os.path.realpath(p))
        in_build = rel.parts[0] == "build"
        if _within(real, d) or (not in_build and _allowed(real, Path(root), Path(design))) or (in_build and not _within(real, top)):
            continue
        bad.append(f"{rel}: a symbolic link that leaves the design")
    return bad


def graded_candidates(spec_md: Path | str | None, hidden_spec: Path | str | None, given: Iterable[str] = ()) -> list[Path]:
    """The graded folders to look for: the ones given (also ``FDA_GRADED_PATHS``), and those beside the task's spec when the spec sits in a task
    folder (one under benchmark/ or pilots/, or one with a hidden/, ref/, faults/ or cheats/ beside it). Only existence is asked."""
    out = [Path(p) for p in given]
    out += [Path(p) for p in os.environ.get(GRADED_ENV, "").split(os.pathsep) if p]
    for f in (spec_md, hidden_spec):
        if not f:
            continue
        task = Path(os.path.abspath(f)).parent
        if task.name == "hidden":
            out.append(task)
            task = task.parent
        if {"benchmark", "pilots"} & set(task.parts) or any(os.path.isdir(task / n) for n in TASK_GRADED if n != "tests"):
            out += [task / n for n in TASK_GRADED]
    return out


def graded_reachable(root: Path, paths: Iterable[Path | str]) -> list[str]:
    """The paths that exist inside the tree the run runs from (directly or through a link). Nothing is opened or listed."""
    top = Path(os.path.realpath(root))
    found: list[str] = []
    for p in paths:
        p = Path(p)
        p = p if p.is_absolute() else top / p
        if os.path.exists(p) and (_within(Path(os.path.realpath(p)), top) or _within(Path(os.path.abspath(p)), top)):
            s = str(p)
            if s not in found:
                found.append(s)
    return found
