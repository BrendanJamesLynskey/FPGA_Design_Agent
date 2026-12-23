# Brief 346 design note: "can this test fail"

Written before any code of the check (see git history). It fixes how a customer-linked simulation requirement gets its evidence.

## What is checked

A requirement is checked when it has `from:` (customer-linked), its trace methods include simulation (or a formal proof re-planned to simulation) and at
least one cocotb test verifies it. A customer-linked requirement proved only by hardware, analysis or formal is `not_applicable`. The check needs a bench
that passes on the unmutated RTL; otherwise nothing is checked and the existing simulation gate reports the failure.

## Mutants

One engine, `flow/mutation_blind.py`. Its operator mutants are used unchanged, on the design's RTL files that the bench compiles and that are reachable
from the simulated top level (simulator stubs excluded). One opt-in operator is added to the same module (not to its default set, so seeded samples in
older records do not move): **dropped action**, a clocked assignment `x <= e;` replaced by `x <= x;`. It is the standard statement-deletion mutant: the
design stops doing something it should do. It was chosen after reading the planted faults and their benches, which is stated here so that the plant
result is not read as blind evidence.

## Which mutants count for a requirement

The requirement's **terms** are the words and identifiers in its text, less a fixed list of generic words (write, read, value, register, clock, ...). A
term matches an RTL identifier when it equals the whole name or one `_`-separated part of it (with a few usual abbreviations: count/cnt, error/err,
address/addr, control/ctrl). A register address constant (`A_CRC`) passes its name to the identifiers of its read-mux arm, and a select or strobe net
(`do_init`, `sel_ctrl`) carries the names in its `assign`.

* **Relevant mutants**: mutants whose changed line, or the `if`/`case` conditions around it, names a term.
* **Focus mutants**: dropped-action mutants whose assigned signal names one term and whose enclosing condition names a *different* term ("CRC ... after
  INIT": the CRC register under the INIT condition). Reset conditions are not triggers: registers have initial values, so removing a reset branch changes
  nothing after configuration.

## How a linked test is run against a mutant

The design's own pytest entry runs against a copy of the design, with the mutated file swapped in by `$FDA_MUTANT_ORIG` / `$FDA_MUTANT_DIR` (the
mechanism of `flow/mutate.py`), first seed only. **Each linked test is run alone** (`COCOTB_TEST_FILTER`), cheapest first, stopping at the first failure,
so that state left by an earlier test cannot create a kill. A test that does not pass alone on the unmutated design is judged from a run of the whole bench,
and the record names it. The whole bench is otherwise run on a mutant only to show that the mutant differs from the design.

(Amended before any kept run was measured. The first version ran the whole bench once per mutant and then confirmed a failure alone; one seed of one pilot
bench takes about 35 s, so the budget would have ended after a few mutants.)

## Verdicts

| Verdict | Rule |
|---|---|
| `cannot_fail` | (a) a focus mutant that is shown not equivalent is missed by every linked test; or (b) the linked tests kill none of the relevant mutants, and at least one relevant mutant is shown not equivalent |
| `can_fail` | neither (a) nor (b), and a linked test kills a relevant mutant |
| `undecided` | no mutant touches what the requirement names; or every relevant mutant that could be run is equivalent, timed out or invalid; or the equivalence of a missed focus mutant could not be decided; or the budget ended first |
| `not_applicable` | hardware, analysis or formal only |

**No surviving mutant is never read as `can_fail`.** `can_fail` needs a kill by a linked test.

**Third case (P11: a requirement about a part that the design never drives).** When no mutant touches what the requirement names the verdict is
`undecided`, with that reason. It is not `cannot_fail`: the check does not read the test text, so it cannot show that no test could fail.

## Equivalent mutants

A mutant that any test of the bench kills is not equivalent: the simulation is the proof. Only a mutant that the whole bench misses, and on which a
verdict depends, goes to the formal filter (`flow/mutation_equiv.classify`, as `mutation_score` uses it). `equivalent` mutants are ignored;
`undecided`, `error` or `skipped` (no OSS CAD Suite) can never produce `cannot_fail`. Nothing is judged by hand.

## Budget

At most 120 mutant simulations and 600 s of wall time per design (both are arguments). A mutant run is limited to the larger of 60 s and six times the
unmutated run. Order: focus mutants first, then relevant mutants, those that touch the most requirements still without a kill first; a requirement that
has its kill asks for no more. At the budget the requirements still open are `undecided` with that reason, never `can_fail` or `cannot_fail`.

## The gate (only if every bar in `expect.yaml` is met)

The check writes `build/trace/can_fail.json`, keyed by the hashes of the RTL and tests. The customer gate at stage 9 reads that record: a `cannot_fail`
requirement is a problem, `undecided` is a note.

## What it does not show

A `can_fail` verdict says the linked tests notice some fault on the named signals, not that they check the requirement as written (its values, counts or
corner cases). The term match is on names; a requirement in words that no identifier uses is `undecided`. Brief 354 found that a check of this kind would
have caught none of the four root causes behind three designs that passed the gates and failed the hidden tests, so nothing is claimed about the success rate.
