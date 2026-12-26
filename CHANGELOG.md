# Changelog

All notable changes to Axil are documented in this file.

## [3.0.0] — 5-Stage Roadmap Completion
### Stage 1 (`v2.1-alpha`) — Compiler Correctness & Validation
- Added `verify_ir()` structural and liveness IR verification pass (`--verify-ir`).
- Added `-O0` unoptimized baseline mode for differential `-O0` vs `-O2` testing.
- Fixed recursive subroutine parameter capture (`::sub [ > param`), nested `?` inside inline branch sequences, and unsigned `/+`/`%+` variable-divisor fallback.
- Published formal v2.1 language specification (`axil-lang/docs/SPECIFICATION.md`).

### Stage 2 (`v2.1-beta`) — Multi-Target Architecture & Conformance
- Replaced stub `darwin-arm64` and `darwin-x86_64` Mach-O emitters with general-purpose AArch64 and x86-64 backends supporting variables, arithmetic, branches, loops, subroutines, `print_int`, `R-X` `__TEXT`, and multi-page SHA-256 `LC_CODE_SIGNATURE`.
- Added `TARGET_REGISTRY` and independent binary-format validators (`validate_elf64`, `validate_pe32plus`, `validate_macho64`, `validate_wasm32`).
- Added cross-target conformance suite (`test_stage2_cross_target.py`) verifying all 6 targets.

### Stage 3 (`v2.1-rc`) — Security, W^X & Compiler Hardening
- Eliminated RWX ELF64 segments: emitted separate `PT_LOAD` `R-X` (code + `.rodata`) and `RW-` (2 MB `.bss` arena) segments, enforced in `elf64_run.py`.
- Added explicit `--unsafe` and `--no-raw-syscall` flags alongside `--safe` and `--strict`.
- Added compiler capacity guards (`MAX_SOURCE_BYTES`, `MAX_TOKENS`, `MAX_FIXUPS`) and 200-iteration fuzz tests.

### Stage 4 (`v2.2`) — Full Self-Hosting Parity & Reproducible Bootstrap
- Added Python-vs-Native semantic parity tests (`test_stage4_selfhost_parity.py`) and automated 3-stage `SHA256(stage2) == SHA256(stage3)` reproducibility verification.

### Stage 5 (`v3.0`) — Production Ecosystem & Tooling
- Expanded portable `axil-lang/lib/std.axil` (`square`, `cube`, `pow2`, `sign`, `gcd`, `cstr_len`, `sum8`).
- Added `axilfmt.py` formatter, `axillint.py` linter, `axil_lsp.py` JSON-RPC 2.0 LSP server, VS Code TextMate grammar (`axil-lang/editors/vscode/`), reproducible benchmark runner, and GitHub Actions CI.
