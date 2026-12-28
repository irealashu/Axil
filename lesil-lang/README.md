# Lesil (`lesil-lang`) v0.1.0

> **Modern, Zero-GC, Data-Oriented Application Language Powered by Axil v4.0.0**
> Write once in `.lesil` — compile directly to standalone **Linux W^X ELF64**, **Windows PE32+ (`.exe`/`.dll`)**, **Android 14–16 (`arm64-v8a`/`x86_64` `.so` + 100% Java-free Dalvik `classes.dex`)**, and **WebAssembly (`wasm32`)** with zero VM, zero GC, zero libc, and zero LLVM.

## Implemented Core Pillars (`v0.1.0`)

- **Clean Ergonomic Syntax & Pratt Expressions**: `fn`, `let` / `let mut`, `if`/`else`, `while`, `for i in 0..n`, string interpolation (`"Total = {total}\n"`), and bidirectional inline `axil { ... }` blocks.
- **Lexical `region name { ... }` Arenas + Compile-Time Escape Analysis**: 1-cycle bump-pointer allocation (`region_alloc`) and 1-instruction reset on block exit; `RegionEscapeError` statically prevents returning or assigning inner-region pointers to outer scopes without `<'a>` lifetime annotations.
- **Data-Oriented SoA `table<T>` + Zero-Allocation Fused `|>` Pipelines**: `table<T>` splits fields into 32-byte-aligned contiguous columns in `.bss`, and `txs |> where(...) |> map(...) |> sum()/count()` fuses into a single flat Axil `@` loop with zero intermediate allocations.
- **Algebraic `enum`, Exhaustive `match` & Register Error Unions (`T ! E` + `fail` + `catch`)**: Unboxed `[tag, payload]` register pairs with compile-time exhaustiveness checking (`ExhaustivenessError`) and zero-unwinding error propagation.
- **`comptime` Evaluation & Monomorphized Generics (`fn f<T>(...)`)**: Folds compile-time expressions and specializes generic functions per concrete type directly into Axil subroutines.
- **Zero-Cost Platform Abstraction (`@target("linux"|"windows"|"android"|"wasm")`)**: Compile-time target pruning with zero runtime overhead.

## Quick Start

```bash
# Inspect lowered Axil v4.0 code
python3 lesil-lang/compiler/lesilc.py emit-axil lesil-lang/examples/table_analytics.lesil

# Build & run natively (Windows .exe or Linux ELF64)
python3 lesil-lang/compiler/lesilc.py run lesil-lang/examples/hello_pipeline.lesil
python3 lesil-lang/compiler/lesilc.py build lesil-lang/examples/table_analytics.lesil --target windows-x86_64-native -o analytics.exe

# Cross-compile to Android arm64-v8a .so + Dalvik classes.dex
python3 lesil-lang/compiler/lesilc.py build app.lesil --target android-arm64-so --android-pkg com.lesil.app.MainActivity -o liblesil.so
python3 lesil-lang/compiler/lesilc.py build app.lesil --target android-dex --android-pkg com.lesil.app.MainActivity -o classes.dex

# Run Lesil end-to-end verification suite
python3 -m unittest discover -s lesil-lang/tests -v
```
