# Brief 352: the agent's stages on the Quartus back end (DE10-Lite)

Code, tests with synthetic fixtures and documents. How it works, what each gate reads and what a run is not judged on:
[docs/quartus_back_end.md](../../docs/quartus_back_end.md).

- **No Quartus result is published here**, nor how well the agent does on this board: the Quartus Prime licence (section 2.2.8) restricts publishing the
  results of testing the software. The records are kept outside this repository.
- The Vivado path is unchanged: the gate replay over the kept run corpus shows 0 changes against the baseline ([gate_replay.txt](gate_replay.txt), predicted by
  [expect.yaml](expect.yaml), which was written before the replay). It exits 2 for the reason briefs 348, 350 and 351 reported: the evidence of one run folder,
  `333a2_p2_bram_rom_r1`, changed after the corpus was made, so that run is not replayed. The requests a Vivado run sends are identical (the request golden
  is unchanged).

## Records

- [expect.yaml](expect.yaml): the replay prediction, written before the replay.
- [gate_replay.txt](gate_replay.txt): the replay output.
- The Quartus build records and the agent's run records are not in this repository (see above).

## Reproduce

```
.venv/bin/python -m pytest -q agent/tests/test_352_*.py flow/tests/test_352_*.py
.venv/bin/python -m flow.gate_replay --expect results/352_quartus_agent/expect.yaml
```

The tests that read the private prompts are skipped where those are not available.

## Known gaps and limits

- A pass on this board covers fewer checks than a Vivado pass; the list is in the document above and in every run's summary.
- The clock-crossing, reset and structure rules are judged on a stand-in family, because Design Assistant does not support MAX 10.
- The MAX 10 knowledge the roles read is uncurated.
- Nothing is programmed onto a board (brief 353).
