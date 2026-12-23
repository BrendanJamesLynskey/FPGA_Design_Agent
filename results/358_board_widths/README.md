# Board port widths, and pin groups driven in part (brief 358)

Every role is now given the widths of the board's multi-bit ports, and a check looks for a board pin group the top drives in part. This folder holds the count made
before the check's verdict was chosen and the gate replay. See [docs/board_pin_groups.md](../../docs/board_pin_groups.md) for what the two
changes do.

## The fault, on a neutral design

A counter on the DE10-Lite shows 0 to 9 on `HEX0`, `HEX1` stays blank, and the request says no decimal point is lit. With 7-bit digit ports the eighth pin of each
digit is on no output. The tests (`agent/tests/test_358b_pin_groups.py`) seed this and the variants around it.

## The rule, and the count under it

The check fails a design only where `spec.yaml` declares a board port at its full width and the top declares fewer bits. A specification that is itself narrow is put to
the Clarifier once, as a question. What the request says fails nothing ([the rule](../../docs/board_pin_groups.md)).

Kept designs counted: 131. Passing hidden tests (the public reference designs count as passing): 65. Records:
[counts.json](counts.json), made by [count.py](count.py). Designs without hidden tests are in neither the passing nor the failing number.

| Set | Designs | Pass hidden tests | With a group driven in part | of those passing | Failed by the rule | Question to the Clarifier |
|---|---|---|---|---|---|---|
| repository designs | 31 | 0 (no hidden tests) | 5 | 0 | 0 | 0 |
| public reference designs | 57 | 57 | 1 | 1 | 0 | 0 |
| December success-rate runs, finished | 33 | 8 | 0 | 0 | 0 | 0 |
| December success-rate runs, attempt 2 | 6 | no grade | 0 | 0 | 0 | 0 |
| gate replay corpus (not already above) | 4 | no grade | 0 | 0 | 0 | 0 |

The six designs with a partly driven group use a plain bus in part, and none has a specification declaring more than it drives:

| Design | Group | Pins driven | A real fault? |
|---|---|---|---|
| c16_nexys_aes_uart (reference, passes) | LED | 1 of 16 | no |
| b30_hil_audio | LED | 2 of 16 | no |
| b30_hil_audio_pinfault | LED | 3 of 16 | not of this kind: its planted fault puts another output on an LED pin |
| b59a_axi_tx | LED | 2 of 16 | no |
| b63d_nexys_net | LED | 4 of 16 | no |
| b304_nexys_realpin | JA | 1 of 8 | no |

A rule that failed every partly driven group would fail good designs. 26 of the kept specifications declare an output narrower than the board's (LEDs), none of a digit
and none naming a pin left out, so no question is asked about them.

Limit of the evidence: no passing design in the count drives a digit group in part, and none declares a port it drives in part, so the zero says little about how often
the failing form would be wrong.

## Gate replay

[replay_expect.yaml](replay_expect.yaml) was written first and predicts no change. [replay.log](replay.log): no change against the baseline; exit code 2 for the one kept
run whose evidence changed after it was recorded (known since brief 356). The replay reads saved evidence and does not run lint again, so it cannot show the rule's effect.

## Records

- [counts.json](counts.json): the count, one record per kept design; [count.py](count.py) made it.
- [replay_expect.yaml](replay_expect.yaml) and [replay.log](replay.log): the gate replay.

## Reproduce

The count needs the kept design folders, which are not all published: `python3 results/358_board_widths/count.py <sets.json> <out.json>` (the format of `sets.json` is in
the script). The tests of the rule need no record: `python -m pytest agent/tests/test_358a_board_widths.py agent/tests/test_358b_pin_groups.py`.

## Known gaps and limits

- No passing design in the count drives a digit group in part, so the zero false failures rests on plain buses.
- The replay cannot show the rule's effect: it does not run lint again.
- Nothing here shows that a role writes anything different because it is given the widths: no live comparison is reported, and no agent run to a bitstream was made.
- What the check does not look at is listed in [docs/board_pin_groups.md](../../docs/board_pin_groups.md).
