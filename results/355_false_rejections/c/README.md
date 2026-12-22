# Brief 355 C: the recorded verdict of a run paused for the board

At stage 9 a run stops and asks the owner before it programs the board. The review node asks before it writes its history entry, so at the pause the history still ended at the visit before. A BCD
counter from the December success-rate runs failed stage 9 once, was repaired, built its bitstream and passed every gate, and its record said stage 9 had failed.

At a pause `gates_last` now counts the visit that is waiting. The visit is added to the record only, never to the saved run state, so the reply still makes one history entry. The approval stays pending in the
record, and the handover keeps the stage as not run: without that second part a paused run with ten passed stages would have been written up as signed off. See "Resuming a hardware pause" in
[docs/agent.md](../../../docs/agent.md).

## Records

* [checkpoints.json](checkpoints.json), made by [checkpoints.py](checkpoints.py): old and new `gates_last` from the saved state of 29 kept December runs, read from copies. Of the 19 paused for the board, stage 9 goes from
  false to true in 1 and from absent to true in 18. The 6 runs that ended with stage 9 really failed still read false, no run that was not paused changes, and no other stage changes.
* [expect.yaml](expect.yaml) and [replay.log](replay.log): the expect file (no verdict change), written before the gate replay, and the replay.
* Tests: [agent/tests/test_355c_paused_verdict.py](../../../agent/tests/test_355c_paused_verdict.py), through a real LangGraph interrupt and resume: fail, repair, pass, pause; resume with approve (one entry); a stage 9 that fails
  and stops (false); and the handover. Brief 348's tests pass unchanged.

## Reproduce

```
python -m pytest agent/tests/test_355c_paused_verdict.py agent/tests/test_348_hw_resume.py
python -m flow.gate_replay --expect results/355_false_rejections/c/expect.yaml
python results/355_false_rejections/c/checkpoints.py <runs folder> <out.json>
```

The run folders are kept on the PC that ran them, not in the repository.

## Known gaps and limits

* **The December scores were made with the old behaviour and are not rescored.** `checkpoints.json` is a what-if, not a new score.
* A paused run that used to have no stage-9 entry now has one, true. A script that read "no entry" as "paused" must read the `paused` field.
* True at a pause means every stage-9 gate that needs no board passed. The board result is still missing, and `paused` and the handover say so.
* The history entry written after the reply is unchanged: the visit is entered as waiting for approval, and the visit that programs the board follows it.
* The gate replay exits 2: one kept run folder (333a2_p2_bram_rom_r1) was changed after it was recorded, so it is not replayed. This was so before this change.
