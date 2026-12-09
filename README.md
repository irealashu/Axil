# Axil: Zero-Dependency Stream-Directional Language & Native ELF Compiler

[![License: Apache 2.0](https://img.shields.io/badge/License-Apache%202.0-blue.svg)](LICENSE.md)
[![GitHub Repository](https://img.shields.io/badge/GitHub-irealashu%2FAxil-181717.svg?logo=github)](https://github.com/irealashu/Axil)
[![Target: Linux x86_64](https://img.shields.io/badge/Target-x86__64--linux--elf-cyan.svg)](https://github.com/irealashu/Axil)
[![Syscalls: Direct 0F 05](https://img.shields.io/badge/Syscalls-Direct%200F%2005-emerald.svg)](https://github.com/irealashu/Axil)
[![Dependencies: Zero](https://img.shields.io/badge/Dependencies-Zero%20(No%20libc)-purple.svg)](https://github.com/irealashu/Axil)

**Axil** is an original, keyword-free, stream-directional systems programming language and toolchain that compiles directly into standalone Linux x86-64 ELF executables with zero external dependencies — no GCC, no Clang, no LLVM, and no libc.

---

## Key Highlights

- **Keyword-Free Syntax**: Eliminates boilerplate keywords (`if`, `else`, `while`, `for`, `let`, `var`, `return`, `print`) in favor of strict left-to-right stream operators.
- **Direct Linux ELF64 Emission**: Emits self-contained `ET_EXEC` binaries with 64-byte `Elf64_Ehdr` and 56-byte `Elf64_Phdr` headers mapped at `0x400000`.
- **Bare-Metal Syscalls**: Invokes Linux `sys_write (1)` and `sys_exit (60)` via raw `0F 05` machine opcodes, with `RAX` preserved across `$` sinks.
- **Pure Python 3 Compiler**: `axil-lang/src/axilc.py` compiles `.axil` source files directly into executable machine code using only Python's standard library.
- **Interactive Developer Studio**: Tactile neumorphic web workspace with live syntax-highlighted editor, real-time disassembly, stdout/strace/hexdump console, and register & stack frame inspector.

---

## Language Syntax & Stream Operators

Data in Axil flows strictly left-to-right through pipeline expressions:

| Operator | Name | Semantics & Example |
|---|---|---|
| `\|` | **Stream Pipe** | Forwards the active stream head (`RAX`) into the next stage: `"Hi\n" \| $` |
| `>` | **Store (Non-Consuming)** | Copies `RAX` into a named stack slot `[RBP - 8*N]` without consuming it: `10 > x` |
| `$` | **Kernel Output Sink** | Emits string or signed 64-bit integer to stdout via `sys_write`, preserving `RAX` |
| `+`, `-`, `*`, `/`, `%` | **Arithmetic Apertures** | Signed 64-bit ALU ops (`add`, `sub`, `imul`, `cqo; idiv`): `10 \| + 20 \| * 2 > total` |
| `? [ ... ]` | **Decision / Match Aperture** | Conditional branching or multi-branch pattern matching with `_` wildcard |
| `@ [ ... ]` | **Loop Aperture** | Pre-test Turing-complete iteration without keywords |
| `#` | **Line Comment** | Single-line comment ignored by the lexer |
| `;` | **Statement Separator** | Optional inline statement separator alongside newlines |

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

### Example 3: Conditional Branching & Pattern Matching
```axil
15 | ? [ < 18 : "Under 18\n" | "Adult\n" ] | $

1 > status
status | ? [
  0 : "IDLE\n"
  1 : "RUNNING\n"
  _ : "UNKNOWN\n"
] | $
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
# Compile an Axil program into a standalone Linux x86-64 ELF binary
python3 axil-lang/src/axilc.py axil-lang/examples/01_hello.axil -o axil-lang/bin/01_hello

# Inspect ELF64 headers, generated x86-64 assembly, tokens, and hex dump
python3 axil-lang/src/axilc.py axil-lang/examples/04_loop.axil --readelf --dump-asm --dump-hex --dump-tokens

# Run the automated Linux verification harness
bash axil-lang/test_runner.sh
```

| Test Program | Pipeline Expression | Kernel Output |
|---|---|---|
| `01_hello.axil` | `"Hello, World from Axil!\n" \| $` | `"Hello, World from Axil!"` |
| `02_arithmetic.axil` | `10 \| + 20 \| * 2 > total; total \| $` | `"60"` |
| `03_branches.axil` | `15 \| ? [ < 18 : "Under 18\n" \| "Adult\n" ] \| $` | `"Under 18"` |
| `04_loop.axil` | `5 > n; 1 > acc; n \| @ [ > 0 : ... ]; acc \| $` | `"120"` |
| `05_modulo.axil` | `17 \| % 2 \| ? [ == 0 : "Even\n" \| "Odd\n" ] \| $` | `"Odd"` |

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
