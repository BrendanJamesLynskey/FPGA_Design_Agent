# Board port widths, and pin groups driven in part

A request for a counter on a two-digit display once ended with a specification that gave each seven-segment port 7 bits. The board's ports are 8 bits wide, the eighth
being the decimal point. The eighth pin of each digit was never driven, and no gate said so. Two things now guard this.

## The widths are given to every role

Code adds to every role's request (beside the left-to-right note) the board's ports of more than one bit, read from the board's own pin file (the master XDC, or the
Quartus pin list), with the ordered groups of `board.yaml`'s `resources` that join single-bit ports (the Nexys A7's cathodes CA to CG and DP). What a bit is for is said
only where the pin list's own note says it (the DE10-Lite's bit 7). The note states facts and does not ask a design to use every pin (`agent/core/boards.py`,
`widths_note`).

A board with no pin file, or with no port of more than one bit, gets no note: `kv260` has no pin file, and the `ultra96_v2` pin file has single-bit ports only.

## FDA-CON-20: a group the top drives in part

A group is a multi-bit board port, or one of those resource groups. A pin is driven when an output of the top is on it, whatever it is tied to: on a Vivado board the
pins are read from `design.xdc`, on a Quartus board from the port names. A group with a pin on an input is not judged.

| Case | What happens | Who is told |
|---|---|---|
| `spec.yaml` declares the port narrower than the board's, and the request, a requirement or an answer names a pin that would be left out | the clarify stage fails | the Clarifier |
| the same, nobody names the pin, and it is a digit's (the board data says what it is for, or it is in a resource group) | one note to the Clarifier, once per run; nothing fails | the Clarifier |
| the top leaves out a pin that is named (or a meaningful one the specification itself declares), and the specification is not the narrow one | lint and `check_constraints` fail | the RTL writer |
| the top is narrow because the specification is | advice in the lint output; nothing fails | the RTL writer, who is told not to change the port against the specification |
| a digit's pin left out and unnamed | advice | the RTL writer |
| a plain bus used in part (4 of 16 LEDs), unnamed | nothing | nobody |

A sentence that says a pin is unused or not connected does not count as naming it.

The rule was chosen after a report-only count over kept designs ([results](../results/358_board_widths/README.md)).

## What it does not do

- A bit inside a declared width that nothing assigns is left to lint (`verilator -Wall`, UNDRIVEN). For VHDL, lint is GHDL and no such check is made.
- VHDL is judged on Vivado boards through `design.xdc` only.
- Whether a pin is "named" is read from wording. A request that asks for a decimal point on one digit can be read as naming every digit's decimal point; the cure is to
  drive the pin with a constant.
- Only outputs that are partly driven are judged. A board port the design does not use at all is not.
- Nothing is said here about what an undriven pin does on the board.

`python -m flow.pin_groups <design folder> --board <board>` prints the report-only record for one design.
