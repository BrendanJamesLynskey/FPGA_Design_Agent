# Brief 351: a Quartus back end for MAX 10 on the DE10-Lite, behind the same build entry point and gates.json schema as Vivado

Code, a board file and proof designs: no agent change, no agent run, no model call, no board. How it works and what each gate reads:
[docs/quartus_back_end.md](../../docs/quartus_back_end.md). Code: [flow/quartus/](../../flow/quartus/) (project generator, runner,
report parsers, gates), [flow/vendor.py](../../flow/vendor.py) (which vendor's flow builds a design), the dispatch at the top of
[flow/run_vivado.sh](../../flow/run_vivado.sh). Board file: [boards/de10_lite/](../../boards/de10_lite/). Tests:
[flow/tests/test_351_quartus_project.py](../../flow/tests/test_351_quartus_project.py),
[flow/tests/test_351_quartus_gates.py](../../flow/tests/test_351_quartus_gates.py).

## Result, nulls first

- **No Quartus measurement is published here.** The Quartus Prime licence (section 2.2.8 of the agreement installed with Quartus Prime
  Lite 25.1std) says results of benchmarking or testing the software may not be published or disclosed without Intel's prior written
  permission. The build records (exit codes, wall times, memory peaks, gate outcomes, timing, utilisation, `.sof` hashes) are kept
  outside this repository until that is settled; the report excerpts the tests use are synthetic.
- The proof designs and seeded faults were built locally through `flow/run_vivado.sh`; `test_real_builds_meet_their_expectation`
  checks each local build against its expectation (every proof design passes every gate; each seeded fault fails its named gate) and
  is skipped where the builds are absent.
- The Vivado path is unchanged: the gate replay over the kept run corpus shows 0 changes against the baseline ([gate_replay.txt](gate_replay.txt),
  predicted by [expect.yaml](expect.yaml)). It exits 2 for one reason only: the evidence hash of the run folder `333a2_p2_bram_rom_r1`
  changed after the corpus was made (the caveat briefs 348 and 350 also reported), so that run is not replayed.

## Records

- [expect.yaml](expect.yaml): the replay prediction (no verdict changes), written before the replay.
- [gate_replay.txt](gate_replay.txt): the replay output (148 events, 9 differences from the recorded verdicts, all explained in the
  corpus, 0 against the baseline).
- The Quartus build records are not in this repository (see above).

## Reproduce

From the worktree root, with Quartus Prime Lite 25.1std at `~/altera_lite/25.1std` (or `FDA_QUARTUS_ROOT` set) and a heavy slot held
on the shared PC:

```
for d in de10_t1_dimmer_counter de10_t1_gray_stepper de10_t1_elevator_fsm de10_t1_pattern_sequencer de10_t1_debounce_bank \
         faults/f1_unconstrained_clock faults/f2_impossible_period faults/f3_unassigned_pin; do
  flow/run_vivado.sh flow/quartus/proof/$d          # gates.json, run.json and the .sof in flow/quartus/proof/$d/build/base/
done
.venv/bin/python -m pytest -q flow/tests/test_351_quartus_project.py flow/tests/test_351_quartus_gates.py
.venv/bin/python -m flow.gate_replay --expect results/351_quartus_back_end/expect.yaml
```

`flow/run_vivado.sh flow/quartus/proof/de10_all_pins` writes the pin report that the bank fields of `boards/de10_lite/pins.yaml` were
read from (that design's gates are not expected to pass: its I/O is not constrained for timing).

## Known gaps and limits

- The agent cannot target the DE10-Lite yet: its constraints stage writes XDC, not SDC and Quartus pin assignments (brief 352).
- Nothing was programmed; `quartus_pgm` and the board bring-up are brief 353's.
- Checks with no Quartus counterpart in this flow (methodology, CDC, QoR assessment, DRC/Design Assistant, power) are listed as not
  judged in every gates.json; see the gate table in the doc.
- The RTL's `ASYNC_REG` attribute is not recognised by Quartus, so synchronisers are not marked for Quartus's metastability analysis.
- No output drive strength or slew is assigned from the board file, so the fitter's I/O Assignment Warnings list every output
  (recorded as the warning `io_assignment_incomplete`, not a gate).
- The DE10-Lite stays `documented` in the board catalogue: the `built` label reads Vivado smoke records only.
