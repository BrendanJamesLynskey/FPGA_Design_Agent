# Brief 355: three false rejections of the December success-rate runs

Three faults in the gates made sound designs, or sound stages, read as failures. Each has its own change, pull request and folder here.

## Records

* `a/`: a slow second simulation (Icarus) was read as a disagreement between the two simulators.
* `b/`: a false path the flow wrote itself was reported as overridden by another the flow wrote, on a design whose inputs are all switches.
* `c/`: a run paused for the owner's approval to program the board recorded an earlier, repaired failure of the last stage.

Each folder has a README with what was wrong, what changed, what must still fail, and the gate replay. A folder is present once its pull request is merged.

## Reproduce

From the repository root, `python -m flow.gate_replay --expect results/355_false_rejections/a/expect.yaml` (or `b`, `c`) replays the saved evidence of the kept runs through the
changed gates. The simulator, Vivado and test commands of each change are in the README of its folder.

## Known gaps and limits

The December runs were scored with the old behaviour and are not rescored.
