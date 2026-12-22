# Brief 355 A: a slow Icarus cross-check is not a mismatch

The stage-2 gate runs a bench on Verilator and then on Icarus, each with a 600 s wall-clock limit. A press classifier built in the December success-rate runs passed every seed on
Verilator (260 s) and was cut on Icarus with six seeds passed; the gate said "simulate not passing", the failure went to the RTL role, and the run stopped at its visit limit. Icarus
needs 833 s for that bench. The gate now judges a cut cross-check by what it had finished: see "A cut cross-check" in [docs/agent_core.md](../../../docs/agent_core.md).

A second fault was found on the way: the record of a cut run (`FDA_HANG {...}`) is printed after pytest's progress dots on the same line, and its reader wanted it at the start of a line. So once a
seed had passed, the reader never saw that a run had been cut. Both ends are fixed (the watchdog starts a new line, the reader no longer needs one).

## Records

* [press_gate.json](press_gate.json): the new gate on a copy of that press classifier design, in the sandbox image on this PC: wall times, the seeds that finished, the gate's result. Made by [press_gate.py](press_gate.py).
* [expect.yaml](expect.yaml) and [replay.log](replay.log): the expect file (no verdict change), written before the gate replay, and the replay.
* Tests: [agent/tests/test_355a_cross_check_limit.py](../../../agent/tests/test_355a_cross_check_limit.py). Four of them run real simulators: a bench padded past the limit (partial, passes), a fault
  only Icarus shows seeded in seed 1 (fails), a stalled bench (fails), and a bench with no seed inside the limit (a time limit, sent to the tests role).

Checked on both simulators: 6 of 8 seeds.
Result: the press classifier passes the gate as partial, with seeds 1 to 6 checked on both simulators and seeds 7 and 8 on Verilator only. The gate took 862.8 s in all (Verilator 259.1 s, Icarus cut at 600 s), at a load of about 2 on this PC. Before the change the same evidence failed the stage.

## Reproduce

```
python -m pytest agent/tests/test_355a_cross_check_limit.py                                   # needs Icarus for the four real-simulator tests
python -m flow.gate_replay --expect results/355_false_rejections/a/expect.yaml
python results/355_false_rejections/a/press_gate.py runs/<run>/<design> <out.json>            # needs docker, the fda-sim image and the agent's access key; about 15 minutes
```

The press classifier's run folder is kept on the PC that ran it, not in the repository.

## Known gaps and limits

* A partial pass can hide a fault that only Icarus shows and that appears only in a seed that did not run there. Verilator has passed that seed. The record names the seeds that were not checked.
* The limit is wall time: a slower or busier machine checks fewer seeds. One seed is the least that passes.
* cocotb logs at the start and end of a test, so a bench that prints nothing for a long time can look still. The cap is read as a hang only when the silence is longer than 30 s and more than twice the longest
  silence the run had come out of; a bench whose last test is far longer than all the others could still be failed as a hang. That is the strict side of the choice.
* The runs recorded in December are scored as they were; they are not rescored.
* The gate replay exits 2: one kept run folder (333a2_p2_bram_rom_r1) was changed after it was recorded, so its evidence hashes no longer match and it is not replayed. This was so before this change.
