#!/usr/bin/env bash
# run_vivado.sh: the memory-safe local Vivado runner.
#
#   flow/run_vivado.sh designs/<name> [base|ila|both]      (default: base)
#   flow/run_vivado.sh designs/<name> program|program-ila  (program the board's SRAM:
#       hands over to flow/program.py, which applies the same guard rails, the
#       USB-power gate and the build-stamp check; flash is never written)
#
# For each variant it:
#   1. refuses to start if another Vivado is running, or if MemAvailable is
#      below MIN_AVAIL_GB (default 7), and says why;
#   2. writes build/<variant>/inputs.tcl (flow/prepare.py);
#   3. reuses an earlier build of the same inputs where it can (flow/build_cache.py,
#      brief 33): the same flow key and the requested stage already reached is a
#      cache hit (no Vivado, the gates re-run); an earlier stage reached resumes
#      from its post_synth.dcp or post_route.dcp; FDA_BUILD_CACHE=0 turns this off;
#   4. otherwise runs Vivado in batch mode in a transient systemd scope capped at
#      MemoryMax=6G, under nice 15, with FDA_VIVADO_THREADS threads (default 2;
#      flow/build.tcl; _handoff/take_heavy_slot.sh --env sets it on the shared PC);
#   5. records wall time, the Vivado process's peak RSS (/usr/bin/time -v) and,
#      from the scope's cgroup (polled every 2 s), its peak charged memory
#      (memory.peak, page cache included), its peak anonymous memory (all
#      processes), its peak swap, how often the cap was hit, the thread count and
#      the cache decision, in run.json (FDA_RESULT_HASH=1 adds the placement and
#      routing hashes of flow/result_hash.py);
#   6. runs the gates (flow/gates.py) into gates.json.
# Variants run one after the other, never together. Logs: designs/<name>/build/<variant>/.
# Brief 351: a design whose board file says `flow: quartus` (flow/vendor.py) is handed to flow/quartus/run_quartus.sh
# before any of the above; Vivado is not looked for.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/.." && pwd)"
VIVADO="${VIVADO:-$(python3 "$ROOT/flow/version_pin.py" --vivado)}"
PY="${PYTHON:-python3}"
MIN_AVAIL_GB="${MIN_AVAIL_GB:-7}"
MEM_MAX="${MEM_MAX:-6G}"
# brief 33: 1, 2 and 4 threads gave the same placement, routing and WNS on three designs (results/33_vivado_speed), so the
# default is 2, safe beside a second Vivado job on the 4-core build PC; take_heavy_slot.sh --env sets 4 when it runs alone
THREADS="${FDA_VIVADO_THREADS:-2}"
case "$THREADS" in [1-8]) ;; *) echo "run_vivado: FDA_VIVADO_THREADS must be 1-8, not $THREADS" >&2; exit 1 ;; esac
export FDA_VIVADO_THREADS="$THREADS"

die() { echo "run_vivado: $*" >&2; exit 1; }
# Brief 395: run_variant runs where set -e is off (it is the left side of ||), so a removal or a move that fails must stop the script itself:
# going on would move the new build INSIDE the old folder, and the cache decision would read an older build.
remove_dir() {
  rm -rf -- "$1" || die "cannot remove $1: $2. Remove it by hand and build again."
  if [ -e "$1" ] || [ -L "$1" ]; then die "$1 is still there after rm: $2. Remove it by hand and build again."; fi
}
move_dir() { mv -- "$1" "$2" || die "cannot move $1 to $2: nothing was built over it. Clear the way and build again."; }
# Brief 399: the same for a step of the flow that fails inside run_variant. $1 is the step; the step's own message is above ours.
step_failed() { die "$1 failed for $REL ($variant), so the build stopped: ${2:-Vivado was not run}. See the message above."; }

[ $# -ge 1 ] || die "usage: flow/run_vivado.sh designs/<name> [base|ila|both|program|program-ila]"
DESIGN="$(cd "$1" && pwd)" || die "no design directory $1"
REL="${DESIGN#"$ROOT"/}"
[ -f "$DESIGN/build.yaml" ] || die "$REL has no build.yaml"
# brief 351: the board file names the vendor's flow (flow/vendor.py); a Quartus board's design goes to the Quartus back end, before any
# Vivado check. Every board without `flow:` is a Vivado board, so this path is unchanged for them.
FLOW_VENDOR="$("$PY" "$ROOT/flow/vendor.py" "$DESIGN")" || die "cannot tell which vendor's flow builds $REL (flow/vendor.py failed)"
if [ "$FLOW_VENDOR" = "quartus" ]; then
  # brief 337B1: the supplied processor and its program are Vivado only; the Quartus back end would ignore the keys
  grep -qE '^(soc|firmware):' "$DESIGN/build.yaml" && die "$REL: soc: and firmware: are not supported by the Quartus flow"
  exec "$ROOT/flow/quartus/run_quartus.sh" "$@"
fi
case "${2:-base}" in
  program)     exec "$PY" "$ROOT/flow/program.py" "$DESIGN" base "${@:3}" ;;
  program-ila) exec "$PY" "$ROOT/flow/program.py" "$DESIGN" ila "${@:3}" ;;
  base) VARIANTS=(base) ;;
  ila)  VARIANTS=(ila) ;;
  both) VARIANTS=(base ila) ;;
  *) die "variant must be base, ila, both, program or program-ila" ;;
