# A name used above its declaration (brief 530)

Vivado's simulator reader, `xvlog`, refuses a file that uses a name above the line that declares it. Verilator, Icarus and this
repository's rule set pass it, and Vivado synthesis mostly does too, so such a design could reach a user whose first simulation in Vivado
fails. `flow/run_vivado.sh` now runs `xvlog` on the design's sources before Vivado is started (`flow/declared_first.py`) and stops with
the file, the line and the mend:

```
designs/<d>/rtl/top.sv:12: 'count' is used above its declaration, which Vivado's simulator (xvlog) refuses (VRFC 10-3380): declare it above line 12
```

## Measured on 2026.1

Small modules, `xvlog` and `xelab`, and Vivado synthesis out of context (xc7a100t). "Above" means used above the declaration. The use was
put in a continuous assignment, a port connection, a clocked always block and an if-generate block.

| Name | `xvlog`, used above | Synthesis, used above |
|---|---|---|
| variable, net | refused (10-3380; 10-2938 in a port connection) | accepted with a warning |
| parameter, localparam, enum label | refused (10-3380; 10-2934 in a port connection) | accepted with a warning; refused in a port connection |
| typedef | refused (10-3762) | refused (Synth 8-6902), also inside a generate block |
| genvar | refused (10-3365), in all four places | refused |
| implicit net, declared further down | refused (10-2938) | accepted (a warning or an info line) |
| function called above its definition | accepted | accepted |
| any of these but a genvar, used inside a generate block and declared below at module level | accepted, also by `xelab` | accepted |

## What follows from it

- The reader is `xvlog` itself, so the check refuses nothing that `xvlog` accepts. Only its messages about declaration order count.
- `xvlog` stops at its first such message, so a design with several is told of them one build at a time.
- Without `xvlog` beside the `vivado` binary the check says `not judged` and the build goes on. It runs at the build, not at lint: lint
  runs in a sandbox that has no Vivado.
- The slang front end of `flow/checks/elab.py` keeps `--allow-use-before-declare`. Without it slang also refuses the generate-block form,
  which `xvlog` accepts, and the reset and pin checks would stop reading sources that synthesis takes.
- The Quartus flow is not checked.
- Six files in this repository had the fault before the check existed. They are listed by hash in `flow/declared_first_known.yaml` and get a
  warning, because moving the line changes no hardware but would make their recorded evidence stale. An entry holds only while its file is
  unchanged: after any edit the build stops until the declaration is moved up. A second fault in such a file, or in one read after it, can
  stay hidden until then.
