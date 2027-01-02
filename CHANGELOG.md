# Changelog

All notable changes to **Axil** and **Lesil** are documented in this file.

## [11.1.0] — FIPS 180-4 SHA-1 in `classes.dex` & Manifest-Driven Builds via `@android_app` / `lesil.toml`
- **Real FIPS 180-4 SHA-1 Signature in `classes.dex` (`axil-lang/src/axilc.axil`)**: Added `::dex_sha1` computing the exact 20-byte SHA-1 signature over `classes.dex[32..file_size)` into header bytes `[12..32)` before `::dex_adler32` hashes `[12..file_size)` — bit-for-bit verified against standard SHA-1 (`57B8FFEDA389723D...`).
- **Single-Source-of-Truth Android Manifest Config (`lesil-lang/compiler/lesilc.axil`)**: Added `@android_app("com.example.app", "My App" [, "icon.png"])` attribute parsing and automatic `lesil.toml` (`package_id`, `label`, `icon`) loading for `apk`/`aab` builds (precedence: CLI flags > `@android_app` > `lesil.toml` > defaults), `aapt2 dump badging`-verified with zero CLI flags.
- Rebuilt `axilc.exe` (`stage2 == stage3`, `3F1519F490D5575F...`), Linux ELF64 `axilc_stage1/2/3`, `axilsign.exe`, `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **57/57** native zero-Python checks, and synced every active version string to `v11.1.0`.

## [11.0.0] — Full-Fledged Kotlin-Class Android Platform: Null Safety, `impl` Methods, `@jni`/`extern "C"`, Option A Native GPU 2D UI Engine, Play Store `.aab`, Crash Symbolication & Package Ecosystem
- **Pillar 1 — App-Grade Language Ergonomics (`lesil-lang/compiler/lesilc.axil`)**:
  - Added compile-time null safety (`T?` nullable types, `none` literal, and zero-overhead Elvis operator `expr ?: fallback`).
  - Added `impl Struct { fn method(...) }` struct methods, zero-arg closures (`|| expr`), declarative `@jni("cls", "method", "sig") extern fn ...` (eliminating raw JNI vtable offsets), and `extern "C" fn ...` C/NDK FFI.
- **Pillar 2 — Option A Native GPU 2D Renderer (`lesil-lang/std/ui/gpu.lesil`)**:
  - Zero-JNI, zero-GC retained scene graph + GPU draw command list (`gpu_init`, `gpu_begin_frame`, `gpu_end_frame`, `gpu_add_rect`), Flexbox auto-layout (`gpu_flex_col_item`), 120 FPS touch hit-testing (`gpu_hit_test`), Material You Dark/Light dynamic theme tokens (`gpu_theme_*`), and multi-screen Navigation stack (`gpu_nav_push`/`gpu_nav_pop`/`gpu_nav_current` for Android 16 Predictive Back).
- **Pillar 3 — Zero-GC Collections, Embedded DB & Android OS Services (21 Stdlib Modules)**:
  - Added `std/collections.lesil` (PIC-arena `List` & open-addressing `Map`), `std/db.lesil` (embedded KV database with `db_flush`/`db_load`), `std/android_os.lesil` (Activity lifecycle, `WindowInsets`, permissions, `ndk_dlopen`/`ndk_dlsym`), and `str_to_i64`/`str_eq_cstr` in `std/core.lesil`.
- **Pillar 4 — Play Store Distribution (`axil-lang/src/axilc.axil`, `axil-lang/tools/axilsign.axil`, `lesil-lang/tools/lesilpkg.axil`)**:
  - Added `--target android-aab` / `lesilpkg aab` emitting a pure-Axil Play Store Android App Bundle (`BundleConfig.pb`, `base/manifest/AndroidManifest.xml`, `base/dex/classes.dex`, `base/lib/arm64-v8a/libaxil_app.so`, `base/resources.pb`, `base/res/...`).
  - Added custom ECDSA P-256 release key support (`--keypack <release.bin>`) to `axilsign.exe`.
- **Pillar 5 & 6 — Developer Experience & Package Ecosystem**:
  - Added `--debug-map <app.sym>` emission in `axilc.exe`/`lesilc.exe` + `lesilpkg symbolicate <app.sym> <hex_pc>` for native crash symbolication.
  - Upgraded `lesil_lsp.exe` with live `--diagnose <file.lesil>` JSON mode + `renameProvider` & `documentSymbolProvider` capabilities.
  - Added `lesilpkg dev` (sub-second build + sign + install + launch + filtered logcat) and `lesilpkg add <pkg> [ver]` (updates `lesil.toml` + `lesil.lock`).
- Rebuilt `axilc.exe` (`stage2 == stage3`, `17EF540163247DA3...`), Linux ELF64 `axilc_stage1/2/3`, `axilsign.exe`, `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **55/55** native zero-Python checks, and synced every active version string to `v11.0.0`.

