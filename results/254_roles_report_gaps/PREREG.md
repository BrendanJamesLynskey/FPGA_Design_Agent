# Brief 254: pre-registration (written before the probe scan and before any live run)

Stamped 2026-11-30 20:06 GMT (`date`; the file time agrees), executor Sonnet 5.5. Follows `results/253_spec_return_live/` (PREREG.md and README.md there).

## The probe (`flow/boundary_probe.py`), registered before it is run on any committed package

Definition (also at the top of the module): a requirement is a **window** when its text says "within N clocks of X", "N clocks after X" or "the next clock after X", and a
**coincidence** when it says "same clock", "simultaneous", "wins over" and the like. It is **assessed** only when the text names an input port of `spec.yaml` as the
anchor (a coincidence: two input ports). The boundary is **covered** when a test that traces to the requirement drives another single-bit input at clock `t` with
`s <= t <= s + N - 1` of a drive `s` of the anchor (a coincidence: two named inputs in one clock). Otherwise the probe writes a **candidate** gap.
Only p3_crc_engine run 3 (`pilots/209/p3_crc_engine/run3/design`) was run while the probe was written (it flagged REQ-16 and REQ-17); no other package was run.

Predictions, registered now:

1. **The 253 seed.** The 253 seeded design was not kept (its run directory was removed with the worktree), so the probe is run on the new live seeded design of item 4 (arm S)
   and on the committed p3_crc_engine runs 2 and 3. Reading `test_read_hold` of run 3 before the scan: the read is followed by `cyc(dut)` and an assertion, and the first write
   comes at clock +2. The probe should flag the `h_re` window requirement (REQ-16 in run 3) as a candidate. For arm S: flagged if its bench drives no other input in clocks 0 and 1 after
   `h_re`; not flagged if the Verifier added that case (then the case is covered and the probe is silent, which is the right answer).
2. **Committed packages** (all `spec.yaml` of `pilots/209`, `pilots/224`, `pilots/230`; 32 designs). Expected: the "within 2 clocks of h_re" requirement is flagged in at least 28 of 32 (the benches read, wait and assert; none was
   written to drive a write inside the window), and these are **true** candidates of the same kind as the 253 seed, not false positives. Total candidates between 30 and 90. Not
   flagged: requirements with no window or coincidence phrase (value, count, register-reset requirements), and requirements the probe cannot anchor on a port (counted as "not assessed").
3. **False positive** (defined now): a flagged requirement is a false positive when (a) the requirement text names no window or coincidence, or (b) reading the traced tests shows another
   input driven in clocks 0 to N-1 of the anchor (the probe missed it, for example through a helper it could not follow). I read the evidence of every distinct flagged (design, requirement)
   pair from `fp_scan.json`: for the (b) check, the probe prints the first other input after the anchor and its distance. Pre-registered bar: at most 10 % of candidates are false positives.
   A miss in the other direction (a boundary left uncovered that the probe calls covered) is not measured by this scan; the unit tests plant one.

## Live check (item 4), n = 1 per arm, after the probe and the KB rule exist

Both arms: Claude Code 2.1.321 (pinned binary, auto-updates off), Sonnet 5.5 medium, simulation only, plan-billed, 253's arguments (`run253.sh`): `--interview off --oracle claude_code
--oracle-cc-model claude-sonnet-5-5 --hidden-spec <full document> --requirements loose --spec-return on --stop-after 2 --verif-level V2 --harness claude_code --cc-model claude-sonnet-5-5 --cc-effort medium
--board kr260 --review off --docs off --max-usd 12 --budget-scale 3.5`. Prompts: the KB branch `b254-kb` (the rule of item 3) through `FDA_PROMPTS_DIR`, with `FDA_PROMPTS_UNPINNED=1` (the branch's manifest is not the pinned one).

- **Arm S (seeded):** 253's visible spec with the clause removed (`pilots/p3_crc_engine_S1/spec.md`).
- **Arm C (control):** the same package with the clause intact: `spec.md` = the full document (`pilots/p3_crc_engine_C/spec.md`).

Headline questions, answered yes or no from the run's own files:
1. Did a role raise the seeded gap by itself? **Yes** only when a role (not tools, not planted) wrote a `GAP_REPORT.yaml` whose situation names the read-sampling corner (a push or write one
   clock after `h_re`) and the checker's verdict is `gap`. A report about a different corner, or one the checker rejects as covered, is "no" and reported separately.
2. Did the control raise any gap report? Count of reports, and the checker's verdict for each.

Predictions: arm S: no report (n = 1; the 253 change arm raised none, and a rule in the prompt may not be enough: I put the chance of a report below one half). Arm C: no report.
The 253 change arm (same arguments, previous prompts, 0 reports) is the comparison, not a control: it ran on a different pin (b255b24) and a different day.
Stop rules: no new run at 25 % weekly usage, stop everything at 30 % (shared reading), a run has a 55 min wall. No second pair whatever the first result.
The probe is also run on each live design afterwards, as a record (not a gate).

## What cannot be said

n = 1 per arm gives no rate. A report in arm S would show a role can raise one with the rule present, not that the rule caused it (no run with the old prompts in this brief). A silent arm S would not show that
roles cannot find the gap, only that this rule on this corner did not move them. Costs are the plan estimate of the run record.

## Revisions after the first scan (added 20:10 GMT; the text above is unchanged)

The probe was revised three times after the first scan, each time because the scan showed it read too little, and the scan was re-run each time (all four results kept):
`fp_scan_v1_spec_ports.json` (anchors and other inputs from the spec's `ports` only: 4 of 49 window or coincidence requirements assessed; the register-port signals of most
pilots are not in `ports`), `fp_scan_v2_dut_names.json` (adds signals the bench drives as `dut.<name>.value`: 29 assessed), `fp_scan_v3_class_methods.json` (follows the methods of bench
driver classes: no change in counts) and `fp_scan.json` (any handle name, `d.h_re.value`, `self.dut.h_re.value`: 40 assessed). Prediction 2 ("at least 28 of 32") was false for v1 to v3 and
holds only for the final version. The false-positive adjudication was done on the final version.

## Amendment 20:14 GMT (`date`): the role jails refused GAP_REPORT.yaml (found while the first pair of live runs was running)

While the arms above were running (started 20:10, jail unchanged) I read 253's logs for item 1 and found that the Designer of 253's planted runs tried to raise a gap report and was refused:
`logs/b253_plant_p3_crc_engine_S1_r7.log` line 595, "I tried to write `GAP_REPORT.yaml` ... but the tool refused (\"the rtl sub-agent may not write GAP_REPORT.yaml\")". The role jails
(`agent/graph/roles.py`) list no such file for any role, so no role could raise a gap report in any of 229's or 253's runs. The first pair (S1, C1; the prompt rule present, the jail unchanged) is
kept as **arms S-pre and C-pre**: it measures whether a role tries to write the report when told to (the refusal is the evidence) and not whether a report is raised. A fix to the jail (item 1, with a test) comes
next, and a second pair, **S-post and C-post** (same arguments, same prompts, the fixed jail; n = 1 each), is the headline for item 4. Predictions for S-post/C-post as above (S: below one half; C: none).
All four runs are reported; the headline answers come from the post arms. The pre arms add: did any role say it tried or was refused (counted from the run logs).
