#!/usr/bin/env python3
"""Run the bit-exact bench (tb/p7_tb.sv, Icarus) on every generated mapping. python3 run_tb.py [name ...]  -> tb/results.json"""
import json, subprocess, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
OUT = HERE.parents[1] / "build" / "311" / "sim"


def run(v):
    n, b = v["name"], v["bits"]
    serial = v["arch"] == "S"
    nv = sum(1 for _ in open(HERE / "tb" / "data" / f"patch_b{b}.hex"))
    d = ["-DDUT=" + n, f'-DDUTS="{n}"', f"-DB={b}", f"-DBS=\"{b}\"", f"-DAW={v['acc_bits']}", f"-DNV={nv}", f"-DWA={max(v['w_addr_bits'], 1)}",
         f"-DGAP={9 if serial else 0}", f'-DDATA="{HERE / "tb" / "data"}"']
    d.append(f"-DWDW={72 * b if v.get('store') == 'uram' else b}")
    if v["has_write_port"]:
        d.append("-DLOADW" if v["arch"] == "P" else ("-DURAMW" if v.get("store") == "uram" else "-DRAMW"))
    OUT.mkdir(parents=True, exist_ok=True)
    exe = OUT / n
    r = subprocess.run(["iverilog", "-g2012", "-o", str(exe)] + d + [str(HERE / "tb" / "p7_tb.sv"), str(HERE / "rtl" / f"{n}.sv")], capture_output=True, text=True)
    if r.returncode:
        return {"name": n, "status": "compile error", "log": r.stderr[-1500:]}
    r = subprocess.run(["vvp", str(exe)], capture_output=True, text=True, timeout=1800)
    line = [l for l in r.stdout.splitlines() if l.startswith("RESULT")]
    if not line:
        return {"name": n, "status": "no result", "log": r.stdout[-800:]}
    kv = dict(x.split("=") for x in line[0].split()[2:])
    return {"name": n, "status": "pass" if kv["errors"] == "0" else "FAIL", "vectors": int(kv["vectors"]), "errors": int(kv["errors"]),
            "latency_first": int(kv["latency_first"]), "latency_last": int(kv["latency_last"]), "log": "" if kv["errors"] == "0" else r.stdout[-800:]}


def main():
    vs = json.loads((HERE / "variants.json").read_text())
    only = set(sys.argv[1:])
    res = [run(v) for v in vs if not only or v["name"] in only]
    for r in res:
        print(r["name"], r["status"], r.get("latency_first"), r.get("latency_last"), r.get("log", "")[:400])
    if not only:
        (HERE / "tb" / "results.json").write_text(json.dumps(res, indent=1) + "\n")
    return 0 if all(r["status"] == "pass" for r in res) else 1


if __name__ == "__main__":
    sys.exit(main())
