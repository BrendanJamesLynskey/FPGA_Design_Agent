# Reusing a verified library block (`--reuse on`, brief 386)

## Use it

`python -m agent run ... --reuse on` (default `off`). The run needs the two `graph/reuse/` prompts in the pinned prompts
bank; without them it is refused at the start, with the reason. To add a parameter point or an entry: edit or write
`ip_lib/<entry>/verif/reuse.yaml`, then `python -m flow.reuse record <entry>` and `python -m flow.verified ip_lib/<entry>`,
and commit what both wrote. CI refuses a committed record that the generator would not reproduce.

Shown so far with a scripted stand-in for the model and real Icarus simulations
([test_386_reuse_rtl.py](../agent/tests/test_386_reuse_rtl.py), [unit tests](../agent/tests/test_386_reuse.py),
[fixture](../agent/tests/fixtures/386_stream)). Live runs with a model, one of each kind, in simulation only and with no
build: where a library block fitted, it was copied in, and the design passed the run's stage-2 checks and its hidden tests. Where a tempting block
did not fit, it was left alone; that design passed its hidden tests and failed the stage-2 checks on a reset rule, over a requirement the request had not
asked for. No rate and no saving are measured.

## The design standards rules and a copied block

Scanned as a design's own RTL, none of the four blocks passes the standards rules: `STD-INIT-01` (their parameter guards
are `initial` blocks that call `$error`), `STD-CLK-01` (`.clk` and `.*` port connections, which the scanner reads as an
unconnected clock: a false finding) and, for `pipe_reg`, `STD-AXI-02` (its stream ports are not a declared interface of
the design). A build that takes these files from `ip_lib` is not scanned for them, so the scan treats a copy the same way:
a finding in a file that is listed in `build/reuse/reuse.json` **and is byte for byte the library's file** is not judged,
and is listed in the result under `library_copies_not_judged`. An edited copy is judged again. This is a change to what a
gate reads, and it applies only where `--reuse on` made a copy.

Lint is the same case: under `verilator --lint-only -Wall` three of the four blocks raise warnings of their own
(`pipe_reg`, `crc32_step`, `fir`: unused signals and parameters), which no role could clear in a frozen file. The lint
tool waives warnings located in a genuine copy; a warning at the design's own instantiation stays.

## Planted faults (scripted design, Icarus)

| Fault | Reuse check that names it | Today's check (the design's own bench) |
|---|---|---|
| the record is stale | `reuse-record-stale` (at stage 1 the declaration is refused) | passes: missed |
| a parameter outside the record | `reuse-parameters` (at stage 1 the declaration is refused) | passes: missed |
| the copy edited in a mode the design does not use | `reuse-digest` | passes: missed |
| the block swapped for another version | `reuse-digest` | passes: missed |
| reset polarity wired wrongly | none | fails: caught, as today |
| a stream port wired to the wrong neighbour | none | fails: caught, as today |

## Design note

With the switch off nothing below runs.

## The problem

The lookup (`ip_lookup`) names library entries, but no step copies one into a design, no entry says what was verified at
which parameters, and no scored run is offered the lookup. So reuse neither happens nor gets measured.

## The least new machinery

| Need | Reused | New |
|---|---|---|
| record of what was verified | `verified.json` / `VERIFIED.md` (`flow/verified.py`), each entry's `tb/` and `faults.yaml`, `char/` | a `reuse` section in the same record; its inputs `verif/reuse.yaml` (authored: requirements, limits, points) and `verif/reuse_runs.json` (written by code from runs) |
| naming a block | `architecture.yaml` | a `reuse:` key on a block |
| copying it in, frozen | `agent/core/managed.py` `ManagedPolicy` (refuses writes to a frozen component and any second definition of its module) | the policy is built from `build/reuse/reuse.json`; **no** `project.yaml` is written |
| checking it | the entry's cocotb bench | `flow/reuse.py`: run the bench at the design's parameters on the design's copy |

No `project.yaml`, because a managed project also changes how waivers, the build file's source list (a glob would be
listed twice) and `resume` behave. None of that is wanted here.

## The record

