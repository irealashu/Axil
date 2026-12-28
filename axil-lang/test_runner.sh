#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
COMPILER="${SCRIPT_DIR}/bin/axilc_stage2"
BIN_DIR="${SCRIPT_DIR}/bin"
mkdir -p "${BIN_DIR}"
chmod +x "${COMPILER}"

declare -A EXPECTED_OUTPUTS
EXPECTED_OUTPUTS["01_hello.axil"]="Hello, World from Axil!"
EXPECTED_OUTPUTS["02_arithmetic.axil"]="60"
EXPECTED_OUTPUTS["03_branches.axil"]="Under 18"
EXPECTED_OUTPUTS["04_loop.axil"]="120"
EXPECTED_OUTPUTS["05_modulo.axil"]="Odd"

PASSED=0
FAILED=0

for test_file in "${SCRIPT_DIR}/examples"/*.axil; do
    test_name="$(basename "${test_file}")"
    bin_name="${BIN_DIR}/$(basename "${test_file}" .axil)"

    echo "--> Testing [${test_name}] (native axilc_stage2, zero Python)"
    if "${COMPILER}" "${test_file}" -o "${bin_name}"; then
        chmod +x "${bin_name}"
        echo "    Compilation: OK ($(wc -c < "${bin_name}") bytes)"
    else
        echo "    Compilation: FAILED"
        FAILED=$((FAILED + 1))
        continue
    fi

    ACTUAL_OUTPUT="$("${bin_name}" | tr -d '\r')"
    EXPECTED="$(echo -n "${EXPECTED_OUTPUTS[${test_name}]:-}" | tr -d '\r')"
    if [ "${ACTUAL_OUTPUT}" = "${EXPECTED}" ]; then
        echo "    Verification: PASSED (${ACTUAL_OUTPUT})"
        PASSED=$((PASSED + 1))
    else
        echo "    Verification: FAILED (expected '${EXPECTED}', got '${ACTUAL_OUTPUT}')"
        FAILED=$((FAILED + 1))
    fi
done

echo "Results: ${PASSED} passed, ${FAILED} failed"
test "${FAILED}" -eq 0
