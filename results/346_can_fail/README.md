# Brief 346: "can this test fail", a per-requirement mutation check

**Result, nulls first. The check missed every bar set for it, so it was not wired into the customer gate. The gate is unchanged and still lets P03 and P08 through.**

| Bar (fixed before the check was built) | Result | Met |
|---|---|---|
| Planted drops P01 to P10 caught: 10 of 10 | 8 of 10 before, 8 of 10 after: P03 and P08 are not caught in a full run | no |
| False alarms: 0 unexplained `cannot_fail` on the runs without a plant | 13, in 4 of 12 runs | no |
| Undecided at most 10 % of checked requirements | 195 of 451 (43.2 %) | no |

- **P03 is not a dropped requirement as planted.** The plant moved the `# req: REQ-02` tag from `test_init` to `test_unmapped`, but the testplan's `proof` list still
  names `test_init` for REQ-02, and `test_init` does check it. The check answered `can_fail`, which is right, and the gate that passed it in brief 343 was right
  too. My own prediction missed the proof entry. The plant's note that `test_unmapped` never reads the CRC is also wrong. With the proof entry moved as well
  (a change made after the first run, outside the bar) the check answers `cannot_fail` and names the dropped assignment to `crc_q`.
- **P08** is caught when its requirement is the only one asked about (`--only REQ-56`, as the test does). In the run over all of that design's requirements the
  time budget ended first: `undecided`.
- **P11** (a requirement that every decimal point stays dark, on a design with 7-bit digit ports) is `undecided`, "no mutant touches what the requirement names",
  as DESIGN.md said before it was built. Reported separately from the 10.
- Predicted and seen: the expect file predicted `can_fail` for nearly every requirement; 243 of 451 came out so.

## Where the undecided and the false alarms come from

| Cause of `undecided` | Requirements |
|---|---|
| the 600 s budget ended first (slow benches: one seed of the FIR and async-FIFO pilots takes long) | 128 |
| no mutant touches what the requirement names | 45 |
| a missed dropped action whose equivalence was not decided | 19 |
| no kill, and no mutant shown to differ | 3 |

The 13 `cannot_fail` were read after the run. Several look like the match on names picking an action the requirement does not ask about (a requirement that lists
the register port's signals makes every read-mux arm relevant; "a write to MEM_ADDR updates MEM_ADDR" matched the auto-increment). A few may be real weak links
(a stall-counter snapshot that no test linked to the counter requirement notices). None was predicted, so all count against the bar.

## Time

128.7 s to 694.4 s a run (the budget is checked before each mutant, after the unmutated runs, so a run can pass 600 s). Four of the twelve runs passed 10 minutes.

## Records

| File | What |
|---|---|
| [DESIGN.md](DESIGN.md) | the rules, committed before the check; one amendment (how a linked test is run), made before any kept run was measured |
| [expect.yaml](expect.yaml) | predicted verdict per plant and requirement, committed before the check |
| [runs/](runs/) | one record per design: verdict, reason, linked tests, mutant, counts, wall time |
| [summary.json](summary.json) | the totals above |
| [summarise.py](summarise.py) | makes summary.json and the per-run table from the records |

## Reproduce

- `python3 -m pytest -q flow/tests/test_346_can_fail.py` (no simulator); `python3 -m pytest -q flow/tests/test_346_can_fail_rtl.py` (Icarus and cocotb, about five minutes).
- One design: `python3 -m flow.can_fail <design directory> --json out.json` (exit 1 when a requirement is `cannot_fail`, 2 when the bench does not pass).
- The fixture designs: `results/343_customer_gate_letthrough/make_fixtures.py designs <run folder>/runs`. The twelve kept runs are not published, so their records
  can be remade only on the machine that holds them.
- `python3 results/346_can_fail/summarise.py`.

## Known gaps and limits

- Not usable as a gate in this form. It is a command, run by hand.
- The match between a requirement's words and RTL names is crude. Names of two letters (`ID`) are dropped, so "ID reads 0x20930001" is `undecided`.
- One simulator run per linked test and mutant, one at a time; no reuse of a build. This is why the budget ends.
- Each design was measured once; the machine was shared, so wall times carry other load.
- P02 and P09 were not run through the check (their benches fail, which the existing gate reports). P01, P04 to P07 and P10 are caught by the existing gate and the
  check was not run on their planted copies.
- The formal filter ran only on a missed mutant that no test of the bench tells apart.
- No live agent run, no model call, no Vivado, no board. Nothing is claimed about the success rate: brief 354 found that a check of this kind would have caught
  none of the four root causes it traced.
