#!/usr/bin/env bash
# run_quartus.sh: the memory-safe local Quartus runner (brief 351). Normally reached through the one build entry point:
#
#   flow/run_vivado.sh designs/<name>          (a design whose board file says `flow: quartus` is handed here)
#   flow/quartus/run_quartus.sh designs/<name> [base]
#
# Only the base variant exists: no ILA / Signal Tap variant and this script programs nothing (flow/quartus/program_sof.py does), so `ila`, `both`,
# `program` and `program-ila` are refused with a message rather than run as something else.
#
# It:
#   1. refuses to start if MemAvailable is below MIN_AVAIL_GB (default 4; exit 69, as run_vivado.sh);
#   2. writes the Quartus project (flow/quartus/project.py) and its prepare record into build/base/ (an earlier build is removed:
#      there is no build cache on this path yet);
#   3. runs the tools (steps.sh: analysis and synthesis, the post-synthesis checks, fitter, assembler, timing analyser), up to FDA_STOP_AFTER, in a transient
#      systemd scope capped at MEM_MAX (default 3G), under nice 15, with NUM_PARALLEL_PROCESSORS = FDA_QUARTUS_THREADS (default 1);
#   4. records wall time, the peak RSS (/usr/bin/time -v; the tools are separate processes, so this is the largest
#      single tool's peak, not the sum) and from the scope's cgroup (polled every 2 s) the peak charged and anonymous memory,
#      swap and how often the cap was hit, in run.json, with the .sof's SHA-256 (the artefact stage 9's hardware approval binds to);
#   5. runs the gates (flow/quartus/gates.py) into gates.json, in the schema flow/gates.py writes (with "vendor": "quartus").
# FDA_QUARTUS_DRYRUN=1 stops after step 2 (tests). Logs: designs/<name>/build/base/.
set -euo pipefail

ROOT="$(cd "$(dirname "$0")/../.." && pwd)"
QROOT="${FDA_QUARTUS_ROOT:-$HOME/altera_lite/25.1std/quartus}"
QMAP="$QROOT/bin/quartus_map"
PY="${PYTHON:-python3}"
MIN_AVAIL_GB="${MIN_AVAIL_GB:-4}"
MEM_MAX="${MEM_MAX:-3G}"
THREADS="${FDA_QUARTUS_THREADS:-1}"
case "$THREADS" in [1-4]) ;; *) echo "run_quartus: FDA_QUARTUS_THREADS must be 1-4, not $THREADS" >&2; exit 1 ;; esac

die() { echo "run_quartus: $*" >&2; exit 1; }
# the stage to stop after, as flow/run_vivado.sh reads it. The fitter places and routes in one step and the assembler follows at once, so place and route run
# to the end; there is no result to stop at in between.
case "${FDA_STOP_AFTER:-bitstream}" in
  rtl|synth) STOP="$FDA_STOP_AFTER" ;;
  place|route|bitstream) STOP=bitstream ;;
  *) die "FDA_STOP_AFTER must be rtl, synth, place, route or bitstream" ;;
esac

[ $# -ge 1 ] || die "usage: flow/quartus/run_quartus.sh designs/<name> [base]"
DESIGN="$(cd "$1" && pwd)" || die "no design directory $1"
REL="${DESIGN#"$ROOT"/}"
[ -f "$DESIGN/build.yaml" ] || die "$REL has no build.yaml"
case "${2:-base}" in
  base) ;;
  ila|both) die "the Quartus back end has no debug (ila) variant yet (Signal Tap is out of scope until a later brief); build 'base'" ;;
  program|program-ila) die "the Quartus runner only builds; an approved .sof is loaded by flow/bringup.py (or flow/quartus/program_sof.py); nothing was programmed" ;;
  *) die "variant must be base (the Quartus back end has no other)" ;;
esac

out="$DESIGN/build/base"
rm -rf "$out"
mkdir -p "$out"
prep="$(cd "$ROOT" && "$PY" -m flow.quartus.project "$DESIGN" --out "$out" --threads "$THREADS")"
echo "$prep" >"$out/prepare.json"
top="$("$PY" -c 'import json, sys; print(json.loads(sys.argv[1])["top"])' "$prep")"
if [ "${FDA_QUARTUS_DRYRUN:-0}" = "1" ]; then
  echo "run_quartus: dry run: project written to $out/$top.qsf; Quartus not run"
  exit 0
fi
[ -x "$QMAP" ] || die "Quartus not found at $QMAP (set FDA_QUARTUS_ROOT=.../quartus)"
command -v systemd-run >/dev/null || die "systemd-run not found"

