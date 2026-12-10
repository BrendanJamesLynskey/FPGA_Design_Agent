# Requirements: div_nr

Owner: Requirements agent, with the user
Status: generated, not approved
Version: 9e09d7245f63

Every number, ID, hash and status below is filled by code from the design's records; the model writes only the prose blocks. A change to a record or to a prose block makes a new version, and an approval applies to one version only.

## Summary

<!-- filled:summary -->
- 9 requirements for `div_nr`, read from verif/testplan.yaml: SHALL 9.
- Verification methods (T test, A analysis, I inspection, D demonstration): A 2, T 8.
- Evidence state: partially_verified 7, unapproved 1, verified 1.
- EARS pattern (advisory, `flow/req_style.py`): ubiquitous 9. Acceptance criterion stated: 0 of 9.
- Agreed by a human: 0 of 9. With a rationale: 9 of 9.
- Roll-up label: verified except: 8 of 9 requirements without passing evidence; 9 of 9 requirements not agreed; required method mix not yet measured; mutation floor not yet measured; formal rigour not yet measured; fresh re-run not yet measured.
<!-- /filled:summary -->

## Overview

<!-- prose:overview -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:overview -->

## Requirements

<!-- filled:requirements -->
| ID | Modal | Requirement | EARS | Acceptance | Method | Evidence | Status | Origin |
|---|---|---|---|---|---|---|---|---|
| DIVNR-F-MODEL | SHALL | For the reciprocal-multiply divider: both variants' error (exact quotient minus result, in units of the last place, by exact rational arithmetic) is within the spec's bound over every normalised pair at W = 8 (A = 2 to 6, IT = 1 to 3), W = 9 (A = 3 to 5, IT = 1 to 3) and W = 10 (A = 4, IT = 2), and over 15000 sampled pairs at ten (W, A, IT) points to W = 32; the Newton variant never exceeds the exact quotient; the residual and the iterates never overflow their widths (asserted at every step). | ubiquitous | not stated | T | V-DIVNR-MODEL | partially_verified | written in verif/testplan.yaml (arith/div_nr/spec.md#the-function) |
| DIVNR-F-RTL-EXH | SHALL | Simulation (Icarus 14) of both variants against the model: every pair of normalised operands at W = 8 (A = 2 to 6, IT = 1 to 3) and W = 9 (A = 4, IT = 2), with input gaps; value, order and latency checked. | ubiquitous | not stated | T | V-DIVNR-RTL-EXH | partially_verified | written in verif/testplan.yaml (arith/div_nr/spec.md#the-function) |
| DIVNR-F-RTL-RAND | SHALL | Simulation of both variants against the model with 4000 random and extreme pairs at W = 12, 16, 20, 24 and 32. | ubiquitous | not stated | T | V-DIVNR-RTL-RAND | partially_verified | written in verif/testplan.yaml (arith/div_nr/spec.md#the-function) |
| DIVNR-F-LAT | SHALL | The measured latency equals the spec (2 + 4 * IT for newton, 2 + 2 * IT for goldschmidt) for IT = 1 to 4 at W = 8, one result per clock with back-to-back inputs. | ubiquitous | not stated | T | V-DIVNR-LAT | partially_verified | written in verif/testplan.yaml (arith/div_nr/spec.md#the-function) |
| DIVNR-F-LINT | SHALL | Verilator -Wall --lint-only reports nothing for either variant at W = 8, 10, 16, 24 and 32 (IT = 1 to 3). | ubiquitous | not stated | T | V-DIVNR-LINT | partially_verified | written in verif/testplan.yaml (arith/div_nr/spec.md#the-function) |
| DIVNR-F-MUTANT | SHALL | Each of 16 seeded faults (one text change in the RTL, verif/mutants.yaml) makes the bench fail: killed/total = 16/16. | ubiquitous | not stated | T | V-DIVNR-MUTANT-RUN, V-DIVNR-MUTANT-SCORE | partially_verified | written in verif/testplan.yaml (arith/div_nr/spec.md#the-function) |
| DIVNR-F-FORMAL-BOUND | SHALL | SymbiYosys with the slang front end: each variant's result q satisfies the error characterisation (two products, no shared code with the RTL) for all input sequences from reset, proved by k-induction at an induction depth above the latency (the datapath is a feed-forward pipeline): 6 jobs (newton and goldschmidt at W = 8 for three (A, IT) points each). 7 faults or an over-tight bound make the proof fail (bounded model checking), which shows the harness is not vacuous. Not proved for other widths. | ubiquitous | not stated | A, T | V-DIVNR-FORMAL-BOUND-RUN, V-DIVNR-FORMAL-BOUND, V-DIVNR-FORMAL-FAULTS | verified | written in verif/testplan.yaml (arith/div_nr/spec.md#the-function) |
| DIVNR-F-LEAN-GS | SHALL | For all integers: multiplying numerator and denominator by the same factor keeps n*b = d*a (so the numerator is the quotient when the denominator reaches 1.0), and the denominator update d(2S - d) has S*S - d*(2S - d) = (S - d)**2, hence never exceeds 1.0 once d <= S. Proved in Lean, statements not approved; the truncations of the RTL and the seed table's accuracy are not in Lean (they are measured and proved at fixed widths by SymbiYosys). | ubiquitous | not stated | A | V-LEAN-DIVNR-GS-RATIO-INVARIANT, V-LEAN-DIVNR-GS-DENOMINATOR-RESIDUAL | unapproved | written in verif/testplan.yaml (arith/div_nr/spec.md#verification-everything-before-vivado) |
| DIVNR-F-BUILD | SHALL | For every variant of the reciprocal-multiply divider there is a build.yaml and an out-of-context clock constraint for xc7a100t and xck26, current against arith/tools/gen_build.py, consistent with the RTL (top, parameters, sources), with the expected primitive use evaluated for each point; the out-of-context wrapper lints clean and is functionally exact for every variant; the packaged verification harness (harness/run.py) passes on the library instance with every coverage bin hit. No Vivado run has been made: this requirement is about preparation, not about area, Fmax or power. | ubiquitous | not stated | T | V-DIVNR-BUILD | partially_verified | written in verif/testplan.yaml (arith/div_nr/spec.md#prepared-for-vivado-not-run) |
<!-- /filled:requirements -->

## Rationale

<!-- filled:rationale -->
| ID | Why it is a requirement |
|---|---|
| DIVNR-F-MODEL | The reciprocal-multiply divider is approximate, so the model has to show that both variants stay within the stated error bound. The RTL and proofs are judged against the model, so the bound is checked on it first. |
| DIVNR-F-RTL-EXH | At small widths every input can be tried, which leaves no untested corner. Exhaustive agreement with the model at those widths is the strongest simulation evidence available. |
| DIVNR-F-RTL-RAND | Exhaustive testing is impossible at the widths a real design uses. Random and extreme-value inputs at large widths check that the design holds where it will actually be used. |
| DIVNR-F-LAT | A user builds the surrounding pipeline around the stated latency and throughput, so a wrong figure shifts every downstream valid bit or loses operands. The bench checks both against the specification for every variant. |
| DIVNR-F-LINT | Lint warnings in SystemVerilog often mark real problems such as width mismatches or undriven signals, and a clean result keeps later warnings visible. It also keeps the files usable in tool flows that treat warnings as errors. |
| DIVNR-F-MUTANT | A bench that never fails proves nothing. Seeding known faults into the RTL shows that the bench would notice the kinds of mistake a real change could introduce. |
| DIVNR-F-FORMAL-BOUND | The error bound is part of what the user is promised. Proving it for all input sequences, with a characterisation that shares no code with the RTL, backs the promise beyond the inputs that were simulated. |
| DIVNR-F-LEAN-GS | The Goldschmidt iteration is only useful if it keeps the quotient intact and converges without overshooting 1.0. Proving these facts for all integers checks the algebra behind the design, apart from the RTL's truncations. |
| DIVNR-F-BUILD | Out-of-context Vivado build descriptions for Artix-7 and K26 let the block be synthesised and placed for both parts the library targets, and keep the stated primitive use checkable against the RTL. Preparing them before any run avoids tuning expectations to the result. |
<!-- /filled:rationale -->

## Defaults and confirmations

<!-- filled:defaults -->
No resolved questions are recorded.
<!-- /filled:defaults -->

## Interface contract

<!-- filled:interface -->
| Item | Contract |
|---|---|
| clock | clk (rising edge) |
| reset | rst (synchronous, active high; clears only the valid pipeline, not the data path) |
| in | {"in_data": "{a, b}, 2*W bits, both unsigned and normalised (MSB set): a / b is in (1/2, 2)", "in_ready": "constant 1 (a free-running pipeline)", "in_valid": 1} |
| out | {"out_data": "q, W bits, unsigned: approximately a * 2**(W-1) / b (W - 1 fractional bits); meaningful only while out_valid is high", "out_valid": 1} |
| handshake | valid only: a new pair may be applied on every clock; out_valid is in_valid delayed by the latency; there is no stall, enable or back-pressure |
<!-- /filled:interface -->

## Change record

<!-- filled:changes -->
No change after a spec return is recorded.
<!-- /filled:changes -->

## Assumptions and open questions

<!-- prose:assumptions -->
Not written: no model call was made for this block, or its reply was refused.
<!-- /prose:assumptions -->

## Records

<!-- filled:records -->
| File | SHA-256 | What it is |
|---|---|---|
| spec.yaml | 7cc00e95e4218e45 | the requirements |
| verif/testplan.yaml | 82f5d9f4faf60b4e | the test plan |
| verified.json | 11f29e591adb5217 | the evidence roll-up |
<!-- /filled:records -->
