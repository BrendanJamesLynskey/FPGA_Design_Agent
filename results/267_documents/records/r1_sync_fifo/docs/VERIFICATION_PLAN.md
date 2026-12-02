# Verification plan: r1_sync_fifo

Owner: Verifier
Status: generated, not approved
Version: 8e9c40442613

Every number, ID, hash and status below is filled by code from the design's records; the model writes only the prose blocks. A change to a record or to a prose block makes a new version, and an approval applies to one version only.

## Summary

<!-- filled:summary -->
- 23 requirements and 31 test items in the plan for `r1_sync_fifo`; 31 rows in the map.
- State of the rows: not evaluated 31.
- Who wrote the evidence: not recorded 31.
- Mutation targets: 0.
- Roll-up label: not evaluated.
<!-- /filled:summary -->

## Strategy

<!-- prose:strategy -->
The plan relies mainly on directed and random simulation tests written against the design's requirements. The records list them as simulation tests in one bench for the synchronous FIFO, and each requirement row points to at least one named test. The tests cover fill and drain order, full and empty behaviour, simultaneous read and write at mid level, the almost-full threshold, reset state, random traffic and the clock period. One bound assertion and cover checker file (v_macros.svh) is recorded. If it is bound into the bench, it would add a second, independent view, because it observes the design's signals continuously and does not depend on the checks inside each test. The records do not say how that checker is used, or which properties it contains. No formal, lint or mutation evidence is recorded. The mutation count is zero, so there is no measure of whether the tests would catch a faulty design. The profile also names coverage floors for lines, toggles, functional bins, cover properties, seeds and mutation score. These are targets only. No result against them is recorded. Every test row currently shows the state 'not evaluated', and the author of each test is 'not recorded'. So the plan is a map from requirements to tests. It is not yet evidence that anything passes.
<!-- /prose:strategy -->

## Requirement to test map

