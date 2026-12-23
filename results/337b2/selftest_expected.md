# Expected routing of the simple self-test on seeded faults (brief 337B2 item 6), written 2026-12-23 20:44:19 before any faulty copy was run

Rule: run the maintainers' known-good program on the design's own RTL (behavioural processor model). It fails: the RTL owns the fault. It passes: the program owns it.

| Fault | Kind | What it is | Expected verdict | Expected to be |
|---|---|---|---|---|
| H5 | RTL | the two LED bytes swapped in the top | rtl | right |
| H7 | RTL | the reset button not wired | rtl | right |
| H6 | RTL | HEARTBEAT_MS ignored (a parameter the self-test does not know) | firmware | wrong |
| F1, F2, F3 | C | three firmware faults of faults.yaml (the self-test does not use the design's C) | firmware | right, trivially |
| H1-H4 | component | faults in mbv_soc.tcl (the maintainers' component) | not testable: the model replaces the component, and an agent's design cannot change it | - |
