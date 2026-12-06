# Verification plan: div_nr

Owner: Verifier
Status: generated, not approved
Version: c4214202fa3b

Every number, ID, hash and status below is filled by code from the design's records; the model writes only the prose blocks. A change to a record or to a prose block makes a new version, and an approval applies to one version only.

## Summary

<!-- filled:summary -->
- 9 requirements and 13 test items in the plan for `div_nr`; 13 rows in the map.
- State of the rows: bounded 1, pass 10, unapproved 2.
- Who wrote the evidence: not recorded 13.
- Mutation targets: 16.
- Roll-up label: verified except: 8 of 9 requirements without passing evidence; 9 of 9 requirements not agreed; required method mix not yet measured; mutation floor not yet measured; formal rigour not yet measured; fresh re-run not yet measured.
<!-- /filled:summary -->

## Strategy

<!-- prose:strategy -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:strategy -->

## Requirement to test map

<!-- filled:map -->
| Requirement | Test | Method | Written by | State |
|---|---|---|---|---|
| DIVNR-F-MODEL | V-DIVNR-MODEL | sim_test | not recorded | pass |
| DIVNR-F-RTL-EXH | V-DIVNR-RTL-EXH | sim_test | not recorded | pass |
| DIVNR-F-RTL-RAND | V-DIVNR-RTL-RAND | sim_test | not recorded | pass |
| DIVNR-F-LAT | V-DIVNR-LAT | sim_test | not recorded | pass |
| DIVNR-F-LINT | V-DIVNR-LINT | sim_test | not recorded | pass |
| DIVNR-F-MUTANT | V-DIVNR-MUTANT-RUN | sim_test | not recorded | pass |
| DIVNR-F-MUTANT | V-DIVNR-MUTANT-SCORE | sim_measurement | not recorded | pass |
| DIVNR-F-FORMAL-BOUND | V-DIVNR-FORMAL-BOUND-RUN | sim_test | not recorded | pass |
| DIVNR-F-FORMAL-BOUND | V-DIVNR-FORMAL-BOUND | formal | not recorded | pass |
| DIVNR-F-FORMAL-BOUND | V-DIVNR-FORMAL-FAULTS | formal | not recorded | bounded |
| DIVNR-F-LEAN-GS | V-LEAN-DIVNR-GS-RATIO-INVARIANT | formal_lean | not recorded | unapproved |
| DIVNR-F-LEAN-GS | V-LEAN-DIVNR-GS-DENOMINATOR-RESIDUAL | formal_lean | not recorded | unapproved |
| DIVNR-F-BUILD | V-DIVNR-BUILD | sim_test | not recorded | pass |
<!-- /filled:map -->

## Checkers, formal jobs, coverage and mutation targets

<!-- filled:checks -->
| Kind | What | File | SHA-256 |
|---|---|---|---|
| mutation targets | 16 seeded faults in verif/mutants.yaml (classes: unclassed 16) | verif/mutants.yaml | 39574d1ecac4cd99 |
<!-- /filled:checks -->

## Verification profile and floors

<!-- filled:profile -->
- Level in the gate record: not recorded.
- Label of the roll-up: verified except: 8 of 9 requirements without passing evidence; 9 of 9 requirements not agreed; required method mix not yet measured; mutation floor not yet measured; formal rigour not yet measured; fresh re-run not yet measured.
- Floor cover_properties_pct: 100.
- Floor functional_bins_pct: 100.
- Floor line_pct: 90.
- Floor mutation_min_evaluated: 10.
- Floor mutation_score_pct: 70.
- Floor seeds_min: 3.
- Floor toggle_pct: 75.
<!-- /filled:profile -->

## Exit criteria

<!-- filled:exit -->
| Criterion | State |
|---|---|
| evidence | 8 of 9 requirements are not in state verified: DIVNR-F-MODEL (partially_verified), DIVNR-F-RTL-EXH (partially_verified), DIVNR-F-RTL-RAND (partially_verified), DIVNR-F-LAT (partially_verified), DIVNR-F-LINT (partially_verified), DIVNR-F-MUTANT (partially_verified), DIVNR-F-LEAN-GS (unapproved), DIVN |
| agreement | 0 agreed by a human, 0 agreed by delegation, 9 draft, 0 marked agreed without a record |
| method_mix | not yet measured: the required method mix per requirement kind is brief 143a; the collector does not supply it yet |
| mutation | not yet measured: the mutation score and floor are brief 143b; the collector does not supply them yet |
| formal_rigour | not yet measured: the vacuity, assumption and depth checks are brief 143c; the collector does not supply them yet |
| fresh | no item is stale by its pins; the nightly fresh re-run comparison is brief 143d and not yet measured |
<!-- /filled:exit -->

## Limits of the evidence

<!-- filled:limits -->
- Verified never means interoperability with a device the design talks to unless a board measurement against that device is listed in the record; a design that checks its own output against its own model accepts its own symmetric mistakes.
- Verified never means timing beyond the stated corner: a post-route timing result is for the part, speed grade, clock and tool version in its evidence file, not for other corners, temperatures or devices.
- Verified never means beyond the widths and depths checked: a simulation covers the vectors it ran, a bounded formal result covers the stated depth only, and a per-width proof covers the widths it names; only a Lean proof marked all widths covers every width, and only for its model.
- Verified never means the requirement is the right one: the text of a requirement is the human's to validate (or the planner's, where the record says delegated), and a record shows that checks exist and pass, not that nothing was left out.
- Verified never means a hardware or board result unless a board measurement item is listed; a simulation is not the board.
- Verified is about the files in the manifest at the hashes given. A change to any of them makes the record out of date (the CI check fails), and the evidence stale until it is re-recorded.
- An agreement or acceptance recorded as delegated is the planner's decision on the owner's delegation, not a human sign-off; the record counts it apart.
- 1 formal items are bounded model checks; each holds to its stated depth only: V-DIVNR-FORMAL-FAULTS.
<!-- /filled:limits -->

## What the plan does not cover

<!-- prose:residual -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:residual -->

## Records

<!-- filled:records -->
| File | SHA-256 | What it is |
|---|---|---|
| verif/testplan.yaml | 82f5d9f4faf60b4e | the test plan |
| verified.json | 11f29e591adb5217 | the evidence roll-up |
| verif/mutants.yaml | 39574d1ecac4cd99 | the mutation targets |
| flow/verif_floors.yaml | b90d72050cdfbd4f | the V3 floors |
<!-- /filled:records -->
