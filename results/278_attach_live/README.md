# Brief 278: one live change run with `resume --attach`: every role read the attached file

Pre-registration: [PREREG.md](PREREG.md) (committed and pushed before the run; amendment 1 records the harness fault of run 1). Numbers: [records/scores.json](records/scores.json).

## Headline

- **Did each of the four roles read the attached file in a live run? Yes.** The Clarifier, Modeller, Verifier (the `tests` role) and Designer (the `rtl` role) each read `docs/change_inputs/t1_step_and_wrap_change.md` once (read calls from the run's own tool audit log; none wrote or was refused). In brief 272 run 2 only the Designer could.
- **The change was made and the design's own tests pass.** The attached file defined a new RW `STEP` register and a new RO `WRAP_COUNT` register; the request text was only "apply the attached change". The spec, model, bench and RTL all carry both registers, and stage 2 passed (lint, simulation on 3 seeds with 10 test cases each and no failure, standards, verification V2). These are the agent's own tests, so they are not independent evidence of correctness.
- **No role's text names the attachment.** None of the 11 model calls mentions the file by name in its reply; the content shows in the outputs instead (STEP in 1 to 15 with a write of 0 stored as 1, WRAP_COUNT at offset 36, the worked-example vectors in the bench, including the 0x1F write).
- **Model and cost:** Claude Code, `claude-sonnet-5-5`, effort medium, harness arm `claude_code`. 103 turns, 1,163 s, 4.08 USD plan-cost estimate (subscription, not a bill).
- n = 1 counted run on one design.

## What was done

- **Design:** the agent's own `t1_dimmer_counter` from recorded run 20261102-135505-a8f2 (stages 0 to 8 passed in that run), kept in `results/68_agent_docs/20261102-135505-a8f2/t1_dimmer_counter/`. Not a LayerNorm design.
- **Change:** [inputs/t1_step_and_wrap_change.md](inputs/t1_step_and_wrap_change.md) holds the whole definition (register offsets, reset values, wrap rule, six worked examples). The request text said nothing else; `--kind spec` was given because the text matches no change class.
- **Run:** `python -m agent resume <design> "apply the attached change" --kind spec --attach <file> --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --verif-level V2 --stop-after 2` on main at 1ab1c054 (this branch also holds main 7c3596ef, which only changed site and results files), prompts at the pinned knowledge commit 57dc8ca, Claude Code CLI 2.1.321, hard timeout 3300 s, no Vivado, no board.

## Records

| Role | Calls | Reads of the attachment | First read (s from start) | Turns | Wall (s) | Plan-cost estimate (USD) |
|---|---|---|---|---|---|---|
| Clarifier | 2 | 1 | 4.8 | 5 | 76.0 | 0.26 |
| Modeller | 1 | 1 | 347.4 | 3 | 22.4 | 0.10 |
| Verifier (`tests`) | 3 | 1 | 369.9 | 23 | 352.0 | 1.29 |
| Designer (`rtl`) | 5 | 1 | 653.3 | 72 | 675.6 | 2.35 |

- The Designer's first three calls (stage 1, planning) did not read it; its read came in stage 2 (RTL), and the Modeller and Verifier read it as soon as stage 2 began. Each later call of a role worked from the files it had already updated.
- **Change made (diffs in `records/run2/`):** `spec.diff` (335 lines), `model.diff` (59), `rtl.diff` (194), `bench.diff` (517). The RTL adds `step` (reset 1, a write of 0 stores 1, bits above 3 ignored) and an 8-bit `wrap_count` (read-only, writes ignored); the model and bench mirror them.
- **Stage-2 gates** ([records/run2/summary.json](records/run2/summary.json), `gates_last`): clarify, planning and RTL creation all passed. Verification: V0, V1, V2 passed; V3, sign-off and hardware were not asked for (`--stop-after 2`) and are false in [records/run2/verif_gates.json](records/run2/verif_gates.json).
- Run 1 ([records/run1_harness_fault/](records/run1_harness_fault/)): a harness fault, not a result. The Python environment lacked the `mcp` package and the repo on the path, so the `fda` MCP server failed and the Clarifier had no tools (0 tool calls over five visits, 1.94 USD estimate spent). Not counted.

## Known gaps and limits

- n = 1 counted run, one design, one change. It shows the roles can and did read the file; it does not show they always will.
- The reads are counted from the tool audit log; whether a role used what it read is judged from the diffs, not from a score. No role text cites the file by name.
- Passing is the agent's own bench and gates. No hidden or independent check of the two registers was run.
- Stage 2 only (`--stop-after 2`): the rebuild, timing, power and board stages were not run. The design came from a run whose own stage 9 failed.
- The Designer reads the attachment only in stage 2, after three planning-stage calls that did not; the Modeller and Verifier read it only once each, and later calls did not re-read it.
- The requirements record in the design lists every requirement as a draft with no human agreement.

## Reproduce

From a checkout at this branch, with a Python environment that has `mcp`, `langgraph` and `langgraph-checkpoint-sqlite`, `PYTHONPATH` set to the checkout, `FDA_PROMPTS_DIR` at the pinned prompts and an access key loaded the way a normal run does it:
`python -m agent resume results/68_agent_docs/20261102-135505-a8f2/t1_dimmer_counter "apply the attached change" --kind spec --attach results/278_attach_live/inputs/t1_step_and_wrap_change.md --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --verif-level V2 --stop-after 2`.
Read counts: the `read_file` lines for `docs/change_inputs/` in the run's `t1_dimmer_counter/build/audit.jsonl` (extracted in `records/scores.json`).
