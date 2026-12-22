# Brief 352: the agent's stages on the Quartus back end (DE10-Lite)

Code, tests with synthetic fixtures and documents. How it works, what each gate reads and what a run is not judged on:
[docs/quartus_back_end.md](../../docs/quartus_back_end.md).

- **No Quartus result is published here**, nor how well the agent does on this board: the Quartus Prime licence (section 2.2.8) restricts publishing the
  results of testing the software. The records are kept outside this repository.
- The Vivado path is unchanged: the gate replay over the kept run corpus shows 0 changes against the baseline ([gate_replay.txt](gate_replay.txt), predicted by
  [expect.yaml](expect.yaml), which was written before the replay). It exits 2 for the reason briefs 348, 350 and 351 reported: the evidence of one run folder,
  `333a2_p2_bram_rom_r1`, changed after the corpus was made, so that run is not replayed. The requests a Vivado run sends are identical (the request golden
  is unchanged).

Reproduce: `.venv/bin/python -m pytest -q agent/tests/test_352_*.py flow/tests/test_352_*.py` and
`.venv/bin/python -m flow.gate_replay --expect results/352_quartus_agent/expect.yaml`.
