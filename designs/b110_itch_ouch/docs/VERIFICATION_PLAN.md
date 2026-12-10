# Verification plan: b110_itch_ouch

Owner: Verifier
Status: generated, not approved
Version: 98fae006218a

Every number, ID, hash and status below is filled by code from the design's records; the model writes only the prose blocks. A change to a record or to a prose block makes a new version, and an approval applies to one version only.

## Summary

<!-- filled:summary -->
- 17 requirements and 18 test items in the plan for `b110_itch_ouch`; 20 rows in the map.
- State of the rows: fail 1, pass 3, stale 16.
- Who wrote the evidence: independent bench 11, not recorded 9.
- Mutation targets: 91.
- Roll-up label: not verified: 1 of 17 requirements fail.
<!-- /filled:summary -->

## Strategy

<!-- prose:strategy -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:strategy -->

## Requirement to test map

<!-- filled:map -->
| Requirement | Test | Method | Written by | State |
|---|---|---|---|---|
| B110-F-ORDER-BYTES | V-UVM-ORDERS | uvm_test | independent bench | stale |
| B110-F-ORDER-BYTES | V-UVM-SVA | assertion | independent bench | stale |
| B110-F-MOLD | V-UVM-MOLD | uvm_test | independent bench | stale |
| B110-F-BOOK | V-UVM-BOOK | uvm_test | independent bench | stale |
| B110-F-RISK | V-UVM-RISK | uvm_test | independent bench | stale |
| B110-F-UDP | V-UVM-UDP | uvm_test | independent bench | stale |
| B110-S-STRICT | V-UVM-STRICT | uvm_test | independent bench | stale |
| B110-S-STRICT | V-UVM-SVA | assertion | independent bench | stale |
| B110-F-SEQ-POISON | V-UVM-SEQ | uvm_test | independent bench | stale |
| B110-V-COVERAGE | V-UVM-COV | coverage_bin | independent bench | stale |
| B110-V-MUTATION | V-UVM-MUT | sim_measurement | independent bench | fail |
| B110-S-QTY | V-FORMAL-BOOK-QTY | formal | not recorded | stale |
| B110-S-QTY | V-SIM-QTY | sim_test | not recorded | stale |
| B110-S-BANDREF | V-SIM-BANDREF | sim_test | not recorded | stale |
| B110-F-HOLDOFF | V-SIM-BANDREF | sim_test | not recorded | stale |
| B110-F-NOTIONAL | V-SIM-NOTIONAL | sim_test | not recorded | stale |
| B110-S-LIMITS-ATOMIC | V-XSIM-LIMITS | sim_measurement | not recorded | stale |
| B110-F-PARSE-INPLACE | V-SIM-PARSE-INPLACE | sim_test | not recorded | pass |
| B110-F-REJECT-BITS | V-SIM-REJECT-BITS | sim_test | not recorded | pass |
| B110-F-FEED-ARB | V-SIM-FEED-ARB | sim_test | not recorded | pass |
<!-- /filled:map -->

## Checkers, formal jobs, coverage and mutation targets

<!-- filled:checks -->
| Kind | What | File | SHA-256 |
|---|---|---|---|
| mutation targets | 91 seeded faults in verif/mutants.yaml (classes: condition 58, constant 23, operator 10) | verif/mutants.yaml | 8502985b6cf5099b |
| formal job or proof file | book.rigour.yaml | verif/formal/book.rigour.yaml | 4d0a015b0bf8c7ca |
| formal job or proof file | book.sby | verif/formal/book.sby | 417f81a58b2d6396 |
| formal job or proof file | book_bind.sv | verif/formal/book_bind.sv | 11a6a9c10e61860b |
| formal job or proof file | book_props.sv | verif/formal/book_props.sv | 3845043d32762d10 |
| formal job or proof file | run_book_formal.py | verif/formal/run_book_formal.py | cdbe36627e46f009 |
<!-- /filled:checks -->

## Verification profile and floors

<!-- filled:profile -->
- Level in the gate record: not recorded.
- Label of the roll-up: not verified: 1 of 17 requirements fail.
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
| evidence | 17 of 17 requirements are not in state verified: B110-F-ORDER-BYTES (stale), B110-F-MOLD (stale), B110-F-BOOK (stale), B110-F-RISK (stale), B110-F-UDP (stale), B110-S-STRICT (stale), B110-F-SEQ-POISON (stale), B110-V-COVERAGE (stale), B110-V-MUTATION (fail), B110-S-QTY (stale), B110-S-BANDREF (stale |
| agreement | 0 agreed by a human, 0 agreed by delegation, 17 draft, 0 marked agreed without a record |
| method_mix | not yet measured: the required method mix per requirement kind is brief 143a; the collector does not supply it yet |
| mutation | not yet measured: the mutation score and floor are brief 143b; the collector does not supply them yet |
| formal_rigour | not yet measured: the vacuity, assumption and depth checks are brief 143c; the collector does not supply them yet |
| fresh | 14 items are stale (a file they are about changed after the evidence was recorded) |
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
<!-- /filled:limits -->

## What the plan does not cover

<!-- prose:residual -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:residual -->

## Records

<!-- filled:records -->
| File | SHA-256 | What it is |
|---|---|---|
| verif/testplan.yaml | 65bfff7784e60136 | the test plan |
| verified.json | f28e9885a523b64c | the evidence roll-up |
| verif/mutants.yaml | 8502985b6cf5099b | the mutation targets |
| flow/verif_floors.yaml | b90d72050cdfbd4f | the V3 floors |
<!-- /filled:records -->
