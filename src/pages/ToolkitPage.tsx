import React, { useState } from 'react';
import { Download, Copy, Check } from 'lucide-react';
import { FULL_SCRIPT_TEXT } from '../scriptText';

interface ToolkitPageProps {
  onDownloadScript: () => void;
}

export function ToolkitPage({ onDownloadScript }: ToolkitPageProps) {
  const [copied, setCopied] = useState<boolean>(false);

  const handleCopy = () => {
    navigator.clipboard.writeText(FULL_SCRIPT_TEXT);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  const testStages = [
    { stage: 'Stage 1 (v2.1-alpha)', suite: 'test_stage1_{lexer_parser,ir_and_opt,semantics_and_stress}.py', scope: 'Lexer/parser diagnostics, verify_ir(), -O0 vs -O2 differential, stress', count: '29 / 29', status: 'Pass' },
    { stage: 'Stage 2 (v2.1-beta)', suite: 'test_stage2_cross_target.py', scope: '6-target conformance (ELF64, PE32+, Mach-O arm64/x64, WASM) & validators', count: '3 / 3', status: 'Pass' },
    { stage: 'Stage 3 (v2.1-rc)', suite: 'test_stage3_security_and_fuzz.py', scope: 'W^X ELF64 (0 RWX), --safe ud2 traps, --strict/--no-raw-syscall, 200-fuzz', count: '6 / 6', status: 'Pass' },
    { stage: 'Stage 4 (v2.2)', suite: 'test_stage4_selfhost_parity.py', scope: 'Python vs native axilc.exe parity & reproducible stage2 == stage3 SHA-256', count: '2 / 2', status: 'Pass' },
    { stage: 'Stage 5 (v3.0)', suite: 'test_stage5_stdlib_and_tooling.py', scope: 'std.axil, axilfmt, axillint, axil_lsp, VS Code grammar, threads, benchmarks', count: '7 / 7', status: 'Pass' },
    { stage: 'Stage 6 (Ecosystem)', suite: 'test_stage6_ecosystem_and_ffi.py', scope: 'UAF/double-free, typed structs, multi-arg subs, Heap/Vec/HashMap/Mutex, W^X self-host, Win64 C FFI, axilpkg', count: '6 / 6', status: 'Pass' },
    { stage: 'Stage 7 (Complete Platform)', suite: 'test_stage7_complete_platform.py', scope: 'Borrow/aliasing checker (&/&!), tagged enums, monomorphized generics, reclaiming free-list heap, UTF-8 strings, Result, constant folding, Winsock FFI, axilpkg templates', count: '6 / 6', status: 'Pass' },
    { stage: 'Stage 8 (Win64 Systems)', suite: 'test_stage8_windows_systems.py', scope: 'PE32+ DLL (--target windows-x86_64-dll), 12-arg direct FFI, [2/]2 + rep movsb + AVX2 UTF-16 pack, { } branch blocks, local scopes (4096 vars), [base+disp], GetCommandLineW UTF-8', count: '6 / 6', status: 'Pass' },
    { stage: 'Stage 9 (Android Native)', suite: 'test_stage9_android.py', scope: 'NDK-free Android arm64-v8a & x86_64 16 KB-aligned ET_DYN .so + automatic JNI trampolines, arm64 PIE CLI, lib/android.axil, axilpkg Gradle+Kotlin scaffolder', count: '6 / 6', status: 'Pass' },
    { stage: 'Stage 10 (Android 14–16 Pro)', suite: 'test_stage10_android_pro.py', scope: 'Bionic ELF64 section headers (e_shentsize=64), ARM64 x19–x25 regalloc + local scopes, f64 + NEON SIMD ([16/]16/+v/+vf), raw JNIEnv*/DirectBuffer FFI (blr x9), Gradle compileAxilNative + Kotlin codegen', count: '5 / 5', status: 'Pass' },
    { stage: 'Stage 11 (Zero-Python Native)', suite: 'test_stage11_native_multitarget.py', scope: 'Pure-Axil axilc.exe directly emits working Windows PE32+ .exe, Android 14–16 Bionic .so, and W^X ELF64 (plus Stage 2 self-compiled PE emission)', count: '3 / 3', status: 'Pass' },
    { stage: 'Stage 12 (Android DEX & APK)', suite: 'test_stage12_android_dex_and_minimal.py', scope: 'Native Dalvik classes.dex (--target android-dex), full JNIEnv* + Logcat + fnv1a_lower/str_contains, negative literals, rodata dedup, f64 JNI returns, axilpkg gen-java / android-minimal / zero-Gradle pack-apk', count: '4 / 4', status: 'Pass' }
  ];

  return (
    <div className="flex-1 max-w-6xl mx-auto w-full px-4 sm:px-6 py-8 flex flex-col gap-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 pb-4 border-b border-slate-300/50">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#16202e]">Toolkit</h1>
          <p className="mt-1 text-xs sm:text-sm text-[#52637a]">
            Self-extracting <code className="font-mono text-[#16202e]">setup_axil.sh</code> installer for the pure Python 3 native ELF compiler.
          </p>
        </div>

        <div className="flex items-center gap-2.5 shrink-0">
          <button
            type="button"
            onClick={handleCopy}
            className="neu-btn px-3.5 py-2 rounded-xl text-xs font-mono flex items-center gap-1.5 cursor-pointer"
          >
            {copied ? <Check className="w-3.5 h-3.5" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
            <span>{copied ? 'Copied' : 'Copy script'}</span>
          </button>
          <button
            type="button"
            onClick={onDownloadScript}
            className="neu-btn-primary px-4 py-2 rounded-xl font-semibold text-xs flex items-center gap-1.5 cursor-pointer"
          >
            <Download className="w-3.5 h-3.5" aria-hidden="true" />
            <span>Download setup_axil.sh</span>
          </button>
        </div>
      </div>

      {/* 3-Step Setup */}
      <div className="grid grid-cols-1 md:grid-cols-3 gap-5">
        {[
          { step: '01', title: 'Make executable', cmd: 'chmod +x setup_axil.sh' },
          { step: '02', title: 'Extract & run tests', cmd: './setup_axil.sh' },
          { step: '03', title: 'Compile any .axil file', cmd: 'python3 axil-lang/src/axilc.py app.axil' }
        ].map((item) => (
          <div key={item.step} className="neu-raised rounded-2xl p-5 space-y-3">
            <div className="flex items-baseline gap-2">
              <span className="font-mono text-xs text-[#0369a1] font-semibold">{item.step}</span>
              <h2 className="text-sm font-semibold text-[#16202e]">{item.title}</h2>
            </div>
            <div className="neu-code-well rounded-xl px-3 py-2.5 font-mono text-xs text-slate-200 overflow-x-auto">
              {item.cmd}
            </div>
          </div>
        ))}
      </div>

      {/* Verification Suite */}
      <div className="neu-raised rounded-2xl p-5 space-y-3">
        <div className="flex items-center justify-between text-xs font-mono">
          <h2 className="text-[#16202e] font-semibold">12-Stage Automated Test Suite (python -m unittest discover -s axil-lang/tests -v)</h2>
          <span className="text-[#047857] font-semibold">83 / 83 passing</span>
        </div>

        <div className="neu-inset rounded-xl overflow-x-auto">
          <table className="w-full text-left text-xs font-mono border-collapse">
            <thead>
              <tr className="border-b border-slate-300/60 text-[#52637a]">
                <th scope="col" className="py-2.5 px-4 font-semibold">Stage</th>
                <th scope="col" className="py-2.5 px-4 font-semibold hidden md:table-cell">Suite</th>
                <th scope="col" className="py-2.5 px-4 font-semibold">Verified Coverage</th>
                <th scope="col" className="py-2.5 px-4 font-semibold hidden sm:table-cell">Tests</th>
                <th scope="col" className="py-2.5 px-4 font-semibold text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-300/40">
              {testStages.map((t) => (
                <tr key={t.stage}>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold whitespace-nowrap">{t.stage}</td>
                  <td className="py-2.5 px-4 text-[#52637a] truncate max-w-xs hidden md:table-cell">{t.suite}</td>
                  <td className="py-2.5 px-4 text-[#16202e]">{t.scope}</td>
                  <td className="py-2.5 px-4 text-[#52637a] hidden sm:table-cell whitespace-nowrap">{t.count}</td>
                  <td className="py-2.5 px-4 text-right text-[#047857] font-semibold">{t.status}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>

      {/* 3-Stage Bootstrap Fixed Point */}
      <div className="neu-raised rounded-2xl p-5 space-y-3">
        <div className="flex items-center justify-between text-xs font-mono">
          <h2 className="text-[#16202e] font-semibold">Reproducible 3-Stage Bootstrap (Zero Python at Stage 1+)</h2>
          <span className="text-[#047857] font-semibold">stage2 == stage3 (bit-for-bit)</span>
        </div>
        <div className="neu-code-well rounded-xl p-4 font-mono text-xs text-slate-200 leading-relaxed space-y-1 overflow-x-auto">
          <div><span className="text-sky-400">Stage 0 → Win64:</span> python axil-lang/src/axilc.py axil-lang/src/axilc.axil -o axil-lang/bin/axilc.exe --target windows-x86_64-native <span className="text-slate-400">(53,248 B)</span></div>
          <div><span className="text-sky-400">Stage 0 → ELF64:</span> python axil-lang/src/axilc.py axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage1 <span className="text-slate-400">(51,175 B, W^X)</span></div>
          <div><span className="text-sky-400">Zero-Python Win:</span> ./axil-lang/bin/axilc.exe app.axil -o app.exe <span className="text-slate-400">(direct native PE32+ .exe)</span></div>
          <div><span className="text-sky-400">Zero-Python And:</span> ./axil-lang/bin/axilc.exe engine.axil -o libengine.so <span className="text-slate-400">(Android 14–16 Bionic .so)</span></div>
          <div className="pt-1 text-emerald-300">Verified: stage2 == stage3 byte-for-byte fixed point across all 12 stages (83/83 tests)</div>
        </div>
      </div>

      {/* Layout & Flags */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="neu-raised rounded-2xl p-5 space-y-3">
          <h2 className="text-xs font-mono text-[#16202e] font-semibold">Directory Layout (v3.0)</h2>
          <div className="neu-code-well rounded-xl p-4 font-mono text-xs text-slate-200 leading-relaxed overflow-x-auto">
            <pre className="m-0">{`axil-lang/
├── src/axilc.axil     # Self-hosted multi-target compiler (ELF64, Win64 .exe, Android .so)
├── src/axilc.py       # Stage 0 optimizing compiler (11-GPR, AVX2, SPCDD)
├── src/targets.py     # Win64 .exe/.dll, Android .so/PIE, Mach-O, WASM
├── src/elf64_run.py   # W^X-enforcing x86-64 ELF64 verification runner
├── bin/axilc.exe      # Native 53.2 KB zero-Python multi-target Windows compiler
├── lib/std.axil       # Reclaiming heap, Vec, HashMap, Mutex, UTF-8, Winsock
├── lib/android.axil   # Android ARM64 syscalls, JNI helpers & FNV-1a
├── tests/             # 83 automated tests across Stages 1–12
├── tools/             # axilpkg.py (cli/mt/ffi/android), axilfmt, axillint, LSP
├── editors/vscode/    # VS Code TextMate syntax grammar
├── benchmarks/        # Reproducible benchmark harness
└── docs/              # Formal v2.1/v3.0 specification & ROADMAP.md`}</pre>
          </div>
        </div>

        <div className="neu-raised rounded-2xl p-5 space-y-3">
          <h2 className="text-xs font-mono text-[#16202e] font-semibold">Compiler Flags &amp; Modes</h2>
          <div className="neu-code-well rounded-xl p-4 font-mono text-xs text-slate-200 leading-relaxed space-y-1.5 overflow-x-auto">
            <div><span className="text-sky-400">-o &lt;binary&gt;</span>       Specify output executable or shared library path</div>
            <div><span className="text-sky-400">--target &lt;t&gt;</span>      linux-x86_64 | windows-x86_64-native | windows-x86_64-dll | windows-x86_64 | android-arm64-so | android-x86_64-so | android-arm64 | android-dex | darwin-arm64 | darwin-x86_64 | wasm32</div>
            <div><span className="text-sky-400">--android-pkg</span>     Emit automatic Java_* JNI trampolines for Kotlin/Java</div>
            <div><span className="text-sky-400">-O0 / -O2</span>         Unoptimized differential baseline vs full optimizations</div>
            <div><span className="text-sky-400">--safe / --strict</span> Runtime ud2 traps + static borrow (&amp;/&amp;!), UAF &amp; div0 checks</div>
            <div><span className="text-sky-400">--debug</span>           Emit sidecar .axildbg.json source-line &amp; symbol map</div>
            <div><span className="text-sky-400">axilpkg new</span>       Scaffold cli, mt, ffi, or Android Gradle+Kotlin projects</div>
            <div><span className="text-sky-400">--dump-ir / -asm</span>  Inspect 32-bit V-ISA stream, regalloc, opt stats &amp; x86-64 ASM</div>
          </div>
        </div>
      </div>
    </div>
  );
}
