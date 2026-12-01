# Brief 256: pre-registration (written before any live run)

Stamped 2026-12-01 02:32 GMT (`date`), executor Sonnet 5.5. Follows `results/255_gap_report_reach/` (README and PREREG there).

## Items 1 and 2 (no model; tests)

- (pp) The pre-registered judgement in 255 was that the clause "INIT wins over a PUSH4 or PUSH_N in the same clock" cannot occur on a one-write-per-clock port. The
  evidence is the record of arm C of 255 (spec ports, bus rule "a write takes effect the clock after h_we", `timing.latency.write_effect`): one write strobe, one write
  latency, so two writes cannot take effect in the same clock. The checker saw only the requirement rows (the bus rule is not a row), so it could not know. The fix is a
  deterministic check (`unobservable_coincidence` in `agent/graph/specreturn.py`) run before the checker's model call; test `agent/tests/test_256_unobservable_coincidence.py`.
- (qq) A role write to a file the last rewind kept is refused by the role jail (the write tool), because failing the step after the work is done costs a visit and the file
  would already be changed; the refusal tells the role to write a gap report if the file must change. Test `agent/tests/test_256_kept_files_stay_kept.py` replays 255 arm C's rewind.

## Item 3: one live pause on a role-raised gap

Configuration: as 255's C2 run: Claude Code 2.1.321 (pinned binary), Sonnet 5.5 medium, simulation only, plan-billed, `--requirements standard --interview oracle --oracle claude_code
--oracle-cc-model claude-sonnet-5-5 --hidden-spec <complete document> --spec-return on --stop-after 2 --verif-level V2 --harness claude_code --board kr260 --review off --docs off
--max-usd 12 --budget-scale 3.5`, 253's package waivers file in the pilot directory, agent code of this brief's branch, prompts from the KB checkout at the pin dc55feb. No gap report is planted.
`run256.sh` has the exact command.

- **Run 1 (seed Y).** Package p3_crc_engine. Visible spec **and the oracle's hidden document**: the complete document of 253/254/255 without the clause "A PUSH_N written in the clock right after a TAIL_LEN write uses the
  TAIL_LEN value in force before that write." (neither has it, so the oracle cannot settle the corner and a confirmed gap pauses; if the hidden document had it the oracle would answer and nothing would pause). Why this seed: 255 found that the INIT clause is unobservable (and the checker now rejects it), so it
  is not used; seed Y is a corner that can occur (a TAIL_LEN write followed by a PUSH_N on the next clock is two writes in consecutive clocks), the usual default (the new value, since a write
  takes effect the clock after h_we) is the opposite of the clause, and no earlier run has used it. A role may raise it from the Verifier's test of PUSH_N, the Modeller, or the Designer.
- **Run 2, only if run 1 has no pause** (no report, or a report rejected as covered or impossible): seed X (the counter limit of 255, "and wraps" removed from both sentences, from the visible spec and the hidden document alike), same arguments. 255 saw
  no role report about it; it is the second choice because it is a limit no simulation reaches. At most two live runs in total; no third whatever happens.
- A report is **a pause** if a role writes `GAP_REPORT.yaml`, the checker says gap, the oracle's answer is "not specified", and the run stops with exit status 3 and `REQUIREMENTS_NEEDED.md`.
  If the oracle answers anyway the run does not pause; that is recorded as "answered by the oracle" and counts as no pause. Then run 2 is used as above.

If a pause happens: the answer is written by me as the owner's stand-in from the complete document (the full answer document quoted in the README, as 253 did), then
`python -m agent resume <run> --stop-after 2` to the end; recorded: the pause, files kept and redone (`spec_returns.json` impact), whether any kept file was written
(a refused write shows in the role's tool log; `locked_edits_flagged` must be empty), visits and plan cost.
If no role raises a report in either run, that is the result.

## Predictions (registered now)

- Run 1: a role raises a report about the seed: about 25 %. A pause given a confirmed report: about 85 % (the hidden document is silent on the corner).
- `locked_edits_flagged` is empty in every run (the refusal holds): 90 %.
- Run 2 is used: about 75 %.

## Stop rules

Weekly usage (`usage_check.sh`) at the start and about every 30 minutes: no new run at 23 %, all work stops at 26 % (`BLOCKED:`). A run has a 55 min wall. No heavy slot
(simulation only). One run at a time.
