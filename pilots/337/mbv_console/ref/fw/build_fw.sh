#!/usr/bin/env bash
# build_fw.sh <out dir> [source dir]: compile the firmware and write fw.elf, fw.mem (one 32-bit word per line, for the BRAM
# simulation model) and fw.dis. The compiler is the RISC-V GCC shipped with Vivado 2026.1 (RISCV_PREFIX overrides it).
set -euo pipefail
OUT="$1"
SRC="${2:-$(cd "$(dirname "$0")" && pwd)}"
P="${RISCV_PREFIX:-/opt/Xilinx/2026.1/gnu/riscv/lin/bin/riscv64-unknown-elf-}"
mkdir -p "$OUT"
"${P}gcc" -march=rv32im_zicsr -mabi=ilp32 -O2 -ffreestanding -fno-builtin -fno-tree-loop-distribute-patterns -mno-relax \
  -msmall-data-limit=0 -Wl,--build-id=none -Wall -Wextra -Werror -nostartfiles -T "$SRC/link.ld" -o "$OUT/fw.elf" "$SRC/crt0.S" "$SRC/main.c"
"${P}objcopy" -O binary "$OUT/fw.elf" "$OUT/fw.bin"
"${P}objdump" -d "$OUT/fw.elf" > "$OUT/fw.dis"
"${P}size" "$OUT/fw.elf"
python3 - "$OUT/fw.bin" "$OUT/fw.mem" <<'PY'
import sys
data = open(sys.argv[1], "rb").read()
assert len(data) <= 32768, "firmware does not fit in 32 KB"
data += bytes(32768 - len(data))
with open(sys.argv[2], "w") as f:
    for i in range(0, len(data), 4):
        f.write(f"{int.from_bytes(data[i:i+4], 'little'):08x}\n")
PY
