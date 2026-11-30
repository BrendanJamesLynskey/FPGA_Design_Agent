"""Brief 252: STD-CDC-03 (configuration applied at a defined point) and STD-CDC-04 (closest spacing of pulses) over every committed design with an architecture.yaml, at any depth.
A design that passed the standards check before must not fail it now: neither rule may report a failure on a committed design (STD-CDC-03 is advisory by construction; STD-CDC-04 fails only
on a stated spacing that is too short, or unknown, and no committed design states one). The row for each design says how many warnings each rule gives.
Usage: python false_positive_scan.py <out.json>"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from flow import standards_check as sc  # noqa: E402

NEW = ("STD-CDC-03", "STD-CDC-04")
rows, fails, errors = [], 0, 0
dirs = sorted(p.parent for p in (ROOT / "designs").glob("**/architecture.yaml") if "build" not in p.relative_to(ROOT).parts)
for d in dirs:
    rel = str(d.relative_to(ROOT))
    try:
        rules = {r["id"]: r for r in sc.evaluate(d, ROOT, stages=("rtl",))["rules"]}
    except Exception as e:  # noqa: BLE001
        errors += 1
        rows.append({"design": rel, "error": f"{type(e).__name__}: {e}"[:160]})
        continue
    row = {"design": rel}
    for r in NEW:
        row[r] = {"status": rules[r]["status"], "warnings": len(rules[r].get("warnings", [])), "findings": len(rules[r]["findings"])}
        fails += rules[r]["status"] == "fail"
    rows.append(row)
out = {"designs_read": len(dirs), "failures": fails, "errors": errors,
       "warnings_03": sum(r.get("STD-CDC-03", {}).get("warnings", 0) for r in rows), "warnings_04": sum(r.get("STD-CDC-04", {}).get("warnings", 0) for r in rows),
       "designs_with_a_warning": sum(1 for r in rows if any(r.get(k, {}).get("warnings") for k in NEW)), "rows": rows}
Path(sys.argv[1]).write_text(json.dumps(out, indent=1) + "\n")
print({k: v for k, v in out.items() if k != "rows"})
