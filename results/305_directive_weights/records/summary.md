### fir16 (4.0 ns)

| arm | WNS (ns) | tool Fmax (MHz) | placement after place | placement after route | routing | wall (s) | peak anon / charged (MiB) | note |
|---|---|---|---|---|---|---|---|---|
| baseline (303) | -4.532 | 117.2 | `5258b95cd038` | `5258b95cd038` | `b0708ab38da8` | 426.2 | 1748 / 1820 |  |
| ExtraNetDelay_high (303) | -4.207 | 121.8 | `5bb6925f84ed` | `5bb6925f84ed` | `82e655e735a1` | 1413.3 | 1747 / 2022 |  |
| extra_netdelay set (305) | -4.224 | 121.6 | `b030230043d1` | `69cd6768bf94` | `dbefaa3594cb` | 1803.1 | 1751 / 1873 |  |

Same placement hash after route as the bare directive: **False**; bare directive minus set WNS: 0.017 ns.

### udp_tx_6p5ns (6.5 ns)

| arm | WNS (ns) | tool Fmax (MHz) | placement after place | placement after route | routing | wall (s) | peak anon / charged (MiB) | note |
|---|---|---|---|---|---|---|---|---|
| baseline (303) | -0.926 | 134.7 | `19817e494c8d` | `19817e494c8d` | `af521eed49b5` | 180.4 | 1756 / 1798 |  |
| ExtraNetDelay_high (303) | -0.816 | 136.7 | `297e42de6542` | `297e42de6542` | `574fd4980e90` | 724.0 | 1749 / 1981 |  |
| extra_netdelay set (305) | -0.818 | 136.6 | `c2c67ee411aa` | `c2c67ee411aa` | `bd442cbba53e` | 866.2 | 1749 / 1929 |  |

Same placement hash after route as the bare directive: **False**; bare directive minus set WNS: 0.002 ns.

### Decision rule

Branch **(c)** fired: neither (a) nor (b): weights kept.

### fir64_8ns (8.0 ns), not in the rule

| arm | WNS (ns) | tool Fmax (MHz) | placement after place | placement after route | routing | wall (s) | peak anon / charged (MiB) | note |
|---|---|---|---|---|---|---|---|---|
| baseline | -0.189 | 122.1 | `065e234d42db` | `065e234d42db` | `16ac182fef07` | 404.9 | 1774 / 1912 |  |
| ExtraNetDelay_high | -0.105 | 123.4 | `03509f9f9887` | `03509f9f9887` | `6e91d2446dac` | 1529.1 | 1775 / 1912 |  |

Directive minus baseline WNS: 0.084 ns (not above the 0.1 ns margin).