esac
[ -x "$VIVADO" ] || die "Vivado not found at $VIVADO (set VIVADO=...)"
export VIVADO                  # flow/prepare.py keys the supplied processor's checkpoint on it (brief 337B1)
command -v systemd-run >/dev/null || die "systemd-run not found"

preflight() {
  # pgrep -x matches the process name exactly, so it never matches this script
  # FDA_VIVADO_MAX (default 1) is how many Vivado jobs may run at once; the owner may raise it to 2 on the 32 GB PC
  # (2026-11-07 trial, measured by _handoff/fpga_agent/resources/vivado_monitor.sh). It counts the real binaries.
  local running n max="${FDA_VIVADO_MAX:-1}"
  # capped at 2: the owner's limit of two heavy jobs on this PC (a non-number counts as 1)
  case "$max" in ''|*[!0-9]*) max=1 ;; esac
  [ "$max" -ge 1 ] || max=1
  [ "$max" -le 2 ] || max=2
  # Vivado's own task_worker.tcl helpers (synthesis children) are part of their parent job, so they are not counted
  # count only processes whose executable (argv[0]) IS the Vivado binary: a shell that merely names the path in its command line
  # (another session waiting for Vivado to finish, a pgrep loop) is not a Vivado job (planner, 2026-11-21, after brief 118 was refused by one)
  running="$(ps -eo pid=,args= | awk '$2 ~ /unwrapped\/lnx64\.o\/vivado$/ && $0 !~ /task_worker\.tcl/ {print $1}' | paste -sd, - || true)"
  n="$(ps -eo pid=,args= | awk '$2 ~ /unwrapped\/lnx64\.o\/vivado$/ && $0 !~ /task_worker\.tcl/' | wc -l || true)"
  # tests only: a test that runs a fake Vivado sets the count it wants, so other sessions' real jobs on the PC do not
  # decide its result (flow/tests/test_33_build_cache.py)
  if [ -n "${FDA_TEST_VIVADO_RUNNING:-}" ]; then n="$FDA_TEST_VIVADO_RUNNING"; running="(test override)"; fi
  # brief 314: exit 75 (EX_TEMPFAIL) says "refused for the Vivado limit, nothing ran": the agent's build tool waits and retries on it
  [ "${n:-0}" -lt "$max" ] || { echo "run_vivado: $n Vivado job(s) running (PIDs $running), limit FDA_VIVADO_MAX=$max on this PC" >&2; exit 75; }
  local avail_kb need_kb
  avail_kb="$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)" || avail_kb=""
  # brief 399: an unreadable figure must not pass the test below (`[ "" -lt N ]` is an error, so the refusal would be skipped)
  case "$avail_kb" in ''|*[!0-9]*) echo "run_vivado: cannot read MemAvailable from /proc/meminfo, so nothing was built" >&2; exit 1 ;; esac
  need_kb=$((MIN_AVAIL_GB * 1024 * 1024))
  if [ "$avail_kb" -lt "$need_kb" ]; then
    # brief 317: exit 69 (EX_UNAVAILABLE) says "refused for too little free memory, nothing ran": the agent's build tool waits and retries on it, like 75
    echo "run_vivado: only $((avail_kb / 1024)) MiB available, need ${MIN_AVAIL_GB} GiB; close something (Chrome, other builds) and retry" >&2
    exit 69
  fi
  echo "run_vivado: preflight ok ($((avail_kb / 1024)) MiB available, no other Vivado)"
}

# brief 500: asynchronous inputs, and the resets of both sides of a crossing, judged on the RTL this build reads (flow/edge_checks.py). The gates read the file;
# a check that could not run says "not judged" in it.
edge_checks() {
  (cd "$ROOT" && "$PY" -m flow.edge_checks "$DESIGN" --out "$1/edge_checks.json") || step_failed "the edge checks (flow/edge_checks.py)"
  # brief 515: reads that answer a clock this FPGA sends, and the pins that must not glitch or fight, on the same RTL
  (cd "$ROOT" && "$PY" -m flow.pin_checks "$DESIGN" --out "$1/pin_checks.json") || step_failed "the pin checks (flow/pin_checks.py)"
}

