# p3 soak: board run plan (brief 259)

For the owner. Nothing here has been run on a board. The bitstream is built (record: `results/259_soak_mode/build_p3_soak.json`; the bitstream is not committed, it is `pilots/209/p3_crc_engine/soak/build/base/crc32_top_soak.bit` on the build PC); it has not been programmed. The planner gives the
command for each step when you say go; no command is written here on purpose.

## What the run does

The soak bitstream is p3's CRC engine with a wrapper between the JTAG register bus and the engine (`flow/soak_rtl/soak_wrap.sv`). Given a seed and a
number of operations, the wrapper draws random register operations (a 64-bit xorshift generator; a 16-slot table: six PUSH4 writes, two PUSH_N,
a TAIL_LEN write in 0 to 3, INIT (rare), a SCRATCH write, and six reads), applies one every 4 clocks at 100 MHz, resets the engine at the start, and folds
every value the engine returns into a 32-bit signature. `p3_ref.c`, written from the specification, computes the same signature. The host
compares the final signature and a checkpoint every 30 s (the wrapper latches count and signature together).

Why it is worth a board run: simulation cannot reach the wrap of a 32-bit counter (it takes 2^32 pushes). On the board, one operation every 4 clocks
is 25 million a second. Measured per operation in simulation of the reference (see the README): BYTE_COUNT gains 1.69 per operation and wraps after
about 102 s; BUSY_CYCLES gains 0.47 per operation and wraps after about 367 s. With INIT switched off, both wrap on the board.

## Before any run

1. A clean smoke run of this bitstream comes first (owner's rule: an unattended soak only after a clean smoke run of that bitstream). The owner's yes to
   the smoke run is not a yes to an unattended soak: ask for that separately.
2. Board rules as in the house rules: the owner's KR260 only, selected by its JTAG serial number; SRAM only, never flash; no one else on `board.lock`
   (take it like the heavy slot, release only your own text). The design is the p3 engine plus a small wrapper; the build's power report is in
   the build record (0.458 W total on-chip, junction 43.4 C at 40 C ambient, no heat sink; the limit on wall power is 2.0 W and 85 C). Nothing toggles at more than the design's own 100 MHz clock.
3. Read the ID (0x20930001), the BUILD word (must read 0xA87631FE, the build record's `usr_access`), then the soak ID (0x50AC0001) and TABLE_ID (must equal `ops.json`'s
   `soak_table_id`). The host does the last two itself and refuses to run on a mismatch.

## The plans (`board_soak.py`)

| Plan | Seeds | Operations per seed | INIT | Board time | What it covers |
|---|---|---|---|---|---|
| smoke | 1 to 8 | 100 million | one draw in 65536 | about 4 s each, 32 s | the wrapper and the bus work; INIT is exercised (about 100 INITs a seed); no wrap yet |
| wrap | 101, 102, 103 | 25 billion | never | about 1000 s each, 50 min | per seed about 10 wraps of BYTE_COUNT and 2.7 of BUSY_CYCLES, at the full 32 bits |
| long | 201 to 206, repeated | 100 billion each | never | about 4000 s each; as many rounds as the owner allows | the same, for hours |

The seeds are fixed so a run can be repeated exactly. The long plan reuses its six seeds each round: a repeat of the same seed on the same bitstream
tests that the board repeats itself, not new stimulus. For new stimulus in later rounds, change the seeds (the planner will).

## Pass rule

A run passes when all of these hold:

- the final signature equals the C reference's (and the Python references' for the short plan);
- every checkpoint (about every 30 s) equals the reference's signature at that operation count;
- the operations done equal the operations asked for, and the done flag came without a timeout;
- the engine's ID register still reads 0x20930001 afterwards.

A plan passes when every run passes. A failing run is not retried to make it pass: the host runs the seed once more (a board that does not repeat
itself is a board or bring-up fault), and the record says which window of operations went wrong (the first bad checkpoint bounds it; a directed test
over that window comes from `flow.soak.directed_test`). The triage (`flow.soak.triage`) sorts it:

- the board repeats and the RTL in simulation (same seed, reduced width if the count is beyond simulation's reach) differs from the references: design bug;
- the RTL in simulation and the board agree with one reference and the other differs: reference fault (this is how the RISC-V lane's soak found a fault in
  the reference model, not the core);
- the board alone differs, or does not repeat: board or bring-up fault (programming, clock, power, the cable);
- anything else: unresolved, a person decides.

Simulation reaches about 1,500 operations a second, so only a mismatch inside the first 100,000 operations or so can be re-simulated at full width. A
wrap-related mismatch is re-simulated at a reduced counter width (the `CNT_W` parameter), which shows the same mechanism, not the same signature.

## What "0 mismatches in T" supports, and what it does not

- It supports: for the exact operation sequences of those seeds, each value the engine returned (CRC, BYTE_COUNT, BUSY_CYCLES, TAIL_LEN reads) equals the
  reference's, including after the counters wrapped at the full 32 bits, at 100 MHz, at the board's temperature and supply of the day. After 8 hours of
  the long plan (about 720 billion operations) that is a statement about 720 billion operations, not about every input.
- A rough bound: if a fault struck each operation independently with probability p, seeing none in N operations puts p below 3/N with 95 % confidence (the
  "rule of three"): about 4e-11 for the 75 billion of the wrap plan, about 4e-12 for 8 hours of the long plan. Faults that depend on a long history, on
  temperature, on a rare sequence the table does not draw, or on the bus path are not bounded by this. The operations are pseudo-random and not independent.
- It does not support: correctness of anything the table does not draw (the table never writes TAIL_LEN above 3, never touches an unmapped address, never
  sets a reserved bit); correctness of back-to-back pushes (the wrapper spaces operations 4 clocks apart, so the design's one-word-per-clock path
  with consecutive pushes is not exercised: the spec-test bench and hw_checks cover that, and a burst mode in the wrapper would be the way to put it on
  the board); the JTAG bus path (the host only starts, polls and reads; the operations themselves do not cross JTAG); other clock rates, other
  temperatures or other boards; the timing of the design (the build report says it met timing; a soak is not a timing test).
- A mismatch is never explained away by the signature alone: it is classed with the triage above, and a directed test is written from the seed.
