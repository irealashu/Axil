# Axil & Lesil: Dual Self-Hosting, Zero-Dependency Systems & Application Languages

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE.md)
[![Trademark Policy](https://img.shields.io/badge/Trademark-Policy-047857.svg)](TRADEMARK.md)
[![GitHub Repository](https://img.shields.io/badge/GitHub-irealashu%2FAxil-181717.svg?logo=github)](https://github.com/irealashu/Axil)
[![Version: v5.0.1](https://img.shields.io/badge/Version-v5.0.1%20Verified-0369a1.svg)](https://github.com/irealashu/Axil)
[![Targets: Linux | Windows | Android | WASM](https://img.shields.io/badge/Targets-Linux%20%7C%20Windows%20%7C%20Android%20%7C%20WASM-cyan.svg)](https://github.com/irealashu/Axil)
[![Tests: 107/107 Passing](https://img.shields.io/badge/Tests-107%2F107%20Passing-emerald.svg)](https://github.com/irealashu/Axil)
[![Dependencies: Zero](https://img.shields.io/badge/Dependencies-Zero%20(No%20libc)-purple.svg)](https://github.com/irealashu/Axil)

**Axil** (`axil-lang/`) and **Lesil** (`lesil-lang/`) form a dual self-hosting, zero-dependency programming stack that compiles directly into standalone Linux W^X ELF64, Windows PE32+ (`.exe` & `.dll`), Android 14–16 Bionic `.so` & Java-free Dalvik `classes.dex`, and WebAssembly+WASI binaries — with no GCC, no Clang, no LLVM, no NDK, and no libc.

As of **v5.0.0**, the stack ships **107/107 passing tests** (95 Axil + 12 zero-Python Lesil), **100% zero-Python native Win64 `GetCommandLineA` + 6-arg dynamic FFI** inside `axilc.exe` (so `axilc.exe` compiles `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, and the full 3-stage `lesilc.lesil` `stage2 == stage3` bootstrap with zero Python!), **native Dalvik `classes.dex` & 17 KB 16 KB-aligned Android APK packaging** (`lesilc.exe apk`, zero Python/Java/Kotlin/Gradle!), **14 pure-Lesil stdlib modules** (`crypto`, `http`, `kv`, `ui/gpu`, `net`, `json`, `table`, `mem`, `io`, `pal`, `core`, `ui/android`, `ui/desktop`, `ui/wasm`), **VS Code extension**, and verified **1.03×–6.93× speedups over Rust 1.101.0 (`rustc -O`)** + **22.3× faster compile latency**. See [TRADEMARK.md](TRADEMARK.md) for brand and logo usage guidelines.

---

## Key Highlights (v3.0)

- **Faster Than Rust `-O` Across All 6 Benchmark Fronts (Up to 6.93×)**: Outer-Loop Radix-Power Batching, `SPCDD`, 8×-unrolled 256-bit AVX2 (`ymm0–ymm7`, `+`/`^`/`||`/`&`/`+f`), 11-GPR pinning + 2-address in-place ALU, 16-token LTO inlining, PGO/cold-error branch layout, and native OS multithreading (`CreateThread`/`WaitForSingleObject` via `56 | $$ (&worker, arg)`) beat Rust `1.101.0 -O` with bit-for-bit identical outputs: **`500k × 9^81`** (`6.93×`), **`2,000 × 1000!`** (`1.69×`), **4-Thread Parallel `2,000 × 1000!`** (`1.43×` in `3.5 KB`), **`2B i64` Array Sum** (`1.42×`), **`2B` Series** (`1.27×`), and **10-Live-Var Irregular Kernel** (`1.03×`).
- **Stage 1 Correctness & IR Verification**: `verify_ir()` structural/liveness IR checker, `-O0` vs `-O2` differential test suite, formal v2.1/v3.0 specification (`axil-lang/docs/SPECIFICATION.md`), and 29 Stage 1 tests.
- **Multi-Target Direct Emitters (`axil-lang/bootstrap/targets.py`)**: General-purpose emitters for `linux-x86_64`, `windows-x86_64-native`, `windows-x86_64-dll`, `windows-x86_64`, `android-arm64-so`, `android-x86_64-so`, `android-arm64`, `android-dex`, and `wasm32`, plus `TARGET_REGISTRY` and independent ELF64/PE32+/WASM/DEX format validators.
- **Stage 3 W^X Security & Hardening**: Separate `R-X` (code/rodata) and `RW-` (2 MB `.bss`) ELF64 `PT_LOAD` segments (zero `RWX`), `--safe` (`ud2` traps), `--strict`, `--unsafe`, `--no-raw-syscall`, compiler capacity guards, and 200-input fuzzing.
- **Stage 4 Native Self-Hosting (`axilc.exe` & `axilc.axil`)**: Standalone `29,696 B` Windows native self-hosted compiler (zero Python at runtime), Python-vs-Native parity suite, and reproducible `stage2 == stage3` SHA-256 bootstrap (`F7F2C5678DC2CBAD433E2425B7FC904B7EFEF0586BC5B56F4DB79D109844B80B`).
- **v3.2.0 Pure-Axil Toolchain, Dalvik DEX & Direct APK Platform**: 100% pure-Axil `axil-lang/src/` (Stage 0 Python isolated in `bootstrap/`), standalone `59.9 KB` zero-Python `axilc.exe` directly emitting Linux ELF64, Windows PE32+ `.exe` & `.dll`, and Android 14–16 Bionic `.so` (`stage2 == stage3`), zero-Python `axilfmt.exe` (`3.1 KB`) & `axillint.exe` (`3.6 KB`), native Dalvik `classes.dex` emitter (`--target android-dex`), full 28-entry `JNIEnv*` bridge + Logcat + `android_fnv1a_lower`/`android_str_contains` in `lib/android.axil`, `axilpkg gen-java` + `android-minimal` + zero-Gradle 16 KB-aligned `pack-apk`, 12-arg direct FFI, borrow/UAF checking, generics, and **87/87 passing tests**.

---

## 3-Stage Bootstrap Verification

```bash
# Run on Linux / WSL2
bash axil-lang/bootstrap_test.sh
```

| Stage | Command | Binary Size | SHA-256 |
|---|---|---|---|
| Stage 0 → 1 | `python3 axil-lang/bootstrap/axilc.py axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage1` | `57,697 B` | W^X ELF64 |
| Stage 1 → 2 | `./axil-lang/bin/axilc_stage1 axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage2` | `28,734 B` | `d023c053761a0db72f9f487db88fc89b87391c19132df33908186fc639c3cf20` |
| Stage 2 → 3 | `./axil-lang/bin/axilc_stage2 axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage3` | `28,734 B` | `d023c053761a0db72f9f487db88fc89b87391c19132df33908186fc639c3cf20` |

- **Fixed point**: `stage2 == stage3` (bit-for-bit identical)
- **Self-compile footprint**: `5,798,527` x86-64 instructions executed (down from unoptimized `35,804 B` binary)
- **Cross-platform verification**: Includes [`axil-lang/bootstrap/elf64_run.py`](axil-lang/bootstrap/elf64_run.py), a strict x86-64 ELF64 Linux-syscall executor for running compiled binaries on Windows.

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

# Or compile with the Stage 0 Python 3 bootstrap compiler
python3 axil-lang/bootstrap/axilc.py axil-lang/examples/01_hello.axil -o axil-lang/bin/01_hello

# Inspect ELF64 headers, generated x86-64 assembly, tokens, and hex dump
python3 axil-lang/bootstrap/axilc.py axil-lang/examples/04_loop.axil --readelf --dump-asm --dump-hex --dump-tokens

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

## Repository Structure

```
Axil/
├── studio/       # Axil + Lesil Studio, docs, and logos (Vite + React + TS)
├── axil-lang/    # Self-hosting Axil compiler, stdlib, tools, and 95-test suite
├── lesil-lang/   # Self-hosted Lesil compiler (lesilc.lesil stage2==stage3 + 26.6 KB lesilc.exe, 10 stdlib modules, zero Python!)
├── TRADEMARK.md  # Axil & Lesil Trademark and Logo Policy
└── LICENSE.md    # Apache License 2.0
```

## Studio Web App Development & Build

```bash
cd studio
npm install
npm run dev      # http://localhost:3000
npm run lint     # TypeScript type check
npm run build    # Static bundle in ./studio/dist/
```

---

## License

Released under the **Apache License, Version 2.0**. See [LICENSE.md](LICENSE.md) for details.
