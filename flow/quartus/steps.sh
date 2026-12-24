#!/usr/bin/env bash
# steps.sh: the Quartus tools of one build, in order, inside run_quartus.sh's memory-capped scope (brief 352). Run in the build directory.
#   steps.sh <quartus bin dir> <flow/quartus dir> <top> <stop: rtl|synth|bitstream> <python>
# rtl: analysis and elaboration only. synth: synthesis, the post-synthesis timing netlist queries (async_inputs.tcl) and Design Assistant on the
# stand-in family (structure.py). bitstream: synth, then the fitter, the assembler and the timing analyser. A failing tool of the design's own build
# stops it; the queries and Design Assistant never do (their gates are then not judged, with the reason). After the timing analyser the
# constraint reports are made (constraint_checks.tcl, brief 368).
set -uo pipefail
B="$1" HERE="$2" top="$3" stop="$4" PY="$5"
if [ "$stop" = rtl ]; then
  "$B/quartus_map" --analysis_and_elaboration "$top"; rc=$?
  [ -f "$top.map.rpt" ] && mv "$top.map.rpt" elaboration.map.rpt
  exit "$rc"
fi
"$B/quartus_map" "$top" || exit $?
"$B/quartus_sta" -t "$HERE/async_inputs.tcl" "$top" post_map.sta.rpt async_inputs.txt || echo "steps: the post-synthesis queries failed; their gates are not judged"
if (cd "$HERE/../.." && "$PY" -m flow.quartus.structure "$OLDPWD" "$top"); then
  (cd design_assistant && { "$B/quartus_map" "$top" && "$B/quartus_drc" --post_syn=on "$top"; } >da.txt 2>&1)
  # synthesis messages are the design's own build's business: keep an error of it, and everything Design Assistant says
  { grep -E '^Error' design_assistant/da.txt; sed -n '/Running Quartus Prime Design Assistant/,$p' design_assistant/da.txt; } >design_assistant.log
fi
[ "$stop" = synth ] && exit 0
"$B/quartus_fit" "$top" && "$B/quartus_asm" "$top" && "$B/quartus_sta" "$top" || exit $?
# brief 368: the reports the gates on skew, net delay and cut bounds read. It never stops the build: without its END line those gates fail.
timeout -k 10 600 "$B/quartus_sta" -t "$HERE/constraint_checks.tcl" "$top" || echo "steps: the constraint reports failed; their gates fail"
exit 0
