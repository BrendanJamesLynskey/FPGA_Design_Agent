#!/usr/bin/env python3
"""Brief 318: labeller 1's labels (this executor, Sonnet 5.5), written from the item text, the merged briefs' reports (307, 309, 310, 312, 313) and the
fixes that followed, before any map existed. Writes labels_a.json; every name must be in catalogue.json."""
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent
RPT_RST = ["reading-timing-reports", "sta-report-interpretation", "reset-strategy", "xdc-exceptions-right-and-masking", "timing-closure", "clock-domain-crossing"]
RPT_MUX = ["amd-clock-mux-constraints", "amd-clock-mux-switching", "reading-timing-reports", "xdc-clock-definitions", "timing-checks-clock-relationships", "sta-report-interpretation"]
RPT_GRAY = ["xdc-cdc-crossing-margin-method", "clock-domain-crossing", "reading-timing-reports", "timing-closure", "amd-clock-mux-constraints", "xdc-exceptions-right-and-masking"]
RES = ["synthesis", "zynqmp-bram-uram-dsp48e2-carry8", "vivado-inference-templates", "board-and-device-planning", "vivado-inference-templates-datapath"]
EXC = ["xdc-exceptions-right-and-masking", "xdc-precedence-order-and-scoping", "xdc-cdc-crossing-margin-method", "constraints", "xdc-clock-definitions"]
MUXEXC = ["xdc-exceptions-right-and-masking", "amd-clock-mux-constraints", "xdc-precedence-order-and-scoping", "xdc-clock-definitions", "constraints", "timing-checks-clock-relationships"]
STDMUX = ["amd-clock-mux-switching", "amd-clock-mux-constraints", "rtl-design-creation", "clock-domain-crossing"]
OOCROW = ["xdc-exceptions-right-and-masking", "xdc-cdc-crossing-margin-method", "xdc-precedence-order-and-scoping", "clock-domain-crossing", "fifo-design", "constraints"]
NORUN = ["rtl-design-creation", "non-project-flow-and-checkpoints", "implementation"]
L = {
    "F001": RPT_RST, "F013": RPT_MUX, "F015": RPT_RST, "F016": RPT_GRAY, "F032": RPT_MUX,
    "F002": ["xdc-cdc-crossing-margin-method", "timing-closure", "zynqmp-clock-enabled-synchroniser", "clock-domain-crossing", "reading-timing-reports"],
    "F003": RES + ["dsp-filter-structures"],
    "F004": ["synthesis", "zynqmp-bram-uram-dsp48e2-carry8", "vivado-inference-templates", "board-and-device-planning"],
    "F005": ["synthesis", "dsp-filter-structures", "zynqmp-bram-uram-dsp48e2-carry8", "vivado-inference-templates-datapath", "board-and-device-planning", "rtl-design-creation"],
    "F006": ["vivado-inference-templates", "zynqmp-bram-uram-dsp48e2-carry8", "memories-and-register-files", "memory-and-arithmetic-inference", "synthesis"],
    "F007": ["synthesis", "board-and-device-planning", "zynqmp-bram-uram-dsp48e2-carry8", "vivado-inference-templates-datapath"],
    "F008": ["xdc-exceptions-right-and-masking", "xdc-precedence-order-and-scoping", "xdc-cdc-crossing-margin-method", "constraints", "timing-checks-clock-relationships", "xdc-clock-definitions"],
    "F009": ["xdc-exceptions-right-and-masking", "xdc-precedence-order-and-scoping", "xdc-cdc-crossing-margin-method", "constraints", "timing-checks-clock-relationships", "xdc-clock-definitions"],
    "F010": ["xdc-exceptions-right-and-masking", "xdc-precedence-order-and-scoping", "constraints", "xdc-coverage-and-audit-checks", "xdc-cdc-crossing-margin-method", "synthesis"],
    "F011": STDMUX, "F012": NORUN, "F020": NORUN,
    "F014": ["reading-timing-reports", "sta-report-interpretation", "timing-closure", "xdc-cdc-crossing-margin-method", "xdc-exceptions-right-and-masking", "constraints"],
    "F017": ["xdc-coverage-and-audit-checks", "constraints", "xdc-clock-definitions", "timing-checks-clock-definitions", "synthesis", "xdc-constraints-basics"],
    "F018": ["timing-checks-clock-relationships", "timing-checks-clock-definitions", "drc-closure", "drc-and-cdc-report-triage", "synthesis", "reading-timing-reports"],
    "F019": ["drc-and-cdc-report-triage", "clock-domain-crossing", "xdc-cdc-crossing-margin-method", "drc-closure", "constraints"],
    "F021": ["xdc-exceptions-right-and-masking", "timing-checks-clock-relationships", "xdc-cdc-crossing-margin-method", "drc-closure", "constraints", "xdc-precedence-order-and-scoping"],
    "F022": ["timing-checks-clock-relationships", "timing-checks-clock-definitions", "drc-closure", "drc-and-cdc-report-triage", "synthesis"],
    "F023": ["xdc-exceptions-right-and-masking", "xdc-precedence-order-and-scoping", "xdc-cdc-crossing-margin-method", "constraints", "xdc-clock-definitions"],
    "F024": MUXEXC, "F025": MUXEXC, "F031": MUXEXC,
    "F026": ["drc-and-cdc-report-triage", "clock-domain-crossing", "xdc-cdc-crossing-margin-method", "drc-closure", "amd-clock-mux-constraints"],
    "F027": ["amd-clock-mux-switching", "amd-clock-mux-constraints", "rtl-design-creation", "self-check-and-cocotb", "v2-tests-assertions-formal", "rtl-debugging"],
    "F028": ["constraints", "xdc-coverage-and-audit-checks", "xdc-constraints-basics", "xdc-precedence-order-and-scoping", "xdc-clock-definitions"],
    "F029": ["reading-timing-reports", "xdc-cdc-crossing-margin-method", "amd-clock-mux-constraints", "xdc-clock-definitions", "timing-closure", "constraints"],
    "F030": ["timing-checks-clock-definitions", "amd-clock-mux-constraints", "xdc-clock-definitions", "xdc-coverage-and-audit-checks", "constraints", "xdc-cdc-crossing-margin-method"],
    "F033": ["drc-closure", "drc-and-cdc-report-triage", "synthesis", "constraints"],
    "F034": ["amd-clock-mux-switching", "amd-clock-mux-constraints", "rtl-design-creation", "clock-enables-not-gated-clocks", "ultrafast-rtl-checklist"],
    "F035": ["constraints", "board-and-device-planning", "xdc-constraints-basics", "kr260-clocks-and-pl-io", "zynqmp-pin-planning-hp-hd-banks"],
    "F036": ["constraints", "board-and-device-planning", "xdc-constraints-basics", "kr260-clocks-and-pl-io", "zynqmp-pin-planning-hp-hd-banks"],
    "F037": ["xdc-exceptions-right-and-masking", "xdc-cdc-crossing-margin-method", "xdc-precedence-order-and-scoping", "constraints", "clock-domain-crossing", "fifo-design"],
    "F038": ["timing-checks-clock-relationships", "xdc-cdc-crossing-margin-method", "xdc-exceptions-right-and-masking", "clock-domain-crossing", "drc-closure", "reading-timing-reports"],
    "F039": OOCROW, "F040": OOCROW, "F041": OOCROW, "F042": OOCROW,
    "F043": ["xdc-cdc-crossing-margin-method", "xdc-exceptions-right-and-masking", "fifo-design", "vivado-inference-templates", "zynqmp-bram-uram-dsp48e2-carry8", "xdc-precedence-order-and-scoping"],
    "S01": ["clock-domain-crossing", "axi4-lite-slave-and-master-design", "bus-and-register-interfaces", "counters-timers-and-edges", "gth-clocking-plls-and-line-rates", "xdc-clock-definitions"],
    "S02": ["memories-and-register-files", "vivado-inference-templates", "power-up-values-amd-and-altera", "bus-and-register-interfaces", "axi4-lite-slave-and-master-design", "fsm-design"],
    "S03": ["crc-lfsr-and-line-codes", "bus-and-register-interfaces", "axi4-lite-slave-and-master-design", "counters-timers-and-edges", "ethernet-mac-rmii-and-fcs", "pipelining-and-latency"],
    "S04": ["dsp-filter-structures", "fixed-point-and-dsp-datapaths", "zynqmp-dsp-registers-cascades-fmax", "vivado-inference-templates-datapath", "fifo-design", "zynqmp-mmcme4-plle4-and-buffers"],
    "S05": ["clock-domain-crossing", "fifo-design", "xdc-cdc-crossing-margin-method", "gth-clocking-plls-and-line-rates", "crc-lfsr-and-line-codes", "bus-and-register-interfaces"],
    "S06": ["amd-clock-mux-switching", "amd-clock-mux-constraints", "clock-domain-crossing", "xdc-cdc-crossing-margin-method", "xdc-clock-definitions", "counters-timers-and-edges"],
}
# stop items: the labels of the failure the stop names
L["F003"] = RES + ["dsp-filter-structures"]
cat = {r["name"] for r in json.loads((HERE / "catalogue.json").read_text())}
items = [i["id"] for i in json.loads((HERE / "items.json").read_text())["items"]]
missing = [i for i in items if i not in L]
bad = {k: [n for n in v if n not in cat] for k, v in L.items() if any(n not in cat for n in v)}
assert not missing, missing
assert not bad, bad
out = {k: list(dict.fromkeys(L[k])) for k in items}
assert all(1 <= len(v) <= 6 for v in out.values())
(HERE / "labels_a.json").write_text(json.dumps(out, indent=1) + "\n")
print(len(out), "items labelled")
