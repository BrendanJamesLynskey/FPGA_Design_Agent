# Brief 356 C: the grader must not fail a design for a file clash

A design from the December success-rate runs (`t2_qspi_sfdp`) was recorded as failed with no test run. It carries its own simulation stand-in for the `STARTUPE2`
primitive, as the flow asks, and the benchmark's bench supplies one too. Icarus refuses two modules of one name, so nothing was built. On a copy of the design with its
stand-in taken out, 5 of 5 hidden tests pass.

When both define a module, the grader's is now compiled and the design's is left out of a copy of its file; the rest of that file is still compiled, and the result names
the module. The result also says `passed`, `failed` or `not graded`. The rule and the table of cases are in [benchmark/README.md](../../../benchmark/README.md), the dated
amendment in [benchmark/AMENDMENTS.md](../../../benchmark/AMENDMENTS.md).

## What was checked

* The December design, on a copy, through the changed grader: 5 of 5 hidden tests, with `STARTUPE2` named as replaced ([after.json](after.json); [before.json](before.json)
  is the same copy through the old grader).
* Two stand-ins written to cheat, each in a broken design: one hides that the design never drives the flash clock, one forces the expected flash ID into a register the
  design never loads. Both designs fail. With the design's stand-in compiled in place of the grader's, both pass, so the check has something to catch.
* A design with a syntax error, one without the top module and one without a port are still `failed`; a clash the reader cannot see (a module named through a macro), a
  primitive with no model and a simulation that ends with no result are `not graded`.
* [kept_designs.json](kept_designs.json), made by [kept_designs.py](kept_designs.py): of 20 kept benchmark designs, 1 defines a module the grader supplies. Files were read,
  nothing was graded again.
* [expect.yaml](expect.yaml) and [replay.log](replay.log): the expect file (no verdict change), written before the gate replay, and the replay: 0 changed.

## Reproduce

```
python -m pytest benchmark/tests/test_356c_grader_clash.py benchmark/tests/test_356c_grader_clash_rtl.py benchmark/tests/test_shell_freeze.py
python benchmark/tools/freeze.py verify && python benchmark/course/tools/freeze.py verify
python -m flow.gate_replay --expect results/356_three_causes/c/expect.yaml
```

The simulator tests need Icarus Verilog 12 on the PATH; they skip without it.

## Known gaps and limits

* The December scores stand and are not rescored. The change comes from one run.
* Only modules the grader supplies are replaced. A stand-in for a primitive it does not supply (`xpm_cdc_*`, for example) is still the design's own, so a false one could
  still help a design.
* A module defined through a macro or an included file is not recognised. Icarus then refuses the build and the result is `not graded`; it is never a pass.
* With a module of the test shell replaced, the hidden tests run on the shell's version. The design as written would clash in Vivado; the result names the module, and the
  agent's own flow is what stops it.
* The gate replay exits 2: one kept run folder (333a2_p2_bram_rom_r1) was changed after it was recorded, so it is not replayed. This was so before this change.
* The two manifests in the private repository still hold the old digests of the two shared grader files until the owner re-records them.
