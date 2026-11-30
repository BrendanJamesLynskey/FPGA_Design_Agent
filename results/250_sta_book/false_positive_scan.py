"""Brief 250: the new constraint rules (FDA-CON-16, -17, -18) over every committed .xdc file of the repository except the boards' master files
(third-party) and the held-out benchmark. A rule that fires here on a design that closes today is a false positive.
Usage: python false_positive_scan.py <out.json>"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from agent.core import constraints as con  # noqa: E402

BOARD = ROOT / "boards" / "nexys_a7_100t"
NEW = ("FDA-CON-16", "FDA-CON-17", "FDA-CON-18")
files = [p for p in sorted(ROOT.glob("**/*.xdc"))
         if not any(part in {"boards", "benchmark_private", "build", "runs", "node_modules", ".git", "results", "pilots"} for part in p.relative_to(ROOT).parts)]
rows, errors = [], 0
for p in files:
    try:
        hits = [x for x in con.check_xdc(p.read_text(errors="replace"), BOARD) if x["rule"] in NEW]
    except Exception as e:  # noqa: BLE001
        errors += 1
        rows.append({"file": str(p.relative_to(ROOT)), "error": f"{type(e).__name__}: {e}"[:160]})
        continue
    if hits:
        rows.append({"file": str(p.relative_to(ROOT)), "findings": [{"rule": h["rule"], "line": h["line"], "text": h["text"][:140]} for h in hits]})
Path(sys.argv[1]).write_text(json.dumps({"files_read": len(files), "files_with_new_findings": sum(1 for r in rows if "findings" in r), "errors": errors,
                                        "rows": rows}, indent=1) + "\n")
print(len(files), "xdc files read;", sum(1 for r in rows if "findings" in r), "with a new finding;", errors, "errors")
for r in rows:
    print(r)