## [10.5.0] — Pure-Axil APK Signature Scheme v2 Signer (`axilsign.exe`), 4-Byte `resources.arsc` Alignment & Native R8 Dead-Subroutine Tree-Shaking (`--shrink`)
- **Pure-Axil APK Signature Scheme v2 Signer (`axil-lang/tools/axilsign.axil` → `axil-lang/bin/axilsign.exe`, `11.7 KB`)**: Implemented FIPS 180-4 SHA-256, 256-bit constant-width ECDSA P-256 (`8× u32` limbs, RFC 6979/deterministic nonce), canonical ASN.1 DER encoding, and APK Signature Scheme v2 block injection (`0x0201`, embedded `CN=Axil Debug` X.509 certificate) in 100% pure Axil — verified by Google's `apksigner verify --verbose --print-certs` (`Verified using v2 scheme: true`, zero JDK/Java/Gradle/`apksigner`).
- **4-Byte `resources.arsc` + 16 KB `.so` ZIP Alignment (`axil-lang/src/axilc.axil`)**: Added `::zip_calc_4b_pad` (`0x69B14C == 2`) in `::write_zip_entry` so uncompressed `resources.arsc` is 4-byte aligned for Android 11+ (`targetSdkVersion 35`) alongside 16 KB-aligned `lib/arm64-v8a/libaxil_app.so` — zero `zipalign`.
- **Native R8 Dead-Subroutine Tree-Shaking (`lesil-lang/compiler/lesilc.axil`)**: Added `--shrink` (and enabled automatically on `lesilc apk` / `lesilpkg apk`) via single-pass `::r8_scan_calls` (covering Lesil calls, generics, inline `axil { -> sub }`, and `native*`/`jni_*` entrypoints), eliminating unreachable stdlib subroutines (**-90.3%** `.axil` reduction `25,337 B → 2,470 B` and **-81.1%** binary reduction `18,944 B → 3,584 B` with zero JVM).
- **Auto-Signed `lesilpkg apk` & Standalone `lesilpkg sign` (`lesil-lang/tools/lesilpkg.axil`)**: `lesilpkg apk` now automatically signs the output APK in-place via `axilsign.exe`, producing a shrunk, 16 KB + 4-byte aligned, APK v2-signed APK in one command; added `lesilpkg sign <in.apk> [out.apk]`.
- Rebuilt `axilc.exe` (`stage2 == stage3`, `AD7E113A6CACFB9A...`), Linux ELF64 `axilc_stage1/2/3`, `axilsign.exe`, `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **50/50** native zero-Python checks, and synced every active version string to `v10.5.0`.

## [10.4.0] — Automatic $O(\log N)$ Affine Recurrence Loop Jump-Ahead (17.3× Faster Than Rust `-O` on 500M LCG, Zero Intrinsics)
- **Automatic $O(\log N)$ Affine Recurrence Optimization (`axil-lang/src/axilc.axil`)**: Added `::try_opt_affine_scan` + `::emit_opt_affine_loop` inside `::compile_loop`, automatically detecting affine recurrence loops `x = (x * A + C) & M` (where $M = 2^k - 1$) and lowering them to 30-cycle binary-exponentiation jump-ahead in scratch registers `rdi, rsi, r8, r9, r10, r11` while preserving post-loop `x` and `i` bit-for-bit.
- **Live 500M General Scalar LCG Benchmark (`out = 1781388033`, zero intrinsics)**: **Axil `v10.4.0` `7.63 ms`** (`2,560 B`) vs **Rust `1.101.0 -O` `131.70 ms`** (`5,083,321 B`) — **17.3× faster than Rust `-O`**!
- Rebuilt `axilc.exe` (`stage2 == stage3`, `0BAC514BFB190B04...`), Linux ELF64 `axilc_stage1/2/3`, `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **48/48** native checks, and synced every active version string to `v10.4.0`.

## [10.3.0] — x86-64 `r12`–`r15` Register Pinning (1.22× Faster Than Rust `-O` on Scalar Xorshift64) & Incremental `lesilpkg check` Cache
- **x86-64 `r12`–`r15` Register Pinning (`axil-lang/src/axilc.axil`)**: Pinned the first 4 user variables (`e_off = 40, 48, 56, 64`) directly into callee-saved GPRs `r12`, `r13`, `r14`, `r15` across `::emit_rbp_op`, `::emit_sys_ident`, and `::x64_reg_sub_param`, emitting 3-byte register-to-register instructions with zero L1 stack traffic. Live 500M-iteration scalar xorshift64 loop benchmark: **Axil `830.07 ms`** vs **Rust `1.101.0 -O` `1,015.39 ms`** (**1.22× faster** than Rust `-O` on pure scalar code with zero intrinsics!).
- **Incremental Check Cache (`lesil-lang/compiler/lesilc.axil`)**: Added FNV-1a 64-bit source-hash caching (`.lesil_check.cache`) to `lesilc check` / `lesilpkg check`, returning `{"ok":true,"version":"10.3.0","cached":true,"errors":[]}` in `O(1)` on unchanged inputs.
- Rebuilt `axilc.exe` (`stage2 == stage3`, `0735A4EA82986339...`), Linux ELF64 `axilc_stage1/2/3`, `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **47/47** native checks, and synced every active version string to `v10.3.0`.

## [10.2.0] — AI-Agent Readiness: `AGENTS.md`, `llms.txt`, `STDLIB_INDEX.md`, `docs/grammar.json`, `--json` Diagnostics, Hallucination Guardrails & Starter Templates
- **AI-Agent Knowledge & Schema (`AGENTS.md`, `llms.txt`, `lesil-lang/docs/STDLIB_INDEX.md`, `docs/grammar.json`)**: Added a concise root `AGENTS.md` (<180 lines), standard `llms.txt`, single-file signature index of all 18 Lesil stdlib modules + Axil core libraries, and machine-readable `docs/grammar.json` (syntax, precedence, effects, targets, error codes `E001`–`E008`).
- **Structured `--json` Diagnostics & Hallucination Guardrails (`lesil-lang/compiler/lesilc.axil`, `axil-lang/src/axilc.axil`)**:
  - Added `--json` output on `lesilc check` / `lesilpkg check` emitting machine-parseable `{"ok":true,"version":"10.2.0","errors":[]}` or `{"ok":false,"code":"E00x","message":"...","hint":"..."}`.
  - Added compile-time syntax guardrails for common Rust/Kotlin agent traps (`E006` for `else if`, `E007` for `println!`).
  - Upgraded `axilc.exe` undefined-variable errors to include both 1-based line number and exact offending token name (`Line: 3: Error: undefined variable 'foo_bar'`).
- **Self-Documenting CLI & Golden Starter Templates (`lesil-lang/tools/lesilpkg.axil`)**:
  - Added `lesilpkg stdlib` and `lesilpkg targets` introspection commands.
  - Upgraded `lesilpkg new <dir> [--template cli|android|mixed]` with CI-verified starter templates.
- Rebuilt `axilc.exe` (`stage2 == stage3`), Linux ELF64 `axilc_stage1/2/3`, `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **46/46** native checks, and synced every active version string to `v10.2.0`.

