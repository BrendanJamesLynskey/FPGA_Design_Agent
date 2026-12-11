#!/usr/bin/env python3
"""Summarise run_fifo_ooc.sh output: python3 collect.py <out dir> -> records/<run>/{apply.txt,xpm_cdc_lines.txt,exceptions_ignored_rows.txt,methodology_codes.txt,
timing_through_ram.txt,timing_to_read_reg.txt} and records/summary.json (counts per run: Constraints 18-514, 18-402, ignored exceptions, methodology codes)."""
import json, re, sys
from pathlib import Path
src = Path(sys.argv[1]); dst = Path(__file__).parent / (sys.argv[2] if len(sys.argv) > 2 else "records")
rows = {}
def head(t, n=40):
    return "\n".join(t.splitlines()[:n]) + "\n"
for d in sorted(p for p in src.iterdir() if p.is_dir()):
    o = dst / d.name; o.mkdir(parents=True, exist_ok=True)
    ap = (d / "apply.txt").read_text() if (d / "apply.txt").is_file() else ""
    (o / "apply.txt").write_text(ap)
    log = (d / "vivado.log").read_text(errors="replace") if (d / "vivado.log").is_file() else ""
    lines = [l for l in log.splitlines() if l.startswith("xpm_cdc:") or "CRITICAL WARNING" in l or "Constraints 18-402" in l]
    (o / "xpm_cdc_lines.txt").write_text("\n".join(lines) + "\n")
    def rows_of(f):
        t = (d / f).read_text() if (d / f).is_file() else ""
        return [" ".join(r.split())[:400] for r in re.split(r"\n(?=\d+\s{2})", t) if re.match(r"\d+\s{2}", r)]
    ign = rows_of("exceptions_ignored.rpt"); exc = rows_of("exceptions.rpt")
    (o / "exceptions_ignored_rows.txt").write_text("\n".join(ign) + "\n")
    meth = (d / "methodology.rpt").read_text() if (d / "methodology.rpt").is_file() else ""
    codes = sorted(set(re.findall(r"\b(TIMING-\d+)\b", meth)))
    (o / "methodology_codes.txt").write_text(" ".join(codes) + "\n")
    for f in ("timing_through_ram", "timing_to_read_reg"):
        t = (d / f"{f}.rpt").read_text() if (d / f"{f}.rpt").is_file() else ""
        (o / f"{f}.txt").write_text(head("\n".join(l for l in t.splitlines() if not l.startswith(("| Date", "| Host", "| Command", "Copyright"))), 60))
    rows[d.name] = {"apply": "ERROR: " + ap.split("ERROR:")[1].strip() if "ERROR:" in ap else ("OK" if "OK" in ap else "missing"),
                    "ram_cells": (re.search(r"ram cells: (.*)", ap) or [None, ""])[1],
                    "exception_rows": len(exc), "ignored_rows": len(ign),
                    "constraints_18_514": len(re.findall(r"Constraints 18-514", log)), "constraints_18_402": len(re.findall(r"Constraints 18-402", log)),
                    "critical_warnings": sum("CRITICAL WARNING" in l for l in lines), "timing_codes": codes,
                    "timing_through_ram_reported": "Slack" in ((d / "timing_through_ram.rpt").read_text() if (d / "timing_through_ram.rpt").is_file() else "")}
(dst / "summary.json").write_text(json.dumps(rows, indent=1) + "\n")
for k, v in rows.items():
    print(k, v["apply"][:40], "| exc", v["exception_rows"], "| ign", v["ignored_rows"], "| 18-514", v["constraints_18_514"], "| 18-402", v["constraints_18_402"], "|", " ".join(v["timing_codes"]), "| thru-RAM timing", v["timing_through_ram_reported"])
