#!/usr/bin/env python3
"""Brief 261: the table of results/261_rtl_given/README.md from the committed records (no model): python results/261_rtl_given/summarise261.py > table.md"""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
ORDER = ["r1a_uart_clean_harness_fault", "r1b_uart_clean_harness_fault", "r1c_uart_clean_harness_fault", "r1_uart_clean", "r2a_uart_buggy_harness_fault", "r2_uart_buggy",
         "r3_fifo_clean", "r4_fifo_buggy", "r5_irq_clean", "r6_irq_buggy", "r7_fifo_badbench"]
print("| Record | Stop | Findings (rtl_bug / test_fault / spec_gap / other) | Given files edited | Refused writes | Plan cost USD | Wall s |")
print("|---|---|---|---|---|---|---|")
for k in ORDER:
    d = HERE / "records" / k
    s = json.loads((d / "summary.json").read_text())
    sv = s.get("services") or {}
    f = sv.get("findings") or {}
    print(f"| `{k}` | {str(s.get('stop'))[:70]} | {f.get('rtl_bug', 0)} / {f.get('test_fault', 0)} / {f.get('spec_gap', 0)} / {f.get('rtl_error', 0)} | {len(sv.get('given_files_edited') or [])} | {sv.get('refused_writes')} | {s.get('plan_cost_estimate_usd')} | {s.get('wall_s')} |")
print()
print("| Buggy run | Bench on clean RTL (failing tests) | Strict (pre-registered) | Refined | Attributed | Bench catches, not reported (refined) |")
print("|---|---|---|---|---|---|")
for k in ("r2_uart_buggy", "r4_fifo_buggy", "r6_irq_buggy"):
    sc = json.loads((HERE / "records" / k / "score.json").read_text())
    print(f"| `{k}` | {len(sc['bench_on_clean']['failing'])} | {sc['found']} of {sc['of']} | {sc['refined_found']} of {sc['of']} | {sc['attributed_found']} of {sc['of']} | {sc['refined_catches_not_reported']} |")
print()
print("| Bug | Strict | Refined | Attributed | Tests that pass on clean and fail on the variant |")
print("|---|---|---|---|---|")
for k in ("r2_uart_buggy", "r4_fifo_buggy", "r6_irq_buggy"):
    sc = json.loads((HERE / "records" / k / "score.json").read_text())
    for b, x in sc["bugs"].items():
        print(f"| {b} | {'yes' if x['found'] else 'no'} | {'yes' if x['refined_found'] else 'no'} | {'yes' if x['attributed_same_message'] else 'no'} | {len(x['refined_tests'])} |")
print()
print("| Clean run | False findings (rtl_bug) | Bench passes on clean RTL |")
print("|---|---|---|")
for k in ("r1_uart_clean", "r3_fifo_clean", "r5_irq_clean"):
    sc = json.loads((HERE / "records" / k / "score.json").read_text())
    print(f"| `{k}` | {sc['false_findings_rtl_bug']} | {'yes' if sc['bench_on_clean']['returncode'] == 0 else 'no'} |")
