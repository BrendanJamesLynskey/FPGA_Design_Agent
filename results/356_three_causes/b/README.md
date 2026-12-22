# Brief 356 B: which seven-segment digit is on the left

A design from the December success-rate runs (`t2_sevenseg_marquee`) scrolled its text the wrong way round: it put the first character on digit 0. On the Nexys A7 the
leftmost digit is digit 7. The board file did not say so, no role was told, and the run's own design notes listed it as an open question.

The order is now in the board file (`left_to_right` in `boards/<board>/board.yaml`), with the page or figure it was read from, and code adds it to the request of every
role that writes the specification, the model, the tests or the RTL. It is added in one place (`run_role` in `agent/graph/run.py`), so repairs and later stages have it too.
No private prompt changed.

## What was checked

* **The source.** Digilent Nexys A7 Reference Manual, Figure 9.1 draws AN7 on the leftmost digit and AN0 on the rightmost. Section 9.1 agrees: 1 on AN0 and 7 on AN1 reads "71".
* **Delivery.** [Tests](../../../agent/tests/test_356b_board_order.py) read the text in the request of each of the four roles, directly and through a whole stage visit; a board
  with another order gets its own.
* **On a copy of the December design, the digit order alone is not enough.** As recorded, 1 of 7 hidden tests pass. With only the order reversed, 4 of 7 pass: the
  raw segment, window and dimming tests are fixed. Three still fail, for other reasons: what the design does with an out-of-range length,
  and that it does not restart the scroll timer when the position is written, which the hidden specification requires.
* **A seeded fault still fails.** The task's reference design passes 7 of 7; with the same reversal put into it, 2 of 7.
* [expect.yaml](expect.yaml) and [replay.log](replay.log): the expect file (no verdict change), written before the gate replay, and the replay: 0 changed.
  [grades.json](grades.json) holds the four grader results.

## The other boards

| Board | Read from the manual | Not stated |
|---|---|---|
| Nexys A7-100T, Basys 3 | digits, LEDs, switches: highest index on the left | |
| DE10-Lite | digits HEX5 to HEX0, LEDs, switches: highest index on the left | the two buttons are one above the other |
| Arty A7-35T and A7-100T, Arty S7-50, Zybo Z7-10 and Z7-20 | LEDs, switches, buttons: highest index on the left | |
| Genesys 2, Nexys Video, ZedBoard | LEDs, switches: highest index on the left | |
| Cora Z7-07S and Z7-10 | buttons: BTN1 on the left | |
| Cmod A7-35T | | LEDs, buttons: the manual has a circuit drawing only |
| PYNQ-Z2 | | LEDs, switches, buttons: the photograph shows no index |
| ZCU104 | | LEDs, switches, buttons: the manual could not be fetched, so this was not checked |
| AUP-ZU3, KR260, STEMlab 125-14 | | LEDs (and the AUP-ZU3's switches and buttons): no labelled figure found |
| KV260, Ultra96-V2, ADALM-Pluto | | no indexed row in the pin list |

## Reproduce

```
python -m pytest agent/tests/test_356b_board_order.py flow/tests/test_95_boards.py
python -m flow.gate_replay --expect results/356_three_causes/b/expect.yaml
```

## A fault found while testing this change

The board files' new block was first called physical order. The settings interview takes any board key with "phy" in its name for an Ethernet PHY, so it would have proposed the block
to the customer as one. The full agent test suite found it before the merge; the block is now `left_to_right`, and a test holds the two apart.

## Known gaps and limits

* The December scores stand and are not rescored. The change comes from one run, and no new agent run was made: the tests show that the text arrives, not that a model follows it.
* The orders were read by eye from the manuals' figures and photographs (Digilent's from Internet Archive copies), not checked on a board. The Nexys A7 digit order agrees with
  the bring-up notes of `designs/t1_dimmer_counter`.
* The remaining three failures of the December design are behaviour the request did not ask for, or did not settle, and are left to a later change.
* The gate replay exits 2: one kept run folder (333a2_p2_bram_rom_r1) was changed after it was recorded, so it is not replayed. This was so before this change.
