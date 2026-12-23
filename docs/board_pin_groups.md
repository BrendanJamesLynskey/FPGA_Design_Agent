# Board port widths, and pin groups driven in part

A specification can give a seven-segment port 7 bits where the board's port is 8, the eighth being the decimal point. The eighth pin of each digit is then on no
output, and until this change no gate said so. Two things now guard it.

## The widths are given to every role

Code adds to every role's request (beside the left-to-right note) the board's ports of more than one bit, read from the board's own pin file (the master XDC, or the
Quartus pin list), with the ordered groups of `board.yaml`'s `resources` that join single-bit ports (the Nexys A7's cathodes CA to CG and DP). Such a group is given by its
one-bit ports and never by the label `board.yaml` uses for it: `seg` is not a port of the pin file, and a design told of `seg: 8 pins` declared `seg[7:0]` where the
request asked for the pin file's names (brief 362). What a bit is for is said
only where the pin list's own note says it (the DE10-Lite's bit 7). The note states facts and does not ask a design to use every pin (`agent/core/boards.py`,
`widths_note`).

A board with no pin file, or with no port of more than one bit, gets no note: `kv260` has no pin file, and the `ultra96_v2` pin file has single-bit ports only.

## FDA-CON-20: a group the top drives in part

A group is a multi-bit board port, or one of those resource groups. A pin is driven when an output of the top is on it, whatever it is tied to: on a Vivado board the
pins are read from `design.xdc`, on a Quartus board from the port names. A group with a pin on an input is not judged. Scalar ports (`CA` to `CG`, `DP`) are counted
together over their group.

**Wording never fails a design.** The check fails only on structure: `spec.yaml` declares the group at the board's width and the top declares fewer bits.

| Case | What happens | Who is told |
|---|---|---|
| `spec.yaml` declares the port narrower than the board's, and a left-out pin is a digit's (the board data says what it is for, or it is in a resource group) or its board name appears in the request, a requirement or an answer | one question, once per run: give the port the board's width, or keep it narrower if leaving the pins unconnected is what the customer wants. Nothing fails | the Clarifier |
| `spec.yaml` declares the board's width and the top declares fewer bits | lint fails; `check_constraints` fails from the constraints stage on | the RTL writer |
| the top declares the bits and `design.xdc` places too few | advice naming `design.xdc` | the reader of the lint or constraints output |
| the top is narrow because the specification is | advice; the port is not to be changed against the specification | the RTL writer |
| a digit's pin, or a pin named in the text, left out and not declared by the specification | advice | the RTL writer |
| a plain bus used in part (4 of 16 LEDs), no left-out pin named | nothing | nobody |

In the clarify, board-and-device-planning and rtl-design-creation stages `check_constraints` prints these as advice: their roles either cannot change the RTL or have
lint for it.

`FDA-CON-14` (every top port has a constraint) works per port, not per bit: it says the same with seven of eight bits placed as with all eight (tested). So before the
build, the advice above is what names `design.xdc`.

The first version of this rule also failed a design where the request's wording named a left-out pin. A code review showed it read "do not drive the decimal point" as
asking for it, and missed a request when another word of the same sentence said "unused". Matching words cannot tell these apart, so wording now only decides whether a
plain bus is worth a question.

The counts behind the rule are in [results](../results/358_board_widths/README.md).

## What it does not do

- A customer who names a pin and a specification that drops it are not caught by any gate: the Clarifier is asked once and its answer stands.
- Widths are read only from a plain number in `spec.yaml` and one packed range `[n:0]` on the top. A parameterised width (`[W-1:0]`), a packed two-dimensional port
  (`[3:0][7:0]`) and a range not ending at zero (`[8:1]`) are not read, and a width that is not read never fails.
- VHDL widths are not read either: a VHDL top gets advice through `design.xdc` on Vivado boards, never a failure.
- A bit inside a declared width that nothing assigns is left to lint (`verilator -Wall`, UNDRIVEN). For VHDL, lint is GHDL and no such check is made.
- Only outputs that are partly driven are judged. A board port the design does not use at all is not.
- Nothing is said here about what an undriven pin does on the board.

`python -m flow.pin_groups <design folder> --board <board>` prints the report-only record for one design.
