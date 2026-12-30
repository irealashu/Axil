# Lesil (`lesil-lang`) — 100% Zero-Python & Self-Hosted Compiler (v10.3.0)

> **Zero-Python, Zero-Java, Zero-Gradle, Zero-GC Application Language Powered by Axil v5.0**
> Compiled directly by pure-Axil `axilc.exe` (`bin/lesilc.exe` `24.0 KB`, `bin/lesilpkg.exe` `5.1 KB`, `bin/lesil_lsp.exe` `2.5 KB`) **AND self-hosted in Lesil itself** (`compiler/lesilc.lesil`, `7.6 KB` native binary with verified 100% zero-Python `stage2 == stage3` SHA-256 fixed point). Emits standalone **Windows `.exe`/`.dll`**, **Linux W^X ELF64**, and **ready-to-install 17 KB Android APKs** (`lesilc.exe apk`) with **ZERO Python, ZERO Java, ZERO Kotlin, and ZERO Gradle**.

## Zero-Python Quick Start

```bash
# 1. Single-command build: .lesil -> standalone native Windows .exe (zero Python!)
./lesil-lang/bin/lesilc.exe build app.lesil -o app.exe
./app.exe

# 2. Emit Axil IR (.axil) directly
./lesil-lang/bin/lesilc.exe app.lesil -o app.axil

# 3. Compile directly to Android 14-16 Bionic arm64-v8a .so with JNI exports (zero Python!)
./axil-lang/bin/axilc.exe app.axil --target android-arm64-so --android-pkg com.lesil.Engine -o libeng.so
```

## Language Features (100% Native in `lesilc.exe`)

- **Structure-of-Arrays (`table<T>`) + Zero-Allocation Stream Fusion (`|>`)**: Columnar 32-byte-aligned buffers with `.push(...)` and fused `|> where(...) |> map(...) |> sum()/count()`.
- **Lexical Memory Regions (`region name { ... }`)**: 1-cycle bump-pointer allocation and compile-time escape checking (`RegionEscapeError`).
- **Algebraic Types & Safety**: `struct`, `enum`, exhaustive `match` (`ExhaustivenessError`), and `T ! E` error propagation (`fail`).
- **Control Flow & Metaprogramming**: `if`/`else`, `while`, `for i in start..end`, `comptime (a op b)` constant folding, monomorphized generics `<T>`, compile-time `@target("linux"|"windows"|"android"|"wasm")` branching, and inline `axil { ... }` blocks.

## Directory Layout (Zero `.py` in `compiler/`, `lsp/`, `std/`, `examples/`)

```text
lesil-lang/
├── compiler/lesilc.axil    # 100% pure-Axil full Lesil compiler (26.6 KB native lesilc.exe)
├── compiler/lesilc.lesil   # Self-hosted Lesil compiler (7.1 KB, verified stage2 == stage3 SHA-256)
├── lsp/lesil_lsp.axil      # 100% pure-Axil native LSP binary source
├── bin/lesilc.exe          # 26.6 KB standalone native zero-Python Lesil compiler
├── bin/lesil_lsp.exe       # 1.5 KB standalone native zero-Python Lesil LSP
├── std/                    # 10-module stdlib: core, io, mem, table, net (io_uring/IOCP), json, pal, ui/{android,desktop,wasm}
├── examples/               # Sample .lesil applications
└── tests/                  # 10 automated verification tests (including stage2 == stage3 bootstrap)
```
