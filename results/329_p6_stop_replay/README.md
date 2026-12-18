# 329: replay of p6 r4's stop under the new standards rules, stage-2 reserve and turn cap

Question: would 326's p6 r4 stop (STD-CLK-01 refusing the transceiver reference-clock buffer, a plain-buffer swap that stage 2 accepted, stage 2 with no visits left for the constraints stage's correction) change under brief 329's five changes? Answered from the committed records only: no agent run, no model, no Vivado, no board.

Executor: Sonnet 5.5, 2026-12-18. Report: [reports/329_p6_stop_and_hw_approval_report.md](../../reports/329_p6_stop_and_hw_approval_report.md). Code: `flow/standards_check.py` (`CLOCK_PRIMS`, `rule_gt_refclk`), `agent/graph/stages.py` (`entry_limit`, the constraints turn cap), `agent/graph/run.py` (`entered_by_route`, `hw_authorised`), `agent/core/permissions.py` (the bound hardware approval).

## Records

| File | What |
|---|---|
| [replay.py](replay.py), [replay.json](replay.json) | The replay. Inputs: `results/326_p5r4_p6r4_rerun/p6_glitchfree_mux/run4/stage_visits.json` and `architecture.yaml`, and a reconstruction of the design's top module (`flow/tests/test_329_gt_refclk.py`; the run's own RTL files are not in the committed records). Output: STD-CLK-01 and STD-CLK-05 on the reference-clock buffer before and after (with the old and the new `CLOCK_PRIMS`), STD-CLK-05 on the plain-buffer swap with and without an XDC, the stage 2 entry walk under the new limits, and the constraints turn cap. |

## Reproduce

No Vivado and no model. Paths are from the repository root.

```
export FDA_PROMPTS_DIR=<pinned prompts>/prompts PYTHONPATH=.
python -m pytest -q flow/tests/test_329_gt_refclk.py agent/tests/test_329_visits_and_hw_approval.py
python results/329_p6_stop_replay/replay.py
```

## Known gaps and limits

- The RTL is a reconstruction of the committed architecture and the trace's description, not the run's files. The replay shows what the two rules say about that structure, and which stage 2 entry the new limit refuses; it does not show what the agent would have written.
- STD-CLK-05 without an XDC rests on a clock domain at the board's reference-clock frequency on a port named like a reference clock.
- p6's stages 4 to 9 have never run in a live agent run.
