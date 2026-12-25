"""Write ``cases.json`` and probe every case (brief 394). Reads the records of rounds 1 and 2 and the kept run folders (copies only); calls no
model and runs no tool.

    python results/394_stage_cases/build_cases.py --round1-runs DIR --round2-runs DIR
"""

from __future__ import annotations

import argparse
import importlib.util
import json
from pathlib import Path

from agent.graph import stage_case as SC
from flow import failure_kind as FK

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
ROUNDS = {"r1": "333_rate_baseline", "r2": "361_rate_round2"}

#: (round, run, stage, why it is in the set). The visit is the run's first failed one at that stage; at stage 0 it is its second, the first one whose
#: refusal today's checks no longer make (brief 379).
CHOSEN = [
    *[("r1", "t2_pdm_vu_r1", 0, "flow"), ("r2", "t2_pdm_vu_r1", 0, "flow"), ("r2", "t2_spi_master_modes_r1", 0, "flow"), ("r2", "t2_vga_sprite_r1", 0, "flow")],
    *[("r1", "p6_glitchfree_mux_r2", 3, "flow"), ("r1", "p6_glitchfree_mux_r3", 3, "flow"), ("r2", "p6_glitchfree_mux_r2", 3, "flow"),
      ("r2", "p6_glitchfree_mux_r3", 3, "flow"), ("r2", "p3_crc_engine_r1", 3, "stopped"), ("r2", "p3_crc_engine_r2", 3, "stopped")],
    *[("r2", "t2_i2c_cmd_master_r1", 2, "stopped"), ("r2", "t2_i2c_scanner_r1", 2, "stopped"), ("r2", "p4_fir_dsp_r3", 2, "stopped"),
      ("r1", "p4_fir_dsp_r1", 2, "stopped"), ("r1", "t1_press_classifier_r1", 2, "stopped"), ("r1", "p5_async_fifo_r3", 2, "stopped"),
      ("r1", "t2_vga_sprite_r1", 2, "stopped"), ("r1", "t1_debounce_bank_r1", 3, "stopped")],
    *[("r2", "p2_bram_rom_r1", 2, "control"), ("r2", "t1_sync_fifo_regs_r1", 2, "control"), ("r2", "t1_pattern_sequencer_r1", 2, "control"),
      ("r1", "t2_adt7420_alarm_r1", 2, "control"), ("r2", "p3_crc_engine_r3", 2, "control"), ("r1", "t1_debounce_bank_r1", 2, "control"),
      ("r1", "p1_clkmeter_r1", 2, "control"), ("r2", "p3_crc_engine_r1", 2, "control"), ("r1", "t1_bcd_updown_r1", 3, "control"),
      ("r2", "p5_async_fifo_r1", 3, "control"), ("r1", "p4_fir_dsp_r2", 3, "control")],
]

LIVE = {
    0: "whether the role writes a spec that passes the clarify gate in the visits left",
    2: "whether the roles make the failing tests, requirements and checks pass in the visits left, without breaking the ones that passed",
    3: "whether the role's constraints pass the post-synthesis gates (needs Vivado and a heavy slot)",
}


def _relabel():
    spec = importlib.util.spec_from_file_location("relabel394", ROOT / "results" / "394_failure_kinds" / "relabel.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def one(rnd: str, run: str, stage: int, group: str, runs: Path, rl) -> tuple[dict, dict]:
    folder = ROOT / "results" / ROUNDS[rnd] / "records" / run
    rec = json.loads((folder / "run_record.json").read_text())
    source = (runs / rec["run_id"]).resolve()
    hist = rl.history_of(source)
    at = [(i, h) for i, h in enumerate(hist) if h["n"] == stage and h.get("gated", True)]
    row, first = next((i, h) for i, h in at if not h.get("passed") and (stage != 0 or h["visit"] >= 2))
    fixed = next((h["visit"] for i, h in at if i > row and h.get("passed")), None)
    case = {"id": f"{rnd}-{run}-s{stage}", "round": rnd, "run": run, "run_id": rec["run_id"], "group": group, "stage": stage, "visit": first["visit"], "row": row,
            "kept_outcome": f"passed at visit {fixed}" if fixed else "did not pass", "kept_failed_visits": sum(not h.get("passed") for _, h in at),
            "kind": None, "fail_gates": list(first.get("fail_gates") or []), "live_shows": LIVE[stage]}
    probe = SC.probe(case, [runs])                 # the one source of the kind: the lines of the visit the runner itself restores
    case["kind"] = probe["kind"]
    if stage == 0:
        visit = {"stage": 0, "fails": [str(f) for f in first.get("fails") or []]}
        refuted = rl.refute(visit, rl.spec_at(source, run, first["snapshot"]), rl.request_of(rec, ROOT))
        case["refuted_by_todays_checks"] = probe["refuted_by_todays_checks"] = f"{len(refuted)} of {len(visit['fails'])}"
    case["shown_without_a_model"] = ("the case sets up from the kept run: its files are those of the failed visit, byte for byte, and its failing lines sort to the kind above"
                                     + (f"; today's clarify checks no longer make {case['refuted_by_todays_checks']} of the kept refusal (brief 379)" if stage == 0 else "")
                                     + (f"; a later visit overwrote {', '.join(probe['dcp_stale'])}, which is removed and built again" if probe.get("dcp_stale") else ""))
    meant = FK.of_visit(first.get("fails") or [])["kind"]
    if meant != case["kind"] or not probe["files_exact"]:
        raise SystemExit(f"{case['id']}: the runner restores a failure of kind {case['kind']} (files exact: {probe['files_exact']}); the chosen visit's "
                         f"lines sort to {meant}. Not written.")
    return case, probe


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--round1-runs", required=True)
    ap.add_argument("--round2-runs", required=True)
    a = ap.parse_args()
    rl = _relabel()
    cases, probes = [], []
    for rnd, run, stage, group in CHOSEN:
        c, p = one(rnd, run, stage, group, Path(a.round1_runs if rnd == "r1" else a.round2_runs), rl)
        cases.append(c)
        probes.append(p)
    (HERE / "cases.json").write_text(json.dumps({"schema": SC.SCHEMA, "cases": cases}, indent=1) + "\n")
    (HERE / "probe.json").write_text(json.dumps(probes, indent=1) + "\n")
    for c, p in zip(cases, probes):
        print(c["id"], c["group"], c["visit"], c["kept_outcome"], c["kind"], p.get("files_exact"), p.get("dcp_stale"), p.get("error", ""), p.get("refuted_by_todays_checks", ""))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
