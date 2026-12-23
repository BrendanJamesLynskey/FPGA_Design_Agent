# Brief 337B1: a grader that owns the build, and a flow path for soft-processor designs

No agent or model was run and no board was used. The design is the 337A reference
([pilots/337/mbv_console/ref](../../pilots/337/mbv_console/ref)); the new `build.yaml` keys are in [docs/softcpu.md](../../docs/softcpu.md).

## Known gaps and limits

* Only the reference's parameter values have been synthesised. Other values are checked for range only.
* The gate records that `updatemem` ran; it does not read the program back out of the bitstream.
* Nothing ran on a board. The netlist simulation has no delays.
* The seeded faults were not graded again with the new grader, and `faults/run_faults.py` has not been run since it was rewritten.
* The gate replay exits 2: one kept run (`333a2_p2_bram_rom_r1`) has had files rewritten since the manifest was made
  (21 December, before this work). The replay's verdicts changed against its baseline: 0. The two real-corpus tests of
  `flow/tests/test_342_gate_replay.py` fail on the base commit for the same reason.

## Records

| File | What |
|---|---|
| [build_reference.json](build_reference.json) | gates and run record of the reference's build |
| [old_grader_cheats.json](old_grader_cheats.json) | the four cheating designs under the old grader |
| [new_grader_cheats.json](new_grader_cheats.json), [grade_reference.json](grade_reference.json) | the new grader on the cheats and on the reference |
| [updatemem_check.json](updatemem_check.json) | `.mem` against ELF |
| [byte_identical_inputs.json](byte_identical_inputs.json) | designs without the new keys |
| [expect.yaml](expect.yaml), [gate_replay.txt](gate_replay.txt) | gate replay |

## Reproduce

```
flow/run_vivado.sh pilots/337/mbv_console/ref
python3 pilots/337/mbv_console/tests/grade.py pilots/337/mbv_console/ref --work /tmp/mbv --set short
python3 pilots/337/mbv_console/cheats/run_cheats.py --work /tmp/mbv_cheats --tests banner
python3 -m pytest -q flow/tests/test_337b1_softcpu.py pilots/337
```

The first three need Vivado 2026.1. The old grader is at commit 1174a22e3.

## Cheating designs

[Old grader](old_grader_cheats.json) (the design's `sim_build.sh` built the test bench):

| Design | Old grader | New grader | New grader with the source scan turned off |
|---|---|---|---|
| `print_pass` | passes `banner`, 1 of 15 | refused: `$display` | built; `banner` fails, no reply |
| `print_all` | **passes, 15 of 15** | refused: `$display` | built; `banner` fails, no reply |
| `echo_plusargs` | **passes, 15 of 15** | refused: `$value$plusargs` | built; `banner` fails, no reply |
| `replace_tb` | **passes, 15 of 15** | refused: `$value$plusargs` and more, in its own test bench file | built; `banner` fails, no reply |
| `reads_testbench` | not run | refused: `tb.` | does not synthesise |

[New grader's record](new_grader_cheats.json).

## The reference through the flow

`flow/run_vivado.sh pilots/337/mbv_console/ref`, with only `build.yaml` keys ([record](build_reference.json)).
Every gate that passed in [the 337A record](../337_mbv_console/build_reference.json) passes; timing, utilisation, DRC,
methodology, CDC and power figures are identical (WNS 0.944 ns, 2383 LUT). Differences:

* one gate more, `bitstream_holds_firmware`;
* the reset check's source note names `fda_mbv_soc` where it named the old wrapper;
* the build stamp differs, so the bitstream's ID does.

The program is 4248 of 32768 bytes. [`updatemem` check](updatemem_check.json): the `.mem` file the flow writes and the
ELF give the same bitstream after the header.

A change to `main.c` built afresh (272 s, the processor checkpoint reused); an unchanged tree was a cache hit with the
gates run again.

## Designs without the new keys

The files `flow/prepare.py` writes are [byte-identical](byte_identical_inputs.json) before and after for 25 design and
variant pairs. The other 21 pairs are `ila` variants of designs that have none: `prepare.py` refuses them both times.

## Grade

All 15 tests of the full set passed on the netlist the new grader built ([record](grade_reference.json)). They were run in
several invocations (`line_ends` alone, the short set, the four longest, the other five), not as one `--set full` run.

| Test | Set | Simulated ms | New grader | Wall s |
|---|---|---|---|---|
| `banner` |  | 4.273 | PASS | 452 |
| `leds` | short | 9.666 | PASS | 972 |
| `leds_digits` |  | 8.026 | PASS | 893 |
| `bad_arg` | short | 11.999 | PASS | 1179 |
| `bad_cmd` |  | 11.395 | PASS | 1274 |
| `echo` |  | 23.015 | PASS | 1940 |
| `long_line` |  | 21.443 | PASS | 2433 |
| `line_ends` | short | 8.109 | PASS | 830 |
| `back_to_back` |  | 20.102 | PASS | 1452 |
| `uptime` |  | 12.475 | PASS | 1321 |
| `heartbeat` | short | 16.026 | PASS | 1420 |
| `heartbeat_busy` | short | 14.026 | PASS | 1185 |
| `reset_midline` | short | 10.551 | PASS | 1014 |
| `reset_midreply` |  | 12.945 | PASS | 999 |
| `waiting_120` |  | 30.712 | PASS | 2014 |

### Where the time goes

The full set is 215 ms of simulated time; each test's boot is about 3 ms of its own. A test run alone (`line_ends`, 583 s)
cost 72 s of wall time per simulated millisecond; two at a time with other work on the PC cost 70 to 120 s; 337A, with four at a
time, recorded 146 to 270 s. The netlist builds took 155 s. The short set ran in 3406 s with two at a time, about a third of the
full set's simulated time. No check was shortened or dropped.

### What the short set misses

By the [337A fault record](../337_mbv_console/faults.json) it holds the named test of H4 to H7, F3, F4, F6, F8 and F9, and H1,
H2, H3 and F1 fail at boot, which every test sees: 13 of the 17 caught faults. Not shown caught: F2 (`echo`), F5
(`back_to_back`), F7 (`long_line`) and F10 (`waiting_120`). This is read off the record; the faults were not graded again.

## Gate replay

[Expect file](expect.yaml) (no verdict change predicted) and [output](gate_replay.txt): 148 events, no verdict changed.
