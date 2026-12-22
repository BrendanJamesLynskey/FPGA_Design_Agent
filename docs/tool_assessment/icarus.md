# Icarus Verilog

**Kind.** Verification tool: event-driven four-state simulator, used with cocotb.

**Used for.** Running the cocotb benches against the RTL and the reference model: the agent's own iterations (the fast
simulator) and the cross-check run of every bench.

**How its output is checked independently.**
- The same bench runs on Verilator; a test must pass on both (`flow/traceability.py --also`, `flow/verif_gates.py --also`).
  A disagreement between the two is a finding (a race in the bench, an X the two-state simulator hides, or a tool
  defect), never averaged away.
- The agent's stage-2 gate gives this cross-check the same wall-clock limit as any simulation (600 s). When the limit cuts it, what it had finished decides
  (`agent/core/cross_check.py`): see "A cut cross-check" in [docs/agent_core.md](../agent_core.md).
- The tests themselves are checked by mutation testing (`flow/mutate.py`): changes to the RTL must make a test fail.

**Known limits.**
- No `bind`, no concurrent assertions, no code coverage: the checkers and coverage run only under Verilator.
- Four-state: X propagation can differ from Verilator's two-state results; reset values matter.
- SystemVerilog support is partial (no classes, limited interfaces); the RTL stays in the subset both simulators read.
