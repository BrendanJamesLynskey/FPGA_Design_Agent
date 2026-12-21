# Brief 348: the stage-9 hardware approval on resume

This folder holds the records of brief 348, which fixed the loss of the owner's stage-9 hardware approval when a paused run is resumed: the expect file, the gate replay log and pointers to the tests.

## Records

* [expect.yaml](expect.yaml): written before the replay; predicts no verdict change (the change is in the review node's hand-edit detection and the resume driver, not a gate).
* [replay.log](replay.log): the gate replay with that expect file. 0 changes against the baseline for every run it replayed.
* Tests: [agent/tests/test_348_hw_resume.py](../../agent/tests/test_348_hw_resume.py). Report: kept in the planner hand-off folder, not in the repository.

## Reproduce

Run the gate replay with the expect file (`python -m flow.gate_replay --expect results/348_hw_resume/expect.yaml`) and then the brief's tests (`python -m pytest agent/tests/test_348_hw_resume.py`), both with the repository's virtual environment, from the repository root.

## Known gaps and limits

* The replay exits 2: one kept run folder (333a2_p2_bram_rom_r1, the run whose resume failed) was changed by that 21 December resume, so its evidence hashes no longer match and it is not replayed.
* The tests stand in for LangGraph's `interrupt`; no live run, board or Vivado was used.