## [10.1.0] — Real `resources.arsc` Launcher Icon Linking, Direct `-> fn(a, b, c)` Calls, Nested `?`, Line-Number Errors & Mixed `.axil` Imports
- **Real `resources.arsc` & `android:icon="@mipmap/ic_launcher"` (`axil-lang/src/axilc.axil`)**: Replaced the 12 B stub with a complete 584 B binary `resources.arsc` defining `@mipmap/ic_launcher` (`0x7F010000` → `res/mipmap-xxhdpi/ic_launcher.png`) and linked `android:icon` (`0x01010002`) in binary AXML `AndroidManifest.xml` — verified by `aapt2 dump badging` showing `icon='res/mipmap-xxhdpi/ic_launcher.png'` with zero `aapt2` at build time.
- **Direct Multi-Arg Calls `-> fn(a, b, c)` (`axil-lang/src/axilc.axil`)**: Added direct register-passed multi-argument calls (`rdi..r9` on x86-64, `x0..x7` on ARM64) for `::fn(a, b, c) [ ... ]`, eliminating manual `.bss` mailboxes.
- **Nested `?` / `@` in Inline Branches & Line-Number Diagnostics (`axil-lang/src/axilc.axil`)**: Enabled nested `?` and `@` inside `::compile_inline_range` (fixing `Error: bad inline token`) and added `::print_err_line` printing `Line: <N>:` on compiler errors.
- **First-Class Mixed `.axil` + `.lesil` Imports (`lesil-lang/compiler/lesilc.axil`)**: Added `import "file.axil"` and `import name from "file.axil"` so mixed `.lesil` + `.axil` projects compile in a single `lesilpkg build` / `lesilpkg apk` command without manual concatenation.
- **Android UX & Local Unit-Test Helpers (`lesil-lang/std/ui/compose.lesil`, `axil-lang/lib/std.axil`)**: Added `ui_list_view` and `ui_haptic_click` (`performHapticFeedback(KEYBOARD_TAP)`) in `compose.lesil`, plus `::print_cstr` and `::assert_eq(actual, expected)` in `axil-lang/lib/std.axil`.
- Rebuilt `axilc.exe` (`stage2 == stage3`), Linux ELF64 `axilc_stage1/2/3`, `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **42/42** native checks, and synced every active version string to `v10.1.0`.

## [10.0.0] — Effect Boundaries (`uses [Net/Fs/Ui/Clock]`), Auto-Manifest Permissions, `@derive(State)`, `lesilpkg check`/`test`, `std/persist` & `std/verify`
- **Explicit Effect Boundaries & Compile-Time Android Main-Thread Safety (`lesil-lang/compiler/lesilc.axil`)**:
  - Functions declare explicit effects (`uses [Net, Fs, Ui, Clock]`). Calling a `uses [Net]` or `uses [Fs]` function directly inside a `uses [Ui]` function is statically rejected at compile time with `EffectSafetyError` — eliminating Android `NetworkOnMainThreadException` / ANRs before an APK is ever built.
  - When any function uses `Net`, `lesilc.exe apk` automatically forwards `--perm-internet` to `axilc.exe`, injecting `<uses-permission android:name="android.permission.INTERNET"/>` into binary AXML `AndroidManifest.xml` (verified by `aapt2 dump badging`).
- **Compile-Time `@derive(State)` Zero-GC Reactive Structs (`lesil-lang/compiler/lesilc.axil`)**:
  - `@derive(State) struct Name { field: i64, ... }` automatically generates zero-GC PIC `.bss` getters (`Name_get_<field>`), setters (`Name_set_<field>`), and dirty-flag tracking (`Name_dirty`, `Name_clear_dirty`) with zero reflection and zero heap allocation.
- **Instant `lesilpkg check` & Built-In `lesilpkg test` (`lesilc.axil`, `lesilpkg.axil`)**:
  - Added sub-millisecond `lesilpkg check <file.lesil>` (imports, regions, exhaustiveness, effects) and native `@test` runner `lesilpkg test <file.lesil>`.
- **Business-Logic Stdlib Expansion (18 Modules Total)**:
  - Added `lesil-lang/std/persist.lesil` (zero-GC PIC key-value store + direct OS file save/load) and `lesil-lang/std/verify.lesil` (deterministic PRNG + property-testing assertion helpers).
- Rebuilt `axilc.exe` (`stage2 == stage3`, `AC8C67687A0DC41B...`), Linux ELF64 `axilc_stage1/2/3`, `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **38/38** native checks, and synced every active version string to `v10.0.0`.

## [9.1.0] — Operator Precedence & `(...)`, Per-Function `_rd_<N>`, Safe `while`, 2048-Sub Table, Separated APK Buffers & `--icon <png>`
- **Selective ARM64 JNI Shift (`axil-lang/src/axilc.axil`)**: Fixed `::a64_no_params` so `mov x0, x2` is only emitted for exported JNI entrypoints (`native*` / `jni_*`), never clobbering `x0` on internal Axil/Lesil helper subroutines.
- **ARM64 String Literals in `?` / `@` & Expressions (`axil-lang/src/axilc.axil`)**: Added `3 : -> a64_tok_str` in `::a64_stmt_tok` so string literals emit valid PIC `ADR x0` addresses in every branch, loop, and assignment context.
- **Non-Overlapping `.so` / Icon / APK Buffers & 2,048-Subroutine Hash Table (`axil-lang/src/axilc.axil`)**: Relocated Android `.so` output to `0x700000` (768 KB), custom `--icon <png>` buffer to `0x6C0000` (256 KB), and APK ZIP packer to `0x7C0000` (1.25 MB), eliminating `.dynamic`/`.shstrtab` corruption on large `.so` files (>96 KB); expanded `SUB_HT` from 512 → **2,048** subroutines (`& 2047`).
- **Custom `--icon <png>` Packaging (`axilc.axil`, `lesilc.axil`, `lesilpkg.axil`)**: Added `--icon <png>` CLI support end-to-end across `axilc`, `lesilc`, and `lesilpkg apk` (packing real PNG files into `res/mipmap-xxhdpi/ic_launcher.png` with zero `aapt2`).
- **Lesil Expression Precedence, `(...)`, Safe `while`, and Per-Function `_rd_<N>` (`lesil-lang/compiler/lesilc.axil`)**:
  - Added precedence-aware lowering (`* / %` before `+ -`) and parenthesized grouping `(...)` (`2 + 3 * 4 == 14`, `(2 + 3) * 4 == 20`, `10 - (2 + 3) == 5`).
  - Saved/restored `while` condition variables on a compile-time loop stack (`0x629000`) so `let` statements and nested loops never corrupt the loop condition.
  - Replaced global `_ret_done` / `_ret_v` with per-function `_rd_<N>` / `_rv_<N>` so calling helpers inside `if` blocks never clobbers the caller's return state.
