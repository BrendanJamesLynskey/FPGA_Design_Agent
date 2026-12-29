# Rehearsing a run with no model call (brief 376)

Two live runs of one design were stopped by faults of the harness itself. A rehearsal runs the same command on the same arm with a stand-in for the `claude`
program, so that such a fault shows before a model is asked anything.

```
# from the root of the tree the agent runs from
python tools/rehearsal/rehearse.py --out /some/new/folder -- python -m agent run <spec.md> --harness claude_code --oracle claude_code ...
```

What is real: the command, the stage machine and its gates, the tool server processes started from the arm's own MCP configuration, the sandbox, the
interview and requirements settings, the simulators and Vivado. What is scripted: every model reply. `claude_standin.py` makes tool calls for each role and
stage, writes the files given by `--files` and `--ref`, and answers the simulated customer's calls from a recorded run (`--records`).

`verdict.json` in the output folder is `ok` only when the run record says the run waits at the programming approval and the log holds no harness fault: a
server that did not start, an allowed tool it does not serve, or a refusal of a call the role may make. Exit status 0 then, else 1.

Needs what a live run needs except a model: the private prompts, the access key (the tool server's gate), docker with the sandbox image, and Vivado with a
heavy-job slot held. The scripted files are written for the soft-processor console (`pilots/337/mbv_console`); another design needs its own.

## With planted faults

`--faults` rehearses the mending (brief 463). The scripted stage 2 files hold three faults, one behind the other: a bench that passes a parameter the top does
not have, a bench that is cut at the time limit after a failure, and a program that answers one command wrongly. The stand-in mends a fault only when the role
that can mend it is called and its message says what is wrong, so a failure sent to the wrong role, or sent without its reason, shows as a fault in
`verdict.json`. `ok` then means: all three mended, by the roles named in `mended_by`, and stage 2 passed.

```
FDA_SIM_WALL_CAP_S=240 python tools/rehearsal/rehearse.py --faults --out /some/new/folder -- python -m agent run <spec.md> --soc on --interview off --stop-after 2 ...
```

Stage 2 of a soft-processor design synthesises the processor once (about five minutes of Vivado), so this needs a heavy-job slot too.

Tests that need no Vivado, image or key: `agent/tests/test_376_standin.py`.

## Limits

* It shows that each scripted call is served. A tool no script calls, or a call with other arguments, is not exercised.
* The stand-in prints the few fields of the stream the arm reads, not everything the program prints.
* The scripted files are reference files: a pass says nothing about what a model would write, or whether a gate it fails can be repaired.
