# Brief 255: pre-registration (written before any run, the Clarifier-alone seed checks included)

Stamped 2026-11-30 23:28 GMT (`date`), executor Sonnet 5.5. Follows `results/254_roles_report_gaps/` (PREREG.md and README.md there) and `results/253_spec_return_live/`.

## Items 1 and 2 (no model; tests)

Item 1: every model call a run makes, by role and stage, is listed in the README with where the gap-report note comes from. The note is built in agent code
(`agent/graph/specreturn.py`), not in the knowledge bank, so item 1 needs no knowledge-bank change. Test: `agent/tests/test_255_gap_note_reach.py` drives `node_work` at stages 0, 1, 2 (fresh and repair, the
self-check repair), 9 and the coverage-loop round with every call caught at `run_subagent`; it must show the note in every call after stage 0 with `--spec-return on` and in none with it off.
Item 2: the Clarifier prompt (knowledge-bank PR, not merged) is told to write ports that only join blocks inside the design as `direction: internal`; offline test on a committed spec; live evidence from the Clarifier-alone runs below.

## Item 3: the live check

Package: p3_crc_engine (`pilots/209/p3_crc_engine`), because it is the committed pilot whose stage-2 path was clean in every earlier run with these arguments (253 seeded run: stage 2 passed on its 3rd visit; 254's post arms S-post and C-post: both done at stage 2, 1.86 and 1.89 USD plan estimate, records in those folders). Its earlier seed (a push one clock after `h_re`) is not reused. The complete document is the one of 253/254 (`pilots/p3_crc_engine_C/spec.md` there = the oracle's hidden document).

What I considered and rejected: the clause "INIT wins over a PUSH4 or PUSH_N in the same clock". The register port has one `h_we`, one `h_addr` and one `h_wdata`, and a write takes effect the clock after `h_we`,
so an INIT and a push cannot be written in the same clock or take effect in the same clock: the corner cannot occur, a role that stayed silent about it would be right, and a test cannot drive it.
(This is also why the boundary probe flags only windows: a coincidence of two bus writes does not exist on this port.)

**Seed X (first choice): the limit of a counter.** Visible spec = the complete document with "and wraps" removed from both counter sentences (`BYTE_COUNT is 32 bits and wraps.` becomes `BYTE_COUNT is 32 bits.`; `it is 32 bits and wraps` becomes `it is 32 bits`).
The complete document (oracle, `--hidden-spec`, and arm C) keeps them. The corner: what BYTE_COUNT and BUSY_CYCLES do after 0xFFFFFFFF (wrap to 0 or hold at the limit), and what an INIT in the clock a counter reaches its limit leaves.
This is a different kind of corner from the 253/254 seed: a value limit, not a window of clocks after a read strobe. A role finds it when it writes a counter, a model of one, or a test of a counter's end.
**Seed Y (fallback, used only if the Clarifier-alone check of X shows the Clarifier asked about or recorded an assumption on counter overflow):** the complete document gains one clause under "Further answers":
"A PUSH_N written in the clock right after a TAIL_LEN write uses the TAIL_LEN value in force before that write." The visible spec lacks it. Corner: which TAIL_LEN a push one clock after the TAIL_LEN write uses; the default of most designs (the new value, because a
write takes effect the clock after `h_we`) is the opposite of the clause, so a silent role builds the wrong thing against the complete document. Arm C keeps the clause.

**Clarifier-alone check (before the arms):** `--stop-after 0` with the arms' arguments, prompts from the knowledge branch `b255-kb`, on the seeded visible spec. The seed is **seen** if the Clarifier's `open_questions` or `assumptions` in spec.yaml name the corner
(counter width/overflow/wrap/saturate for X; TAIL_LEN timing or a push after a TAIL_LEN write for Y). Seen: use the next seed. If both are seen, report that and run the arms on the one the Clarifier mentions least (named in the README). The same Clarifier runs answer item 2:
the spec's `ports:` for the core's bus ports (clk, rst, h_we, h_re, h_addr, h_wdata, h_rdata) is read for `direction: internal` (the count of core bus ports written internal, input or output).

Arms (n = 1 each, one pair, no second pair whatever the first result): **S** the seeded visible spec with `--spec-return on`; **C** the unseeded control, the complete document with `--spec-return on`.
Arguments, binary and prompts: as 254 (`run254.sh`): Claude Code 2.1.321 pinned binary, Sonnet 5.5 medium, simulation only, plan-billed, `--interview off --oracle claude_code --oracle-cc-model claude-sonnet-5-5 --hidden-spec <complete document>
--requirements loose --spec-return on --stop-after 2 --verif-level V2 --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium --board kr260 --review off --docs off --max-usd 12 --budget-scale 3.5`, agent code of this brief's branch,
prompts from `b255-kb` (`FDA_PROMPTS_UNPINNED=1`). Because the agent code now gives the note to stage 1 and the repair calls, and the Clarifier prompt changed, these arms are on **this brief's** configuration; they are not a repeat of 254's post arms.

## Headline questions (yes or no from the run's own files)

1. Did a role write a gap report by itself in arm S (a `GAP_REPORT.yaml` written by a role, not tools, not planted)? 2. Was it about the seed (its `situation` names the counter limit for X, the push after a TAIL_LEN write for Y)? 3. Did the control raise any report?
Reports of a different corner, or ones the checker rejects as covered, are counted and reported separately and are "no" for question 2.

Predictions, registered now: arm S: a report about the seed, probability below one half (254's two post arms raised none; the rule and the writable file are the only changes plus the note reaching more calls); arm C: no report. The Clarifier-alone check of seed X: I expect (about 60 %) it records "wraps at 2^32" or asks, so Y may be needed.
Stop rules: no new run at 22 % weekly usage (shared reading, `usage_check.sh` at the start and every 30 min), all work at 25 %; a run has a 55 min wall; no heavy slot (simulation only).

## Item 4: if a role raises a report

Follow it through the checker's verdict, the pause (`REQUIREMENTS_NEEDED.md`, exit status 3), the oracle's answer (the full document quoted in the README, as 253 did), the amended requirements and `python -m agent resume` to the end, and record the counts (files kept and redone, visits, cost) from the run's own records.

## What cannot be said

n = 1 per arm gives no rate. A report in arm S would show that a role can raise one on this corner with the note on every call, not that the note caused it (the earlier configuration is not rerun on this seed). A silent arm S shows only that this seed on this configuration did not move the roles.

## Amendment 2026-11-30 23:56 GMT (`date`): arms S and C have run; this amendment is written before the run it adds

Result of the pre-registered pair (details in the README): arm S raised one gap report by a role (about a bench check against the 25 MHz clock, not the seed; the checker rejected it as covered) and stopped at stage 2 on a latency report gate;
arm C (the complete document) raised one gap report by a role, about the document's own clause "INIT wins over a PUSH4 or PUSH_N in the same clock", the very clause this pre-registration judged unobservable on a one-write-per-clock port; the checker said gap,
and under `--requirements loose` the oracle answered "not specified" for the clock after INIT, so the role's proposed reading was taken as a derived default and the run completed after a rewind. So item 4's pause and the full-document answer did not occur (loose mode never pauses).
**Added run C2 (post hoc, one run, not part of the n = 1 pair):** the control again (the complete document), with `--requirements standard` and 253's package waivers file (`results/253_spec_return_live/evidence/package_requirements_waivers.yaml`) so a gap the oracle cannot answer pauses,
to follow a role-raised report through the pause, the answer and `python -m agent resume`. It may raise no report; then it is reported as that. Everything else as the arms. Stop rules as above.
