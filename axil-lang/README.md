# Axil Programming Language (v3.0 — 5-Stage Verified, Multi-Target & Self-Hosting)

> **Self-Hosting, Zero-Dependency, Keyword-Free, Stream-Directional Language**  
> Native Linux x86-64 ELF64 Compilers (`src/axilc.axil` & `src/axilc.py`)

Axil is an original, keyword-free, stream-directional programming language designed for mechanical sympathy and direct machine execution. It abandons English keywords (`if`, `while`, `let`, `def`, `return`), operator precedence hierarchies, and runtime dependencies.

Instead, Axil models computation as a linear, left-to-right stream of values flowing through `RAX`:

- **Stream Pipe (`|`)**: Channels `RAX` into the next operation, aperture, or sink.
- **Store Operator (`>`)**: Copies `RAX` into a named stack slot `[RBP - 8*N]` without consuming it.
- **Output / Error / Exit Sinks (`$`, `!$`, `!!`)**: Direct `sys_write`/`sys_exit` syscalls preserving `RAX` across `$`.
- **Memory Apertures (`[1`, `[4`, `[8`, `]1`, `]4`, `]8`)**: Byte, dword, and qword reads/writes into the flat 2 MB `.bss` arena (`0x500000`–`0x6FFFFF`).
- **Subroutines (`::name [ ... ]`, `-> name`)**: Direct `call rel32` / `ret` routines with forward references and recursion.
- **Raw Syscall Sink (`$$ (a, b, c, d)`)**: Direct `0F 05` Linux x86-64 syscalls (`openat`, `read`, `write`, `close`, `exit`).
- **Arithmetic, Bitwise, Shifts & Power**: `+`, `-`, `*`, `/`, `%`, `**`, `&`, `||`, `^`, `<<`, `>>`, `++`, `--`, `~`, `!`.
- **Control Flow**: Conditional / pattern match aperture `? [ ... ]` and pre-test loop aperture `@ [ ... ]`.

---

## Self-Hosting & 3-Stage Bootstrap

`src/axilc.axil` compiles Axil source code directly into Linux x86-64 ELF64 executables with 6-argument `$$` syscalls, O(1) open-addressed djb2a hash tables, and optimizing codegen. `src/axilc.py` + `src/targets.py` add the 32-bit Linear Stream IR, `R12–R15` register pinning, `cmovcc`, loop inversion, leaf inlining, TCO, `--safe` traps, `<<` imports, struct offset maps, AVX2/SSE2/atomic ops, and direct emitters for `windows-x86_64` (PE32+), `wasm32` (WASI), `darwin-arm64`, and `darwin-x86_64` (Mach-O 64-bit).

```bash
bash bootstrap_test.sh
```

| Stage | Size | SHA-256 |
|---|---|---|
| `bin/axilc_stage1` (compiled by `src/axilc.py`) | `28,248 B` | `a51b4c7695012fbb88d0d8d037931de42d1d09b490373570237f59279cf6a5aa` |
| `bin/axilc_stage2` (compiled by `axilc_stage1`) | `28,734 B` | `d023c053761a0db72f9f487db88fc89b87391c19132df33908186fc639c3cf20` |
| `bin/axilc_stage3` (compiled by `axilc_stage2`) | `28,734 B` | `d023c053761a0db72f9f487db88fc89b87391c19132df33908186fc639c3cf20` |

`stage2 == stage3` (verified bit-for-bit identical fixed point).

---

## Zero-Dependency Architecture

- **No C runtime (`crt1.o`, `libc.so`), GCC, Clang, assembler, or linker required.**
- **Executables run natively on Linux x86-64 and WSL2**, or cross-platform via `src/elf64_run.py`.
- **2 MB zero-initialized `.bss` arena** mapped in `PT_LOAD` (`p_memsz = max(0x300000, p_filesz + 0x200000)`).
- **Embedded `print_int` routine** in pure x86-64 machine code.
- **Built-in inspection flags**: `--readelf`, `--dump-asm`, `--dump-hex`, `--dump-tokens`.

---

## Directory Structure

```
axil-lang/
├── README.md               # Overview, self-hosting bootstrap, and CLI usage
├── bootstrap_test.sh       # Native Linux 3-stage bootstrap fixed-point test
├── test_runner.sh          # Automated example verification harness
├── docs/
│   ├── SPECIFICATION.md    # Language syntax, mechanics, and formal EBNF
│   └── ARCHITECTURE.md     # ELF64 packaging, register map, and syscall ABI
├── examples/
│   ├── 01_hello.axil       # String literal emission to $ sink
│   ├── 02_arithmetic.axil  # Arithmetic chaining and variable assignment
│   ├── 03_branches.axil    # Conditional branching aperture
│   ├── 04_loop.axil        # Turing-complete loop aperture (Factorial)
│   └── 05_modulo.axil      # Modulo arithmetic and branch decision
├── bin/
│   ├── axilc_stage1        # Stage 1 native compiler (from axilc.py)
│   ├── axilc_stage2        # Stage 2 native compiler (from axilc_stage1)
│   └── axilc_stage3        # Stage 3 fixed-point binary (== stage2)
└── src/
    ├── axilc.axil          # Self-hosted Axil native ELF64 compiler
    ├── axilc.py            # Multi-target Python 3 bootstrap compiler
    ├── targets.py          # Direct PE32+, WASM+WASI & Mach-O 64-bit emitters
    └── elf64_run.py        # x86-64 ELF64 Linux-syscall test executor
```

---

## Quick Start

### 1. Compile with the Self-Hosted Compiler
```bash
./bin/axilc_stage2 examples/01_hello.axil -o bin/01_hello
./bin/01_hello
```

### 2. Inspect with the Python Bootstrap Compiler
```bash
python3 src/axilc.py examples/01_hello.axil --readelf --dump-asm
```

### 3. Verify Examples & 3-Stage Bootstrap
```bash
./test_runner.sh
./bootstrap_test.sh
```
