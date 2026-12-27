#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SRC="${SCRIPT_DIR}/src/axilc.axil"
PY_COMPILER="${SCRIPT_DIR}/bootstrap/axilc.py"
BIN_DIR="${SCRIPT_DIR}/bin"
mkdir -p "${BIN_DIR}"

echo "=== Stage 0 -> Stage 1 (Python axilc.py compiles axilc.axil) ==="
python3 "${PY_COMPILER}" "${SRC}" -o "${BIN_DIR}/axilc_stage1"

echo "=== Stage 1 -> Stage 2 (axilc_stage1 compiles axilc.axil) ==="
"${BIN_DIR}/axilc_stage1" "${SRC}" -o "${BIN_DIR}/axilc_stage2"
chmod +x "${BIN_DIR}/axilc_stage2"

echo "=== Stage 2 -> Stage 3 (axilc_stage2 compiles axilc.axil) ==="
"${BIN_DIR}/axilc_stage2" "${SRC}" -o "${BIN_DIR}/axilc_stage3"
chmod +x "${BIN_DIR}/axilc_stage3"

echo "=== Fixed-Point Verification (cmp axilc_stage2 axilc_stage3) ==="
cmp "${BIN_DIR}/axilc_stage2" "${BIN_DIR}/axilc_stage3"
echo "SUCCESS: axilc_stage2 and axilc_stage3 are byte-for-byte identical ($(wc -c < "${BIN_DIR}/axilc_stage2") bytes)."
