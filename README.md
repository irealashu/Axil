# Axil: Self-Hosting, Zero-Dependency Stream Language & Native ELF64 Compiler

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE.md)
[![GitHub Repository](https://img.shields.io/badge/GitHub-irealashu%2FAxil-181717.svg?logo=github)](https://github.com/irealashu/Axil)
[![Version: v3.0](https://img.shields.io/badge/Version-v3.0%205--Stage%20Verified-0369a1.svg)](https://github.com/irealashu/Axil)
[![Targets: ELF64 | PE32+ | Mach-O | WASM](https://img.shields.io/badge/Targets-ELF64%20%7C%20PE32%2B%20%7C%20Mach--O%20%7C%20WASM-cyan.svg)](https://github.com/irealashu/Axil)
[![Syscalls: Direct 0F 05](https://img.shields.io/badge/Syscalls-Direct%200F%2005-emerald.svg)](https://github.com/irealashu/Axil)
[![Dependencies: Zero](https://img.shields.io/badge/Dependencies-Zero%20(No%20libc)-purple.svg)](https://github.com/irealashu/Axil)

**Axil** is a self-hosting, keyword-free, stream-directional systems programming language and toolchain that compiles directly into standalone Linux x86-64 ELF64 executables with zero external dependencies — no GCC, no Clang, no LLVM, and no libc.

As of **v3.0**, Axil completes its full 10-Stage Systems & Mobile App Platform (`v2.1-alpha` through `v3.0`): compiling directly to **Linux x86-64 (W^X ELF64)**, **Windows x86-64 (`windows-x86_64-native`, `windows-x86_64` PE32+ `.exe`, and `windows-x86_64-dll` native PE32+ `.dll`)**, **Android 14–16 (`android-arm64-so` & `android-x86_64-so` Bionic section-header + 16 KB-aligned ELF64 `ET_DYN` `.so` with ARM64 `x19–x25` regalloc, hardware `f64`/NEON SIMD, raw `JNIEnv*` DirectBuffer/dlopen FFI & Gradle/Kotlin bridge + `android-arm64` PIE CLI, zero NDK)**, **macOS (`darwin-arm64` AArch64 & `darwin-x86_64` general-purpose Mach-O 64-bit with multi-page SHA-256 `LC_CODE_SIGNATURE`)**, and **WebAssembly (`wasm32` + WASI)** — backed by **76/76 automated tests**, 12-arg direct Win64 C ABI FFI, `[2`/`]2` + `rep movsb` + AVX2 UTF-16LE->ASCII pack, `{ ... }` branch sub-blocks, per-subroutine local scopes (4,096-var dynamic frames), `[base+disp]` folding, `GetCommandLineW` UTF-8 CLI args, static borrow/aliasing & ownership checking, tagged `enum`s, monomorphized generics, a reproducible **3-stage bootstrap fixed point** (`stage2 == stage3`), and verified **1.03×–6.93× speedups over Rust 1.101.0 (`rustc -O`)** across all 6 compute fronts.

---

## Key Highlights (v3.0)

- **Faster Than Rust `-O` Across All 6 Benchmark Fronts (Up to 6.93×)**: Outer-Loop Radix-Power Batching, `SPCDD`, 8×-unrolled 256-bit AVX2 (`ymm0–ymm7`, `+`/`^`/`||`/`&`/`+f`), 11-GPR pinning + 2-address in-place ALU, 16-token LTO inlining, PGO/cold-error branch layout, and native OS multithreading (`CreateThread`/`WaitForSingleObject` via `56 | $$ (&worker, arg)`) beat Rust `1.101.0 -O` with bit-for-bit identical outputs: **`500k × 9^81`** (`6.93×`), **`2,000 × 1000!`** (`1.69×`), **4-Thread Parallel `2,000 × 1000!`** (`1.43×` in `3.5 KB`), **`2B i64` Array Sum** (`1.42×`), **`2B` Series** (`1.27×`), and **10-Live-Var Irregular Kernel** (`1.03×`).
- **Stage 1 Correctness & IR Verification**: `verify_ir()` structural/liveness IR checker, `-O0` vs `-O2` differential test suite, formal v2.1/v3.0 specification (`axil-lang/docs/SPECIFICATION.md`), and 29 Stage 1 tests.
- **Stage 2 Multi-Target Direct Emitters (`axil-lang/src/targets.py`)**: General-purpose emitters for `linux-x86_64`, `windows-x86_64-native`, `windows-x86_64`, `darwin-arm64`, `darwin-x86_64`, and `wasm32`, plus `TARGET_REGISTRY` and independent ELF64/PE32+/Mach-O/WASM format validators.
- **Stage 3 W^X Security & Hardening**: Separate `R-X` (code/rodata) and `RW-` (2 MB `.bss`) ELF64 `PT_LOAD` segments (zero `RWX`), `--safe` (`ud2` traps), `--strict`, `--unsafe`, `--no-raw-syscall`, compiler capacity guards, and 200-input fuzzing.
- **Stage 4 Native Self-Hosting (`axilc.exe` & `axilc.axil`)**: Standalone `29,696 B` Windows native self-hosted compiler (zero Python at runtime), Python-vs-Native parity suite, and reproducible `stage2 == stage3` SHA-256 bootstrap (`F7F2C5678DC2CBAD433E2425B7FC904B7EFEF0586BC5B56F4DB79D109844B80B`).
- **Stage 5–10 Complete Cross-Platform, Win64 & Android 14–16 Pro Platform**: Zero-NDK Android 14–16 Bionic-compliant `.so` libraries (`e_shentsize=64` + 7 section headers, 16 KB aligned, ARM64 `x19–x25` regalloc + local scopes, hardware `f64` & NEON SIMD `[16`/`]16`/`[32`/`]32`/`+v`/`+vf`, raw `JNIEnv*` passthrough + `blr x9`/`call r10` DirectBuffer/dlopen FFI, `lib/android.axil`, Gradle `compileAxilNative` + `axilpkg gen-kotlin`), Win64 PE32+ `.dll`, 12-arg direct Win64 FFI, `[2`/`]2` + `rep movsb` (`303`) + AVX2 UTF-16LE->ASCII pack (`304`), `{ ... }` branch sub-blocks, per-subroutine local scopes (up to 4,096 vars), `[base+disp]` folding, `GetCommandLineW()` UTF-8 startup args, reclaiming free-list heap, `Vec`, `HashMap`, `Mutex`, static borrow/aliasing (`&`/`&!`) & UAF/double-free checker, tagged `enum`s, monomorphized generics, `axilpkg`, `axilfmt`, `axillint`, `axil_lsp`, VS Code grammar, and **76/76 passing tests**.

---

## 3-Stage Bootstrap Verification

```bash
# Run on Linux / WSL2
bash axil-lang/bootstrap_test.sh
```

| Stage | Command | Binary Size | SHA-256 |
|---|---|---|---|
| Stage 0 → 1 | `python3 axil-lang/src/axilc.py axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage1` | `28,248 B` | `a51b4c7695012fbb88d0d8d037931de42d1d09b490373570237f59279cf6a5aa` |
| Stage 1 → 2 | `./axil-lang/bin/axilc_stage1 axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage2` | `28,734 B` | `d023c053761a0db72f9f487db88fc89b87391c19132df33908186fc639c3cf20` |
| Stage 2 → 3 | `./axil-lang/bin/axilc_stage2 axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage3` | `28,734 B` | `d023c053761a0db72f9f487db88fc89b87391c19132df33908186fc639c3cf20` |

- **Fixed point**: `stage2 == stage3` (bit-for-bit identical)
- **Self-compile footprint**: `5,798,527` x86-64 instructions executed (down from unoptimized `35,804 B` binary)
- **Cross-platform verification**: Includes [`axil-lang/src/elf64_run.py`](axil-lang/src/elf64_run.py), a strict x86-64 ELF64 Linux-syscall executor for running compiled binaries on Windows/macOS.

---

## Language Syntax & Stream Operators

Data in Axil flows strictly left-to-right through pipeline expressions:

| Operator | Name | Semantics & Example |
|---|---|---|
| `\|` | **Stream Pipe** | Forwards the active stream head (`RAX`) into the next stage: `"Hi\n" \| $` |
| `>` | **Store (Non-Consuming)** | Copies `RAX` into a named stack slot `[RBP - 8*N]` without consuming it: `10 > x` |
| `$` | **Kernel Output Sink** | Emits string (with `{var}` interpolation) or signed 64-bit integer to stdout, preserving `RAX` |
| `!$` | **Error Sink** | Writes error message to `stderr (fd=2)` and exits with status `1` |
| `!!` | **Custom Exit Sink** | Exits immediately with `RAX` as the process status code: `42 \| !!` |
| `$$ (a,b,c,d)` | **Raw Kernel Syscall** | Invokes syscall number `RAX` with `(RDI, RSI, RDX, R10)` via `0F 05`; return value lands in `RAX` |
| `[1`, `[4`, `[8` | **Memory Read Aperture** | Dereferences address in `RAX` (1, 4, or 8 bytes) back into `RAX` |
| `]1`, `]4`, `]8` | **Memory Write Aperture** | Writes low 8/32/64 bits of `RAX` to the address in a slot or immediate |
| `::name [ ... ]` | **Subroutine Definition** | Defines a callable routine (emits forward skip jump + `ret`) |
| `-> name` | **Subroutine Call** | Emits `call rel32`, passing `RAX` in and returning `RAX` out |
| `+`, `-`, `*`, `/`, `%`, `**` | **Arithmetic & Power** | Signed 64-bit ALU ops and fast binary exponentiation |
| `&`, `\|\|`, `^`, `<<`, `>>` | **Bitwise & Shifts** | Native bitwise logic and bit shifts |
| `++`, `--`, `~`, `!` | **Unary Transforms** | Increment, decrement, bitwise NOT, and logical NOT |
| `? [ ... ]` | **Decision / Match Aperture** | Conditional branching or multi-branch pattern matching with `_` wildcard |
| `@ [ ... ]` | **Loop Aperture** | Pre-test Turing-complete iteration without keywords |
| `#` / `;` | **Comment / Separator** | Single-line `#` comment and optional `;` inline statement separator |

Pre-bound CLI argument slots at `_start`: `arg1` (`argv[1]`), `arg2` (`argv[2]`), `arg3` (`argv[3]`), and `argc`.

### Example 1: Hello World
```axil
# Direct stream to Linux stdout
"Hello, World from Axil!\n" | $
```

### Example 2: Arithmetic & Non-Consuming Storage
```axil
10 | + 20 | * 2 > total
total | $
```

### Example 3: Subroutines & `.bss` Memory Arena
```axil
0x500000 > ptr
::emit1 [
  ]1 ptr
  ptr | + 1 > ptr
]
0x41 | -> emit1
0x0A | -> emit1
1 | $$ (1, 0x500000, 2, 0)   # sys_write(stdout, 0x500000, 2)
```

### Example 4: Turing-Complete Loop (Factorial 5! = 120)
```axil
5 > n
1 > acc
n | @ [ > 0 : acc | * n > acc | n | - 1 > n ]
acc | $
```

---

## Offline CLI Toolkit & Quickstart

```bash
# Compile with the self-hosted native compiler (Linux / WSL2)
./axil-lang/bin/axilc_stage2 axil-lang/examples/01_hello.axil -o axil-lang/bin/01_hello

# Or compile with the pure Python 3 bootstrap compiler
python3 axil-lang/src/axilc.py axil-lang/examples/01_hello.axil -o axil-lang/bin/01_hello

# Inspect ELF64 headers, generated x86-64 assembly, tokens, and hex dump
python3 axil-lang/src/axilc.py axil-lang/examples/04_loop.axil --readelf --dump-asm --dump-hex --dump-tokens

# Run the automated Linux verification harness & 3-stage bootstrap
bash axil-lang/test_runner.sh
bash axil-lang/bootstrap_test.sh
```

| Test Program | Pipeline Expression | Output | Size (v1.3) | x86-64 Instrs |
|---|---|---|---|---|
| `01_hello.axil` | `"Hello, World from Axil!\n" \| $` | `"Hello, World from Axil!"` | `299 B` | `24` |
| `02_arithmetic.axil` | `10 \| + 20 \| * 2 > total; total \| $` | `"60"` | `403 B` | `64` |
| `03_branches.axil` | `15 \| ? [ < 18 : "Under 18\n" \| "Adult\n" ] \| $` | `"Under 18"` | `326 B` | `27` |
| `04_loop.axil` | `5 > n; 1 > acc; n \| @ [ > 0 : ... ]; acc \| $` | `"120"` | `447 B` | `120` |
| `05_modulo.axil` | `17 \| % 2 \| ? [ == 0 : "Even\n" \| "Odd\n" ] \| $` | `"Odd"` | `332 B` | `32` |

---

## Web App Development & Build

```bash
npm install
npm run dev      # http://localhost:3000
npm run lint     # TypeScript type check
npm run build    # Static bundle in ./dist/
```

---

## License

Released under the **Apache License, Version 2.0**. See [LICENSE.md](LICENSE.md) for details.