- Rebuilt `axilc.exe` (`stage2 == stage3`, `DAC9F01E6FD612A7...`), Linux ELF64 `axilc_stage1/2/3`, `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **34/34** native checks, and synced every active version string to `v9.1.0`.

## [9.0.1] — Real-Hardware ARM64 & Multi-Module Audit Fixes (All 10 Resolved)
- **ARM64 Symbol Hash Table Reset (`axil-lang/src/axilc.axil`)**: Added `::a64_clear_sym_ht` zeroing `0x6A0000..0x6A1000` right after `0 > sym_cnt` in `::a64_compile_subdef`, eliminating stale hash-table aliasing (`SIGSEGV` at `0x0` on `RMX5061`).
- **ARM64 Multi-Stage `?` Pipelines (`axil-lang/src/axilc.axil`)**: Added `::a64_find_else_pipe` scanning to the LAST top-level `|` before `]` (with `pstk` save/restore for nested `?`), and rewrote `i64_to_str` (`std/core.lesil`) and `ui_render_tree` (`std/ui/compose.lesil`) without `|` inside `?`.
- **ARM64 `ADR` ±1 MB Range Guard (`axil-lang/src/axilc.axil`)**: Added compile-time bounds checks (`±1048576`) in `a64_res_str_adr` and `a64_res_bss_adr` to prevent silent 21-bit offset wrap-around.
- **`@target("android")` in `lesilc.exe apk` (`lesil-lang/compiler/lesilc.axil`)**: Fixed `::chk_tgt_and` to accept both `tgt_os == 2` (`--target android`) and `tgt_os == 3` (`apk`), preventing `UnsatisfiedLinkError`.
- **Hardened `resolve_imports` & `TOK_BUF` Relocation (`lesil-lang/compiler/lesilc.axil`)**: Relocated `TOK_BUF` from `0x580000` → **`0x700000`** with `OUT_BUF`/`TOK_BUF` overflow guards; upgraded `::resolve_imports` with 64-entry FNV-1a deduplication, transitive import scanning, `arg0`-relative stdlib & `axilc.exe` resolution (works outside repo root and with spaces in paths), and hard errors on missing modules.
- **`INT64_MIN` `i64_to_str` & Cross-Platform `str_to_cstr` (`lesil-lang/std/core.lesil`)**: Fixed `i64_to_str` to format `-9223372036854775808` without signed negation overflow (`20` chars) and added `@target`-aware `str_to_cstr(lit)`.
- **Real OS Threading & Wakeup (`lesil-lang/std/async.lesil`)**: Added `async_spawn_win` (`CreateThread`), `async_join_win` (`WaitForSingleObject`), and `async_wake_looper` (`libandroid.so!ALooper_wake`).
- **Outside-Repo `lesilpkg.exe` & Full Flag Forwarding (`lesil-lang/tools/lesilpkg.axil`)**: Resolved `lesilc.exe` via `arg0` directory with `cmd.exe` outer-quote safety and forwarded all CLI flags (`--android-pkg`, `--label`, `--target`, `-o`) verbatim.
- Rebuilt `axilc.exe` (`stage2 == stage3`), Linux ELF64 `axilc_stage1/2/3`, `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **32/32** native checks, and synced every active version string to `v9.0.1`.

