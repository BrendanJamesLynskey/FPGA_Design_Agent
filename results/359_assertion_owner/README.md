# Brief 359: a failed assertion is not a compile error

Verilator prints a failed assertion at run time as `%Error: <file>:<line>: Assertion failed in <scope>`, followed by `%Error: <path>:<line>: Verilog $stop`.
`agent/graph/repair.py` read any `%Error` as a compile error, so the failure was "certainly" the Designer's: the Verifier, who writes the checkers, got no
repeat hint and neither did the Modeller. A failed run-time assertion is now a behavioural mismatch: the Designer alone on the first visit, the Verifier from
the second equal failure, the Modeller from the third, as for any mismatch. When the assertion's file is under `tests/` or `verif/`, both roles are told the
file, line and scope. A compile error, and a `$stop` with no failed assertion, stay as they were.

## Records

* [capture.py](capture.py): the small neutral design and checkers; it writes [the recorded output](../../agent/tests/fixtures/359_assertion_outputs.json)
  (Verilator 5.055 and Icarus 12.0; machine paths replaced).
* [owners_333.md](owners_333.md): every failed stage-2 visit of the kept success-rate runs, who was asked before and after. No visit changes.
* [replay_expect.yaml](replay_expect.yaml) and [replay.log](replay.log): the gate replay, the expect file written first (no verdict change). The replay shows
  verdicts, not routing to roles.
* Tests: [agent/tests/test_359_assertion_owner.py](../../agent/tests/test_359_assertion_owner.py).

## Can the Verifier pass by deleting or weakening the assertion?

| Edit | Seen by a gate? |
|---|---|
| Assertion deleted, still named in the test plan | yes: V1 `unresolved_references` |
| Assertion deleted from the checker and the test plan, the requirement keeps a test | no |
| Assertion body weakened (for example to `1'b1`) | no: V1 and V2 check names and that nothing failed, not what is asserted |

Mutation score (V3) would fall only if the assertion were the only thing killing some mutants and the score then fell below its threshold; this was not
measured. The traceability record hashes each assertion's first line only, so a change on a later line does not even show as changed evidence, and a changed
hash blocks nothing.

## Known gaps and limits

* This shows who is asked. It does not show that the Verifier then repairs its assertion, which needs a live run. No success rate is claimed.
* Icarus fails a test only on `$fatal`; a failed `assert` without `$fatal`, or `$error`, prints `ERROR:` and the test passes. Unchanged here.
* The failure signature is made from the first failing test's first message line, which for a simulator failure is the wrapper's "the cocotb run failed":
  two different assertions failing in one test count as the same failure. This was so before.

## Reproduce

```
python -m pytest agent/tests/test_359_assertion_owner.py        # recorded output, no simulator; needs the private prompts for the repeat hints
python3 results/359_assertion_owner/capture.py <empty folder>   # re-record the output: Verilator 5.036+, Icarus, cocotb; under a memory cap
python -m flow.gate_replay --expect results/359_assertion_owner/replay_expect.yaml     # on the PC that holds the kept run folders
```

The owner tables were recomputed from the run folders' saved checkpoints, which are not in the repository.
