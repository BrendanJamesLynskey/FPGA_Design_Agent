# inputs

The user's inputs area (brief 261): specifications, RTL folders and test folders that a run takes as **given artefacts** when one of its services is off (`--given-spec`, `--given-rtl`, `--given-tests`, or the Navigator's choosers, which list what is in here). The agent copies a given artefact into the run's design and locks it for the whole run; it never edits what is in this folder.

- `b261/`: the three designs of brief 261 (`uart_rx`, `sync_fifo`, `irq_regs`): the specification (`spec.md`), the clean RTL (`rtl_clean/`), the RTL with four planted bugs (`rtl_buggy/`, added after the runs) and, for `sync_fifo`, a given bench with one wrong expectation (`tests_badbench/`). Results: [results/261_rtl_given](../results/261_rtl_given/README.md).
