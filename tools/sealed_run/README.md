# One sealed, graded agent run

For scoring a set of tasks the agent must not see: the run gets the customer's request and nothing else of the task, is sealed off from
what grades it by the kernel, and is then graded under a wall-clock limit. The task folder and the grader are arguments. No benchmark file is changed.

## What a task folder holds

`spec.md` (the request), `data/` if the request comes with files, `hidden/spec.yaml` (the interview customer answers from it),
`hidden/bench.yaml` and the rest of the grader's files.

## Run it

```bash
python -m tools.sealed_run.runner prepare --repo <repo> --commit <frozen sha> --tree <run tree>        # a fresh tree for each run
python -m tools.sealed_run.runner run --repo <repo> --tree <run tree> --task <task folder> --name <name> --repeat 1 \
    --out <records> --work <scratch> --grader-root <checkout with the grader> --grader-shell <frozen shell> \
    --ledger <private ledger> --set <set id> --set-version <version> --round <round name> \
    --knowledge <knowledge repo> --prompts-dir <pinned prompts> --cli <saved copy>/claude --cli-sha256 <sha256> --cli-version <version> --env-file <file with the access key> \
    -- --board nexys_a7_100t --review off --requirements loose --verif-level V2 --budget-scale 3.5 \
    --harness claude_code --cc-model claude-sonnet-5-5 --oracle claude_code
python -m tools.sealed_run.stats <records> --tasks <n>
```

Before queueing for a slot, run the pre-launch steps alone (no model call, no build):

```bash
python -m tools.sealed_run.runner preflight --repo <repo> --tree <fresh run tree> --task <task folder> --name <name> --out <records> \
    --work <scratch> --grader-root <checkout with the grader> --commit <frozen sha> --cli <saved copy>/claude --cli-sha256 <sha256> \
    --cli-version <version> --usage-cmd <usage command> --usage-stop <percent> --knowledge <knowledge repo> --prompts-dir <pinned prompts> \
    --ledger <private ledger> --set <set id> --set-version <version> --round <round name>
```

It checks the commit and that the tree is clean and holds no graded folder, the CLI's hash and version, the prompts against the pin, the usage,
copies the request and deletes it, checks that the seal reaches nothing forbidden, starts git, the CLI and the docker client under the seal (and starts Vivado there once, to print one line: no build),
and runs the planted-marker probe. The probe makes no agent runtime (the agent refuses to make one while a graded folder is in its tree). `run` does the same steps
except the sealed start and the probe (with the pins and usage checked when they are given).

`--grader-cmd` replaces the default `benchmark/tools/run_task.py` command (placeholders `{python} {grader_root} {task} {rtl} {json} {tag}`).
The caller takes the heavy-job slot first and exports `FDA_HEAVY_SLOT` (the run is refused without it: a tool that finds no held slot would
write the shared lock file, which the seal refuses), and reads the logs. A run is never repeated over its record: for the one re-run after an
infrastructure failure, rename the record folder and keep it.

`run` and `preflight` refuse to start with `FDA_SKILLS_UNPINNED` set (to any value): a sealed run takes the pinned knowledge only.

## The ledger of rounds

A held-out set or a pool stands for two revision rounds; after that it is spent. `run` and `preflight` read a private ledger and refuse a
further round, printing the count. A **round** is one version of the agent measured on one version of a set: every `run` of it gives the
same `--round` name. An interrupted or partly run round counts.

The file is JSON, one object a line, kept outside every repository (`--ledger`, or `FDA_ROUND_LEDGER`):

