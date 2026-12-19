#!/usr/bin/env bash
# Brief 332, item 4: one Sonnet call per brief-327 run, through the pinned Claude Code CLI on the Max plan (no tools, no session kept).
# Usage: results/332_requirements_gate/judge.sh <folder for the raw outputs>; then: python3 results/332_requirements_gate/judge.py merge <that folder>
set -euo pipefail
RAW="${1:?folder for raw outputs}"; mkdir -p "$RAW"
HERE="$(cd "$(dirname "$0")" && pwd)"
CLI=/home/brendan/Claude_sandbox/_worktrees/307-evalbin/bin/claude
SYSTEM='You compare a statement a customer made with the evidence lines found in the design'"'"'s files. For each statement, say whether the design keeps
what the customer asked for. Answer with one JSON object per statement: {"id": "<id>", "verdict": "carried" | "changed" | "lost", "why": "<one short sentence>"}.
"carried" means the same behaviour, value or name is present, even if worded differently. "changed" means present but different (another value, a weaker
or wider behaviour, a renamed signal). "lost" means nothing in the evidence keeps it. Use only the evidence lines given; never guess about files you were
not shown. Return a JSON list and nothing else.'
for run in p1_clkmeter_loose p2_bram_rom_loose p3_crc_engine_loose p4_fir_dsp_loose p5_async_fifo_loose; do
  python3 "$HERE/judge.py" inputs "$run" | "$CLI" -p --model sonnet --output-format json --tools "" --no-session-persistence --system-prompt "$SYSTEM" > "$RAW/$run.json"
done