avail_kb="$(awk '/^MemAvailable:/ {print $2}' /proc/meminfo)"
if [ "$avail_kb" -lt $((MIN_AVAIL_GB * 1024 * 1024)) ]; then
  echo "run_quartus: only $((avail_kb / 1024)) MiB available, need ${MIN_AVAIL_GB} GiB; close something and retry" >&2
  exit 69
fi
echo "run_quartus: preflight ok ($((avail_kb / 1024)) MiB available)"

unit="fda-quartus-$$-base"
t_start="$(date +%s.%N)"
(cd "$out" && exec systemd-run --user --scope --quiet --unit="$unit" -p MemoryMax="$MEM_MAX" \
    nice -n 15 /usr/bin/time -v -o "$out/time.txt" \
    "$ROOT/flow/quartus/steps.sh" "$QROOT/bin" "$ROOT/flow/quartus" "$top" "$STOP" "$PY" >"$out/stdout.txt" 2>&1) &
pid=$!
peak=0 anon=0 swap=0 hits=0 ooms=0 cg=""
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
rc=0
wait "$pid" || rc=$?
t_end="$(date +%s.%N)"

"$PY" - "$out" "$rc" "$t_start" "$t_end" "$peak" "$MEM_MAX" "$REL" "$anon" "$swap" "$hits" "$ooms" "$THREADS" "$unit" "$top" "$STOP" <<'EOF'
import hashlib, json, re, subprocess, sys
from pathlib import Path
out, rc, t0, t1, peak, cap, rel, anon, swap, hits, ooms, threads, unit, top, stop = sys.argv[1:]
out = Path(out)
t = (out / "time.txt").read_text() if (out / "time.txt").exists() else ""
m = re.search(r"Maximum resident set size \(kbytes\): (\d+)", t)
log = (out / "stdout.txt").read_text(errors="replace") if (out / "stdout.txt").exists() else ""
ver = re.search(r"Version (\d[\w.]+ Build \d+[^\n]*?Edition)", log) or re.search(r"Version (\d[\w.]+ Build \d+)", log)
def git(*a):
    try:
        return subprocess.run(["git", *a], capture_output=True, text=True, cwd=out, check=True).stdout.strip()
    except Exception:
        return ""
prep = json.loads((out / "prepare.json").read_text())
sof = out / f"{top}.sof"
run = {
    "design": rel, "variant": "base", "vendor": "quartus", "exit_code": int(rc), "stop_after": stop,
    "wall_s": round(float(t1) - float(t0), 1),
    "quartus_peak_rss_mib": round(int(m.group(1)) / 1024) if m else None,
    "scope_memory_peak_mib": round(int(peak) / 2**20) if int(peak) else None,
    "scope_anon_peak_mib": round(int(anon) / 2**20) if int(anon) else None,
    "scope_swap_peak_mib": round(int(swap) / 2**20),
    "scope_cap_hits": int(hits), "scope_oom_kills": int(ooms),
    "memory_cap": cap, "max_threads": int(threads), "nice": 15, "scope_unit": unit,
    "quartus_version": ver.group(1).strip() if ver else None,
    "git_commit": git("rev-parse", "HEAD"), "git_dirty": bool(git("status", "--porcelain")),
    "build_stamp": prep["build_stamp"], "sources_sha256": prep["sources_sha256"],
    "sof": {"file": sof.name, "bytes": sof.stat().st_size, "sha256": hashlib.sha256(sof.read_bytes()).hexdigest()} if sof.is_file() else None,
}
(out / "run.json").write_text(json.dumps(run, indent=2) + "\n")
print(f"run_quartus: {rel}: exit {rc}, {run['wall_s']} s, largest tool peak RSS {run['quartus_peak_rss_mib']} MiB, scope peak "
      f"{run['scope_memory_peak_mib']} MiB (anon {run['scope_anon_peak_mib']} MiB, swap {run['scope_swap_peak_mib']} MiB; cap {cap} hit "
      f"{run['scope_cap_hits']} times, OOM kills {run['scope_oom_kills']})"
      + (f"; {sof.name} sha256 {run['sof']['sha256']}" if run["sof"] else "; no .sof"))
EOF

gate_rc=0
(cd "$ROOT" && "$PY" -m flow.quartus.gates "$out" --json "$out/gates.json") || gate_rc=$?
if [ "$rc" -ne 0 ]; then
  tail -n 30 "$out/stdout.txt" >&2 || true
  die "Quartus failed for $REL, exit $rc; see $out/stdout.txt and $out/*.rpt"
fi
exit "$gate_rc"