| Line | Meaning |
|---|---|
| `{"set": S, "kind": "held-out" \| "pool" \| "development"}` | declares a set. A development set has no limit |
| `{"set": S, "version": V, "round": R, "date": ..., "commit": ..., "task": ..., "by": ...}` | a round. `run` adds one before the agent starts (`task` is a digest of the folder's name); a line written by hand for an earlier round may give `tasks_seen` and `saw` instead |
| `{"set": S, "rounds": "unknown", "note": ...}` | the record does not settle the count: a held-out set or pool is refused until the line is replaced by what happened |
| `{"set": S, "note": ...}` | for a reader (a repair of the set, who saw what); not a round |

What a user could guess wrong:

- Rounds are counted by set id across its versions: repairing a set does not give it new rounds.
- A round that is in the file may go on, also when the set has had its two, but only with the same set version and agent commit.
- Refused: no `--set`, `--set-version` or `--round`; no file, or one that cannot be read (or, for `run`, written); a line not in the table
  (nothing is skipped); a set no line declares. The file is never made by the runner.
- `preflight` only reads. `run` writes its line after every pre-launch step has passed and before the agent starts; the line stays if the
  agent fails or the machine stops.
- What it does not check: that the task folder belongs to the set named, and that a task is run once in a round. The seal does not let a
  run reach the file.

## What the seal does

The run has a home folder of its own under its scratch folder (`protect.py`): links to the real home, so the allow-list below decides what can be
read as before, except that `.Xilinx` and `.altera.quartus` are new and empty but for the licence files. The user's own are not granted, so no init
script can be left there for a later run or for your own Vivado.

`prepare` makes a shallow clone of one commit with its own `.git` (no branch, no other ref) and without the graded folders.
`run` starts the agent through `shim.py`, which reads the task's hidden spec and `bench.yaml` into memory and then applies a Linux Landlock
allow-list (`domain.py`): the system's program folders, the user's tools, the run tree, the run's scratch folder, the pinned prompts, the
knowledge folder without its benchmark parts, and the token file of the CLI. Everything the agent starts inherits it. The run does not start if
the list would reach the task folder, the grader, the records, the key file, a worktree of the repository or its `.git`. After the run the run
folder is moved out of the tree, and a tree is used once, so a later run cannot read it. The CLI is the file given with `--cli`, never a
`claude` found on PATH: its hash and version are checked before every run, and it is started through a small wrapper, first on PATH, that turns
auto-updates off and keeps its temporary files in the run's scratch folder, because `/tmp` is outside the seal.

`python -m tools.sealed_run.probe --repo <repo> --tree <run tree> --work <scratch>` plants markers (graded folder, a folder beside the
worktrees, a branch) and tries to read them with and without the seal. The tool-level probe of the model's own routes is
`flow/tests/soc_leak_probe.py`.

## Grading and measures

The grader runs outside the seal with a wall-clock limit (default 2400 s). At the limit its process group is killed and the design counts
as **failed**, `timed_out: true`; read the simulator logs copied beside the record (`grader.log` is empty then). A grader that wrote no result is `not graded`, not a failure of the design.
Hold slack counts as met when the timing report gives none, as brief 361's recorder does.

`run_record.json` holds `own_gates` (paused at the programming approval with every gate passing), `hidden_tests`, `both` (those two, timing
met and a bitstream), and the grader's block. A `--sim-only` run has no build: its `own_gates` is true when it ended by itself after stage 2 with
every gate passing, `both` is `own_gates` and `hidden_tests`, the timing and bitstream fields are null and `sim_only` is true.

`preflight --tool-probe` (with `--env-file`) also runs brief 374's probe of the tools' routes under the seal, the tool server as its own process; it
simulates. `run --trace-refusals` (stand-ins only) runs under strace and keeps `refused.txt`: every file access the run was refused. It is refused for an
agent run: under strace Vivado segfaults at start, with or without the seal, so a live run has no complete list of refused accesses. Do not use
`--trace-refusals` anywhere Vivado runs.

## Limits

- Not sealed: a daemon reached over a socket (the docker daemon, the user's systemd manager) can start a process outside the domain. The
  model is offered no tool that runs its own commands on the host.
- Readable inside the seal: the CLI's token file, the run's own folder, the system's folders, and `/proc` entries of the run's own processes
  (their environment holds the access key).
- `stat` is not restricted: that a file exists can be learnt, its content cannot.
- A run needs Linux with Landlock ABI 3 or later. A tool that needs a folder outside the list fails visibly; add it with `--allow-ro` or
  `--allow-rw` and record that.
- The Vivado install may sit behind a link (`/opt/Xilinx/<version>` into `~/Xilinx` here): `~/Xilinx` is granted read-only for that.
