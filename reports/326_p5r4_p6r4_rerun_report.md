# Brief 326 report: p5 r4 and p6 r4 run again after 325

Plain headline: **one of the two runs reached the stage 9 programming-approval pause with every gate passing (p5, the async FIFO); the other (p6, the glitch-free clock mux) stopped at stage 3.** Neither stopped on 324's line "rtl: did not run": both passed stage 2, with the RTL-stage record made by the harness (325). p6 stopped on a new cause: the standards rule STD-CLK-01 does not accept the transceiver reference-clock buffer as a clock source, so stage 2 passed only after the agent swapped it for one that may not work on the board, the constraints stage swapped it back, and stage 2 had no visits left.

Interview note: the first live test of fixes 314 to 325 together moved one of two stopped pilots to the end of the flow and moved the other from a gate that never ran to a rule that cannot be satisfied; the lesson is that each fix exposes the next stop.
How to say it: "after the harness started making the elaboration record itself, the async FIFO ran from specification to the pause in an hour; the clock mux stopped later than before, on a standards rule that refuses the only legal reference-clock buffer; n = 1 each."

Executor: Sonnet 5.5, 2026-12-18 (stamps from `date`). Branch `b326-rerun` from main `a93e54bca`. Results: [results/326_p5r4_p6r4_rerun/README.md](../results/326_p5r4_p6r4_rerun/README.md). Pre-registration committed before the first run: `aabfe66d5`, 2026-12-18 10:25:06 UTC (first slot taken 10:25:23).

## Done

- Pre-registered, then ran p5 r4 and p6 r4 one at a time through the Claude Code arm (pinned CLI 2.1.321, subscription login, 310's flags, prompts at the private commit `a9871e5`, manifest hash equal to the agent's pin), each in slot 1 (`peak 6G` declared, posts in `confer_2026-12-07.md` before and after).
- Diagnosed p6's stop from the run summary, the agents' last messages, the trace and `flow/standards_check.py`.
- Wrote the per-stage outcome file for the partner project (`stage_outcomes.json`, fields in the results README) and the approval check below.

| Design | Run | 326 outcome | First failing gate | Refusals | Wall min | Weekly usage | 310 outcome | 324 outcome |
|---|---|---|---|---|---|---|---|---|
| p5_async_fifo | 4 | stage 9 pause, all gates pass | stage 2 visit 1, `simulate` (a bench line refused by the simulator, per the agent) | 0 | 61.0 | 60 to 61 % | stopped, stage 3 limit (15 refusals) | stopped, stage 2 limit |
| p6_glitchfree_mux | 4 | stopped at stage 3; stage 2 had no visits left | stage 2 visit 1, STD-CLK-01 x2 and V3 (per the agent); stop line `reverify_built` at stage 3 | 0 | 62.0 | 61 to 62 % | stopped, stage 2 limit (6 refusals) | stopped, stage 2 limit |

Primary measure: **1 of 2** (310 and 324: 0 of 2 each for these slots). **Fix paths fired:** 325's harness record (both); 322's `clock_pin` and `clock_muxes` declarations (p6; p5 has only port clocks); 319's clock objects in the flow's own bounds (p6: `u_core/u_bufgctrl/O`); refusal waits 0 (nothing refused); 319's skip beside a design clock group not exercised; architecture change request none in both. **Login source:** `apiKeySource: none` on every init event; text calls `oauth_token`; every model call endpoint `claude_code`. **Slots:** slot 1 both times, 10:25 to 11:29 and 11:31 to 12:51 UTC, released by the script's trap; Vivado builds 378 s (p5) and 236 s (p6), scope peaks 4201 and 3738 MiB under `MemoryMax=7G`.

## How it was verified

