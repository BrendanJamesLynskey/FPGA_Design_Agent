### fir16 (4.0 ns)

| arm | WNS (ns) | tool Fmax (MHz) | placement after place | placement after route | routing | verdict vs baseline | duplicate of | wall (s) | wall / baseline | peak anon (MiB) | peak incl. cache (MiB) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | -4.532 | 117.2 | `5258b95cd038` | `5258b95cd038` | `b0708ab38da8` | baseline |  | 426.2 | 1.0 | 1748 | 1820 |
| Explore | -4.577 | 116.6 | `57f8d8c3e0e6` | `57f8d8c3e0e6` | `2f6ae6b9b7d5` | ties |  | 329.6 | 0.77 | 1752 | 1967 |
| AltSpreadLogic_high | -4.315 | 120.3 | `c158b8a57d35` | `c158b8a57d35` | `b11bfaf2302a` | helps |  | 831.3 | 1.95 | 1749 | 1883 |
| ExtraNetDelay_high | -4.207 | 121.8 | `5bb6925f84ed` | `5bb6925f84ed` | `82e655e735a1` | helps |  | 1413.3 | 3.32 | 1747 | 2022 |

Best WNS: -4.207 ns, arm `ExtraNetDelay_high`.

### udp_tx_6p5ns (6.5 ns)

| arm | WNS (ns) | tool Fmax (MHz) | placement after place | placement after route | routing | verdict vs baseline | duplicate of | wall (s) | wall / baseline | peak anon (MiB) | peak incl. cache (MiB) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| baseline | -0.926 | 134.7 | `19817e494c8d` | `19817e494c8d` | `af521eed49b5` | baseline |  | 180.4 | 1.0 | 1756 | 1798 |
| Explore | -0.912 | 134.9 | `0f4a8825d661` | `0f4a8825d661` | `7aa0e515f478` | ties |  | 271.7 | 1.51 | 1752 | 1883 |
| AltSpreadLogic_high | -0.923 | 134.7 | `a40b91fc2b2f` | `a40b91fc2b2f` | `b1015f873f1c` | ties |  | 328.1 | 1.82 | 1748 | 1781 |
| ExtraNetDelay_high | -0.816 | 136.7 | `297e42de6542` | `297e42de6542` | `574fd4980e90` | helps |  | 724.0 | 4.01 | 1749 | 1981 |

Best WNS: -0.816 ns, arm `ExtraNetDelay_high`.

### Cells (design x directive)

helps 3, hurts 0, ties 3; duplicate placements: 0

| design | directive | WNS minus baseline WNS (ns) | verdict | duplicate of |
|---|---|---|---|---|
| fir16 | Explore | -0.045 | ties |  |
| fir16 | AltSpreadLogic_high | 0.217 | helps |  |
| fir16 | ExtraNetDelay_high | 0.325 | helps |  |
| udp_tx_6p5ns | Explore | 0.014 | ties |  |
| udp_tx_6p5ns | AltSpreadLogic_high | 0.003 | ties |  |
| udp_tx_6p5ns | ExtraNetDelay_high | 0.11 | helps |  |

### Repeat

| build pair | verdict | WNS (ns) | wall (s) | fields that differ |
|---|---|---|---|---|
| udp_tx_6p5ns/AltSpreadLogic_high | repeatable | -0.923 / -0.923 | 328.1 / 324.1 |  |
| udp_tx_6p5ns/ExtraNetDelay_high | repeatable | -0.816 / -0.816 | 724.0 / 723.2 |  |