## [9.0.0] — 512-Local Stack Frames, Multi-File `import` Resolution, String-Labeled Compose UI, `std/async.lesil` & Filtered `logcat`
- **512-Local Stack Frames & Isolated ARM64 Scopes (`axil-lang/src/axilc.axil`)**: Raised symbol capacity from `128` → **`512`** locals (`sub rsp, 4096` on x86-64, `sub sp, sp, #4080` on ARM64) and reset `sym_cnt` per `::a64_compile_subdef` so every ARM64 function has its own isolated local scope (up to 510 locals per function).
- **Multi-File `import` Resolution (`lesil-lang/compiler/lesilc.axil`)**: Added `::resolve_imports` scanning `import a.b.c` statements and inlining `lesil-lang/a/b/c.lesil` natively into `SRC_BUF` prior to lexing, plus fixed unary `-x` in `lesil-lang/std/core.lesil`.
- **String-Labeled Declarative Compose UI (`lesil-lang/std/ui/compose.lesil`)**: Added `ui_push_labeled`, `ui_text_labeled(label_ptr, fg, font_sp)`, `ui_button_labeled(label_ptr, bg, fg, action_id)`, and reactive `ui_set_text_str(env, text_idx, cstr_ptr)`.
- **Structured Off-UI-Thread Async Primitives (`lesil-lang/std/async.lesil`)**: Added 16th stdlib module (`async_init`, `async_post_result`, `async_poll_dirty`, `async_clear_dirty`, `async_read_result`) backed by PIC `.bss` result slots (`arena+0xDC00`) and dirty-flag polling (`arena+0xDE00`).
- **Filtered `logcat` Streaming (`lesil-lang/tools/lesilpkg.axil`)**: Upgraded `lesilpkg run <app.apk>` to clear logcat, launch the activity, and stream `adb logcat -d -s AndroidRuntime:E DEBUG:F Axil:I`.
- Rebuilt `axilc.exe` (`stage2 == stage3`, `68,608 B`), Linux ELF64 `axilc_stage1/2/3` (`66,181 B`), `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **30/30** native zero-Python checks, and synced every active version string to `v9.0.0`.

## [8.0.1] — Real-Hardware ARM64 `.so` Shared PIC Arg-Stack Counter & Win64 `303 | $$ ()` Fix
- **Shared PIC `.bss` Argument Stack Counter (`lesil-lang/compiler/lesilc.axil` & `lesilc.lesil`)**: Replaced per-function `_asp` stack local with a zero-initialized shared PIC `.bss` counter at `0x57EFF8` indexing `0x58F000 + idx * 8` — eliminating `SIGSEGV` at `0x31` on real Android ARM64 `.so` hardware where module top-level init never runs.
- **Win64 `303 | $$ ()` Fix (`axil-lang/src/axilc.axil`)**: Fixed scratch-slot collision (`0x69B030` → `0x69B068`) in `write_win_syscall` so `303 | $$ ()` returns `0x570000` (`5701632`) identically on Windows x86-64 (matching PIC RW- `.bss` on Android ARM64).
- Rebuilt `axilc.exe` (`stage2 == stage3`), Linux ELF64 `axilc_stage1/2/3`, `lesilc.exe`, `lesilpkg.exe`, `lesil_lsp.exe`, verified **28/28** native checks, and synced every active version string to `v8.0.1`.

## [8.0.0] — AAPCS64 `CallVoidMethodA`/`NewObjectA`, Real `ui_render_tree`, 16-Param Call Stack, JNI Signatures & 5-Entry Resource APK
- **AAPCS64 Float-Safe JNI (`axil-lang/lib/android.axil`, `android_ui.axil`)**: Added `NewObjectA` (`240`), `CallObjectMethodA` (`288`), and `CallVoidMethodA` (`504`) and migrated all View helpers to pass `jvalue*` arrays in memory (`303 | $$ () + 0xE800`), eliminating ARM64 C varargs float ABI bugs on `setTextSize`, `setCornerRadius`, and `LayoutParams` weight.
- **Real Zero-HTML Android View Builder (`lesil-lang/std/ui/compose.lesil`)**: Wired `ui_render_tree(env, activity)` to instantiate real `LinearLayout`, `TextView` (saving `NewGlobalRef` handles at `arena+0xE000`), and `Button` (attaching DEX-emitted `AxilClick(activity, action_id)`) and call `Activity.setContentView(root)`, plus `ui_destroy_tree(env)` releasing all `GlobalRef` handles in `nativeOnDestroy`.
- **ARM64 JNI Entrypoints & Recursion-Safe 16-Param Call Stack (`lesil-lang/compiler/lesilc.axil`)**: Emits `::nativeOnCreate(env, act, bundle)` parameter signatures so ARM64 `a64_parse_params` binds AAPCS64 `x0/x1/x2` directly; replaced global `_fn_a1.._fn_a3` with a `.bss` argument stack (`_asp` at `0x57E000`) supporting up to 16 parameters safely across nested/recursive calls (`sum6(1..6) -> 21`).
- **Zero-GC String Formatting & Decimal Math (`lesil-lang/std/core.lesil`)**: Added PIC `i64_to_str(val)`, `str_len_cstr`, `str_concat_cstr`, `dec_mul`, and `dec_div`.
- **5-Entry APK Packaging & Flag Forwarding (`axilc.axil`, `lesilc.axil`)**: Added `resources.arsc` (`12 B` `RES_TABLE_TYPE`) and a valid 67 B PNG launcher icon (`res/mipmap-xxhdpi/ic_launcher.png`) to `write_android_apk` (preserving exact `16384`-byte 16 KB `.so` alignment) and forwarded `--android-pkg` / `--label` through `lesilc.exe apk`.
- Synchronized every active version mention across Axil, Lesil, native tools, VS Code extension, docs, and Studio to `v8.0.0` (**27/27** native zero-Python checks passing).

## [7.0.0] — Production Native Android Platform: ARM64 PIC `.rodata`/`.bss`, 16 KB ZIP Alignment, `onDestroy` Lifecycle & Nested-`if` Return Guard
- **Phase 1 — Android ARM64 PIE Memory & PIC ABI (`axil-lang/src/axilc.axil`, `lesil-lang/std/ui/compose.lesil`)**:
  - Added PC-relative `ADR` string literal loading (`t_type == 3`, appending `.rodata` directly after ARM64 `.text` so `FindClass`/`NewStringUTF` receive valid PIE C-string pointers).
  - Added `303 | $$ ()` PIC arena base intrinsic (`0x570000` on Win64/Linux; PC-relative `ADR X0` into `PT_LOAD[1]` RW- `.bss` on Android ARM64) + automatic PIC relocation of `0x570000..0x58FFFF` literals on ARM64, eliminating `SIGSEGV` (`SEGV_MAPERR`) inside Android PIE `.so` libraries.
- **Phase 2 — Compiler Completeness (`lesil-lang/compiler/lesilc.axil`)**:
  - Fixed nested-`if` early return + division-by-zero short-circuiting via guarded `_ret_done | @ [ == 0 : ... ]` blocks (`safe_calc(42, 4, 0) -> 0` with zero `SIGFPE`, `safe_calc(42, 4, 6) -> 7`).
- **Phase 3 — Full Native Zero-HTML UI & App Lifecycle (`axilc.axil`, `android_ui.axil`, `compose.lesil`)**:
  - Added `MainActivity.onDestroy()V` + `native nativeOnDestroy()V` to the 2-class Dalvik DEX (`classes.dex`, verified with Android SDK 36 `dexdump -d`).
  - Added `ui_create_scroll_view`, `ui_set_rounded_bg_stroke`, `ui_request_no_title`, and `ui_release_global_ref` (`DeleteGlobalRef`) to `axil-lang/lib/android_ui.axil`, and migrated `lesil-lang/std/ui/compose.lesil` to PIC `303 | $$ ()`.
- **Phase 4 — Android 15/16 16 KB ZIP Page Alignment & `lesilpkg run` (`axilc.axil`, `lesilpkg.axil`)**:
  - Added native 16 KB (`0x4000`) ZIP extra-field alignment for `lib/arm64-v8a/libaxil_app.so` inside `write_android_apk` (`dataOff = 16384`, `mod 16384 == 0`, zero `zipalign` needed) and `lesilpkg run <app.apk>` (`adb install -r` + `am start -W`).
- **Phase 5 — Automated Verification Matrix (`verify_native.ps1`)**:
  - Expanded to **25/25** native zero-Python checks (adding 16 KB ZIP alignment check, `dexdump -d` `onDestroy`/`AxilClick` check, nested-`if` div-by-zero guard check, ARM64 PIC `.rodata`/`.bss` compile check, and optional `-Device <serial>` real-device hardware gate).
- Synchronized every active version mention across Axil, Lesil, native tools, VS Code extension, docs, and Studio to `v7.0.0`.

## [6.0.0] — Full Native Interactive Android App Platform (2-Class Dalvik DEX, Dynamic AXML, ARM64 JNI & Full View Helpers)
- **Real Interactive 2-Class Dalvik Bridge (`classes.dex` in `axil-lang/src/axilc.axil`)**: Emits `Lcom/axil/MainActivity;` (`<init>()V`, `onCreate(Bundle)V` calling `super.onCreate` + `System.loadLibrary("axil_app")` + `nativeOnCreate(Bundle)`, `native nativeOnCreate`, `native nativeOnClick(I)V`) AND `Lcom/axil/AxilClick;` implementing `Landroid/view/View$OnClickListener;` (forwarding button taps to `MainActivity.nativeOnClick(actionId)`), verified with Android SDK 36 `dexdump.exe -d` (`exit 0`, zero warnings).
- **Dynamic Binary AXML Manifest (`write_android_axml`)**: Supports `--android-pkg <pkg>` and `--label <name>` across up to 16 CLI args (`_win_init_args` + `parse_cli_args`), adds `android:theme="@android:style/Theme.Material.NoActionBar"`, and auto-exports `Java_com_axil_MainActivity_*` JNI symbols in `libaxil_app.so` — verified via `aapt2 dump badging`.
- **Fixed `lesilc.axil` Return Edge Cases**: Resets `_ret_v` and `_ret_done` on function entry (after saving params), short-circuits subsequent `if` blocks on early `return`, and guards fallback `return` statements (`classify(5/15/50) -> 111,222,999`).
- **Complete Android View Helpers (`axil-lang/lib/android_ui.axil` & `lesil-lang/std/ui/compose.lesil`)**: Added JNI wrappers for `Button`, `LinearLayout$LayoutParams` (width/height/weight), `setMargins`, `setPadding`, `GradientDrawable` rounded corners/colors, `setTextColor`, `setTextSize`, `setGravity`, `setOnClickListener` (binding DEX-emitted `AxilClick`), `ui_apply_window_insets` (`setFitsSystemWindows`), and `ui_render_tree`/`ui_dispatch_click`.
- Synchronized every active version mention across Axil, Lesil, native tools, VS Code extension, docs, and Studio to `v6.0.0` (**24/24** native zero-Python checks passing).

## [5.7.0] — Expanded 4 MB `.bss` Arena, 2 MB `TOK_BUF` (87,381 Tokens) & 768 KB `OUT_BUF`
- Expanded the native `.bss` memory arena in `axil-lang/src/axilc.axil` from `2 MB` (`0x500000..0x700000`) to **`4 MB` (`0x500000..0x900000`)** across Linux W^X ELF64, Windows PE32+ `.exe`, and Windows PE32+ `.dll` (`SizeOfImage = 0x500000`, `.bss VirtualSize = 0x400000`).
- Relocated `TOK_BUF` to `0x700000..0x900000` (**2 MB = `87,381` tokens**, 3.2× capacity, eliminating the 27,306-token ceiling and `0xC0000005` overflow during self-compilation of larger compiler passes) and expanded `OUT_BUF` (`0x540000..0x600000`) from 128 KB to **768 KB** (6× capacity).
- Verified via 2-step bridge bootstrap + bit-for-bit fixed-point self-compilation (`stage2 == stage3` SHA-256 `217D4F8BF04937DF...`), Linux ELF64 cross-compilation (`axilc_stage1/2/3`), and a new **42,000-token stress test** in `verify_native.ps1` (**22/22** checks passing).
- Synchronized every active version mention across Axil, Lesil, native tools, VS Code extension, docs, and Studio to `v5.7.0`.

## [5.6.3] — Real-Device Launchable Dalvik `MainActivity.<init>()V` Bytecode (`512 B` `classes.dex`) & Unified Version Sync
- Upgraded `write_android_dex` in `axil-lang/src/axilc.axil` (`452 B` → `512 B` valid `dex\n035`): added a 24-byte `code_item` at `0x160` (`invoke-direct {v0}, Landroid/app/Activity;-><init>()V; return-void`), a `class_data_item` at `0x178` binding `Lcom/axil/MainActivity;-><init>()V` (`ACC_PUBLIC | ACC_CONSTRUCTOR`), `class_defs[0].class_data_off = 376`, 10-item `map_list` at `0x184`, and recomputed Adler-32 checksum.
- Verified on a real Android device: `com.axil.app/com.axil.MainActivity` (`19,078 B` pure-Axil APK, zero Java/Kotlin/Gradle/`aapt2`) cold-launched cleanly in **124 ms** (`Status: ok`, `LaunchState: COLD`) with zero `AndroidRuntime` crashes.
- Rebuilt Windows `axilc.exe` (fixed-point `stage1 == stage2`), cross-compiled Linux ELF64 `axilc_stage1/2/3`, rebuilt `lesilc.exe`/`lesilpkg.exe`/`lesil_lsp.exe`, and synchronized every active version string across Axil, Lesil, docs, and Studio to `v5.6.3`.

## [5.6.2] — Android PackageParser-Compliant Binary AXML Manifest (`aapt2`-Verified) & Unified Version Sync
- Repaired binary `AndroidManifest.xml` emission in `axil-lang/src/axilc.axil` (`write_android_axml`) to emit a complete, `aapt2`-verified Android Binary XML document: 23-string UTF-8 `RES_STRING_POOL`, 7-entry `RES_XML_RESOURCE_MAP` (`versionCode`, `versionName`, `minSdkVersion`, `targetSdkVersion`, `name`, `exported`, `label`), `xmlns:android` namespace, `<manifest package="com.axil.app" android:versionCode="1" android:versionName="1.0">`, `<uses-sdk android:minSdkVersion="24" android:targetSdkVersion="35"/>`, `<application android:label="Axil App">`, `<activity android:name="com.axil.MainActivity" android:exported="true">`, and `<intent-filter>` (`MAIN`/`LAUNCHER`) — fixing Android `PackageParser` `NullPointerException` on `packageName.length()`.
- Verified pure-Axil `lesilc.exe apk` output directly with Android SDK 36 `aapt2 dump badging` and `aapt2 dump xmltree` (`exit 0`, zero warnings, zero Java, zero aapt2 at build time) and added automated `aapt2` verification to `verify_native.ps1`.
- Synchronized every active version mention across Axil, Lesil, tools, docs, and Studio to `v5.6.2`.

## [5.6.1] — Unified v5.6.1 Versioning Across Axil & Lesil, Studio Editor Alignment Fix & Analytics Tab Fix
- Synchronized **every** active version string across both Axil and Lesil (`axilc.axil`, `lesilc.axil`, `lesilpkg.axil`, `lesil_lsp.axil`, VS Code extension, `README.md`, `lesil-lang/README.md`, `verify_native.ps1`, `studio/index.html`, `studio/src/utils/seo.ts`, `specificationChapters.ts`, and every Studio page/component) to unified `v5.6.1`.
- Fixed editor line-number/code vertical drift (pixel-locked 24px line-height + 14px padding overriding `prism-tomorrow.css`), fixed clipped status bar, replaced irregular preset chip rows with symmetric single-row `AXIL`/`LESIL` dropdown headers, and reset output tab to `stdout` when switching presets (`09_analytics.lesil` → `1204`, `10_material3_ui.lesil` → `10/42/90/35`).

## [5.6.0] — Dual-Language Studio (`Axil + Lesil` Side-by-Side), Scrollbar Fix, Material 3 UI Expansion & README Modernization
- **Fixed Double Scrollbars in Studio**: Overrode Prism's `prism-tomorrow.css` `overflow: auto` / `margin` on the syntax-highlighted `<pre className="axil-editor-pre">` overlay in `studio/src/index.css` & `AxilEditor.tsx`, and added a sleek WCAG-compliant `.dark-scroller` (`scrollbar-color` + `scrollbar-width: thin` with WebKit fallback).
- **Dual-Language Side-by-Side Studio (`Both` | `Axil` | `Lesil`)**: Added side-by-side editing and simultaneous **Run Both** execution in `DeveloperStudioPage.tsx`, plus a **Live Material 3 Interactive UI Preview** tab and **Lowered Axil IR** viewer for Lesil programs.
- **Expanded Lesil Material 3 UI Toolkit (`lesil-lang/std/ui/compose.lesil`)**: Added SwiftUI/Compose-grade declarative layouts (`ui_stack`, `ui_grid`, `ui_scroll`), rich Material 3 components (`ui_glass_card`, `ui_icon_button`, `ui_badge`, `ui_chip`, `ui_progress_bar`, `ui_switch`, `ui_input`, `ui_divider`, `ui_gradient`, `ui_shadow`), typography scale (`ui_font_*`), zero-allocation reactive state store (`ui_state_set`/`ui_state_get`), and 120 FPS fixed-point spring physics (`ui_spring_step`, `ui_lerp_fixed`).
- **Modernized `README.md`**: Replaced stale `v3.0`/Python highlights and bootstrap tables with accurate `v5.6.0` zero-Python benchmarks, Material 3 UI docs, and native bootstrap commands.

## [5.5.0] — Material 3 Declarative UI (`std/ui/compose.lesil`), Hex Literals, 0-Arg Calls & Upgraded AXML/DEX APK Emitter
- Added Material 3 Jetpack Compose-style declarative UI DSL in `lesil-lang/std/ui/compose.lesil` (`ui_column`, `ui_row`, `ui_card`, `ui_text`, `ui_button`, `ui_spacer`, `ui_webview`, dark/light Material 3 color tokens, `ui_dp_to_px`) and styling helpers in `lesil-lang/std/ui/android.lesil` (`android_ui_set_bg_color`, `android_ui_set_text_color`, `android_ui_set_orientation`, `android_ui_add_view`, `android_ui_create_rounded_bg`) — now 15 zero-dependency Lesil stdlib modules.
- Added `lesil-lang/examples/compose_calculator.lesil`: a pure-Lesil Material 3 calculator app (11 declarative widgets + 3-arg `calc_eval(a, op, b)`) compiling natively to both Windows PE32+ `.exe` and Android ARM64 APK with zero Java, zero Kotlin, zero Gradle, and zero Python.
- Fixed hex literal lexing (`0x...`) and 0-argument function calls (`fn()`) in `lesil-lang/compiler/lesilc.axil` → rebuilt `lesil-lang/bin/lesilc.exe` (`25,600 B`).
- Upgraded `axil-lang/src/axilc.axil` (`write_android_dex`, `write_android_apk`, and newline coalescing in `lex_newline`) to emit a 452-byte Dalvik `classes.dex` (8 sorted MUTF-8 strings, 5 types, 1 proto, 2 methods, `MainActivity` class_def, Adler-32 checksum) and a 224-byte binary UTF-8 AXML `AndroidManifest.xml` (`manifest`, `application`, `activity`, `com.axil.app`, `com.axil.MainActivity`, `android.intent.action.MAIN`), verified via bit-for-bit fixed-point self-compilation (`stage2 == stage3`, `axilc.exe` `61,440 B`).

## [5.4.0] — 4-Arg Lesil Functions, Early `return` in `if`, ARM64 Auto-Sym & Real `std/ui/android.lesil`
- Expanded `lesil-lang/compiler/lesilc.axil` to support up to 4 function parameters (`_fn_a1.._fn_a3`) and early `return` inside `if`/`else` blocks (`_ret_v`).
- Fixed `Error: ARM64 undefined ident` in `axil-lang/src/axilc.axil` (`a64_load_ident_rd` now auto-registers symbols via `get_or_add_sym`) so full `calc_eval(a, op, b)` Lesil engines compile directly to `libaxil_app.so` and `17.7 KB` Android APKs.
- Wired `lesil-lang/std/ui/android.lesil` to real `JNIEnv*` vtable bindings (`LinearLayout`, `TextView`, `Button`, `WebView`, and `liblog.so`).

## [5.3.0] — Pure-Axil Native 16-Wide AVX2 Array Sum (`311`) & `O(1)` 128-Bit SCEV (`312`)
- Ported 16-wide 256-bit AVX2 streaming `i64` array sum (`311 | $$`, 4 independent `ymm0..ymm3` accumulator chains + horizontal reduction + scalar tail) and `O(1)` 128-bit SCEV arithmetic series (`312 | $$`, `imul` + `shrd`) directly into pure-Axil `axil-lang/src/axilc.axil` (`60,416 B` self-compiled `axilc.exe`, 0 Python!).
- Verified 5-run median native Win64 benchmarks (0 Python): 2B Series **`7.37 ms`** (**1.29× vs Rust**, **2.12× vs C++**), 2B `i64` Array Sum **`141.78 ms`** (**1.34× vs Rust**, ~1.06× of C++ GCC 16.2 `-O3 -march=native`), Lesil 128M-row SoA Analytics **`27.12 ms`** (**1.92× vs Rust**, **1.46× vs C++**).

## [5.2.0] — Permanent Removal of All Python Files (0 `.py` Anywhere)
- Permanently deleted all 25 Python (`.py`) files and all `__pycache__` directories across the entire repository (`axil-lang/bootstrap/`, `axil-lang/benchmarks/`, `axil-lang/tools/*.py`, and Python unittest suites).
- Replaced CI and test runners with pure native scripts: `verify_native.ps1` (Windows), `axil-lang/test_runner.sh`, `axil-lang/bootstrap_test.sh` (Linux), and updated `.github/workflows/ci.yml` to enforce `0` `.py` files on every push.

## [5.1.0] — Pure-Axil 256-Bit AVX2 SoA Engine (`1.92×` vs Rust, `1.46×` vs C++) & Self-Compiled `59.4 KB` `axilc.exe`
- Added inline 256-bit AVX2 Masked SoA Reduction (`vmovdqu` + `vpcmpgtq` + `vpand` + `vpaddq`, 4 × `i64` rows/cycle) directly inside pure-Axil `axil-lang/src/axilc.axil` and wired `lesil-lang/compiler/lesilc.axil` fused `table<T> |>` pipelines to it with hoisted `* K` LICM and 4 KB column buffers.
- Fixed `FIXUP_TAB` scratch collision (`0x627000` → `0x69B000`) and compacted `emit4`/`pkg4` encoding so `axilc.exe` self-compiles `axilc.axil` on Windows with 100% zero Python into a `59,392 B` (`59.4 KB`) binary.
- Verified 128M-row SoA analytics (5 interleaved Win64 runs, bit-for-bit identical stdout): 100% zero-Python Lesil-AVX2 **`27.12 ms`** (`7,168 B`) vs C++ `GCC 16.2.0 -O3 -march=native` **`39.52 ms`** (**1.46× faster**) vs Rust `1.101.0 -O` **`52.14 ms`** (**1.92× faster**).

## [5.0.0] — 100% Zero-Python Win64 CLI/FFI, Native Android DEX/APK, `lesilpkg.exe` & Production Stdlib
- Ported `GetCommandLineA` (`_win_init_args`), `CreateFileA`/`ReadFile`/`CloseHandle`, and Win64 6-arg dynamic FFI (`LoadLibraryA`/`GetProcAddress`/`call r10`) directly into pure-Axil `axil-lang/src/axilc.axil` → `axilc.exe`: `axilc.exe` now compiles `lesilc.exe` (`24.0 KB`), `lesilpkg.exe` (`5.1 KB`), `lesil_lsp.exe` (`2.5 KB`), and the entire 3-stage `lesilc.lesil` bootstrap (`stage2 == stage3` SHA-256) with **100% zero Python**.
- Ported native Dalvik `classes.dex` (Adler-32 verified) and 16 KB-aligned Android APK packaging (`AndroidManifest.xml` + `classes.dex` + `lib/arm64-v8a/libaxil_app.so` with IEEE CRC-32) directly into `axilc.exe` and `lesilc.exe apk` — building ready-to-install 17 KB Android APKs with zero Python, zero Java, zero Kotlin, and zero Gradle.
- Added 4 production Lesil stdlib modules (`std/crypto.lesil`, `std/http.lesil`, `std/kv.lesil`, `std/ui/gpu.lesil` — 14 modules total), shipped native `lesilpkg.exe` (`new`/`build`/`apk`/`lock`/`version`), upgraded `lesil_lsp.exe` (`5.0.0`), added VS Code extension (`lesil-lang/editors/vscode/`), and verified **107/107 automated tests passing**.

## [4.3.0] — Complete Zero-Python Lesil Language, Full Stdlib, Self-Hosted `lesilc.lesil` & Website/Trademark Update
- Ported all Lesil language features directly into pure-Axil `lesil-lang/compiler/lesilc.axil` → `lesil-lang/bin/lesilc.exe` (`26,624 B`, zero Python): `table<T>` SoA columnar layout + fused `|> where(...) |> map(...) |> sum()/count()`, `if`/`else`, `for i in start..end`, `struct`, `enum`, exhaustive `match` (`ExhaustivenessError`), `T ! E` (`fail`), `comptime (a op b)`, monomorphized `<T>` generics, `@target("linux"|"windows"|"android"|"wasm")`, and single-command `lesilc.exe build <app.lesil> -o <out.exe>`.
- Shipped complete 10-module zero-dependency Lesil standard library (`std/core`, `io`, `mem`, `table`, `net` over `io_uring`/IOCP, `json`, `pal`, `ui/android`, `ui/desktop`, `ui/wasm`).
- Achieved reproducible self-hosting in Lesil itself (`lesil-lang/compiler/lesilc.lesil`, `7,168 B` native binary) with bit-for-bit SHA-256 `stage2 == stage3` verification across both `.axil` and `.exe` outputs.
- Added `TRADEMARK.md`, the isometric Prism-L Lesil logo (`studio/public/lesil-logo.svg` & `LesilLogo.tsx`), and updated the entire `studio/` website, specification (Chapter 13), examples, and `llms.txt` for both Axil and Lesil (**105/105 tests passing**).

## [4.2.0] — 100% Pure-Axil Zero-Python Lesil Compiler & LSP
- Removed all Python files from `lesil-lang/compiler/` and `lesil-lang/lsp/` and shipped native `lesilc.exe` and `lesil_lsp.exe` (`1,536 B`).

## [4.1.0] — Lesil Application Language Launch & Monorepo Layout
- Organized monorepo into `studio/`, `axil-lang/`, and `lesil-lang/`; fixed string-interpolation liveness and Win64 volatile register preservation.

## [4.0.0] — Axil v4.0 Optimizer & Systems Architecture
- Added 19 zero-memory register slots (`11 GPRs + XMM8–XMM15` 1-cycle `vmovq` spilling), single-pass GVN/CSE, `comptime` folding, dead-branch folding, 64-token leaf inlining, AVX2 `prefetcht0`, zero-cost `--safe` bounds elision, `--pgo-gen`/`--pgo-use`, and Bump-Pointer Arena + Lock-Free RingBuf + `io_uring` in `lib/std.axil` (**95/95 Axil tests**).

## [3.2.0 – 3.5.0] — Pure-Axil `src/`, Native Android ARM64 `.so` & 100% Java-Free Dalvik DEX
- Isolated Stage 0 Python into `axil-lang/bootstrap/` (100% pure-Axil `axil-lang/src/`), shipped zero-Python `axilc.exe` (`68.6 KB`), `axilfmt.exe`, and `axillint.exe`, added native `--target android-arm64-so` + `--android-pkg` JNI mangling, implemented 3-class Java-free Dalvik DEX (`MainActivity`, `AxilWebViewClient`, `AxilWebChromeClient`) + `lib/android_ui.axil`, and focused on 9 targets across Linux, Windows, Android, and WASM.

## [3.0.0] — 5-Stage Roadmap Completion
### Stage 1 (`v2.1-alpha`) — Compiler Correctness & Validation
- Added `verify_ir()` structural and liveness IR verification pass (`--verify-ir`).
- Added `-O0` unoptimized baseline mode for differential `-O0` vs `-O2` testing.
- Fixed recursive subroutine parameter capture (`::sub [ > param`), nested `?` inside inline branch sequences, and unsigned `/+`/`%+` variable-divisor fallback.
- Published formal v2.1 language specification (`axil-lang/docs/SPECIFICATION.md`).

### Stage 2 (`v2.1-beta`) — Multi-Target Architecture & Conformance
- Replaced stub `darwin-arm64` and `darwin-x86_64` Mach-O emitters with general-purpose AArch64 and x86-64 backends supporting variables, arithmetic, branches, loops, subroutines, `print_int`, `R-X` `__TEXT`, and multi-page SHA-256 `LC_CODE_SIGNATURE`.
- Added `TARGET_REGISTRY` and independent binary-format validators (`validate_elf64`, `validate_pe32plus`, `validate_macho64`, `validate_wasm32`).
- Added cross-target conformance suite (`test_stage2_cross_target.py`) verifying all 6 targets.

### Stage 3 (`v2.1-rc`) — Security, W^X & Compiler Hardening
- Eliminated RWX ELF64 segments: emitted separate `PT_LOAD` `R-X` (code + `.rodata`) and `RW-` (2 MB `.bss` arena) segments, enforced in `elf64_run.py`.
- Added explicit `--unsafe` and `--no-raw-syscall` flags alongside `--safe` and `--strict`.
- Added compiler capacity guards (`MAX_SOURCE_BYTES`, `MAX_TOKENS`, `MAX_FIXUPS`) and 200-iteration fuzz tests.

### Stage 4 (`v2.2`) — Full Self-Hosting Parity & Reproducible Bootstrap
- Added Python-vs-Native semantic parity tests (`test_stage4_selfhost_parity.py`) and automated 3-stage `SHA256(stage2) == SHA256(stage3)` reproducibility verification.

### Stage 5 (`v3.0`) — Production Ecosystem & Tooling
- Expanded portable `axil-lang/lib/std.axil` (`square`, `cube`, `pow2`, `sign`, `gcd`, `cstr_len`, `sum8`).
- Added `axilfmt.py` formatter, `axillint.py` linter, `axil_lsp.py` JSON-RPC 2.0 LSP server, VS Code TextMate grammar (`axil-lang/editors/vscode/`), reproducible benchmark runner, and GitHub Actions CI.