- Every number comes from `results/326_p5r4_p6r4_rerun/<design>/run4/` (`run_record.json`, `summary.json`, `stage_visits.json`) written by `record_run.py` and `extract_visits.py` from the run directories; the CLI version was checked by `run_one.sh` before each launch; usage was read before and after each run (60, 61, 62 %).
- p5 gates: final `build/base/gates.json` `pass: true`, `gates_last` all nine true, stop "paused: awaiting the owner's approval to program the board (stage 9)"; no bitstream was loaded anywhere (no board; hash in the results README).
- The harness record: the trace has no model `build` call in stage 2 in either run, and the final `gates.json` has `rtl.ran: true`; the `Synth 8-11365` error the p5 agent fixed is in the trace (a `read_file` of `build/base/vivado.log` at stage 2).
- p6's rule cause: `flow/standards_check.py` line 150 (`CLOCK_PRIMS`) and the trace of stage 3 (`write_file`, seq 45, 48, 54).
- Site regeneration, `pytest site/tests`, doccheck strict, `flow/tests/test_105a_constraint_gates.py`, `flow/tests/test_144_verified.py`, lint, the prompt-leak test and CI: see the PR and `progress/326.log`.

## What is illustrative

Two single draws; the model's sampling decides much (p5 r4 needed 4 visits to stage 2, p6 r4 6). The reading of why p6's stage 3 failed is from the last messages and the stop line, not from a failing gate list of that visit. The reading that STD-CLK-01 rejects `IBUFDS_GTE4` because of `CLOCK_PRIMS` is from the code and from the agent's attempts; no test was written.

## Known gaps

- No synthesis-to-bitstream result for p6; no board for either design.
- 314/317 refusal handling and 319's skip path were again not exercised (no Vivado refusal in either run).
- `vivado_scope_peak_gib` in the run records is the 20 s sampler (about 1.2 GiB, wrong); use `vivado_last_build`.
- Failing lines of the earlier stage 2 visits are not in the committed records.

## Gotchas

- A worktree that runs the agent needs the access key copy; copied once, never printed.
- The `.env` copy sits in the worktree (git-ignored) until it is removed.
- The route-exhausted stop names the cause correctly but not the file the later stage changed on purpose; a constraints role that edits RTL back to a safe form is punished by stage 2's frozen snapshot.

## Approval check (read only, no runs)

Where an approval resumes a paused run or lets a held action go ahead, from `agent/graph/run.py`, `flow/architecture.py`, `agent/core/permissions.py`, `agent/graph/specreturn.py` and `flow/waiver_trust.py` on main `a93e54bca`:

| Approval | Where | Tied to a fingerprint of what was shown? | Checked again just before the action? | Reusable? |
|---|---|---|---|---|
| Architecture approval (stage 1 to 2) | `architecture.write_approval`, `run.py` review step at stage 1; `--review off`: automatic (`by: auto`) | Partly: the record holds SHA-256 over `architecture.yaml` and `ARCHITECTURE.md`, computed when the approval is written, not a hash the reviewer was shown; with `--review on`, a change to the files since the agent's snapshot turns "approve" into "edit" | Yes at stage 2: `approval_status` at the start of stage 2 and the `arch_approved` gate compare the hash with the files; not at stages 3 to 9 | Yes: a standing record in the design directory; every stage 2 visit uses it until the files change or stage 1 is reopened (which deletes it) |
| Architecture change (`ARCH_CHANGE_REQUEST.yaml`) | `architecture.take_change_request`, `run.arch_change_step` | The request is not hashed and is not an approval: it sends the run to stage 1; the new approval is a new hash and `_record_change` stores a diff against the kept approved copy | The new approval is checked as above; the diff is not compared with the request text | The request is consumed when taken; at most 3 per run (`ARCH_CHANGE_CAP`) |
| Stage review (`--review on`, Navigator `ask_review`) | `interrupt({"kind": "review"})`, `run.py` ~2886; resume with `python -m agent resume <run> --reply '{...}'` | No: the reply carries `decision`, `by`, `note`, `to`; no hash of the page. Hand edits made during the pause are detected against the snapshot manifest and downgrade the approval to "edit" | Edited files are re-gated; nothing else is re-checked | One answer per visit (the interrupt is answered once); `by` is free text, not authenticated |
| Hardware approval (stage 9 pause) | same interrupt with `hardware: true`; sets `hw_approved` in the run state and, through `hw_authorised`, grants the board actions in the policy | **No**: only a boolean; the pause page shows the build, but the state holds no bitstream hash, and stage 9 runs again after approval, building the bitstream again (`_build(rt, "bitstream")`) | The board tools check the grant at each call (`permissions` decide at dispatch); they do not compare the bitstream with the one shown. Not verified here: whether a changed input could give a different file from the build cache | **Standing for the run**: `hw_approved` stays true and the grant stays in `permissions.json` until a resume with another mode drops it; later stage 9 visits reuse it |
| Permission ask (`permission_entry`) | `interrupt({"kind": "permission"})`, `run.py` ~1128 | No: per action name (for example "program the board"), not per command or file; `by` free text | At each tool call (`permissions` raises `permission-not-granted` for an ungranted ask) | Standing for the run (`granted` dict) |
| Spec-return answer (requirements gap) | `specreturn.handle`, pending gap in `build/requirements` state | Tied to the gap id and its text (the pending question); the answer is validated and an answer that conflicts is refused and asked again; changed requirements are re-frozen as a new version and the files kept are locked by hash | Validation at apply time; files locked by hash after | One answer per gap (`pending` is cleared); at most 3 returns per run |
| Waivers that excuse a finding | `waiver_trust.trusted`, baseline in `build/waiver_baseline.json`, owner's `approved_waivers.yaml` | Yes, in effect: an entry matches by its exact content (`_key` = the entry as sorted JSON); a changed entry no longer matches | At every gate evaluation | Standing; applies to every evaluation of that exact entry |

