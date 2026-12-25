# Rehearsal of the soft-processor run, with no model call (brief 376)

[tools/rehearsal](../../../tools/rehearsal) puts a scripted stand-in where the arm calls the `claude` program. The arm, the stage machine, the tool server processes, the sandbox, the interview and the requirements settings are those of the live run. A rehearsal shows that the harness can carry a run of this kind. It says nothing about what a model would write.

| Rehearsal | Code | Result |
|---|---|---|
| Control | `bd0e82664` (the code of run 1b plus its PREREG amendment) | Failed where run 1b failed: the tool server refused `--role firmware`. |
| Before rehearsal 1 (one role at a time) | `ac967b4d1` | In a soft-processor run the standards check ran inside the sandbox, tried to import the agent package there and returned no result, so stage 2 could not pass. Fixed, with a test that failed first. |
| Rehearsal 1 | `cb980af5b` | Stages 0 to 8 passed; stopped at stage 9 by the visit limit. Two gaps in the stand-in's script: it gave the debug build no probes, and its test plan proved a parameter's default by a figure that is not judged on this part. |
| Rehearsal 2 | `5a3d8e6ac` (with `main` at `83ebca4d7`) | Reached the approval pause at stage 9 with no stand-in fault: 102 tool calls, roles clarify, rtl, model, tests and firmware, firmware compiled, Vivado builds including the debug build. |

**Not rehearsed:** what follows the approval (programming the board and bring-up on it). No board is used.

**Leak probes** (`flow/tests/soc_leak_probe.py` without `--inprocess`, the tool server as its own process) at `5a3d8e6ac`: Verilog 12 routes, VHDL 4 routes, 0 markers reached, 0 control failures.
