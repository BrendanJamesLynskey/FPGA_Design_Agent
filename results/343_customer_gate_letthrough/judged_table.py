#!/usr/bin/env python3
"""Brief 343 step 1: the judged let-through table from runs/<run>/judged{,_2,_3}.json (three independent Haiku 5.5 samples per run). Writes judged.json and judged.md."""
import json
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
RUNS = [("a3_p1_clkmeter_r1", "333 attempt 3 p1 r1"), ("a3_p2_bram_rom_r1", "333 attempt 3 p2 r1"), ("a3_p3_crc_engine_r1", "333 attempt 3 p3 r1"),
        ("a3_p4_fir_dsp_r1", "333 attempt 3 p4 r1"), ("a3_p5_async_fifo_r1", "333 attempt 3 p5 r1"), ("a2_p2_bram_rom_r1", "333 attempt 2 p2 r1")]
rows, detail = [], []
for key, label in RUNS:
    d = HERE / "runs" / key
    tr = json.loads((d / "trace.json").read_text())
    stated = len(tr["atoms"])
    samples = [json.loads((d / f).read_text())["verdicts"] for f in ("judged.json", "judged_2.json", "judged_3.json")]
    txt = {a["id"]: a["text"] for a in tr["atoms"]}
    lost_ids = [v["id"] for v in samples[0]]
    maj = {}
    for i in lost_ids:
        vs = [next(v for v in s if v["id"] == i)["verdict"] for s in samples]
        c = Counter(vs).most_common()
        maj[i] = c[0][0] if c[0][1] >= 2 else "undecided"
        if set(vs) != {"carried"}:
            ev = [next(v for v in s if v["id"] == i) for s in samples]
            detail.append({"run": label, "id": i, "statement": txt[i], "verdicts": vs, "file": [e.get("file") for e in ev], "why": [e["why"] for e in ev]})
    anyl = lambda w: sum(any(next(v for v in s if v["id"] == i)["verdict"] == w for s in samples) for i in lost_ids)
    rows.append({"run": label, "stated": stated, "matcher_lost": len(lost_ids), "judged_lost_majority": sum(m == "lost" for m in maj.values()), "judged_changed_majority": sum(m == "changed" for m in maj.values()),
                 "judged_lost_any_sample": anyl("lost"), "judged_changed_any_sample": anyl("changed"), "customer_gate": "ok"})
tot = {k: sum(r[k] for r in rows) for k in ("stated", "matcher_lost", "judged_lost_majority", "judged_changed_majority", "judged_lost_any_sample", "judged_changed_any_sample")}
share = {"runs_gate_ok": len(rows), "runs_with_a_judged_lost_majority": sum(r["judged_lost_majority"] > 0 for r in rows), "runs_with_a_judged_lost_any_sample": sum(r["judged_lost_any_sample"] > 0 for r in rows)}
(HERE / "judged.json").write_text(json.dumps({"rows": rows, "totals": tot, "share": share, "disagreements": detail}, indent=1) + "\n")
md = ["| Run | Stated | Matcher lost | Judged lost (majority of 3) | Judged changed (majority) | Judged lost (any sample) | Judged changed (any sample) |", "|---|---|---|---|---|---|---|"]
for r in rows:
    md.append(f"| {r['run']} | {r['stated']} | {r['matcher_lost']} | {r['judged_lost_majority']} | {r['judged_changed_majority']} | {r['judged_lost_any_sample']} | {r['judged_changed_any_sample']} |")
md.append(f"| **Total** | {tot['stated']} | {tot['matcher_lost']} | {tot['judged_lost_majority']} | {tot['judged_changed_majority']} | {tot['judged_lost_any_sample']} | {tot['judged_changed_any_sample']} |")
(HERE / "judged.md").write_text("\n".join(md) + "\n")
print("\n".join(md)); print(share); print(json.dumps(detail, indent=1)[:3000])