<!-- filled:map -->
| Requirement | Test | Method | Written by | State |
|---|---|---|---|---|
| REQ-01 | REQ-01:bench_sync_fifo.test_fill_drain_order | sim_test | not recorded | not evaluated |
| REQ-01 | REQ-01:bench_sync_fifo.test_random_traffic | sim_test | not recorded | not evaluated |
| REQ-22 | REQ-22:bench_sync_fifo.test_fill_drain_order | sim_test | not recorded | not evaluated |
| REQ-22 | REQ-22:bench_sync_fifo.test_reset_state | sim_test | not recorded | not evaluated |
| REQ-02 | REQ-02:bench_sync_fifo.test_full_behaviour | sim_test | not recorded | not evaluated |
| REQ-23 | REQ-23:bench_sync_fifo.test_full_behaviour | sim_test | not recorded | not evaluated |
| REQ-03 | REQ-03:bench_sync_fifo.test_fill_drain_order | sim_test | not recorded | not evaluated |
| REQ-04 | REQ-04:bench_sync_fifo.test_empty_behaviour | sim_test | not recorded | not evaluated |
| REQ-05 | REQ-05:bench_sync_fifo.test_fill_drain_order | sim_test | not recorded | not evaluated |
| REQ-05 | REQ-05:bench_sync_fifo.test_simultaneous_mid | sim_test | not recorded | not evaluated |
| REQ-06 | REQ-06:bench_sync_fifo.test_fill_drain_order | sim_test | not recorded | not evaluated |
| REQ-06 | REQ-06:bench_sync_fifo.test_simultaneous_mid | sim_test | not recorded | not evaluated |
| REQ-07 | REQ-07:bench_sync_fifo.test_empty_behaviour | sim_test | not recorded | not evaluated |
| REQ-17 | REQ-17:bench_sync_fifo.test_empty_behaviour | sim_test | not recorded | not evaluated |
| REQ-08 | REQ-08:bench_sync_fifo.test_simultaneous_mid | sim_test | not recorded | not evaluated |
| REQ-09 | REQ-09:bench_sync_fifo.test_full_behaviour | sim_test | not recorded | not evaluated |
| REQ-10 | REQ-10:bench_sync_fifo.test_fill_drain_order | sim_test | not recorded | not evaluated |
| REQ-10 | REQ-10:bench_sync_fifo.test_almost_full_threshold | sim_test | not recorded | not evaluated |
| REQ-11 | REQ-11:bench_sync_fifo.test_fill_drain_order | sim_test | not recorded | not evaluated |
| REQ-12 | REQ-12:bench_sync_fifo.test_almost_full_threshold | sim_test | not recorded | not evaluated |
| REQ-13 | REQ-13:bench_sync_fifo.test_reset_state | sim_test | not recorded | not evaluated |
| REQ-18 | REQ-18:bench_sync_fifo.test_reset_state | sim_test | not recorded | not evaluated |
| REQ-19 | REQ-19:bench_sync_fifo.test_reset_state | sim_test | not recorded | not evaluated |
| REQ-20 | REQ-20:bench_sync_fifo.test_reset_state | sim_test | not recorded | not evaluated |
| REQ-14 | REQ-14:bench_sync_fifo.test_reset_state | sim_test | not recorded | not evaluated |
| REQ-14 | REQ-14:bench_sync_fifo.test_empty_behaviour | sim_test | not recorded | not evaluated |
| REQ-15 | REQ-15:bench_sync_fifo.test_full_behaviour | sim_test | not recorded | not evaluated |
| REQ-15 | REQ-15:bench_sync_fifo.test_random_traffic | sim_test | not recorded | not evaluated |
| REQ-21 | REQ-21:bench_sync_fifo.test_empty_behaviour | sim_test | not recorded | not evaluated |
| REQ-21 | REQ-21:bench_sync_fifo.test_random_traffic | sim_test | not recorded | not evaluated |
| REQ-16 | REQ-16:bench_sync_fifo.test_clock_period_10ns | sim_test | not recorded | not evaluated |
<!-- /filled:map -->

## Checkers, formal jobs, coverage and mutation targets

<!-- filled:checks -->
| Kind | What | File | SHA-256 |
|---|---|---|---|
| bound assertion or cover checker (SVA) | v_macros.svh | verif/checkers/v_macros.svh | 013c1a5444e3dbd0 |
<!-- /filled:checks -->

## Verification profile and floors

<!-- filled:profile -->
- Level in the gate record: not recorded.
- Label of the roll-up: not evaluated.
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
No exit criteria are recorded (no roll-up).
<!-- /filled:exit -->

## Limits of the evidence

<!-- filled:limits -->
No limits are recorded.
<!-- /filled:limits -->

## What the plan does not cover

<!-- prose:residual -->
Because no test has been evaluated, the plan cannot yet show that any requirement is met. Even after a full pass, the result would only show that the listed tests passed against the stated requirements. It would not show that the requirements are complete, or that the bench's expected values are correct. The records show no mutation analysis, so they give no evidence that the tests would detect a fault. They also record no coverage results against the profile floors, and no multi-seed runs. The records show only simulation tests plus one assertion checker file. Nothing records formal proof, gate-level or post-implementation simulation, timing closure, or hardware testing. The clock-period test is a simulation check and does not show timing on a device. Most requirements are linked to only one or two tests, so behaviour outside those scenarios is untested as far as the records show. The profile has no verification level or label set, and the exit and limits lists are empty. The records therefore state no closure criteria and no known limitations. Approval of this plan, and any conclusion that the design is verified, remain for the user to decide.
<!-- /prose:residual -->

## Records

<!-- filled:records -->
| File | SHA-256 | What it is |
|---|---|---|
| verif/testplan.yaml | dca1798a365d79f2 | the test plan |
| flow/verif_floors.yaml | b90d72050cdfbd4f | the V3 floors |
<!-- /filled:records -->
