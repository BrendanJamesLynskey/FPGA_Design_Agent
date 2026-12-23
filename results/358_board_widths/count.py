#!/usr/bin/env python3
"""Brief 358 B: the report-only count of partly driven board pin groups over kept designs, made before the check's verdict was chosen. Reads design files and
grade records only: nothing is built, graded or rescored.

    python3 results/358_board_widths/count.py <sets.json> <out.json>

``sets.json``: ``[{"set": label, "board": id or null (read from build.yaml, else nexys_a7_100t), "dirs": glob, "grade": "file.json" beside the design or null,
"passes": true where every design of the set is known good}]``. A design whose files were already counted is skipped.
"""
import glob
import hashlib
import json
import re
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow import pin_groups as PG  # noqa: E402


def files_of(d: Path) -> list[Path]:
    return sorted([*d.glob("rtl/*.sv"), *d.glob("rtl/*.v"), *d.glob("rtl/*.vhd"), *d.glob("*.xdc")])


def top_of(d: Path) -> str:
    """For a reference design with no build.yaml: the one module no other module of the folder instantiates."""
    from flow.standards_check import parse_modules
    mods = [m for f in sorted([*d.glob("rtl/*.sv"), *d.glob("rtl/*.v")]) for m in parse_modules(f.read_text(errors="replace"), f.name)]
    used = {i["type"] for m in mods for i in m.instances}
    tops = [m.name for m in mods if m.name not in used]
    tops.sort(key=lambda n: not n.endswith("_top"))
    return tops[0] if tops else ""


def one(d: Path, board: str) -> list | None:
    if (d / "build.yaml").is_file():
        return PG.analyse(d, board)
    files = [f for f in files_of(d) if f.suffix in (".sv", ".v")]
    ports = PG.design_ports(files, top_of(d))
    if ports is None:
        return None
    found = PG.partly_driven(ports, board)
    text = "\n\n".join(f.read_text(errors="replace") for f in (d.parent / "spec.md", d.parent / "hidden" / "spec.yaml") if f.is_file())
    for f in found:
        f["spec_widths"], f["named_by"] = {}, PG.named_by(f, text)
    return found


def main() -> None:
    seen: set[str] = set()
    out = []
    for s in json.loads(Path(sys.argv[1]).read_text()):
        for d in sorted(Path(p) for p in glob.glob(s["dirs"])):
            if not files_of(d):
                continue
            h = hashlib.sha256(b"".join(f.read_bytes() for f in files_of(d))).hexdigest()
            if h in seen:
                continue
            seen.add(h)
            cfg = yaml.safe_load((d / "build.yaml").read_text()) if (d / "build.yaml").is_file() else {}
            board = s.get("board") or (cfg or {}).get("board") or "nexys_a7_100t"
            passes = True if s.get("passes") else None
            if s.get("grade"):
                g = d / s["grade"]
                passes = json.loads(g.read_text()).get("pass") if g.is_file() else None
            try:
                found = one(d, board)
                err = None if found is not None else "the top's ports were not read"
            except Exception as e:  # noqa: BLE001
                found, err = None, f"{type(e).__name__}: {e}"[:200]
            name = d.name if d.name not in ("design", "ref") else d.parent.name
            narrow = PG.spec_narrower(d, board) if (d / "spec.yaml").is_file() else []
            try:
                spec = yaml.safe_load((d / "spec.yaml").read_text()) if (d / "spec.yaml").is_file() else None
            except yaml.YAMLError:
                spec = None
            text = PG.statements(d, spec)
            for h_ in found or []:
                h_["verdict"] = PG.judge(h_, board, spec, text)
            out.append({"set": s["set"], "design": name, "board": board, "passes_hidden": passes, "error": err, "hits": found or [],
                        "spec_narrower": narrow})
    Path(sys.argv[2]).write_text(json.dumps(out, indent=1) + "\n")
    sets: dict[str, list] = {}
    for r in out:
        sets.setdefault(r["set"], []).append(r)
    for n, rows in sets.items():
        print(n, "designs", len(rows), "errors", sum(bool(r["error"]) for r in rows), "with a hit", sum(bool(r["hits"]) for r in rows),
              "named", sum(any(h["named_by"] for h in r["hits"]) for r in rows), "fail", sum(any(h["verdict"] == "fail" for h in r["hits"]) for r in rows),
              "spec", sum(any(h["verdict"] == "spec" for h in r["hits"]) for r in rows), "advise", sum(any(h["verdict"] == "advise" for h in r["hits"]) for r in rows),
              "spec narrower", sum(bool(r["spec_narrower"]) for r in rows), "of which asked", sum(any(n["asked"] for n in r["spec_narrower"]) for r in rows))


if __name__ == "__main__":
    main()
