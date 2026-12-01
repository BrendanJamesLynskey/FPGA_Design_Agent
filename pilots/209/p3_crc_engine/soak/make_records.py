"""The committed records of brief 259 for p3 (results/259_soak_mode/*.json), from simulation and the references. Run from the repo root:
    FDA_PROMPTS_DIR unset is fine; needs Icarus, cocotb and gcc.
Writes: sim_signatures.json (RTL signature vs the three references, per seed and mode), fault_catch.json (the planted saturating counter),
op_rates.json (per-operation rates measured on the reference, and the board time to each wrap), c_ref_speed.json."""
import json
import subprocess
import sys
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[3]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "run3" / "design"))
import p3_soak  # noqa: E402

from flow import soak  # noqa: E402

OUT = ROOT / "results" / "259_soak_mode"
OUT.mkdir(exist_ok=True)
ents = p3_soak.table()
RUN8, _ = p3_soak.c_ref(8)
RUN32, _ = p3_soak.c_ref(32)


def sigs(res, cnt_w, n, rare):
    rows = []
    for s, v in res.items():
        py = {name: f(s, n, rare)[0] for name, f in p3_soak.refs(cnt_w, ents).items()}
        row = {"seed": s, "n_ops": n, "rare_mask": rare, "cnt_w": cnt_w, "rtl_sig": v["sig"], "refs": py,
               "trace_equal": all([tuple(t[1:]) for t in v["trace"]] == [tuple(t[1:]) for t in f(s, n, rare)[1]] for f in p3_soak.refs(cnt_w, ents).values()),
               "checkpoint": {"ops": v["snap"][0], "rtl_sig": v["snap"][1], "ref_sig": soak.run_ref_at(p3_soak.ZlibRef(cnt_w), ents, s, [v["snap"][0]], rare)[v["snap"][0]]}}
        row["refs"]["p3_ref.c"] = (RUN8 if cnt_w == 8 else RUN32)(s, n, rare)[0]
        row["all_equal"] = len({row["rtl_sig"], *row["refs"].values()}) == 1 and row["trace_equal"] and row["checkpoint"]["rtl_sig"] == row["checkpoint"]["ref_sig"]
        rows.append(row)
    return rows


def wraps(cnt_w, seed, n, rare):
    r = p3_soak.ZlibRef(64)
    r.reset()
    lo = {"bytes": 0, "busy": 0}
    w = (1 << cnt_w) - 1
    nb = nu = 0
    r8 = p3_soak.ZlibRef(cnt_w)
    r8.reset()
    pb = pu = 0
    for i, f, wr, a, d in soak.op_stream(ents, seed, n, rare):
        if f and wr:
            r8.write(a, d)
            if r8.bytes < pb:
                nb += 1
            if r8.busy < pu:
                nu += 1
            pb, pu = r8.bytes, r8.busy
    return nb, nu


def main():
    t0 = time.time()
    rec = []
    for name, seeds, n, rare in (("init one draw in 2048", [1, 2, 3, 0xDEADBEEFCAFE, 0], 3000, 0x7FF), ("init frequent", [11, 12], 2000, 0x3),
                                 ("init never", [21, 22], 4000, 0x80000000)):
        res = p3_soak.rtl_sim(seeds, n, rare, cnt_w=8, name="p3_rec_" + name.split()[1])
        rec += [{"mode": name, **r} for r in sigs(res, 8, n, rare)]
    res32 = p3_soak.rtl_sim([5, 6], 2000, 0x7FF, cnt_w=32, name="p3_rec_w32")
    rec += [{"mode": "full width, init one draw in 2048", **r} for r in sigs(res32, 32, 2000, 0x7FF)]
    (OUT / "sim_signatures.json").write_text(json.dumps({"all_equal": all(r["all_equal"] for r in rec), "n": len(rec), "rows": rec}, indent=1) + "\n")

    good = (HERE / "rtl" / "crc32_core.sv").read_text()
    bad = good.replace("busy <= busy + CNT_W'(1);", "busy <= (busy == {CNT_W{1'b1}}) ? busy : busy + CNT_W'(1);")
    fault = []
    for n in (100, 3000):
        res = p3_soak.rtl_sim([2, 3], n, 0x7FF, cnt_w=8, core_text=bad, name="p3_rec_fault")
        for s, v in res.items():
            ref_sig, ref_tr = p3_soak.refs(8, ents)["zlib"](s, n, 0x7FF)
            k = soak.first_divergence([tuple(t[1:]) for t in v["trace"]], [tuple(t[1:]) for t in ref_tr])
            fault.append({"seed": s, "n_ops": n, "faulty_rtl_sig": v["sig"], "reference_sig": ref_sig, "caught": v["sig"] != ref_sig,
                          "first_wrong_read": None if k is None else {"op": v["trace"][k][0], "addr": v["trace"][k][1], "rtl": v["trace"][k][2], "ref": ref_tr[k][2]}})
    (OUT / "fault_catch.json").write_text(json.dumps({"fault": "BUSY_CYCLES saturates at its maximum instead of wrapping (both push paths), counter width 8",
                                                      "note": "100 operations reach fewer than 256 pushes: no wrap, so the fault is not seen; 3000 reach several wraps and the signature differs",
                                                      "rows": fault}, indent=1) + "\n")

    N = 2_000_000
    r = p3_soak.ZlibRef(64)
    r.reset()
    for i, f, wr, a, d in soak.op_stream(ents, 1, N, 0x80000000):
        if f and wr:
            r.write(a, d)
    rates = {"ops_measured": N, "busy_per_op": r.busy / N, "bytes_per_op": r.bytes / N, "ops_per_s_on_board": 25e6,
             "s_to_busy_wrap_32": 2 ** 32 / (r.busy / N) / 25e6, "s_to_bytes_wrap_32": 2 ** 32 / (r.bytes / N) / 25e6,
             "wrap_plan": {"n_ops": 25_000_000_000, "board_s": 1000, "busy_wraps": 25e9 * r.busy / N / 2 ** 32, "bytes_wraps": 25e9 * r.bytes / N / 2 ** 32},
             "long_plan_per_seed": {"n_ops": 100_000_000_000, "board_s": 4000, "busy_wraps": 1e11 * r.busy / N / 2 ** 32, "bytes_wraps": 1e11 * r.bytes / N / 2 ** 32},
             "reduced_width_8_wraps_in_3000_ops_init_never": {"seed": 21, "bytes_wraps_busy_wraps": list(wraps(8, 21, 3000, 0x80000000))}}
    (OUT / "op_rates.json").write_text(json.dumps(rates, indent=1) + "\n")

    exe = p3_soak.c_ref_binary()
    t = time.time()
    subprocess.run([str(exe), "7", "0x80000000", "32", "1000000000"], check=True, capture_output=True)
    dt = time.time() - t
    t = time.time()
    n_sim = 30000
    p3_soak.rtl_sim([3], n_sim, 0x7FF, cnt_w=8, name="p3_rec_speed")
    (OUT / "speeds.json").write_text(json.dumps({"c_ref_ops_per_s": 1e9 / dt, "c_ref_note": "1e9 operations, gcc -O2, this PC",
                                                 "rtl_sim_ops_per_s_incl_build": n_sim / (time.time() - t), "sim_note": "Icarus + cocotb with the read trace, one seed of 30000 operations including the build"}, indent=1) + "\n")
    print("records written in", round(time.time() - t0), "s")


if __name__ == "__main__":
    main()