`python -m flow.reuse record <entry>` runs the tests and writes `verif/reuse_runs.json`; `python -m flow.verified
ip_lib/<entry>` then writes the record. Fields: digest of the sources; each requirement and the test that shows it (or
"no test shows this"); parameter points run; simulator and version; seeds; planted faults caught out of planted; part,
speed grade and tool of a characterisation or "not recorded"; repeatability (one point run twice with one seed: same
tests, same results, same simulated end times, or not); known limits; the tests to run again on reuse; what makes the
record out of date. No field is blank.

The six-criterion label is **not** changed by this: these four entries stay `not_assessed`, because a list of passing
tests is not an agreed requirement with a method mix. The other 27 entries are untouched.

Four entries, chosen because ordinary requests need them, their benches run under Icarus in minutes and they have planted
faults: `pipe_reg` (stream register), `crc32_step` (CRC-32), `ce_sync` (level synchroniser), `fir` (filter).

## The route

1. **Stage 1.** The Designer may write `reuse: {entry, version, parameters}` on a block. The stage-1 gate (code) refuses
   it unless the entry has a record, the version is the library's, the record's digests match the files on disk, and the
   parameters (defaults filled in) are one of the points run. The reason is given.
2. **On approval** the RTL is copied to `rtl/`, its digests written to `build/reuse/reuse.json` (which no role can write),
   and the files become frozen for every role. A build file that does not take in the copies gets them added by code.
3. **Stage 2,** before the whole design is simulated: the copies still match the digests; the build takes them in; the
   RTL instantiates the block; then the entry's re-test list runs at the parameters used. A failure names the block and
   the parameters.
4. **The report** (`BUILD_NOTE.md` and the run summary) lists each reused block, its record, what was run again and what
   was not.

### Refuse, or allow as "unverified at these parameters"?

**Refuse.** A label would have to be carried through every later report and trust decision, and a reader can lose it. A
refusal is one message at stage 1, lists the points that were run, and leaves the Designer two honest choices: take a
listed point or write the block. The cost is real: a sound but unrun width is refused until a point is added to
`verif/reuse.yaml` and recorded.

### Who owns a failure

A broken copy or a failing re-test cannot be repaired by any role (the block is frozen), so the run stops and says so. A
block that is named but not instantiated, or left out of the build, is the Designer's to repair.

## Refused combinations

Scored runs (the existing rule that withholds `ip_lookup`, unchanged), `--hier on` (a frozen block would still need a
contract and a block bench), a Quartus board, VHDL, a design with its own `project.yaml`, a run without all three services.

A run whose questions a stand-in customer answers (`--interview oracle`, `--hidden-spec`) counts as scored, so it is refused too. For a
run whose subject is the use of the library itself, `--library-trial` beside `--reuse on` lifts that one sign: the reuse route and
`ip_lookup` are then offered as an ordinary user gets them, and `summary.json` says `library_trial: true`. `--spec-tests`, a request
under `benchmark/` and `FDA_SCORED_RUN` still refuse it. Such a run says nothing about what the agent does without the library.

## What could make a run worse

- **A near miss forced in.** The Designer names the nearest entry and bends the design to fit it. The checks above cannot
  see this: the block passes its own tests. Only the whole-design bench and an outside test can. A trial must count it.
- **A stale record trusted.** Digests are compared at stage 1 and again at stage 2, and the re-tests run in this
  environment. A change in something not listed (a tool other than the simulator, the device) is not seen.
- **A wrapper harder than the block.** Adapting widths, reset polarity or handshake around a frozen block can cost more
  turns than writing it, and the Designer cannot edit the block out of trouble.
- **The record is narrower than it looks.** "Verified" here means these tests passed at these points. Timing, resources
  and constraints are not covered by the record. The timing exceptions of `ce_sync` are written by the build itself
  (`flow/build.tcl`, by cell name after synthesis); the Designer is told so, and from stage 3 on the run stops when the
  build's exception report lacks one for any instance (`reuse-exceptions`). An instance that synthesis removes also counts as
  lacking them.
- **A lint or standards finding inside a frozen block** would be unrepairable. CI lints the four blocks with the flow's
  own options.
- **Wiring faults are not the record's business.** Wrong reset polarity or a stream wired to the wrong neighbour is found
  by the design's own bench, exactly as today.
