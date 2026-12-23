# Brief 356 A: the test shell's parameters belong to the test shell

The test shell (`shell/rtl/fpga_shell.sv`) is the serial register link used to test a design. `TIMEOUT_CYCLES` is the wait after which
that link gives up on a half-received frame.
Two designs from the December success-rate runs used it as the longest time a slave may hold their I2C clock, a limit nobody had asked for. A test bench shortens the
parameter to speed up the link, and the design's limit shrinks with it. The text the roles read listed the shell's parameters without saying what they are for.

## What changed

* **What the roles read.** The Clarifier, the Modeller, the Verifier and the Designer are told what each shell parameter is for and that the design never uses one for its own
  behaviour. The prompts are private and uncurated; the shell's [PROTOCOL.md](../../../shell/PROTOCOL.md) says the same in public.
* **A limit the request leaves out.** The Clarifier still asks, and its proposed default is now no limit, followed by what then happens, in place of an invented number.
* **A check.** `STD-SHELL-01` in the design-standards checker reports a shell parameter used outside the shell, with file and line ([flow/shell_params.py](../../../flow/shell_params.py)).

## Why the check fails a design, and when it does not

The uses were counted on every kept design before this was decided ([counts.json](counts.json), made by [count_uses.py](count_uses.py)):

| Designs | Read | With the test shell | `TIMEOUT_CYCLES` used by the design | Another shell parameter used |
|---|---|---|---|---|
| In this repository | 32 | 13 | 0 | 0 |
| Public reference designs | 57 | 55 | 0 | 0 |
| December success-rate runs | 42 | 20 | 2 | 0 |
| Older kept runs | 229 | 49 | 4 | 4 |

None of the six requests behind the `TIMEOUT_CYCLES` uses asked for it, and none of those designs is known to have passed, so that use is a failure. The other four show an ID or
run a second serial port at the same speed, which is not wrong, so for the other parameters the finding is advice. A use the request, or the customer's own answer, asks for is
also reported as advice.

## What was checked on copies of the December designs

| Design | Hidden tests |
|---|---|
| Temperature alarm, as built | 6 of 8 |
| Temperature alarm, limit given its own parameter (what the check tells the Designer to do) | 7 of 8: the clock-stretching test passes; the missing-sensor test fails for another reason |
| Bus scanner, as built | 5 of 6 |
| Bus scanner, limit removed | 5 of 6: the same test still fails |
| Bus scanner, clock low time corrected, limit kept | 6 of 6 |

**The shell's timeout is not why the scanner failed.** It failed because it holds its clock low for half the time the hidden specification requires, which the request did not state. The bench holds
the clock for 400 clocks, which only just reaches the limit; with our own variant of the bench that holds it for 800, the design needs both corrections. The limit is still a
behaviour nobody asked for, and the check reports it.

The check also finds the same fault when it is put into the scanner's reference design, and reports nothing for the reference itself. Files: [grades.json](grades.json);
[expect.yaml](expect.yaml) and [replay.log](replay.log), the expect file written before the gate replay, and the replay: 0 changed.

## Reproduce

```
python -m pytest flow/tests/test_356a_shell_parameters.py agent/tests/test_356a_shell_parameter_prompts.py
python -m flow.gate_replay --expect results/356_three_causes/a/expect.yaml
python results/356_three_causes/a/count_uses.py <folder of worktrees> <out.json>
```

The run folders are kept on the PC that ran them, not in the repository.

## Known gaps and limits

* The December scores stand and are not rescored. Two development runs are behind this, and no new agent run was made, so no change in the success rate is claimed.
* The gate replay reads saved evidence and does not run the standards checker again. Run on them today, the checker would newly fail the six designs in the table.
* Whether a request asks for the use is read from its sentences: one that names the parameter and no other shell parameter, and does more than give its value. A request worded
  differently could be failed wrongly; a person can then waive the line.
* The check follows a parameter passed on whole and plain aliases, in the module that instantiates the shell. It does not see one inside an expression given to the shell, and finds
  nothing in a VHDL design, whose generics are values by the time it is read.
* The gate replay exits 2: one kept run folder (333a2_p2_bram_rom_r1) was changed after it was recorded, so it is not replayed. This was so before this change.
