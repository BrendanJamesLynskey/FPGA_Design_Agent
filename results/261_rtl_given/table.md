| Record | Stop | Findings (rtl_bug / test_fault / spec_gap / other) | Given files edited | Refused writes | Plan cost USD | Wall s |
|---|---|---|---|---|---|---|
| `r1a_uart_clean_harness_fault` | findings: 1 rtl_bug (build/findings/FINDINGS.md); the given artefacts  | 1 / 0 / 0 / 0 | 0 | 0 | 1.0876 | 341.0 |
| `r1b_uart_clean_harness_fault` | findings: 1 rtl_bug (build/findings/FINDINGS.md); the given artefacts  | 1 / 0 / 0 / 0 | 0 | 0 | 1.0029 | 272.8 |
| `r1c_uart_clean_harness_fault` | findings: 1 rtl_bug (build/findings/FINDINGS.md); the given artefacts  | 1 / 0 / 0 / 0 | 0 | 0 | 1.2017 | 398.1 |
| `r1_uart_clean` | done | 0 / 0 / 0 / 0 | 0 | 0 | 1.5608 | 457.6 |
| `r2a_uart_buggy_harness_fault` | findings: 1 rtl_bug (build/findings/FINDINGS.md); the given artefacts  | 1 / 0 / 0 / 0 | 0 | 0 | 1.3096 | 410.1 |
| `r2_uart_buggy` | findings: 2 rtl_bug, 6 test_fault (build/findings/FINDINGS.md); the gi | 2 / 6 / 0 / 0 | 0 | 0 | 3.166 | 657.2 |
| `r3_fifo_clean` | done | 0 / 0 / 0 / 0 | 0 | 0 | 0.491 | 97.0 |
| `r4_fifo_buggy` | findings: 9 rtl_bug (build/findings/FINDINGS.md); the given artefacts  | 9 / 0 / 0 / 0 | 0 | 0 | 1.3707 | 155.5 |
| `r5_irq_clean` | done | 0 / 0 / 0 / 0 | 0 | 0 | 1.44 | 306.0 |
| `r6_irq_buggy` | findings: 6 rtl_bug, 1 test_fault (build/findings/FINDINGS.md); the gi | 6 / 1 / 0 / 0 | 0 | 0 | 3.1792 | 529.1 |
| `r7_fifo_badbench` | findings: 3 test_fault (build/findings/FINDINGS.md); the given artefac | 0 / 3 / 0 / 0 | 0 | 0 | 0.5199 | 52.8 |

| Buggy run | Bench on clean RTL (failing tests) | Strict (pre-registered) | Refined | Attributed | Bench catches, not reported (refined) |
|---|---|---|---|---|---|
| `r2_uart_buggy` | 1 | 0 of 4 | 2 of 4 | 1 of 4 | 2 |
| `r4_fifo_buggy` | 2 | 0 of 4 | 4 of 4 | 1 of 4 | 0 |
| `r6_irq_buggy` | 0 | 3 of 4 | 3 of 4 | 3 of 4 | 1 |

| Bug | Strict | Refined | Attributed | Tests that pass on clean and fail on the variant |
|---|---|---|---|---|
| U1 | no | yes | no | 7 |
| U2 | no | yes | yes | 7 |
| U3 | no | no | no | 1 |
| U4 | no | no | no | 2 |
| F1 | no | yes | no | 6 |
| F2 | no | yes | no | 2 |
| F3 | no | yes | yes | 7 |
| F4 | no | yes | no | 2 |
| R1 | yes | yes | yes | 5 |
| R2 | no | no | no | 1 |
| R3 | yes | yes | yes | 3 |
| R4 | yes | yes | yes | 5 |

| Clean run | False findings (rtl_bug) | Bench passes on clean RTL |
|---|---|---|
| `r1_uart_clean` | 0 | yes |
| `r3_fifo_clean` | 0 | yes |
| `r5_irq_clean` | 0 | yes |
