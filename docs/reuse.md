# Reusing a verified library block (`--reuse on`, brief 386): design note

Default off. With the switch off nothing below runs. Nothing here has been tried with a live model.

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

## What could make a run worse

- **A near miss forced in.** The Designer names the nearest entry and bends the design to fit it. The checks above cannot
  see this: the block passes its own tests. Only the whole-design bench and an outside test can. A trial must count it.
- **A stale record trusted.** Digests are compared at stage 1 and again at stage 2, and the re-tests run in this
  environment. A change in something not listed (a tool other than the simulator, the device) is not seen.
- **A wrapper harder than the block.** Adapting widths, reset polarity or handshake around a frozen block can cost more
  turns than writing it, and the Designer cannot edit the block out of trouble.
- **The record is narrower than it looks.** "Verified" here means these tests passed at these points. Timing, resources
  and constraints are not covered: `ce_sync` needs its timing exceptions written in the design's XDC, and this route does
  not write them.
- **A lint or standards finding inside a frozen block** would be unrepairable. CI lints the four blocks with the flow's
  own options.
- **Wiring faults are not the record's business.** Wrong reset polarity or a stream wired to the wrong neighbour is found
  by the design's own bench, exactly as today.
