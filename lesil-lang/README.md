# Lesil (`lesil-lang`) — 100% Pure-Axil Compiler (Zero Python!)

> **Zero-Python, Zero-GC, Data-Oriented Application Language Powered by Axil v4.0**
> Written directly in Axil (`compiler/lesilc.axil` → `bin/lesilc.exe`, `14.3 KB` & `lsp/lesil_lsp.axil` → `bin/lesil_lsp.exe`, `1.5 KB`) — compiles `.lesil` → `.axil` → standalone **Windows `.exe`/`.dll`**, **Linux W^X ELF64**, and **Android 14–16 `arm64-v8a`/`x86_64` `.so`** with **ZERO Python at runtime**.

## Zero-Python Quick Start

```bash
# 1. Compile .lesil -> .axil (100% pure-Axil lesilc.exe, 14.3 KB, zero Python!)
./lesil-lang/bin/lesilc.exe app.lesil -o app.axil

# 2. Compile .axil -> standalone native Windows .exe (zero Python!)
./axil-lang/bin/axilc.exe app.axil -o app.exe
./app.exe

# 3. Or compile directly to Android 14-16 Bionic arm64-v8a .so with JNI exports (zero Python!)
./axil-lang/bin/axilc.exe app.axil --target android-arm64-so --android-pkg com.lesil.Engine -o libeng.so
```

## Directory Layout (Zero `.py` in `compiler/`, `lsp/`, `std/`, `examples/`)

```text
lesil-lang/
├── compiler/lesilc.axil    # 100% pure-Axil Lesil lexer, parser, region escape checker & Axil emitter
├── lsp/lesil_lsp.axil      # 100% pure-Axil native LSP binary source
├── bin/lesilc.exe          # 14.3 KB standalone native zero-Python Lesil compiler
├── bin/lesil_lsp.exe       # 1.5 KB standalone native zero-Python Lesil LSP
├── std/                    # Zero-cost Platform Abstraction Layer (pal.lesil, core.lesil, ui/android.lesil)
├── examples/               # Sample .lesil applications
└── tests/                  # Automated verification suite
```
