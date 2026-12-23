"""Make (or reuse) the synthesised checkpoint of the supplied system (brief 337B1). The cache is keyed on the parameters, the
part, the Vivado binary and the component's files (config.soc_key). After synthesis the log is checked: every address and the
core's settings must be the ones config.py generates the header and the sheet from, or the checkpoint is not kept.

    python3 -m flow.softcpu.synth <build dir> --vivado <path>        (flow/run_vivado.sh; needs Vivado, inside a heavy slot)
"""
from __future__ import annotations

import argparse
import fcntl
import json
import os
import re
import subprocess
import sys
from pathlib import Path

from flow.softcpu import config as C

SEG = re.compile(r"^SOC-SEG (\S+) (\S*) (\S*)$", re.M)
CPU = re.compile(r"^SOC-CPU (.*)$", re.M)


def check_log(log: str, p: dict) -> list[str]:
    """What the block design says it built, against what the header and the sheet say."""
    problems = []
    got: dict[str, int] = {}
    for name, off, _rng in SEG.findall(log):
        m = re.search(r"SEG_(\w+?)_(?:S_AXI_|s_axi_)?Reg", name)
        if m and off and m.group(1) in C.BASES:
            got[m.group(1)] = int(off, 16)
    want = dict(C.blocks(p))
    if got != want:
        problems.append(f"address map built {got} is not the one declared {want}")
    m = CPU.search(log)
    have = dict(kv.split("=", 1) for kv in m.group(1).split()) if m else {}
    for key, value in (("USE_INTERRUPT", None), ("MULDIV", None), ("COMPRESSION", "0"), ("BASE_VECTORS", None)):
        if key not in have:
            problems.append(f"the build log does not report {key}")
    if have:
        if have.get("USE_INTERRUPT") == "0":
            problems.append("the core has no interrupt input")
        if have.get("MULDIV") == "0":
            problems.append("the core has no multiply/divide but the program is compiled for it")
        if have.get("COMPRESSION") != "0":
            problems.append("the core has compressed instructions on, the flags say off")
        vec = have.get("BASE_VECTORS", "")
        if vec and int(vec, 0) != C.RESET_VECTOR:
            problems.append(f"the core's reset vector is {vec}, not 0x{C.RESET_VECTOR:08X}")
    return problems


def ensure(p: dict, part: str, cache: Path, vivado: str, component: Path | None = None, wrap: list[str] | None = None) -> Path:
    """The checkpoint for these parameters, synthesised into <cache>/<key> unless it is there. ``component`` replaces
    mbv_soc.tcl (seeded faults only) and is part of the key. ``wrap`` prefixes the Vivado command (a memory scope)."""
    key = C.soc_key(p, part, vivado)
    if component is not None:
        import hashlib
        key += "-" + hashlib.sha256(Path(component).read_bytes()).hexdigest()[:8]
    d = Path(cache).resolve() / key
    d.mkdir(parents=True, exist_ok=True)
    with open(d / "lock", "w") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        dcp = d / "soc.dcp"
        if (d / "done").is_file() and dcp.is_file():
            return dcp
        (d / "params.tcl").write_text(C.params_tcl(p))
        cmd = [*(wrap or []), vivado, "-mode", "batch", "-nojournal", "-log", "syn.log", "-source", str(C.HERE / "synth.tcl"),
               "-tclargs", str(d), str(d / "params.tcl"), part, *([str(component)] if component else [])]
        with open(d / "syn.out", "w") as out:
            rc = subprocess.run(cmd, cwd=d, stdout=out, stderr=subprocess.STDOUT).returncode
        log = (d / "syn.out").read_text(errors="replace")
        if rc or "\nSOC-DONE" not in log or not dcp.is_file():
            sys.stderr.write(log[-3000:])
            raise SystemExit(f"softcpu: synthesis of the processor system failed (see {d / 'syn.out'})")
        if component is None:              # a seeded fault changes the design on purpose
            problems = check_log(log, p)
            if problems:
                raise SystemExit("softcpu: the built system does not match its interface sheet: " + "; ".join(problems))
        (d / "done").write_text("")
        return dcp


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("out", type=Path, help="a build directory with soc.json (flow/prepare.py)")
    ap.add_argument("--vivado", required=True)
    a = ap.parse_args(argv)
    soc = json.loads((a.out / "soc.json").read_text())
    wrap = ["systemd-run", "--user", "--scope", "--quiet", "-p", f"MemoryMax={os.environ.get('MEM_MAX', '6G')}", "nice", "-n", "15"]
    dcp = ensure(soc["params"], soc["part"], Path(soc["cache"]), a.vivado, wrap=wrap)
    if str(dcp) != soc["dcp"]:
        raise SystemExit(f"softcpu: the checkpoint is {dcp} but inputs.tcl names {soc['dcp']} (another Vivado than prepare used)")
    print(f"softcpu: {dcp}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
