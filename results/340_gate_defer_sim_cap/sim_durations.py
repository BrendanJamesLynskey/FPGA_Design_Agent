"""Brief 340 item 3: the simulate wall times behind the cap, from the call-hints journal, and the rate of the 1 ps bench from sim_cap_measured.json.
    python3 results/340_gate_defer_sim_cap/sim_durations.py [--until 2026-12-19T12:40:00]
Writes sim_durations.json next to this file."""
import json
import statistics
import sys
from pathlib import Path

JOURNAL = Path.home() / "Claude_sandbox" / "_handoff" / "fpga_agent" / "resources" / "call_hints.jsonl"
HERE = Path(__file__).parent
until = sys.argv[sys.argv.index("--until") + 1] if "--until" in sys.argv else "2026-12-19T12:40:00"
rows = [json.loads(x) for x in JOURNAL.read_text().splitlines() if x.strip()]
w = [r["actuals"]["wall_s"] for r in rows if r["event"] == "actuals" and "simulate" in r["key"] and r["time"] <= until]
done = sorted(x for x in w if x < 1700)
m = json.loads((HERE / "sim_cap_measured.json").read_text())["one_ps_coroutine_logging_every_100ns"]
out = {"journal_rows_until": until, "briefs": "328 to 338", "calls": len(w), "finished": len(done), "at_the_1800_s_limit": len(w) - len(done), "tool_limit_s": 1800,
       "finished_min_s": round(min(done), 1), "finished_median_s": round(statistics.median(done), 1), "finished_max_s": round(max(done), 1),
       "cap_s": 600, "cap_max_s": 1500, "stall_s": 300, "one_ps_bench_ns_per_wall_s": round(m["sim_time_ns"] / m["wall_s"])}
(HERE / "sim_durations.json").write_text(json.dumps(out, indent=1) + "\n")
print(json.dumps(out, indent=1))
