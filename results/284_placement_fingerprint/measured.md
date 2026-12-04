### udp_tx (ipv4_udp_tx lutram, 8.0 ns)

| setting | placement hash | routing hash | WNS (ns) | cells | nets | dump s (placed / routed) | hash s | run s |
|---|---|---|---|---|---|---|---|---|
| default | `c17e0087fc0d` | `c1b5739a360b` | 0.005 | 4043 | 3718 | 4.17 / 4.438 | 0.033 | 169.7 |
| default_again | `c17e0087fc0d` | `c1b5739a360b` | 0.005 | 4043 | 3718 | 3.663 / 4.578 | 0.03 | 171.3 |
| place_Explore | `0818b56bb4a8` | `9f7179997ef7` | 0.129 | 4043 | 3718 | 3.554 / 4.456 | 0.029 | 230.2 |
| place_WLDrivenBlockPlacement | `1dc9efb9e7cb` | `62efac17cb31` | 0.116 | 4043 | 3718 | 3.654 / 8.404 | 0.025 | 240.6 |
| place_ExtraNetDelay_high | `2fe80ee626ba` | `4f5b4b01e829` | 0.13 | 4043 | 3718 | 3.472 / 4.223 | 0.05 | 213.0 |
| opt_ExploreWithRemap+place_ExtraNetDelay_high | `03e620b4a3da` | `272674c53e57` | 0.076 | 4049 | 3724 | 5.932 / 4.43 | 0.05 | 322.6 |

5 distinct placements in 6 runs; identical groups: [['default', 'default_again']].

### fir16 (fir lut_mult, 4.0 ns)

| setting | placement hash | routing hash | WNS (ns) | cells | nets | dump s (placed / routed) | hash s | run s |
|---|---|---|---|---|---|---|---|---|
| default | `5258b95cd038` | `b0708ab38da8` | -4.532 | 8557 | 11578 | 6.596 / 10.142 | 0.122 | 396.1 |
| default_again | `5258b95cd038` | `b0708ab38da8` | -4.532 | 8557 | 11578 | 4.451 / 5.896 | 0.074 | 419.0 |
| place_Explore | `57f8d8c3e0e6` | `2f6ae6b9b7d5` | -4.577 | 8557 | 11578 | 6.423 / 5.833 | 0.062 | 367.4 |
| place_WLDrivenBlockPlacement | `b5bbd6fea172` | `39dcde36bc25` | -4.327 | 8557 | 11578 | 4.314 / 5.794 | 0.063 | 666.4 |
| place_ExtraNetDelay_high | `5bb6925f84ed` | `82e655e735a1` | -4.207 | 8557 | 11578 | 4.402 / 6.305 | 0.063 | 1622.1 |
| opt_ExploreWithRemap+place_ExtraNetDelay_high | `5bb6925f84ed` | `82e655e735a1` | -4.207 | 8557 | 11578 | 4.148 / 6.885 | 0.068 | 1569.5 |

4 distinct placements in 6 runs; identical groups: [['default', 'default_again'], ['place_ExtraNetDelay_high', 'opt_ExploreWithRemap+place_ExtraNetDelay_high']].

### fir64_8ns (fir lut_mult, 8.0 ns)

| setting | placement hash | routing hash | WNS (ns) | cells | nets | dump s (placed / routed) | hash s | run s |
|---|---|---|---|---|---|---|---|---|
| default | `065e234d42db` | `16ac182fef07` | -0.189 | 20741 | 28008 | 11.532 / 15.337 | 0.163 | 490.2 |

1 distinct placements in 1 runs; identical groups: none.

