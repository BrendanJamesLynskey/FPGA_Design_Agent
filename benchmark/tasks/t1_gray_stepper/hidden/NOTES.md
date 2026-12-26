# t1_gray_stepper: reviewer notes

- **Twin:** none (no textbook or Digilent demo is a Gray stepper). No trap.
- **Left out of spec.md on purpose:** the Gray code variant (reflected binary, GRAY = BIN xor BIN >> 1); exactly how
  the automatic timing is phased (prescaler restarts on CTRL/RATE writes; steps exactly RATE * TICK_CYCLES apart);
  that RATE = 0 keeps AUTO set; the reset rate (250); the register map; press/auto collisions; that BIN writes are
  not steps.
- **What is checked:** a monitor records every LED[9:0] change; each must be one bit and the model's next code.
  `test_every_transition_one_bit` drives all 1024 transitions in each direction at RATE = 1 (REQ-01). The reference
  still carries `ifdef FORMAL` assertions (one-bit step, GRAY = f(BIN)); the bench does not run them.
- **Review:** LED[9:0] must be a register (the spec says so) so a design deriving the LEDs combinationally still
  passes simulation; only formal/hardware would see a glitch. The `wrap_at_1000` mutant models a decimal-wrap habit.
- **v1.2 (2026-11-04):** `test_press_during_auto` added (a press while AUTO = 1 gives one extra step and leaves the
  automatic grid at exactly RATE * TICK_CYCLES clocks); mutant `press_restarts_prescaler` (a press restarts the prescaler)
  is killed by it. The formal half of REQ-01/02 is still not scored by the bench: a score here covers simulation only.
- **Amended 2026-11-10 (benchmark/AMENDMENTS.md):** spec.md no longer says "I want that proved": it asks for the one-bit
  step to be checked on every step of the whole count, in both directions, which is what `test_every_transition_one_bit`
  scores. The grader has no formal stage, so a pass never covered a proof; REQ-01/02 are now `proof: [simulation]`. spec.md
  also states the press-during-automatic rule that `test_press_during_auto` and `press_restarts_prescaler` already enforced.
- **Amended 2026-12-26 (brief 418, benchmark/AMENDMENTS.md):** `test_press_on_automatic_step` added. A press and an automatic
  step on one clock must give two LED changes of one bit each, the automatic one on its grid, both in STEPS. The test uses
  only the pins and the shell: it measures the press-to-LED delay with AUTO off, then sweeps presses one clock at a time from
  6 clocks before to 6 after an automatic step, in both directions. It accepts either order, lets the press's step come up to
  8 clocks off its measured delay, and fails with "NO COINCIDENCE REACHED" if the sweep never saw the press's step on both
  sides of the automatic one (so a design whose delay in automatic mode differs by more than about 6 clocks fails there). The
  reference lost the press on that clock (`step = press || astep`); it now holds it for the next clock without an automatic
  step or a BIN write. Mutants `coincident_press_lost` and `coincident_double_step`. A BIN write on the clock of a press's
  step is left untested: the request does not say.