run_variant() {
  local variant="$1"
  local out="$DESIGN/build/$variant"
  local prev="$DESIGN/build/$variant.prev"
  # brief 33: the earlier build of this variant is kept aside until the decision (flow/build_cache.py) is made
  remove_dir "$prev" "nothing was built"
  if [ -d "$out" ]; then move_dir "$out" "$prev"; fi
  mkdir -p "$out" || die "cannot make $out"
  local prep
  prep="$("$PY" "$ROOT/flow/prepare.py" "$DESIGN" --variant "$variant" --out "$out")" || step_failed "preparing the build (flow/prepare.py)"
  echo "$prep" >"$out/prepare.json" || step_failed "writing $out/prepare.json"
  # brief 530: a name used above its declaration passes synthesis with a warning and fails the first simulation in Vivado, so xvlog
  # reads the sources before anything is built (flow/declared_first.py, docs/declared_first.md). Here, after the earlier build was
  # moved aside, so that a refusal is never read as that build's result.
  "$PY" "$ROOT/flow/declared_first.py" "$DESIGN" --vivado "$VIVADO" || die "$REL: a name is used above its declaration, so Vivado was not run. See the message above."
  # brief 337B1: build.yaml firmware: is compiled and checked before anything else, so a bad image costs no Vivado run
  if [ -f "$out/soc.json" ]; then (cd "$ROOT" && "$PY" -m flow.softcpu.firmware "$out" --vivado "$VIVADO") || die "$REL: the firmware was refused"; fi
  # the build manifest (flow/manifest.py) and the build ID, appended to inputs.tcl before the cache decision so that the
  # flow key covers it; flow/build.tcl writes it into the bitstream's USR_ACCESS register
  "$PY" "$ROOT/flow/manifest.py" pre "$out" --vivado "$VIVADO" --threads "$THREADS" >/dev/null || step_failed "the build manifest (flow/manifest.py pre)"
  local decision action
  decision="$("$PY" "$ROOT/flow/build_cache.py" "$out" --prev "$prev" --base "$DESIGN/build/base" \
      --variant "$variant" --vivado "$VIVADO" --threads "$THREADS")" || step_failed "the build cache decision (flow/build_cache.py)"
  action="$("$PY" -c 'import json, sys; print(json.loads(sys.argv[1])["action"])' "$decision")" \
      || step_failed "reading the build cache decision"
  echo "run_vivado: build cache: $action"
  if [ "$action" = "hit" ]; then
    # the same inputs already reached the requested stage: put that build back and re-run its gates
    remove_dir "$out" "the earlier build is in $prev and was not used"
    move_dir "$prev" "$out"
    "$PY" -c 'import json, sys, time
from pathlib import Path
rj = Path(sys.argv[1]) / "run.json"
run = json.loads(rj.read_text()) if rj.is_file() else {}
run.setdefault("cache_hits", []).append({"at": time.strftime("%Y-%m-%dT%H:%M:%S"),
                                         "requested_rank": json.loads(sys.argv[2])["requested"]})
rj.write_text(json.dumps(run, indent=2) + "\n")' "$out" "$decision" || step_failed "recording the cache hit in $out/run.json" "the earlier build is back in $out and its gates were not run"
    edge_checks "$out"
    echo "run_vivado: $REL $variant: cache hit, Vivado not run (the build in $out has the same inputs)"
    "$PY" "$ROOT/flow/gates.py" "$out" --json "$out/gates.json"
    return
  fi
  # Vivado will run: check the machine first, and put the earlier build back if it refuses
  pf=0
  (preflight) || pf=$?
  if [ "$pf" -ne 0 ]; then
    remove_dir "$out" "the earlier build is in $prev and was not put back"
    if [ -d "$prev" ]; then move_dir "$prev" "$out"; fi
    exit "$pf"
  fi
  echo "$decision" >"$out/cache.json" || step_failed "writing $out/cache.json"
  # brief 337B1: the supplied processor system, synthesised out of context once per set of parameters
  if [ -f "$out/soc.json" ]; then (cd "$ROOT" && MEM_MAX="$MEM_MAX" "$PY" -m flow.softcpu.synth "$out" --vivado "$VIVADO") || die "$REL: the processor system failed to synthesise"; fi

  edge_checks "$out"

  local unit="fda-vivado-$$-$variant"
  local t_start t_end
  # brief 328: the resource hint for this call (flow/call_hints.py, stdlib only) goes to $FDA_CALL_HINTS (default
  # _handoff/fpga_agent/resources/call_hints.jsonl); a failure here never fails the build
  local ch_state="$out/call_hint.json"
  (cd "$ROOT" && "$PY" -m flow.call_hints begin --tool vivado --key "vivado:$REL:$variant:${FDA_STOP_AFTER:-bitstream}" --state "$ch_state") >/dev/null 2>&1 || true
  t_start="$(date +%s.%N)"
  # The scope runs from the build dir so Vivado's journal/log/.Xil land there
  (cd "$out" && exec systemd-run --user --scope --quiet --unit="$unit" -p MemoryMax="$MEM_MAX" \
      nice -n 15 /usr/bin/time -v -o "$out/time.txt" \
      "$VIVADO" -mode batch -nojournal -log "$out/vivado.log" \
      -source "$ROOT/flow/build.tcl" -tclargs "$out/inputs.tcl" >"$out/stdout.txt" 2>&1) &
  local pid=$!
  # Poll the scope's cgroup while Vivado runs: memory.peak (all charged memory,
  # page cache included), the largest anonymous total (memory.stat anon: the
  # processes' own memory, summed over every process in the scope), and
  # memory.events (max = times the cap was hit and reclaim ran; oom_kill)
  local peak=0 anon=0 swap=0 hits=0 ooms=0 cg="" v a
  while kill -0 "$pid" 2>/dev/null; do
    if [ -z "$cg" ]; then
      cg="$(systemctl --user show -p ControlGroup --value "$unit.scope" 2>/dev/null || true)"
    fi
    if [ -n "$cg" ] && [ -r "/sys/fs/cgroup$cg/memory.peak" ]; then
      v="$(cat "/sys/fs/cgroup$cg/memory.peak" 2>/dev/null || echo 0)"
      [ "$v" -gt "$peak" ] && peak="$v"
      a="$(awk '$1 == "anon" {print $2}' "/sys/fs/cgroup$cg/memory.stat" 2>/dev/null || echo 0)"
      [ -n "$a" ] && [ "$a" -gt "$anon" ] && anon="$a"
      v="$(cat "/sys/fs/cgroup$cg/memory.swap.peak" 2>/dev/null || echo 0)"
      [ "$v" -gt "$swap" ] && swap="$v"
      v="$(awk '$1 == "max" {print $2}' "/sys/fs/cgroup$cg/memory.events" 2>/dev/null || echo 0)"
      [ -n "$v" ] && hits="$v"
      v="$(awk '$1 == "oom_kill" {print $2}' "/sys/fs/cgroup$cg/memory.events" 2>/dev/null || echo 0)"
      [ -n "$v" ] && ooms="$v"
    fi
    sleep 2
  done
  local rc=0
  wait "$pid" || rc=$?
  t_end="$(date +%s.%N)"
  # brief 328: the actuals of this call: wall, the scope's anonymous peak, CPU and faults from /usr/bin/time -v, pressure before and after
  local ch_wall ch_peak=()
  ch_wall="$(awk -v a="$t_start" -v b="$t_end" 'BEGIN{printf "%.1f", b-a}' 2>/dev/null || true)"
  [ "$anon" -gt 0 ] 2>/dev/null && ch_peak=(--peak-mib "$((anon / 1048576))")
  (cd "$ROOT" && "$PY" -m flow.call_hints finish --state "$ch_state" --exit-code "$rc" --wall-s "${ch_wall:-0}" "${ch_peak[@]}" \
      --time-file "$out/time.txt" --log "$out/vivado.log" --slot-prefix "${FDA_SLOT_PREFIX:-}") >/dev/null 2>&1 || true
  # the manifest records the tool facts, the outputs and the incremental reference actually used (hashed here, before
  # the earlier build that holds it is removed), and checks that the bitstream carries the build ID
  local manifest_ok=1
  if [ "$rc" -eq 0 ]; then
    "$PY" "$ROOT/flow/manifest.py" post "$out" || manifest_ok=0
  fi
  # the earlier build is no longer needed: a resumed build copied what it used, and an incremental one has finished
  remove_dir "$prev" "this build ran, but its manifest was not finished and its gates were not run"
  if [ "${FDA_RESULT_HASH:-0}" = "1" ] && [ -f "$out/result_dump.txt" ]; then
    "$PY" "$ROOT/flow/result_hash.py" "$out/result_dump.txt" --json "$out/result_hash.json" >/dev/null || true
  fi

  # brief 284: hash the placement fingerprint dumps (flow/placement_id.tcl), write placement_id.json, remove the dumps
  "$PY" "$ROOT/flow/placement_id.py" record "$out" >/dev/null || true

  "$PY" - "$out" "$rc" "$t_start" "$t_end" "$peak" "$MEM_MAX" "$REL" "$variant" "$VIVADO" \
      "$anon" "$swap" "$hits" "$ooms" "$THREADS" "$unit" <<'EOF' || step_failed "writing the run record $out/run.json" "Vivado exited with $rc and the gates were not run"
import json, re, subprocess, sys
from pathlib import Path
out, rc, t0, t1, peak, cap, rel, variant, vivado, anon, swap, hits, ooms, threads, unit = sys.argv[1:]
out = Path(out)
t = (out / "time.txt").read_text() if (out / "time.txt").exists() else ""
m = re.search(r"Maximum resident set size \(kbytes\): (\d+)", t)
ver = re.search(r"Vivado v(\S+)", (out / "vivado.log").read_text()) if (out / "vivado.log").exists() else None
def git(*a):
    try:
        return subprocess.run(["git", *a], capture_output=True, text=True, cwd=out, check=True).stdout.strip()
    except Exception:
        return ""
prep = json.loads((out / "prepare.json").read_text())
run = {
    "design": rel, "variant": variant, "exit_code": int(rc),
    "wall_s": round(float(t1) - float(t0), 1),
    "vivado_peak_rss_mib": round(int(m.group(1)) / 1024) if m else None,
    "scope_memory_peak_mib": round(int(peak) / 2**20) if int(peak) else None,
    "scope_anon_peak_mib": round(int(anon) / 2**20) if int(anon) else None,
    "scope_swap_peak_mib": round(int(swap) / 2**20),
    "scope_cap_hits": int(hits), "scope_oom_kills": int(ooms),
    "memory_cap": cap, "max_threads": int(threads), "nice": 15, "scope_unit": unit,
    "vivado_version": ver.group(1) if ver else None,
    "git_commit": git("rev-parse", "HEAD"), "git_dirty": bool(git("status", "--porcelain")),
    "build_stamp": prep["build_stamp"], "sources_sha256": prep["sources_sha256"],
    "stages_s": {l.split()[0]: float(l.split()[1]) for l in (out / "stages.txt").read_text().splitlines()}
                if (out / "stages.txt").exists() else {},
    "cache": json.loads((out / "cache.json").read_text()).get("action") if (out / "cache.json").exists() else None,
    "flow_key": (out / "flow_key.txt").read_text().strip() if (out / "flow_key.txt").exists() else None,
    "build_id": json.loads((out / "manifest.json").read_text()).get("build_id") if (out / "manifest.json").exists() else None,
}
if (out / "result_hash.json").exists():
    run["result_hash"] = json.loads((out / "result_hash.json").read_text())
if (out / "fw" / "firmware.json").exists():
    run["firmware"] = json.loads((out / "fw" / "firmware.json").read_text())      # brief 337B1: the program's hashes
if (out / "placement_id.json").exists():
    run["placement_id"] = json.loads((out / "placement_id.json").read_text())
(out / "run.json").write_text(json.dumps(run, indent=2) + "\n")
print(f"run_vivado: {rel} {variant}: exit {rc}, {run['wall_s']} s, "
      f"Vivado peak RSS {run['vivado_peak_rss_mib']} MiB, scope peak {run['scope_memory_peak_mib']} MiB "
      f"(anon {run['scope_anon_peak_mib']} MiB, swap {run['scope_swap_peak_mib']} MiB; cap {cap} hit {run['scope_cap_hits']} times, OOM kills {run['scope_oom_kills']})")
EOF
  if [ "$rc" -ne 0 ]; then
    tail -n 30 "$out/stdout.txt" >&2 || true
    # If the flow got as far as the reports, the gates still say what is wrong
    if [ -f "$out/power.rpt" ]; then
      "$PY" "$ROOT/flow/gates.py" "$out" --json "$out/gates.json" || true
    fi
    die "Vivado failed for $REL ($variant), exit $rc; see $out/vivado.log"
  fi
  if [ "$manifest_ok" -ne 1 ]; then
    die "the build of $REL ($variant) does not match its manifest (build ID in the bitstream, or the incremental reference); see $out/manifest.json"
  fi
  "$PY" "$ROOT/flow/gates.py" "$out" --json "$out/gates.json"
}

status=0
for v in "${VARIANTS[@]}"; do
  run_variant "$v" || status=$?
done
exit "$status"
