"""results/259_soak_mode/build_p3_soak.json from a finished build of pilots/209/p3_crc_engine/soak (flow/run_vivado.sh ... base). From the repo root:
    python3 pilots/209/p3_crc_engine/soak/make_build_record.py
The bitstream itself is not committed (build/ is ignored); its hash and USR_ACCESS word are."""
import json
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
B = HERE / "build" / "base"
g, run, man = (json.loads((B / f).read_text()) for f in ("gates.json", "run.json", "manifest.json"))
hier = {}
for l in (B / "utilization_hier.rpt").read_text().splitlines():
    m = re.match(r"\|\s+(u_soak|u_core|u_jtag|crc32_top_soak)\s+\|\s+(\S+)\s+\|\s+(\d+)\s+\|\s+\d+\s+\|\s+\d+\s+\|\s+\d+\s+\|\s+(\d+)\s+\|", l)
    if m:
        hier[m.group(1)] = {"module": m.group(2), "lut": int(m.group(3)), "ff": int(m.group(4))}
fails = []
for st, d in g["stages"].items():
    for k, v in d.items():
        if isinstance(v, dict) and v.get("status") == "fail":
            fails.append({"stage": st, "gate": k, "rule": [f["rule"] for f in v.get("failures", [])], "text": [f.get("text") for f in v.get("failures", [])], "file": [f.get("file") for f in v.get("failures", [])], "line": [f.get("line") for f in v.get("failures", [])]})
rec = {
    "design": "pilots/209/p3_crc_engine/soak (top crc32_top_soak)", "part": man["part"], "vivado": g["vivado_version"],
    "board": "kr260", "clock_mhz": 100, "wall_s": run["wall_s"], "threads": run["max_threads"],
    "bitstream": {"file": "crc32_top_soak.bit", "sha256": man["outputs"]["bit"]["sha256"], "usr_access": man["outputs"]["bit"]["usr_access"], "build_id": man["build_id"],
                  "note": "not committed; the BUILD register (0x004) reads the USR_ACCESS word"},
    "timing": g["timing"], "utilization": g["utilization"], "utilization_by_module": hier, "power": g["power"], "junction_c": g["power_environment"]["junction_c"],
    "memory": {"vivado_peak_rss_mib": run["vivado_peak_rss_mib"], "scope_anon_peak_mib": run["scope_anon_peak_mib"], "scope_memory_peak_mib": run["scope_memory_peak_mib"],
               "cap": run["memory_cap"], "cap_hits": run["scope_cap_hits"]},
    "gates_pass": g["pass"], "first_failed_stage": g["first_failed_stage"], "gates_failed": fails,
    "gate_note": "The only failing gate is exceptions_clean (EXC-IGNORED): line 14 of the pilot's own design.xdc, 'set_false_path -to $LEDS', is totally overridden by the false path above it. The file is the agent's run 3 design.xdc, unchanged here (not re-measured whether the pilot's own build tripped the same gate). Every timing, CDC, DRC, power and bitstream gate passes.",
    "advisories": {"CDCM-MTBF-LOW": sum(1 for w in g["warnings"] if w.get("code") == "CDCM-MTBF-LOW"), "XDC-ASYNC-PATHS": sum(1 for w in g["warnings"] if w.get("code") == "XDC-ASYNC-PATHS"),
                   "note": "the CDCM-MTBF-LOW advisories are on the jtag_bus response path (u_jtag/u_resp), the unchanged bus module"},
}
(ROOT / "results" / "259_soak_mode" / "build_p3_soak.json").write_text(json.dumps(rec, indent=1) + "\n")
print(json.dumps({k: rec[k] for k in ("timing", "utilization_by_module", "junction_c", "gates_failed")}, indent=1)[:900])