Recommendations only:
1. **Bind the hardware approval to the artefact.** Store the SHA-256 of the bitstream (and the probe or ILA file) on the review page and in the reply, and have `hw_authorised` and the board tools refuse a different hash. Today a rebuild between the pause and the programming step would be approved by the earlier "yes", and the grant is not consumed.
2. **Make board grants single-use or short-lived.** Consume the programming grant on the first successful programming, and ask again for a new bitstream; the permission grants persist for the whole run.
3. **Record who answered, not a typed name.** `by` in a reply is free text; either sign it (a token the CLI creates) or label it "unauthenticated" in the permissions log.
4. **Hash what the reviewer was shown for the architecture approval.** Write the digest into the review page when it is built and compare it when the reply arrives, rather than hashing the files at the moment the approval is written (the hand-edit check covers most of this).
Not checked: the Navigator's own request path (`agent/graph/requests.py`) beyond the control actions listed in its docstring (pause, stop, abort), which approve nothing.

## Follow-ups for the planner (recommendations only; the agent was not changed)

1. **STD-CLK-01 and `IBUFDS_GTE4`.** Add the GT reference-clock buffers (`IBUFDS_GTE3`, `IBUFDS_GTE4`, and the other families' `IBUFDS_GTE2`) to the clock sources the rule accepts, with a test using p6's own RTL, or give the Architect a declared way (like `clock_gates`) to name a GT reference clock; and say in the failing line what a legal design may use. This is the cause of p6 r4's six stage 2 visits.
2. **Do not let a standards finding buy a hardware-unsafe change.** The p6 agent's last stage 2 message flags that a plain `IBUFDS` may not place; the gate cannot tell. A check that the part's reference pins need a GT buffer (the KB has the family notes) would turn that from a note into a finding.
3. **A later stage that restores a safe RTL form should not be refused on stage 2's budget alone.** The constraints role's change was correct; the router found stage 2 had no visits left. Either give stage 2 one reserved visit for a cause found at stage 3, or let stage 3 own an RTL-restoring change with its own checks.
4. **Turn cap of the constraints stage.** p6's constraints visit used 31 of 30 turns and ended with "I'll build again"; p5's constraints visit used exactly 30 of 30 and passed, so the cap is tight for both designs.
5. **Re-run p6 once 1 and 3 are fixed** (or from p6 r4's state after the rule change), since stages 4 to 9 of the clock mux have still never run in a live agent run.

## Course impact

None (no new measured fact about the device or the flow; the stops and the pass are agent-flow behaviour).
