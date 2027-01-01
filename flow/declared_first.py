#!/usr/bin/env python3
"""Refuse, before a Vivado build, a name used above the line that declares it (brief 530).

    python3 flow/declared_first.py designs/<d> --vivado <path of the vivado binary>

Vivado's simulator reader, ``xvlog``, refuses such a file, so the first simulation in Vivado fails. Synthesis mostly accepts it with a
warning, and Verilator, Icarus and this repository's other checks pass it. The reader used here is ``xvlog`` itself (beside the
``vivado`` binary), on the sources build.yaml names, so nothing is refused that xvlog accepts: a function called above its definition
and a name used inside a generate block above its declaration at module level are both accepted (measured on 2026.1,
``docs/declared_first.md``). Only xvlog's messages about declaration order count; its other messages are left to the build.

Files built before this check are listed by hash in ``declared_first_known.yaml`` and get a warning while they are unchanged.

Exit 1 with one line a finding (file, line, the mend); exit 0 otherwise, also when xvlog could not be run (said in the output).
"""

from __future__ import annotations

import argparse
import hashlib
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:                           # run as a script
    sys.path.insert(0, str(ROOT))
from flow import seal  # noqa: E402

_MSG = re.compile(r"^ERROR: \[VRFC (10-\d+)\] (.*) \[(.+):(\d+)\]\s*$", re.M)
_USED_ABOVE = re.compile(r"^(?:identifier|type) '(.+?)' is used before its declaration")        # 10-3380, 10-3762: at the use
_IMPLICIT = re.compile(r"^'(.+?)' is already implicitly declared on line (\d+)")                # 10-2938: at the declaration
_AGAIN = re.compile(r"^'(.+?)' is already declared")                                            # 10-2934: at the declaration
_GENVAR = re.compile(r"^generate loop index '(.+?)' is not defined as a genvar")               # 10-3365: at the use
_COMMENT = re.compile(r"//[^\n]*|/\*.*?\*/", re.S)


def _lines(path: str) -> list[str]:
    try:
        text = Path(path).read_text(errors="replace")
    except OSError:
        return []
    return _COMMENT.sub(lambda m: "\n" * m.group().count("\n"), text).split("\n")


def _declares(line: str, name: str) -> bool:
    return bool(re.search(rf"\b(?:parameter|localparam|logic|wire|reg|bit|int|integer|genvar|typedef)\b[^;()=]*(?<!\w){re.escape(name)}(?!\w)", line))


def findings(output: str) -> list[dict]:
    """``{file, line, name, id}`` for each name xvlog's ``output`` shows as used above its declaration; ``line`` is the line of the use."""
    out: list[dict] = []
    seen: set[tuple[str, str]] = set()
    for ident, text, path, at in _MSG.findall(output):
        line = int(at)
        name = use = None
        if m := _USED_ABOVE.match(text):
            name, use = m.group(1), line
        elif m := _IMPLICIT.match(text):
            name, use = m.group(1), int(m.group(2))
        elif m := _GENVAR.match(text):              # only when the genvar is there, further down
            name = m.group(1)
            if any(re.search(rf"\bgenvar\b[^;]*(?<!\w){re.escape(name)}(?!\w)", ln) for ln in _lines(path)[line:]):
                use = line
        elif m := _AGAIN.match(text):               # a parameter or enum label first met in a port connection; else a true duplicate
            name = m.group(1)
            word = re.compile(rf"(?<![\w.']){re.escape(name)}(?!\w)")
            first = next(((i, ln) for i, ln in enumerate(_lines(path)[:line - 1], 1) if word.search(ln)), None)
            if first and not _declares(first[1], name):
                use = first[0]
        if use is not None and (path, name) not in seen:
            seen.add((path, name))
            out.append({"file": path, "line": use, "name": name, "id": f"VRFC {ident}"})
    return out


def message(f: dict, root: Path = ROOT) -> str:
    path = Path(f["file"])
    shown = path.relative_to(root) if path.is_relative_to(root) else path
    return (f"{shown}:{f['line']}: '{f['name']}' is used above its declaration, which Vivado's simulator (xvlog) refuses "
            f"({f['id']}): declare it above line {f['line']}")


def known(path: str, root: Path = ROOT, table: Path = Path(__file__).with_name("declared_first_known.yaml")) -> bool:
    """Whether ``path`` is listed as built before this check, and is still the listed file."""
    f = Path(path).resolve()
    if not f.is_relative_to(root) or not f.is_file():
        return False
    return (yaml.safe_load(table.read_text()) or {}).get(f.relative_to(root).as_posix()) == hashlib.sha256(f.read_bytes()).hexdigest()


def sources(design: Path, root: Path = ROOT) -> list[Path]:
    """The Verilog and SystemVerilog files build.yaml names, packages and interfaces first."""
    try:
        from flow import srcorder
    except ImportError:                     # run as a script: flow/ itself is on sys.path
        import srcorder                     # type: ignore[no-redef]
    cfg = yaml.safe_load((design / "build.yaml").read_text()) or {}
    files = {f.resolve() for pat in cfg.get("sources") or [] for f in root.glob(pat) if f.suffix in (".sv", ".v")}
    return [Path(f) for f in srcorder.order_sv(sorted(files))]


def run(files: list[Path], xvlog: str, timeout: int = 300) -> str:
    """xvlog's output on ``files``, each read as build.tcl reads it (.sv SystemVerilog, .v Verilog)."""
    with tempfile.TemporaryDirectory() as work:
        incs = "".join(f' --include "{d}"' for d in sorted({str(f.parent) for f in files}))
        prj = "".join(f'{"sv" if f.suffix == ".sv" else "verilog"} work "{f}"{incs}\n' for f in files)
        (Path(work) / "sources.prj").write_text(prj)
        # brief 395: xvlog reads design files, so it runs sealed: it may write its work folder and read the sources and Vivado
        r = seal.run([xvlog, "--nolog", "-prj", "sources.prj"], write=[work], read=sorted({f.parent for f in files}), cwd=work,
                     env={**os.environ, "VIVADO": str(Path(xvlog).with_name("vivado"))}, capture_output=True, text=True,
                     errors="replace", timeout=timeout)
    return r.stdout + r.stderr


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("design", type=Path)
    ap.add_argument("--vivado", required=True, help="the vivado binary; xvlog is beside it")
    a = ap.parse_args(argv)
    xvlog = Path(a.vivado).parent / "xvlog"
    files = sources(a.design.resolve())
    if not files:
        return 0
    if not xvlog.is_file():
        print(f"declared_first: not judged: no xvlog beside {a.vivado}")
        return 0
    try:
        found = findings(run(files, str(xvlog)))
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"declared_first: not judged: xvlog did not run ({type(e).__name__})")
        return 0
    stops = [f for f in found if not known(f["file"])]
    for f in found:
        print("declared_first: " + ("" if f in stops else "warning (built before this check, file unchanged): ") + message(f), file=sys.stderr)
    return 1 if stops else 0


if __name__ == "__main__":
    sys.exit(main())
