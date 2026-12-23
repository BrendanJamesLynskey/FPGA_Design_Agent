# Brief 356: three causes of a wrong, or wrongly graded, design

Three causes seen in single development runs of the December success-rate set. Each has its own change, pull request and folder here.

## Records

* `a/`: a parameter that belongs to the test shell (the UART link's timeout) was used as a limit in the design.
* `b/`: nothing told the agent which seven-segment digit of the Nexys A7 is on the left.
* `c/`: the benchmark's grader recorded a design as failed because both supplied a module of the same name.

Each folder has a README with what was wrong, what changed, what must still fail, and the gate replay. A folder is present once its pull request is merged.

## Reproduce

From the repository root, `python -m flow.gate_replay --expect results/356_three_causes/a/expect.yaml` (or `b`, `c`) replays the saved evidence of the kept runs. The
test and simulator commands of each change are in the README of its folder.

## Known gaps and limits

Each cause comes from one or two runs of development tasks, so no change in the success rate is claimed. The December runs were scored with the old behaviour and are not
rescored.
