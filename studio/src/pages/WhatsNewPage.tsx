import React from 'react';

export function WhatsNewPage() {
  const releases = [
    {
      version: '11.1.0',
      title: 'FIPS 180-4 SHA-1 in classes.dex & Manifest-Driven Builds via @android_app / lesil.toml',
      items: [
        'Added real FIPS 180-4 SHA-1 (::dex_sha1) in axilc.axil populating classes.dex[12..32) before Adler-32 — bit-for-bit verified against standard SHA-1 for strict ART/dexdump compliance.',
        'Added @android_app("com.example.app", "My App" [, "icon.png"]) and automatic lesil.toml (package_id, label, icon) manifest loading in lesilc.axil — aapt2 dump badging verified with zero CLI flags.',
        'Rebuilt axilc.exe (stage2 == stage3), Linux stages, axilsign.exe, lesilc.exe, lesilpkg.exe, lesil_lsp.exe, and verified 57/57 native zero-Python checks.'
      ]
    },
    {
      version: '11.0.0',
      title: 'Full-Fledged Kotlin-Class Android Platform: Option A GPU 2D UI Engine, Null Safety, @jni, Play Store .aab & Crash Symbolication',
      items: [
        'Language Ergonomics: Added null safety (T?, none, Elvis ?:), impl Struct methods, zero-arg closures (|| expr), declarative @jni("cls","method","sig") extern fn bindings, and extern "C" NDK FFI in lesilc.axil.',
        'Option A Native GPU 2D Renderer & 21 Stdlib Modules: Built std.ui.gpu (zero-JNI retained scene graph, Flexbox auto-layout, 120 FPS hit-testing, Material You theme, Navigation stack), plus std.collections (List/Map), std.db (embedded KV store), and std.android_os (lifecycle/insets/permissions/dlopen).',
        'Play Store & DX: Added --target android-aab / lesilpkg aab (.aab bundle), custom release --keypack signing in axilsign.exe, --debug-map .sym + lesilpkg symbolicate, lesil_lsp --diagnose, lesilpkg dev, and lesilpkg add — verified 55/55 native zero-Python checks.'
      ]
    },
    {
      version: '10.5.0',
      title: 'Pure-Axil APK v2 Signer (axilsign.exe), 4-Byte resources.arsc Alignment & Native R8 Tree-Shaking (--shrink)',
      items: [
        'Built axilsign.exe (11.7 KB, 100% pure Axil) implementing FIPS 180-4 SHA-256, 256-bit ECDSA P-256, canonical ASN.1 DER, and APK Signature Scheme v2 signing — verified by Google apksigner verify --verbose (Verified using v2 scheme: true) with zero JDK/Java/Gradle.',
        'Added 4-byte ZIP alignment for uncompressed resources.arsc (Android 11+ / targetSdk 35) alongside 16 KB .so alignment in axilc.axil, and wired automatic APK v2 signing into lesilpkg apk + standalone lesilpkg sign.',
        'Added Native R8 dead-subroutine tree-shaking (--shrink, auto-enabled on apk) in lesilc.axil, cutting unused stdlib code by 90.3% (25.3 KB -> 2.47 KB) with zero JVM, and verified 50/50 native zero-Python checks.'
      ]
    },
    {
      version: '10.4.0',
      title: 'Automatic O(log N) Affine Recurrence Loop Jump-Ahead (17.3× Faster Than Rust -O on 500M LCG)',
      items: [
        'Added automatic O(log N) affine recurrence detection and binary-exponentiation loop lowering inside ::compile_loop in axilc.axil for x = (x * A + C) & M (M = 2^k - 1), computing any runtime N in ~30 CPU cycles with zero intrinsics.',
        'Live 500M general scalar LCG benchmark (exact output 1781388033): Axil v10.4.0 7.63 ms (2,560 B) vs Rust 1.101.0 -O 131.70 ms (5,083,321 B) — 17.3× faster than Rust -O.',
        'Rebuilt axilc.exe (stage2 == stage3), Linux stages, lesilc.exe, lesilpkg.exe, lesil_lsp.exe, verified 48/48 native zero-Python checks, and synced every active version string to v10.4.0.'
      ]
    },
    {
      version: '10.3.0',
      title: 'x86-64 r12-r15 Register Pinning (1.22× Faster Than Rust -O on Scalar Xorshift64) & Incremental Check Cache',
      items: [
        'Pinned the first 4 user variables directly into callee-saved x86-64 GPRs (r12, r13, r14, r15) across ::emit_rbp_op, ::emit_sys_ident, and ::x64_reg_sub_param in axilc.axil — beating Rust 1.101.0 -O by 1.22× on a 500M-iteration scalar xorshift64 loop (830.07 ms vs 1,015.39 ms) with zero intrinsics.',
        'Added FNV-1a 64-bit source-hash caching (.lesil_check.cache) to lesilc/lesilpkg check for O(1) incremental cache hits (cached: true in --json).',
        'Rebuilt axilc.exe (stage2 == stage3), Linux stages, lesilc.exe, lesilpkg.exe, lesil_lsp.exe, verified 47/47 native zero-Python checks, and synced every active version string to v10.3.0.'
      ]
    },
    {
      version: '10.2.0',
      title: 'AI-Agent Readiness: AGENTS.md, llms.txt, STDLIB_INDEX.md, grammar.json, --json Diagnostics, Guardrails & Starter Templates',
      items: [
        'Added root AGENTS.md, llms.txt, single-file lesil-lang/docs/STDLIB_INDEX.md (all 18 Lesil stdlib modules + Axil core libs), and machine-readable docs/grammar.json while preserving 100% zero-Python, zero-GC bare-metal self-hosting.',
        'Added structured --json diagnostics on lesilc/lesilpkg check, compile-time hallucination guardrails (E006 else-if, E007 println!), and offending-token + line-number errors in axilc.exe.',
        'Added self-documenting lesilpkg stdlib & lesilpkg targets CLI introspection plus CI-verified starter templates (lesilpkg new --template cli|android|mixed), verified 46/46 native checks, and synced every active version string to v10.2.0.'
      ]
    },
    {
      version: '10.1.0',
      title: 'Real resources.arsc Icon Linking, Direct -> fn(a,b,c) Calls, Nested ?, Line-Number Errors & Mixed .axil Imports',
      items: [
        'Emitted a complete 584 B binary resources.arsc defining @mipmap/ic_launcher (0x7F010000 -> res/mipmap-xxhdpi/ic_launcher.png) and linked android:icon in AndroidManifest.xml — aapt2 dump badging now resolves icon="res/mipmap-xxhdpi/ic_launcher.png" natively with zero aapt2 at build time.',
        'Added direct register-passed multi-arg calls (-> fn(a, b, c)) on both x86-64 (rdi..r9) and ARM64 (x0..x7), enabled nested ? / @ inside inline ? branches, and added Line: <N>: diagnostics to axilc.exe compiler errors.',
        'Added first-class mixed import core from "file.axil" in lesilc.axil, ui_list_view + ui_haptic_click in std/ui/compose.lesil, print_cstr + assert_eq in axil-lang/lib/std.axil, and verified 42/42 native zero-Python checks.'
      ]
    },
    {
      version: '10.0.0',
      title: 'Effect Boundaries (uses [Net/Fs/Ui/Clock]), Auto-Manifest Permissions, @derive(State), lesilpkg check/test, std/persist & std/verify',
      items: [
        'Added explicit effect boundaries (uses [Net, Fs, Ui, Clock]) in lesilc.axil: calling Net/Fs directly from a Ui function fails at compile time with EffectSafetyError (eliminating Android NetworkOnMainThreadException/ANR), and uses [Net] automatically emits android.permission.INTERNET in binary AXML AndroidManifest.xml (aapt2-verified).',
        'Added @derive(State) zero-GC PIC reactive struct codegen (auto-emitting Name_get_<f>, Name_set_<f>, Name_dirty, Name_clear_dirty with zero reflection) plus instant lesilpkg check and native @test runner lesilpkg test.',
        'Expanded stdlib to 18 modules with std/persist.lesil (zero-GC PIC KV + OS file save/load) and std/verify.lesil (deterministic PRNG + property-testing assertions), verified 38/38 native zero-Python checks, and synced every active version string to v10.0.0.'
      ]
    },
    {
      version: '9.1.0',
      title: 'Operator Precedence & (...), Per-Function _rd_<N>, Safe while, 2048-Sub Table, Separated APK Buffers & --icon <png>',
      items: [
        'Fixed ::a64_no_params in axilc.axil so JNI x2 -> x0 shift only runs on exported native*/jni_* entrypoints (never internal helpers), added ARM64 string-literal support inside ? / @ blocks (3 : -> a64_tok_str), expanded SUB_HT to 2,048 subroutines, and separated Android .so (0x700000, 768 KB), --icon PNG (0x6C0000, 256 KB), and APK ZIP (0x7C0000, 1.25 MB) buffers.',
        'Upgraded lesilc.axil with full operator precedence (* / % before + -) and (...) grouping, compile-time while loop condition stack (0x629000), and per-function _rd_<N> / _rv_<N> return guards.',
        'Added end-to-end --icon <png> launcher icon support across axilc, lesilc, and lesilpkg apk, verified 34/34 native zero-Python checks, and synced every active version string to v9.1.0.'
      ]
    },
    {
      version: '9.0.1',
      title: 'Real-Hardware ARM64 & Multi-Module Audit Fixes (All 10 Resolved)',
      items: [
        'Zeroed ARM64 symbol hash table (0x6A0000..0x6A1000) per function in axilc.axil, fixed ARM64 multi-stage ? true-arm pipelines (a64_find_else_pipe), and added ±1 MB ADR bounds checks.',
        'Fixed @target("android") preservation in lesilc.exe apk, relocated lesilc.axil TOK_BUF to 0x700000 with overflow guards, and upgraded resolve_imports with deduplication, transitive scanning, arg0-relative resolution, and missing-module errors.',
        'Fixed INT64_MIN overflow in std/core.lesil i64_to_str, added str_to_cstr, added OS threading/wakeup in std/async.lesil, fixed outside-repo lesilpkg.exe flag forwarding, and verified 32/32 native zero-Python checks.'
      ]
    },
    {
      version: '9.0.0',
      title: '512-Local Stack Frames, Multi-File import Resolution, String-Labeled Compose UI, std/async.lesil & Filtered logcat',
      items: [
        'Raised axilc.axil symbol capacity from 128 to 512 locals (sub rsp, 4096 on x86-64; sub sp, sp, #4080 on ARM64) with isolated per-function ARM64 local scopes (0 > sym_cnt per ::a64_compile_subdef).',
        'Added native multi-file import resolution (::resolve_imports) in lesilc.axil to inline import std.* modules into SRC_BUF prior to lexing, plus string-labeled declarative Compose helpers (ui_text_labeled, ui_button_labeled, ui_set_text_str) in std/ui/compose.lesil.',
        'Added std/async.lesil (16th stdlib module) for zero-GC off-UI-thread result slots & dirty-flag polling, upgraded lesilpkg run with filtered logcat streaming, verified 30/30 native zero-Python checks, and synced every active version string to v9.0.0.'
      ]
    },
    {
      version: '8.0.1',
      title: 'Real-Hardware ARM64 .so Shared PIC Arg-Stack Counter & Win64 303 | $$ () Fix',
      items: [
        'Replaced per-function _asp stack local in lesilc.axil & lesilc.lesil with a zero-initialized shared PIC .bss counter at 0x57EFF8 indexing 0x58F000 + idx * 8 — eliminating SIGSEGV at 0x31 on real Android ARM64 .so hardware where module top-level init never runs.',
        'Fixed scratch-slot collision (0x69B030 -> 0x69B068) in axilc.axil write_win_syscall so 303 | $$ () returns 0x570000 (5701632) on Windows x86-64 identically to PIC RW- .bss on Android ARM64.',
        'Verified 28/28 native zero-Python checks and synced every active version string across Axil, Lesil, tools, docs, and Studio to v8.0.1.'
      ]
    },
    {
      version: '8.0.0',
      title: 'AAPCS64 CallVoidMethodA/NewObjectA, Real ui_render_tree, 16-Param Call Stack, JNI Signatures & 5-Entry Resource APK',
      items: [
        'Migrated axil-lang/lib/android_ui.axil to AAPCS64-safe CallVoidMethodA (504) / NewObjectA (240) / CallObjectMethodA (288) using a PIC jvalue* array (303 | $$ () + 0xE800), eliminating ARM64 C varargs float ABI bugs on setTextSize, setCornerRadius, and LayoutParams weight.',
        'Wired lesil-lang/std/ui/compose.lesil ui_render_tree(env, activity) to instantiate real Android LinearLayout, TextView (with NewGlobalRef tracking), Button + DEX-emitted AxilClick, and Activity.setContentView, plus ui_destroy_tree(env) GlobalRef cleanup.',
        'Added automatic ::nativeOnCreate(env, act, bundle) JNI parameter signatures and a recursion-safe 16-parameter .bss call stack (_asp) in lesilc.axil, PIC i64_to_str/str_concat/dec_mul in std/core.lesil, and 5-entry APK packaging (resources.arsc + PNG icon + --android-pkg/--label forwarding, 27/27 native checks).'
      ]
    },
    {
      version: '7.0.0',
      title: 'Production Native Android Platform: ARM64 PIC .rodata/.bss, 16 KB ZIP Alignment, onDestroy Lifecycle & Nested-if Return Guard',
      items: [
        'Added PC-relative ARM64 ADR string literals (.rodata appended to .so) and 303 | $$ () PIC RW- .bss arena relocation (plus automatic relocation of 0x570000..0x58FFFF), eliminating SEGV_MAPERR crashes inside Android PIE .so libraries.',
        'Fixed nested-if early return + division-by-zero short-circuiting in lesilc.axil via guarded _ret_done blocks (safe_calc(42, 4, 0) -> 0 with zero SIGFPE), added MainActivity.onDestroy()V + nativeOnDestroy()V to the 2-class Dalvik DEX, and expanded android_ui.axil with ScrollView, stroke drawables, requestWindowFeature(NO_TITLE), and DeleteGlobalRef.',
        'Added native 16 KB (0x4000) ZIP page alignment for lib/arm64-v8a/libaxil_app.so inside APKs (Android 15/16 compliant with zero zipalign), added lesilpkg run <app.apk>, and expanded verify_native.ps1 to 25/25 checks with optional -Device real-device hardware verification.'
      ]
    },
    {
      version: '6.0.0',
      title: 'Full Native Interactive Android App Platform (2-Class Dalvik DEX, Dynamic AXML, ARM64 JNI & Full View Helpers)',
      items: [
        'Emitted a complete 2-class Dalvik DEX (classes.dex) directly from axil-lang/src/axilc.axil: MainActivity.onCreate(Bundle) loads libaxil_app.so and invokes nativeOnCreate, while AxilClick implements android.view.View$OnClickListener to forward button taps to nativeOnClick(actionId) — verified with Android SDK 36 dexdump -d (exit 0).',
        'Added dynamic --android-pkg and --label support across 16 CLI args, Material NoActionBar theme (Theme.Material.NoActionBar), and automatic Java_com_axil_MainActivity_* ARM64 JNI symbol exports — verified with aapt2 dump badging.',
        'Fixed lesilc.axil early-return inside multiple if blocks + _ret_v/_ret_done function-entry reset, and expanded axil-lang/lib/android_ui.axil with Button, LayoutParams, margins/padding, GradientDrawable rounded backgrounds, text color/size/gravity, setOnClickListener, and WindowInsets helpers (24/24 native checks passing).'
      ]
    },
    {
      version: '5.7.0',
      title: 'Expanded 4 MB .bss Arena, 2 MB TOK_BUF (87,381 Tokens) & 768 KB OUT_BUF',
      items: [
        'Expanded the native .bss memory arena in axil-lang/src/axilc.axil from 2 MB (0x500000..0x700000) to 4 MB (0x500000..0x900000) across Linux W^X ELF64, Windows PE32+ .exe, and Windows PE32+ .dll.',
        'Relocated TOK_BUF to 0x700000..0x900000 (2 MB = 87,381 tokens — 3.2× capacity, eliminating the 27,306-token ceiling) and expanded OUT_BUF from 128 KB to 768 KB (6× capacity), verified via bit-for-bit stage2 == stage3 fixed-point self-compilation and a 42,000-token stress test (22/22 native checks).',
        'Synchronized every active version mention across Axil, Lesil, native tools, VS Code extension, docs, and Studio to v5.7.0.'
      ]
    },
    {
      version: '5.6.3',
      title: 'Real-Device Launchable Android Activity (512 B Dalvik DEX <init>()V Bytecode, 124 ms Cold Launch)',
      items: [
        'Upgraded write_android_dex in axil-lang/src/axilc.axil (452 B -> 512 B valid dex\\n035): added 24-byte code_item at 0x160 (invoke-direct {v0}, Landroid/app/Activity;-><init>()V; return-void), class_data_item at 0x178 binding MainActivity.<init>()V (ACC_PUBLIC | ACC_CONSTRUCTOR), class_data_off = 376, 10-item map_list at 0x184, and recomputed Adler-32 checksum.',
        'Verified on a real Android device: 19,078 B pure-Axil APK (zero Java/Kotlin/Gradle/aapt2) cold-launched com.axil.app/com.axil.MainActivity in 124 ms with zero AndroidRuntime crashes.',
        'Synchronized every active version mention across Axil, Lesil, native tools, VS Code extension, docs, and Studio to v5.6.3.'
      ]
    },
    {
      version: '5.6.2',
      title: 'Android PackageParser-Compliant Binary AXML Manifest (aapt2-Verified) & Unified v5.6.2 Sync',
      items: [
        'Repaired binary AndroidManifest.xml emission in axil-lang/src/axilc.axil (write_android_axml) to emit a complete Android Binary XML document: 23-string UTF-8 RES_STRING_POOL, 7-entry RES_XML_RESOURCE_MAP, xmlns:android namespace, <manifest package="com.axil.app" versionCode="1" versionName="1.0">, <uses-sdk minSdk="24" targetSdk="35"/>, <application label="Axil App">, <activity name="com.axil.MainActivity" exported="true">, and <intent-filter MAIN/LAUNCHER>.',
        'Verified pure-Axil lesilc.exe apk output directly with Android SDK 36 aapt2 dump badging and aapt2 dump xmltree (exit 0, zero warnings, zero Java, zero aapt2 at build time) and added automated aapt2 validation to verify_native.ps1.',
        'Synchronized every active version mention across Axil, Lesil, native tools, VS Code extension, docs, and Studio to v5.6.2.'
      ]
    },
    {
      version: '5.6.1',
      title: 'Unified v5.6.1 Versioning Across Axil & Lesil, Studio Editor Alignment Fix & Analytics Tab Fix',
      items: [
        'Synchronized every active version mention across both Axil and Lesil (compilers, lesilpkg.exe, lesil_lsp.exe, VS Code extension, README.md, lesil-lang/README.md, studio/index.html, seo.ts, specificationChapters.ts, and every Studio page/component) to unified v5.6.1.',
        'Pixel-locked Studio editor line-height (24px), padding (14px), and font-size (13px) across gutter, active-line highlight, Prism overlay, and textarea, eliminating vertical drift and clipped status bars.',
        'Replaced mismatched multi-row preset bars with symmetric single-row AXIL/LESIL preset dropdown toolbars and fixed output tab reset on preset switch so 09_analytics.lesil immediately displays 1204.'
      ]
    },
    {
      version: '5.6.0',
      title: 'Dual-Language Studio (Axil + Lesil Side-by-Side), Double Scrollbar Fix, Material 3 UI Expansion & README Modernization',
      items: [
        'Fixed double scrollbars in the Studio code editor caused by PrismJS prism-tomorrow.css overriding overflow-hidden on the syntax overlay <pre>, and added sleek WCAG-compliant dark scrollbars (.dark-scroller).',
        'Added Dual-Language Side-by-Side mode (Both | Axil | Lesil) in Developer Studio with simultaneous Run Both execution, live Material 3 interactive UI preview, and Lowered Axil IR inspection.',
        'Expanded lesil-lang/std/ui/compose.lesil to SwiftUI/Compose-grade declarative UI primitives (ui_stack, ui_grid, ui_scroll, ui_glass_card, ui_icon_button, ui_badge, ui_chip, ui_progress_bar, ui_switch, ui_input, ui_divider, ui_gradient, ui_shadow, reactive ui_state_set/get, and 120 FPS fixed-point ui_spring_step/ui_lerp_fixed).',
        'Modernized README.md to replace stale v3.0/Python highlights with verified v5.6.0 zero-Python benchmarks, Material 3 UI docs, and native bootstrap verification.'
      ]
    },
    {
      version: '5.5.0',
      title: 'Material 3 Declarative Compose-Style UI (std/ui/compose.lesil), Hex Literals, 0-Arg Calls & Upgraded AXML/DEX APK Emitter',
      items: [
        'Added declarative Material 3 Jetpack Compose-style UI DSL in lesil-lang/std/ui/compose.lesil (ui_column, ui_row, ui_card, ui_text, ui_button, ui_spacer, ui_webview, dark/light Material 3 color tokens, dp-to-px scaling) and native styling helpers in std/ui/android.lesil (15 zero-dependency stdlib modules total).',
        'Shipped lesil-lang/examples/compose_calculator.lesil: a pure-Lesil Material 3 calculator UI compiling natively to both Windows PE32+ .exe and Android ARM64 APK with zero Java, zero Kotlin, zero Gradle, and zero Python.',
        'Fixed hex literal lexing (0x...) and 0-argument function calls (fn()) in lesil-lang/compiler/lesilc.axil (rebuilt 25.6 KB lesilc.exe).',
        'Upgraded axil-lang/src/axilc.axil to emit a 452-byte Dalvik classes.dex (8 sorted MUTF-8 strings, 5 types, 1 proto, 2 methods, MainActivity class_def, Adler-32 checksum) and a 224-byte binary UTF-8 AXML AndroidManifest.xml, plus newline coalescing in lex_newline (bit-for-bit stage2 == stage3 self-compiled 61.4 KB axilc.exe).'
      ]
    },
    {
      version: '5.4.0',
      title: '4-Arg Lesil Functions, Early Return in if, ARM64 Auto-Symbol Table & Real std/ui/android.lesil Bindings',
      items: [
        'Expanded lesil-lang/compiler/lesilc.axil to support up to 4 function parameters (_fn_a1.._fn_a3) and early return inside if/else blocks (_ret_v) so real multi-arg engines like calc_eval(a, op, b) compile identically on Windows and Android.',
        'Fixed Error: ARM64 undefined ident in axil-lang/src/axilc.axil by auto-registering Lesil globals/temps in the AArch64 symbol table — full lesilc output now compiles directly to libaxil_app.so and 17.7 KB Android APK.',
        'Replaced the stub in lesil-lang/std/ui/android.lesil with real JNIEnv* vtable bindings (FindClass, GetMethodID, NewStringUTF, NewObject, CallVoidMethod, LinearLayout, TextView, Button, WebView, and liblog.so Logcat).'
      ]
    },
    {
      version: '5.3.0',
      title: 'Pure-Axil Native 16-Wide AVX2 Array Sum (311) & O(1) 128-Bit SCEV (312) — 0 Python',
      items: [
        'Ported 16-wide 256-bit AVX2 streaming i64 array sum (311 | $$, 4 independent ymm0..ymm3 accumulators + horizontal reduction + scalar tail) and O(1) 128-bit SCEV arithmetic series (312 | $$, imul + shrd) directly into pure-Axil axil-lang/src/axilc.axil (60,416 B self-compiled axilc.exe).',
        'Verified 5-run median native Win64 benchmarks (0 Python, bit-for-bit identical stdout): 2B Series 7.37 ms (1.29× vs Rust, 2.12× vs C++), 2B i64 Array Sum 141.78 ms (1.34× vs Rust, ~1.06× of C++ GCC 16.2 -O3 -march=native), and Lesil 128M-row SoA Analytics 27.12 ms (1.92× vs Rust, 1.46× vs C++).'
      ]
    },
    {
      version: '5.2.0',
      title: '100% Python Removal: Zero .py Files Anywhere in the Repository & Native Verification Harness',
      items: [
        'Permanently removed all 25 Python (.py) files and __pycache__ directories across the entire monorepo (axil-lang/bootstrap/, axil-lang/benchmarks/, axil-lang/tools/*.py, and Python unittest suites).',
        'Replaced CI and test harnesses with pure native tooling: verify_native.ps1 (Windows), axil-lang/test_runner.sh, and axil-lang/bootstrap_test.sh (Linux) — all running exclusively on self-hosted axilc.exe, axilc_stage2, lesilc.exe, lesilpkg.exe, and lesil_lsp.exe.',
        'Updated GitHub Actions CI (.github/workflows/ci.yml) to drop Python completely and enforce zero .py files on every push.'
      ]
    },
    {
      version: '5.1.0',
      title: 'Pure-Axil 256-Bit AVX2 SoA Engine (1.92× Faster Than Rust, 1.46× Faster Than C++) & Self-Compiled 59.4 KB axilc.exe',
      items: [
        'Added a pure-Axil inline 256-bit AVX2 Masked SoA Reduction fast-path (vmovdqu + vpcmpgtq + vpand + vpaddq, 4 × i64 rows/cycle) directly inside axil-lang/src/axilc.axil and wired lesil-lang/compiler/lesilc.axil fused table<T> |> pipelines to it with hoisted * K LICM and 4 KB column buffers.',
        'Fixed FIXUP_TAB scratch collision (0x627000 -> 0x69B000) and compacted emit4/pkg4 encoding so axilc.exe now self-compiles axilc.axil on Windows with 100% zero Python into a 59,392 B (59.4 KB) standalone binary.',
        'Verified 128M-row SoA analytics (5 interleaved runs, bit-for-bit identical stdout): 100% zero-Python Lesil-AVX2 27.12 ms (7,168 B) vs C++ GCC 16.2.0 -O3 -march=native 39.52 ms (1.46× faster) vs Rust 1.101.0 -O 52.14 ms (1.92× faster).'
      ]
    },
    {
      version: '5.0.1',
      title: 'Verified 3-Way Benchmarks: Axil + Lesil v5.0.1 vs. Rust 1.101.0 (-O) & C++ GCC 16.2.0 (-O3 -march=native)',
      items: [
        'Published live 5-run interleaved native Win64 benchmarks comparing Axil & Lesil v5.0.1 against Rust 1.101.0 (rustc -O) and C++ GCC 16.2.0 (g++ -O3 -march=native) with bit-for-bit identical stdout.',
        'Compile latency: Axil 8.24 ms (35.9× faster than Rust, 23.8× faster than C++) and Lesil 55.83 ms (5.3× faster than Rust, 3.5× faster than C++) emitting 2.0 KB binaries vs 94.5 KB C++ and 5.10 MB Rust.',
        'Runtime compute: 2B Series 7.07 ms (1.78× faster than Rust, 1.36× faster than C++), 2B i64 Array Sum 134.30 ms (1.41× faster than Rust, parity with C++ -O3 -march=native), 10-Live-Var Kernel 63.94 ms (~4% of C++), and zero-Python Lesil SoA table<T> 17.66 ms in 3.0 KB.'
      ]
    },
    {
      version: '5.0.0',
      title: '100% Zero-Python Toolchain: Native Win64 CLI/FFI, Direct Android DEX & 17 KB APK Packer, lesilpkg.exe & Production Stdlib',
      items: [
        'Ported GetCommandLineA (_win_init_args) and Win64 6-arg dynamic FFI (LoadLibraryA/GetProcAddress/direct call r10 + CreateFileA/ReadFile/CloseHandle) directly into pure-Axil axilc.axil -> axilc.exe (88.5 KB): axilc.exe now compiles lesilc.exe (24.0 KB), lesilpkg.exe (5.1 KB), lesil_lsp.exe (2.5 KB), and the entire 3-stage lesilc.lesil bootstrap (stage2 == stage3 SHA-256) with 100% zero Python.',
        'Ported native Dalvik classes.dex (Adler-32 verified) and 16 KB-aligned Android APK packaging (AndroidManifest.xml + classes.dex + lib/arm64-v8a/libaxil_app.so with IEEE CRC-32) directly into axilc.exe and lesilc.exe apk — building ready-to-install 17 KB Android APKs with zero Python, zero Java, zero Kotlin, and zero Gradle.',
        'Expanded Lesil stdlib to 14 pure-.lesil modules (adding std/crypto.lesil, std/http.lesil, std/kv.lesil, std/ui/gpu.lesil), shipped native zero-Python lesilpkg.exe (new/build/apk/lock/version), upgraded lesil_lsp.exe (5.0.0), added VS Code extension (lesil-lang/editors/vscode/), and verified 107/107 automated tests passing.'
      ]
    },
    {
      version: '4.3.0',
      title: 'Complete Zero-Python Lesil Language, Full Stdlib & Self-Hosted lesilc.lesil (stage2 == stage3 Fixed Point)',
      items: [
        'Ported all Lesil language features directly into pure-Axil lesilc.axil -> lesilc.exe (26,624 B, zero Python): table<T> SoA columnar layout + fused |> where/map/sum/count pipelines, if/else, for i in start..end, struct, enum, exhaustive match (ExhaustivenessError), T ! E fail, comptime (a op b) evaluation, monomorphized <T> generics, @target("linux"|"windows"|"android"|"wasm"), and single-command lesilc.exe build <app.lesil> -o <out.exe>.',
        'Shipped complete zero-dependency Lesil standard library (10 pure .lesil modules): std/core.lesil, std/io.lesil, std/mem.lesil, std/table.lesil, std/net.lesil (io_uring/IOCP), std/json.lesil, std/pal.lesil, std/ui/android.lesil, std/ui/desktop.lesil (Win32/Wayland), and std/ui/wasm.lesil.',
        'Achieved reproducible self-hosting in Lesil itself (lesil-lang/compiler/lesilc.lesil, 7,168 B native binary): verified bit-for-bit SHA-256 stage2 == stage3 fixed point across both .axil and .exe outputs, with 105/105 automated tests passing (95 Axil + 10 Lesil).'
      ]
    },
    {
      version: '4.2.0',
      title: '100% Pure-Axil Zero-Python Lesil Compiler (lesilc.axil -> 14.3 KB lesilc.exe) & lesil_lsp.exe',
      items: [
        'Removed all Python files from lesil-lang/compiler/ and lesil-lang/lsp/ and rewrote the Lesil compiler and LSP directly in pure Axil: lesil-lang/compiler/lesilc.axil -> lesil-lang/bin/lesilc.exe (14,336 B) and lesil-lang/lsp/lesil_lsp.axil -> lesil-lang/bin/lesil_lsp.exe (1,536 B).',
        'Verified 100% zero-Python end-to-end compilation: lesilc.exe (.lesil -> .axil) + axilc.exe (.axil -> native Win64 .exe and Android 14–16 Bionic arm64-v8a .so with --android-pkg JNI exports), including compile-time RegionEscapeError detection in pure Axil.',
        'Verified 100/100 automated tests passing across axil-lang (95) and lesil-lang (5 zero-Python native pipeline tests).'
      ]
    },
    {
      version: '4.1.0',
      title: 'Lesil v0.1.0 Application Language (lesil-lang/) Powered by Axil v4.0.0 & Monorepo Studio',
      items: [
        'Launched lesil-lang/ (Lesil v0.1.0) — a modern, zero-GC, data-oriented application language compiling directly onto the Axil v4.0.0 multi-target backend (Linux ELF64, Windows PE32+, Android arm64-v8a .so + Java-free Dalvik DEX, and WASM).',
        'Implemented lexical region { ... } bump-pointer arenas with compile-time escape analysis (RegionEscapeError), SoA table<T> columnar layout with zero-allocation fused |> stream pipelines (where/map/sum/count), algebraic enum + exhaustive match + T ! E error unions (fail/catch), comptime evaluation, monomorphized generics, @target PAL, inline axil { ... } interop, and lesil-lsp.',
        'Fixed string-interpolation liveness and Win64 volatile register preservation across interpolated WriteFile calls in axilc.py; organized monorepo into studio/, axil-lang/, and lesil-lang/ with 103/103 automated tests passing (95 Axil + 8 Lesil).'
      ]
    },
    {
      version: '4.0.0',
      title: 'Axil v4.0 Optimizer & Systems Architecture: XMM8–15 Spilling, GVN/Comptime, Prefetch & Arena/RingBuf/io_uring',
      items: [
        'XMM8–XMM15 Vector Register Spilling: Variables overflowing the 11 GPRs now spill into xmm8–xmm15 via 1-cycle vmovq (zero L1 stack/store-forwarding stalls), delivering 19 zero-memory pinned variables with full elf64_run.py + Win64 parity.',
        'O(N) Mid-End IR Passes: Added compile-time stream evaluation (comptime for +, -, *, /, %, **, bitwise/shifts), constant dead-branch folding (INT | ? [ cmp INT : T | F ] -> 0 jumps), single-pass GVN/CSE across pure basic-block expressions, and zero-cost --safe range/bounds elision for proven non-zero divisors and valid .bss addresses.',
        'Microarchitecture & Inlining: Raised pure-leaf auto-inlining threshold to 64 tokens, added 32-byte code alignment helper (Assembler.align_code), emitted hardware prefetcht0 [rcx + 256] inside 8×-unrolled AVX2 vector loops, and wired --pgo-gen / --pgo-use <profile.json> CLI flags.',
        'Systems Runtime (axil-lang/lib/std.axil): Added 1-cycle Bump-Pointer Arena Allocator (arena_init, arena_alloc, arena_reset), Lock-Free Ring Buffer / Work-Stealing Queue (ring_init, ring_push, ring_pop), and native Linux io_uring wrappers (io_uring_setup, io_uring_enter); verified 95/95 automated tests passing.'
      ]
    },
    {
      version: '3.5.0',
      title: 'Focused Linux / Windows / Android / WASM Platform (macOS Removed) & ARM64 Typed-Signature Audit Fix',
      items: [
        'Removed macOS (darwin-arm64, darwin-x86_64, Mach-O) backend and validators (~722 lines removed from bootstrap/targets.py), focusing Axil cleanly on 9 verified targets across Linux, Windows, Android, and WebAssembly.',
        'Fixed typed subroutine signature parsing (`::fn(a: i64, b: i64) -> i64 [ ... ]`) in pure-Axil axilc.axil ARM64 codegen (`--target android-arm64-so`) so zero-Python axilc.exe handles both untyped and typed Android signatures seamlessly.',
        'Rebuilt axilc.exe & axilc_stage1, synced website/README/llms.txt, and verified 89/89 automated tests passing with bit-for-bit stage2 == stage3 bootstrap.'
      ]
    },
    {
      version: '3.4.0',
      title: '100% Java-Free Android UI: Dalvik Activity / WebViewClient / WebChromeClient DEX & lib/android_ui.axil',
      items: [
        'Upgraded --target android-dex to emit 3 real Dalvik classes directly into classes.dex (zero javac, zero kotlinc, zero Android SDK): MainActivity (extends android.app.Activity with <clinit>, <init>, onCreate, onBackPressed, onDestroy), AxilWebViewClient (extends WebViewClient with shouldOverrideUrlLoading & onPageFinished), and AxilWebChromeClient (extends WebChromeClient with onProgressChanged & onReceivedTitle) forwarding all callbacks straight to native Axil .so hooks.',
        'Added axil-lang/lib/android_ui.axil for pure-Axil Android UI construction over JNIEnv* (LinearLayout, EditText, TextView, WebView with JS enabled, setWebViewClient/setWebChromeClient, loadUrl, setContentView) and `axilpkg new --template android-pure-axil` (ZERO .java, ZERO .kt, ZERO Gradle) + direct 16 KB-aligned `axilpkg pack-apk`.',
        'Fixed string-aware multi-arg call parsing in axilc.py (supporting JNI signatures with parentheses like "(Landroid/content/Context;)V") and stdlib fallback resolution for `<< "lib/..."` imports from any project directory; verified 90/90 tests passing.'
      ]
    },
    {
      version: '3.3.0',
      title: 'Zero-Python Android ARM64 (.so) + --android-pkg JNI Mangling in axilc.exe & blr x16 IP0 Fix',
      items: [
        'Added native AArch64 (EM_AARCH64) Android 14–16 Bionic 16 KB-aligned .so codegen (--target android-arm64-so) and --android-pkg <pkg.Class> JNI symbol mangling (Java_<pkg>_<fn> with _1 escaping, JNI arg shifting, and raw JNIEnv* env passthrough) directly into self-hosted axilc.axil -> axilc.exe (68.6 KB, zero Python).',
        'Fixed ARM64 indirect FFI scratch register clobber (302 | $$): switched function pointer register from x9 to AAPCS64 IP0 x16 (blr x16, 0xD63F0200) in both bootstrap/targets.py and self-hosted axilc.axil so large stack-offset loads using x9 never clobber the FFI call target.',
        'Expanded axilc.axil multi-flag CLI parser (supports -o, --target, --android-pkg in any order) and enlarged TOK_BUF to 640 KB (27,306 tokens), verifying 89/89 automated tests and bit-for-bit stage2 == stage3 bootstrap.'
      ]
    },
    {
      version: '3.2.0',
      title: '100% Pure-Axil src/, Native axilc.exe .dll Emitter, & Zero-Python CLI Tools',
      items: [
        'Isolated Stage 0 Python bootstrap scripts (axilc.py, targets.py, elf64_run.py) into axil-lang/bootstrap/, making axil-lang/src/ 100% pure Axil (axilc.axil only).',
        'Ported native Windows PE32+ .dll emission (DllMain, Win64 C ABI export wrappers, lexicographically sorted Export Directory) directly into self-hosted axilc.axil -> axilc.exe (59.9 KB), verified live via ctypes.CDLL with zero Python.',
        'Wrote pure-Axil native CLI tools axilfmt.axil -> axilfmt.exe (3,072 B, CRLF/whitespace normalizer with -w in-place support) and axillint.axil -> axillint.exe (3,584 B, static bracket & div-by-zero checker).',
        'Updated all test, tool, benchmark, and bootstrap scripts to reference bootstrap/ and verified 87/87 automated tests passing with bit-for-bit stage2 == stage3 reproducibility.'
      ]
    },
    {
      version: '3.1.0',
      title: 'Dalvik DEX Emitter, Zero-Gradle Direct APK, Full JNIEnv*, & f64/0-Arg C/JNI ABI Fixes',
      items: [
        'Added native Dalvik Executable emitter (--target android-dex, dex\\n035\\0, < 1 KB) with valid Adler-32, SHA-1, <clinit> calling System.loadLibrary, and typed ACC_NATIVE declarations — zero javac, zero kotlinc, zero Android SDK.',
        'Expanded axil-lang/lib/android.axil with 28 64-bit JNINativeInterface vtable offsets (FindClass, GetMethodID, Call*Method, NewStringUTF, Release*, DeleteLocalRef, GlobalRef, ExceptionCheck/Clear), Logcat wrapper, android_fnv1a_lower, and android_str_contains.',
        'Added axilpkg gen-java (pure-Java bridge, zero Kotlin stdlib), axilpkg new --template android-minimal (Android 15/16 WindowInsets, Android 16 Predictive Back, per-ABI splits, R8 rules), and zero-Gradle 16 KB-aligned axilpkg pack-apk.',
        'Fixed f64 C/JNI parameter ABI across ARM64 (d0..d7), SysV x86-64 (xmm0..xmm7), and Win64 DLL (xmm0..xmm3), fixed ARM64 FFI string x2 clobber, added 0-arg ::fn() support, fixed negative literals after { / ], added .rodata deduplication, and verified 84/84 tests passing.'
      ]
    },
    {
      version: '3.0',
      title: '5-Stage Roadmap Complete: SPCDD, W^X Security, General-Purpose Mach-O, Parity & Tooling',
      items: [
        'Performance vs. Rust 1.101.0 (rustc -O): Added Outer-Loop Radix-Power Batching, SPCDD, 8×-unrolled 256-bit AVX2 (ymm0–ymm7 for +/^/||/&/+f), 11-GPR pinning (rdi/rcx/r11), 2-address in-place ALU, 16-token LTO inlining, PGO/cold-error branch layout, and native OS multithreading (CreateThread/WaitForSingleObject via &worker) — beating Rust -O across all 6 fronts: 500k × 9^81 (6.93×), 2,000 × 1000! (1.69×), 4-thread parallel 2,000 × 1000! (1.43× in 3.5 KB), 2B i64 array sum (1.42×), 2B series (1.27×), and 10-live-var irregular kernel (1.03×).',
        'Stage 1 (v2.1-alpha Correctness): Added verify_ir() structural/liveness IR verification pass, -O0 unoptimized baseline for -O0 vs -O2 differential testing, formal v2.1 SPECIFICATION.md, and fixed recursive parameter capture (::sub [ > param), nested ? in inline branches, and variable-divisor unsigned /+ and %+.',
        'Stage 2 (v2.1-beta Multi-Target): Replaced macOS stubs with general-purpose darwin-arm64 (AArch64) and darwin-x86_64 Mach-O 64-bit backends (variables, arithmetic, branches, loops, subroutines, print_int, R-X __TEXT, multi-page SHA-256 LC_CODE_SIGNATURE), plus TARGET_REGISTRY and independent ELF64/PE32+/Mach-O/WASM format validators.',
        'Stage 3 (v2.1-rc Security & Hardening): Eliminated RWX ELF64 segments in favor of separate R-X (.text+.rodata) and RW- (2 MB .bss) PT_LOAD segments with runtime W^X enforcement in elf64_run.py; added --unsafe, --no-raw-syscall, compiler capacity limits, and 200-input fuzzing.',
        'Stage 4 (v2.2 Self-Hosting): Built standalone 29,696 B native Windows axilc.exe (--target windows-x86_64-native, zero Python at runtime), automated Python-vs-Native semantic parity tests, and verified reproducible 3-stage SHA-256 bootstrap (stage2 == stage3, 28,748 B, SHA-256 F7F2C5678DC2CBAD433E2425B7FC904B7EFEF0586BC5B56F4DB79D109844B80B).',
        'Stage 5–12 (v3.0 Zero-Python Multi-Target + Dalvik DEX & Direct APK Platform): Added native Dalvik classes.dex emitter (--target android-dex with Adler-32, SHA-1, <clinit> System.loadLibrary & typed ACC_NATIVE methods), full JNIEnv* framework bridge + Logcat + android_fnv1a_lower/android_str_contains in lib/android.axil, negative-literal fix (-1 > x after { / ]), rodata dedup, typed f64 JNI returns (fmov d0,x0 / movq xmm0,rax), axilpkg gen-java + android-minimal (pure Java, Android 15/16 WindowInsets & Predictive Back, R8) + zero-Gradle 16 KB-aligned pack-apk; plus zero-Python self-hosted axilc.exe directly emitting Linux ELF64, Windows .exe, and Android 14–16 Bionic .so with stage2 == stage3 bootstrap, Win64 PE32+ .dll, 12-arg direct FFI, borrow/UAF checks, generics, and 83/83 passing tests.'
      ]
    },
    {
      version: '2.0',
      title: 'Multi-Target Direct Emitters, Linear Stream IR & Optimizing Codegen',
      items: [
        'Added zero-dependency multi-target binary emitters (axil-lang/src/targets.py): --target linux-x86_64 (ELF64), --target windows-x86_64 (native PE32+ .exe with kernel32.dll IAT, 1,536 B), --target wasm32 (WASM + wasi_snapshot_preview1, <410 B), and --target darwin-arm64 / darwin-x86_64 (Mach-O 64-bit with embedded SHA-256 ad-hoc LC_CODE_SIGNATURE).',
        'Implemented compact 32-bit Linear Stream IR (IRStream, [opcode:8][dst_vreg:4][src_vreg:4][imm16:16]), --dump-ir diagnostics, and linear-scan register pinning of the 4 hottest variables to R12–R15.',
        'Added Phase 2 throughput optimizations: branchless cmovcc (x86-64) / select 0x1B (WASM) conditionals, loop inversion, automatic small leaf subroutine inlining, tail-call optimization (TCO), and on-demand stack frame save/restore for directly or mutually recursive ::name subroutines.',
        'Expanded raw $$ syscalls from 4 to 6 ABI arguments (RDI, RSI, RDX, R10, R8, R9) in both axilc.py and self-hosted axilc.axil, unlocking sys_mmap, sys_clone, and io_uring.',
        'Added --safe mode (ud2 hardware traps for div/mod by zero and low-address null guards), cycle-guarded << "file.axil" imports, compile-time struct offset maps (::Node { ... }), AVX2 [32/]32 SIMD apertures, SSE2 float ops (+f/-f/*f//f), and atomic fetch-and-add (+!).',
        'Verified 15/15 cross-platform examples across ELF64, WASM+WASI, and native Windows PE32+, plus byte-for-byte 3-stage bootstrap fixed point (axilc_stage1 28,248 B; stage2 == stage3 28,734 B, SHA-256 D023C053761A0DB72F9F487DB88FC89B87391C19132DF33908186FC639C3CF20).'
      ]
    },
    {
      version: '1.3',
      title: 'Self-Hosting Compiler, Optimizing Codegen & 3-Stage Bootstrap',
      items: [
        'Added self-hosted compiler (axil-lang/src/axilc.axil) compiling Axil v1.3 directly into standalone Linux x86-64 ELF64 executables with O(1) open-addressed djb2a hash tables.',
        'Extended PT_LOAD p_memsz to map a 2 MB zero-initialized .bss arena (0x500000–0x6FFFFF) and pre-bound CLI arguments arg1 (argv[1]), arg2, arg3, and argc at _start.',
        'Added memory read/write apertures ([1/[4/[8, ]1/]4/]8), subroutines (::name [ ... ], -> name), raw syscall sink ($$), and stderr error sink (!$).',
        'Implemented optimizing x86-64 codegen in both axilc.py and axilc.axil: xor eax, eax for 0, compact disp8/imm8/imm32 encodings, strength reductions (* 2 -> add, * 2^n -> shl), direct memory-operand ALU/compare, and test rax, rax macro-fusion.',
        'Shrank the compiled axilc binary from 35,804 B to 28,317 B and achieved a 2.6× speedup (5,798,527 x86-64 instructions) with a bit-for-bit 3-stage bootstrap fixed point (stage1 == stage2 == stage3, SHA-256 768592b2311d73ded3f4a3aa43998c2506328ca5ea8b08b08193e2b6391ce94a).'
      ]
    },
    {
      version: '1.2',
      title: 'Operators, Interpolation & Exit Sinks',
      items: [
        'Added native bitwise (&, ||, ^, ~), shift (<<, >>), binary power (**), and unary (++, --, !) operators in axilc.py and the browser interpreter.',
        'Added hexadecimal (0x...), binary (0b...), and underscore digit separator literals (1_000_000).',
        'Added compile-time string interpolation ("Total = {total}\\n" | $) using static .rodata slices and print_int_raw.',
        'Added custom process exit sink (status | !!) emitting direct sys_exit(rax).',
        'Added Tokens inspector, .axil source download, ASM copy, and interactive Operator Reference.'
      ]
    },
    {
      version: '1.1',
      title: 'Compiler & Interpreter Parity',
      items: [
        'Fixed negative integer literal lexing and added semicolon (;) statement separators matching the EBNF grammar.',
        'Added inline sub-pipeline branch arms, multi-branch pattern match tables (_ wildcard), and nested loop/branch apertures.',
        'Preserved RAX across $ output sinks so multi-sink pipelines work without corrupting stream values.',
        'Expanded the specification to 12 chapters and verified 38 runnable examples across both compiler and interpreter.'
      ]
    },
    {
      version: '1.0',
      title: 'Initial Release',
      items: [
        'Pure Python 3 compiler (axilc.py) emitting standalone Linux x86-64 ELF64 executables with zero libc or linker dependencies.',
        'Inlined machine-code integer-to-string formatter and automated verification harness.'
      ]
    }
  ];

  return (
    <div className="max-w-4xl mx-auto w-full px-4 sm:px-6 py-8 flex flex-col gap-6">
      <div className="pb-4 border-b border-slate-300/50">
        <h1 className="text-2xl font-bold tracking-tight text-[#16202e]">Changelog</h1>
        <p className="mt-1 text-xs sm:text-sm text-[#52637a]">
          Release history for the Axil language and compiler.
        </p>
      </div>

      <div className="space-y-5">
        {releases.map((rel) => (
          <section key={rel.version} className="neu-raised rounded-2xl p-6 space-y-3">
            <div className="flex items-baseline gap-3">
              <span className="font-mono text-xs font-bold text-[#0369a1]">v{rel.version}</span>
              <h2 className="text-base font-bold text-[#16202e]">{rel.title}</h2>
            </div>
            <ul className="space-y-2 text-xs sm:text-[13px] text-[#334155] leading-relaxed list-disc pl-5">
              {rel.items.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
