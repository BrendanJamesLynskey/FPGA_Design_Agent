#!/usr/bin/env python3
"""Summarise run_fifo_ooc.sh output: python3 collect.py <out dir> -> records/<run>/{apply.txt,xpm_cdc_lines.txt,exceptions_ignored_rows.txt,methodology_codes.txt} and records/summary.json"""
import json, re, sys
from pathlib import Path
src = Path(sys.argv[1]); dst = Path(__file__).parent / "records"
rows = {}
for d in sorted(p for p in src.iterdir() if p.is_dir()):
    o = dst / d.name; o.mkdir(parents=True, exist_ok=True)
    ap = (d / "apply.txt").read_text() if (d / "apply.txt").is_file() else ""
    (o / "apply.txt").write_text(ap)
    log = (d / "vivado.log").read_text(errors="replace") if (d / "vivado.log").is_file() else ""
    lines = [l for l in log.splitlines() if l.startswith("xpm_cdc:") or "CRITICAL WARNING" in l]
    (o / "xpm_cdc_lines.txt").write_text("\n".join(lines) + "\n")
    def rows_of(f):
        t = (d / f).read_text() if (d / f).is_file() else ""
        return [" ".join(r.split())[:400] for r in re.split(r"\n(?=\d+\s{2})", t) if re.match(r"\d+\s{2}", r)]
    ign = rows_of("exceptions_ignored.rpt"); exc = rows_of("exceptions.rpt")
    (o / "exceptions_ignored_rows.txt").write_text("\n".join(ign) + "\n")
    meth = (d / "methodology.rpt").read_text() if (d / "methodology.rpt").is_file() else ""
    codes = sorted(set(re.findall(r"\b(TIMING-\d+)\b", meth)))
    (o / "methodology_codes.txt").write_text(" ".join(codes) + "\n")
    ram_ign = [r for r in ign if "RAM" in r and "Non-existent" in r]
    rows[d.name] = {"apply": "ERROR: " + ap.split("ERROR:")[1].strip() if "ERROR:" in ap else ("OK" if "OK" in ap else "missing"),
                    "ram_cells": (re.search(r"ram cells: (.*)", ap) or [None, ""])[1],
                    "exception_rows": len(exc), "ignored_rows": len(ign), "ram_exception_ignored": len(ram_ign),
                    "critical_warnings": sum("CRITICAL WARNING" in l for l in lines), "timing_codes": codes}
(dst / "summary.json").write_text(json.dumps(rows, indent=1) + "\n")
for k, v in rows.items():
    print(k, v["apply"][:70], "| ram", v["ram_cells"], "| exc", v["exception_rows"], "| ignored", v["ignored_rows"], "(ram:", v["ram_exception_ignored"], ") | crit", v["critical_warnings"], "|", " ".join(v["timing_codes"]))
