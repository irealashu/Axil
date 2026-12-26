# Axil 5-Stage Development Roadmap (`v2.1` → `v3.0`)

This document tracks the disciplined engineering evolution of Axil from an experimental self-hosting compiler into a verified, secure, multi-platform systems language.

| Stage | Milestone | Focus | Status |
| :---: | :--- | :--- | :--- |
| **Stage 1** | `v2.1-alpha` | Compiler correctness, IR verification, `-O0` vs `-O2` differential tests, formal semantics | Completed & Verified |
| **Stage 2** | `v2.1-beta` | Target capability registry, general-purpose ELF64 / PE32+ / Mach-O / WASM backends, cross-target conformance | Completed & Verified |
| **Stage 3** | `v2.1-rc` | W^X ELF64 segments (no RWX), `--safe`/`--strict`/`--unsafe`/`--no-raw-syscall`, compiler hardening & fuzzing | Completed & Verified |
| **Stage 4** | `v2.2` | Self-hosted `axilc.axil` parity, Python-vs-Native conformance suite, reproducible 3-stage bootstrap | Completed & Verified |
| **Stage 5** | `v3.0` | Expanded portable stdlib, formatter/linter/LSP/VS Code grammar, reproducible benchmarks & CI | Completed & Verified |

## Automated Verification Suites
- `axil-lang/tests/test_stage1_lexer_parser.py` — Lexer, parser, preprocessor, and `line:col` diagnostics
- `axil-lang/tests/test_stage1_ir_and_opt.py` — IR verification and `-O0` vs `-O2` differential optimizer tests
- `axil-lang/tests/test_stage1_semantics_and_stress.py` — Full operator semantics and stress tests
- `axil-lang/tests/test_stage2_cross_target.py` — 6-target conformance and ELF64/PE32+/Mach-O/WASM binary validators
- `axil-lang/tests/test_stage3_security_and_fuzz.py` — W^X enforcement, `--safe`/`--strict`/`--no-raw-syscall`, limits, and 200-input fuzzing
- `axil-lang/tests/test_stage4_selfhost_parity.py` — Python-vs-Native semantic parity and reproducible `stage2 == stage3` bootstrap
- `axil-lang/tests/test_stage5_stdlib_and_tooling.py` — Standard library, `axilfmt`, `axillint`, `axil_lsp`, VS Code grammar, and benchmarks
