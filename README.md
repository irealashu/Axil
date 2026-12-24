# Axil: Self-Hosting, Zero-Dependency Stream Language & Native ELF64 Compiler

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE.md)
[![GitHub Repository](https://img.shields.io/badge/GitHub-irealashu%2FAxil-181717.svg?logo=github)](https://github.com/irealashu/Axil)
[![Version: v2.0](https://img.shields.io/badge/Version-v2.0%20Multi--Target-0369a1.svg)](https://github.com/irealashu/Axil)
[![Targets: ELF64 | PE32+ | Mach-O | WASM](https://img.shields.io/badge/Targets-ELF64%20%7C%20PE32%2B%20%7C%20Mach--O%20%7C%20WASM-cyan.svg)](https://github.com/irealashu/Axil)
[![Syscalls: Direct 0F 05](https://img.shields.io/badge/Syscalls-Direct%200F%2005-emerald.svg)](https://github.com/irealashu/Axil)
[![Dependencies: Zero](https://img.shields.io/badge/Dependencies-Zero%20(No%20libc)-purple.svg)](https://github.com/irealashu/Axil)

**Axil** is a self-hosting, keyword-free, stream-directional systems programming language and toolchain that compiles directly into standalone Linux x86-64 ELF64 executables with zero external dependencies — no GCC, no Clang, no LLVM, and no libc.

As of **v2.0**, Axil compiles directly to **Linux x86-64 (ELF64)**, **Windows x86-64 (PE32+ `.exe`)**, **macOS (`darwin-arm64` / `darwin-x86_64` Mach-O 64-bit with embedded SHA-256 ad-hoc `LC_CODE_SIGNATURE`)**, and **WebAssembly (`wasm32` + WASI)** with zero linkers or libc — while its self-hosted compiler ([`axilc.axil`](axil-lang/src/axilc.axil)) preserves a byte-for-byte **3-stage bootstrap fixed point** (`stage2 == stage3`).

---

## Key Highlights

- **Self-Hosting Compiler (`axilc.axil`)**: Compiles Axil source code into standalone x86-64 ELF64 binaries using a flat 2 MB zero-initialized `.bss` arena (`0x500000`–`0x6FFFFF`), O(1) open-addressed djb2a hash tables, and 6-argument `$$` syscalls (`RDI, RSI, RDX, R10, R8, R9`).
- **Multi-Target Direct Emitters (`axil-lang/src/targets.py`)**: Emits standalone ELF64, Windows PE32+ (`.exe`, 1,536 B), WASM+WASI (`<410 B`), and macOS Mach-O 64-bit with real SHA-256 `CodeDirectory` signatures.
- **32-Bit Linear Stream IR & Optimizing Codegen**: Compacts pipelines into `[opcode:8][dst_vreg:4][src_vreg:4][imm16:16]` IR (`--dump-ir`), pins hot variables to `R12–R15`, emits branchless `cmovcc` / WASM `select`, inverts loops, inlines small leaf subroutines, applies TCO, and supports on-demand recursive stack frames.
- **Safety, Modules & Extended Ops**: Optional `--safe` mode (`ud2` traps), cycle-guarded `<< "file.axil"` imports, struct offset maps (`::Node { ... }`), AVX2 `[32`/`]32` SIMD apertures, SSE2 float ops (`+f/-f/*f//f`), and atomic fetch-and-add (`+!`).
- **Keyword-Free Syntax**: Eliminates boilerplate keywords (`if`, `else`, `while`, `for`, `let`, `var`, `return`, `print`) in favor of strict left-to-right stream operators.
- **Direct Linux ELF64 & Syscalls**: Emits `ET_EXEC` binaries mapped at `0x400000` invoking Linux syscalls (`openat`, `read`, `write`, `close`, `exit`) directly via raw `0F 05` opcodes.
- **Pure Python 3 Bootstrap Compiler**: `axil-lang/src/axilc.py` bootstraps Stage 1 using only Python's standard library.
- **Interactive Developer Studio**: Tactile neumorphic web workspace with live syntax-highlighted editor, real-time disassembly, stdout/strace/hexdump console, and register & stack frame inspector.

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
