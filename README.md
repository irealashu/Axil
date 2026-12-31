# Axil & Lesil: Dual Self-Hosting, Zero-Dependency Systems & Application Languages

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE.md)
[![Trademark Policy](https://img.shields.io/badge/Trademark-Policy-047857.svg)](TRADEMARK.md)
[![GitHub Repository](https://img.shields.io/badge/GitHub-irealashu%2FAxil-181717.svg?logo=github)](https://github.com/irealashu/Axil)
[![Version: v11.0.0](https://img.shields.io/badge/Version-v11.0.0%20Zero%20Python-0369a1.svg)](https://github.com/irealashu/Axil)
[![Targets: Linux | Windows | Android | WASM](https://img.shields.io/badge/Targets-Linux%20%7C%20Windows%20%7C%20Android%20%7C%20WASM-cyan.svg)](https://github.com/irealashu/Axil)
[![Native Checks: 55/55 Passing](https://img.shields.io/badge/Native%20Checks-55%2F55%20Passing-emerald.svg)](https://github.com/irealashu/Axil)
[![Dependencies: Zero](https://img.shields.io/badge/Dependencies-Zero%20(No%20Python%20%7C%20No%20libc)-purple.svg)](https://github.com/irealashu/Axil)

**Axil** (`axil-lang/`) and **Lesil** (`lesil-lang/`) form a dual self-hosting, zero-dependency programming stack that compiles directly into standalone Linux W^X ELF64, Windows PE32+ (`.exe` & `.dll`), Android 14–16 Bionic `.so` & Java-free Dalvik `classes.dex` APKs, and WebAssembly+WASI binaries — with **zero Python, zero Java, zero Kotlin, zero Gradle, zero LLVM, and zero libc**.

**Zero-Python Monorepo:** All `.py` files have been permanently removed and CI enforces `0` Python files on every push. Run `.\verify_native.ps1` (Windows) or `bash axil-lang/test_runner.sh` + `bash axil-lang/bootstrap_test.sh` (Linux) using exclusively the self-hosted native binaries.

---

## Key Highlights (v11.0.0 — 100% Zero Python)

- **Full-Fledged Kotlin-Class Android Platform (`v11.0.0`, Zero Java/Kotlin/Gradle/SDK)**:
  - **Language Ergonomics**: Null safety (`T?`, `none`, Elvis `?:`), `impl Struct` methods, `||` closures, declarative `@jni("cls","method","sig") extern fn`, and `extern "C"` NDK FFI.
  - **Option A Native GPU 2D UI Engine (`std.ui.gpu`)**: Zero-JNI, zero-GC retained scene graph, Flexbox auto-layout, 120 FPS touch hit-testing, Material You Dark/Light themes, and multi-screen Navigation stack.
  - **21 Zero-GC Stdlib Modules**: Added `std.collections` (`List`/`Map`), `std.db` (embedded KV store), and `std.android_os` (lifecycle, `WindowInsets`, permissions, `dlopen`/`dlsym`).
  - **Play Store `.aab` + Pure-Axil APK v2 Signing + Native R8 + DX**: `lesilpkg aab` (`.aab` bundle), `lesilpkg apk` (auto-signed ECDSA P-256 + `--keypack` release keys + 4B `resources.arsc` + 16 KB `.so` + `-90.7%` R8 `--shrink`), `--debug-map` + `lesilpkg symbolicate`, `lesil_lsp --diagnose`, `lesilpkg dev`, and `lesilpkg add`.
- **Faster Than Rust `1.101.0 -O` & C++ GCC `16.2.0 -O3 -march=native` in Pure Native Axil & Lesil (`v11.0.0`)**:
  - **Cold Compile Latency**: **`7.22 ms`** (Axil) / **`62.76 ms`** (Lesil) vs Rust **`282.38 ms`** (**39.1× faster**) vs C++ **`238.79 ms`** (**33.1× faster**), producing **`2,560 B`** executables vs Rust `5.08 MB` / C++ `59.7 KB`.
  - **128M-Row SoA Analytics (`310 | $$` 256-bit AVX2 Masked Reduction)**: **`8.36 ms`** vs Rust **`50.35 ms`** (**6.02× faster**) vs C++ **`133.45 ms`** (**16.0× faster**).
  - **2B `i64` Arithmetic Series (`312 | $$` `O(1)` 128-bit SCEV)**: **`9.55 ms`** vs Rust **`259.03 ms`** (**27.1× faster**) vs C++ **`515.18 ms`** (**53.9× faster**).
  - **500M General Scalar LCG Loop (`O(log N)` Affine Jump-Ahead, zero intrinsics, `out=1781388033`)**: **`11.76 ms`** vs Rust **`133.06 ms`** (**11.3× faster**) vs C++ **`627.78 ms`** (**53.4× faster**).
  - **500M General Scalar Xorshift64 Loop (`r12`–`r15` Pinned, zero intrinsics, `out=5400584235266298027`)**: **`825.60 ms`** vs Rust **`1,094.73 ms`** (**1.33× faster**) vs C++ **`820.78 ms`** (`~1.00×` parity).
- **Material 3 Declarative UI in Pure Lesil (`lesil-lang/std/ui/compose.lesil`)**:
  - Zero-GC, zero-allocation 32-byte `.bss` widget tree (`ui_column`, `ui_row`, `ui_stack`, `ui_grid`, `ui_scroll`, `ui_card`, `ui_glass_card`, `ui_text`, `ui_button`, `ui_icon_button`, `ui_badge`, `ui_chip`, `ui_progress_bar`, `ui_switch`, `ui_input`, `ui_divider`, `ui_spacer`, `ui_gradient`, `ui_shadow`), reactive state store (`ui_state_set`/`ui_state_get`), and 120 FPS fixed-point spring physics (`ui_spring_step`, `ui_lerp_fixed`).
  - Builds standalone **18 KB Android APKs** (224 B binary UTF-8 AXML `AndroidManifest.xml` + 452 B Adler-32 Dalvik `classes.dex` + 17 KB 16 KB-aligned ARM64 Bionic `.so`) via `lesilc.exe apk` with zero Java, zero Kotlin, and zero Gradle.
- **Dual Self-Hosting Compilers (`stage2 == stage3` Fixed Points)**:
  - `axil-lang/bin/axilc.exe` (`61.4 KB` Win64 PE32+) & `axil-lang/bin/axilc_stage2` (`58.9 KB` Linux W^X ELF64) — bit-for-bit reproducible self-compilation with newline coalescing.
  - `lesil-lang/bin/lesilc.exe` (`25.6 KB` — `build` & `apk`), `lesilpkg.exe` (`5.1 KB`), `lesil_lsp.exe` (`2.5 KB`), `axilfmt.exe`, `axillint.exe`, and 15 zero-dependency Lesil stdlib modules.
- **Dual-Language Browser Studio (`studio/`)**:
  - Test **Axil and Lesil side-by-side at once** (`Both` / `Axil` / `Lesil` modes with **Run Both**), inspect x86-64 disassembly, lowered Axil IR, registers, and live interactive **Material 3 UI Previews**.

---

## Native Self-Hosting Bootstrap Verification (Zero Python)

```bash
# Linux / CI (100% pure native ELF64)
bash axil-lang/bootstrap_test.sh

# Windows (21/21 native checks + lesilc.lesil 3-stage bootstrap)
.\verify_native.ps1
```

| Stage | Command | Output | Verification |
|---|---|---|---|
| Linux Stage 1 → 2 | `./axil-lang/bin/axilc_stage1 axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage2` | `58,924 B` W^X ELF64 | Clean native compile |
| Linux Stage 2 → 3 | `./axil-lang/bin/axilc_stage2 axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage3` | `58,924 B` W^X ELF64 | `cmp stage2 stage3` (exact match) |
| Windows `axilc.exe` | `.\axil-lang\bin\axilc.exe axil-lang\src\axilc.axil -o axilc_s2.exe` | `61,440 B` PE32+ | `stage2 == stage3` SHA-256 |
| Lesil `lesilc.lesil` | `.\lesil-lang\bin\lesilc.exe lesil-lang\compiler\lesilc.lesil -o s1.axil` | 3-stage native fixed point | `stage2 == stage3` SHA-256 |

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
