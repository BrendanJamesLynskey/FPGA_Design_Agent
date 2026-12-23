# Brief 337B1: a grader that owns the build, and a flow path for soft-processor designs

No agent or model was run and no board was used. The design is the 337A reference
([pilots/337/mbv_console/ref](../../pilots/337/mbv_console/ref)); the new `build.yaml` keys are in [docs/softcpu.md](../../docs/softcpu.md).

## Known gaps and limits

* Only the reference's parameter values have been synthesised. Other values are checked for range only.
* The gate records that `updatemem` ran; it does not read the program back out of the bitstream.
* Nothing ran on a board. The netlist simulation has no delays.
* The new grader's simulation results and the cheating designs' results are still running as this is written.
* The gate replay exits 2: one kept run (`333a2_p2_bram_rom_r1`) has had files rewritten since the manifest was made
  (21 December, before this work). The replay's verdicts changed against its baseline: 0. The two real-corpus tests of
  `flow/tests/test_342_gate_replay.py` fail on the base commit for the same reason.

## Records

| File | What |
|---|---|
| [build_reference.json](build_reference.json) | gates and run record of the reference's build |
| [old_grader_cheats.json](old_grader_cheats.json) | the four cheating designs under the old grader |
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

Running; the table follows.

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

Running; the results follow.

## Gate replay

[Expect file](expect.yaml) (no verdict change predicted) and [output](gate_replay.txt): 148 events, no verdict changed.
