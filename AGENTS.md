# AGENTS.md — AI Agent Guide for Axil & Lesil (v11.0.0)

> **STRICT ZERO-PYTHON RULE:** This monorepo contains **0 `.py` files**. Never create Python scripts or invoke `python`/`python3`. Use exclusively the self-hosted native binaries (`axilc.exe`, `lesilc.exe`, `lesilpkg.exe`) and PowerShell/Bash.

## 1. Quick-Start Commands (Native Binaries)

```powershell
# Static check (sub-millisecond: imports, regions, exhaustive match, effect safety)
.\lesil-lang\bin\lesilpkg.exe check app.lesil [--json]

# Run built-in @test functions
.\lesil-lang\bin\lesilpkg.exe test app.lesil

# Build native Windows executable (.exe; add --shrink for Native R8 tree-shaking)
.\lesil-lang\bin\lesilpkg.exe build app.lesil -o app.exe [--shrink]

# Build & auto-sign standalone Android APK (APK v2 ECDSA P-256, 4B arsc + 16KB .so, R8 shrunk; zero Java/Gradle/aapt2/apksigner)
.\lesil-lang\bin\lesilpkg.exe apk app.lesil --android-pkg com.example.app --label "My App" --icon icon.png -o app.apk

# Build Play Store Android App Bundle (.aab) + crash symbolication map (.sym)
.\lesil-lang\bin\lesilpkg.exe aab app.lesil --android-pkg com.example.app --label "My App" --debug-map app.sym -o app.aab

# Sign any APK standalone (supports custom release --keypack <release.bin>)
.\lesil-lang\bin\lesilpkg.exe sign app.apk [signed.apk]

# Symbolicate native crash PC / add dependency / hot-reload dev loop
.\lesil-lang\bin\lesilpkg.exe symbolicate app.sym nativeOnCreate
.\lesil-lang\bin\lesilpkg.exe add std_http 1.2.0
.\lesil-lang\bin\lesilpkg.exe dev app.lesil -o app.apk

# Scaffold a new project (templates: cli | android | mixed)
.\lesil-lang\bin\lesilpkg.exe new my_app --template android

# Self-documenting CLI introspection
.\lesil-lang\bin\lesilpkg.exe stdlib
.\lesil-lang\bin\lesilpkg.exe targets

# Compile pure Axil directly
.\axil-lang\bin\axilc.exe prog.axil -o prog.exe
.\axil-lang\bin\axilc.exe prog.axil --target linux-x86_64 -o prog_linux
.\axil-lang\bin\axilc.exe prog.axil --target android-arm64-so --android-pkg com.example.MainActivity -o libapp.so
.\axil-lang\bin\axilc.exe prog.axil --target android-apk --android-pkg com.example.app --label "My App" --icon icon.png -o app.apk

# Run full 55-check native verification suite
.\verify_native.ps1
```

## 2. Architecture & File Map

- **`axil-lang/`** — Bare-metal systems language (stream head `RAX` / `x0`, direct OS syscalls, 256-bit AVX2, ARM64 Bionic `.so`, Dalvik `classes.dex`, binary AXML + `resources.arsc` APK emitter).
  - Compiler source: `axil-lang/src/axilc.axil` → `axil-lang/bin/axilc.exe` (Windows) & `axil-lang/bin/axilc_stage1..3` (Linux ELF64).
  - Core libs: `axil-lang/lib/std.axil`, `lib/android.axil`, `lib/android_ui.axil`.
- **`lesil-lang/`** — High-level, zero-GC, data-oriented application language lowering to Axil.
  - Compiler: `lesil-lang/compiler/lesilc.axil` → `lesil-lang/bin/lesilc.exe`.
  - Package manager: `lesil-lang/tools/lesilpkg.axil` → `lesil-lang/bin/lesilpkg.exe`.
  - 21 stdlib modules: see `lesil-lang/docs/STDLIB_INDEX.md`.
- **`studio/`** — Dual-Language Browser Studio (Vite + React + TypeScript).
- **Machine-readable grammar & error codes:** `docs/grammar.json`.

## 3. Modern v11.0.0 Idioms (Do vs. Don't)

| Goal | DO (Modern v11.0.0) | DON'T (Obsolete / Broken) |
|---|---|---|
| Reactive app state | `@derive(State) struct App { count: i64 }` → `App_set_count(v)`, `App_get_count()`, `App_dirty()` | Hardcoded `.bss` offsets like `0x57FFE0` |
| Mixed Lesil + Axil | `import core from "core.axil"` in `.lesil` | Manually concatenating `.axil` files |
| Multi-arg Axil calls | `::add3(a, b, c) [ a \| + b \| + c ]` and `-> add3(10, 20, 30)` | Manual `.bss` mailbox arguments |
| Android Main-Thread safety | Mark I/O `uses [Net]` / `uses [Fs]`, UI `uses [Ui]` (enforced at compile time!) | Calling network/disk directly from `nativeOnCreate` |
| Android `INTERNET` perm | Declare `uses [Net]` on any fn (auto-emits `<uses-permission>` in AXML!) | Hand-editing XML or running `aapt2` |
| Android launcher icon | Pass `--icon my.png` (`resources.arsc` links `android:icon` natively!) | Running `aapt2` to link icons |
| Cross-platform C-strings | `import std.core` + `str_to_cstr("hi")` | Assuming raw `"hi"` has same offset on x86-64 & ARM64 |
| Business logic tests | `@test fn test_x() -> i64 { ... return 1 }` + `lesilpkg test` | Exit-code shell hacks |

## 4. Exact Syntax Guardrails (Avoid Common Rust/Kotlin Traps)

1. **No `else if` in Lesil:** Use nested `else { if cond { ... } }`.
2. **No `&&` / `||` inside Lesil `if`:** Nest `if a == 1 { if b == 2 { ... } }`.
3. **No `println!(...)`:** Use `print(val)` in Lesil, `val | $` in Axil.
4. **No nested call arguments in Lesil:** Bind intermediate results first: `let x = f(1); let y = g(x)` (not `g(f(1))`).
5. **Operator precedence in Lesil:** `* / %` bind tighter than `+ -`, and `(...)` grouping is fully supported (`2 + 3 * 4 == 14`, `(2 + 3) * 4 == 20`).
6. **Axil inline `?` branches:** Nested `? [ ... ]` and `@ [ ... ]` are supported; on x86-64 avoid extra `|` inside a single `?` arm (use a helper `::sub` or `@ [ == 1 : ... ]`).
7. **Unified Versioning Rule:** Whenever bumping the version, update **every** active version string identically across Axil, Lesil, tools, VS Code extension, docs, `verify_native.ps1`, and `studio/`. Never use `Stage N` in commit messages.
