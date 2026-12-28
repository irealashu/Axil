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
    { stage: 'v2.1-alpha (Correctness)', suite: 'test_stage1_{lexer_parser,ir_and_opt,semantics_and_stress}.py', scope: 'Lexer/parser diagnostics, verify_ir(), -O0 vs -O2 differential, stress', count: '29 / 29', status: 'Pass' },
    { stage: 'v2.1-beta (Multi-Target)', suite: 'test_stage2_cross_target.py', scope: '9-target registry & cross-target conformance (Linux ELF64, Windows PE32+, Android .so/PIE/DEX, WASM)', count: '2 / 2', status: 'Pass' },
    { stage: 'v2.1-rc (W^X Security)', suite: 'test_stage3_security_and_fuzz.py', scope: 'W^X ELF64 (0 RWX), --safe ud2 traps, --strict/--no-raw-syscall, 200-fuzz', count: '6 / 6', status: 'Pass' },
    { stage: 'v2.2 (Self-Hosting)', suite: 'test_stage4_selfhost_parity.py', scope: 'Python vs native axilc.exe parity & reproducible stage2 == stage3 SHA-256', count: '2 / 2', status: 'Pass' },
    { stage: 'v3.0 (Stdlib & Tooling)', suite: 'test_stage5_stdlib_and_tooling.py', scope: 'std.axil, axilfmt, axillint, axil_lsp, VS Code grammar, threads, benchmarks', count: '7 / 7', status: 'Pass' },
    { stage: 'v3.0 (Ecosystem & FFI)', suite: 'test_stage6_ecosystem_and_ffi.py', scope: 'UAF/double-free, typed structs, multi-arg subs, Heap/Vec/HashMap/Mutex, W^X self-host, Win64 C FFI, axilpkg', count: '6 / 6', status: 'Pass' },
    { stage: 'v3.0 (Safety & Generics)', suite: 'test_stage7_complete_platform.py', scope: 'Borrow/aliasing checker (&/&!), tagged enums, monomorphized generics, reclaiming free-list heap, UTF-8 strings, Result, constant folding, Winsock FFI, axilpkg templates', count: '6 / 6', status: 'Pass' },
    { stage: 'v3.0 (Win64 Systems)', suite: 'test_stage8_windows_systems.py', scope: 'PE32+ DLL (--target windows-x86_64-dll), 12-arg direct FFI, [2/]2 + rep movsb + AVX2 UTF-16 pack, { } branch blocks, local scopes (4096 vars), [base+disp], GetCommandLineW UTF-8', count: '6 / 6', status: 'Pass' },
    { stage: 'v3.0 (Android Native)', suite: 'test_stage9_android.py', scope: 'NDK-free Android arm64-v8a & x86_64 16 KB-aligned ET_DYN .so + automatic JNI trampolines, arm64 PIE CLI, lib/android.axil, axilpkg Gradle+Kotlin scaffolder', count: '6 / 6', status: 'Pass' },
    { stage: 'v3.0 (Android 14–16 Pro)', suite: 'test_stage10_android_pro.py', scope: 'Bionic ELF64 section headers (e_shentsize=64), ARM64 x19–x25 regalloc + local scopes, f64 + NEON SIMD ([16/]16/+v/+vf), raw JNIEnv*/DirectBuffer FFI (blr x9), Gradle compileAxilNative + Kotlin codegen', count: '5 / 5', status: 'Pass' },
    { stage: 'v3.4.0 (Java-Free Android DEX)', suite: 'test_stage12_android_dex_and_minimal.py', scope: '3-class Dalvik DEX (MainActivity extends Activity + AxilWebViewClient + AxilWebChromeClient), lib/android_ui.axil, android-pure-axil template (0 .java/.kt files), direct 16 KB-aligned pack-apk, full JNIEnv*, f64 C/JNI ABI', count: '6 / 6', status: 'Pass' },
    { stage: 'v3.3.0 (Zero-Python Native)', suite: 'test_stage11_native_multitarget.py', scope: 'Pure-Axil axilc.exe directly emits working Windows .exe & .dll (live ctypes), Android 14–16 arm64-v8a & x86_64 .so with --android-pkg JNI mangling & blr x16 IP0 FFI, and W^X ELF64; zero-Python axilfmt.exe & axillint.exe; 100% pure-Axil src/', count: '8 / 8', status: 'Pass' },
    { stage: 'v4.0.0 (Optimizer & Runtime)', suite: 'test_v4_optimizations.py', scope: 'XMM8–XMM15 1-cycle spilling (19 zero-mem vars), comptime & dead-branch folding, single-pass GVN/CSE, zero-cost --safe bounds elision, 64-token leaf inlining, AVX2 prefetcht0, Bump-Pointer Arena, Lock-Free RingBuf, io_uring & PGO CLI', count: '6 / 6', status: 'Pass' },
    { stage: 'v5.0.0 (Zero-Python Complete Platform)', suite: 'lesil-lang/tests/test_lesil_v01.py', scope: 'axilc.exe Win64 GetCommandLineA + FFI, native --target android-dex & lesilc.exe apk (17 KB APK, 0 Python/Java/Gradle), 14-module stdlib (crypto/http/kv/gpu), native lesilpkg.exe, lesil_lsp.exe, VS Code grammar, and 100% zero-Python lesilc.lesil stage2 == stage3 fixed point', count: '12 / 12', status: 'Pass' }
  ];

  return (
    <div className="flex-1 max-w-6xl mx-auto w-full px-4 sm:px-6 py-8 flex flex-col gap-8">
      {/* Header */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 pb-4 border-b border-slate-300/50">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#16202e]">Toolkit</h1>
          <p className="mt-1 text-xs sm:text-sm text-[#52637a]">
            Zero-Python native toolchains for <strong className="text-[#16202e]">Axil</strong> (<code className="font-mono text-[#16202e]">axilc.exe</code>, <code className="font-mono text-[#16202e]">axilfmt.exe</code>, <code className="font-mono text-[#16202e]">axillint.exe</code>) and <strong className="text-[#047857]">Lesil</strong> (<code className="font-mono text-[#16202e]">lesilc.exe</code>, <code className="font-mono text-[#16202e]">lesil_lsp.exe</code>, self-hosted <code className="font-mono text-[#16202e]">lesilc.lesil</code>).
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
          { step: '01', title: 'Build a Lesil app (1 command)', cmd: './lesil-lang/bin/lesilc.exe build app.lesil -o app.exe' },
          { step: '02', title: 'Compile an Axil binary', cmd: './axil-lang/bin/axilc.exe app.axil -o app.exe' },
          { step: '03', title: 'Emit Android arm64 .so + JNI', cmd: './axil-lang/bin/axilc.exe eng.axil --target android-arm64-so --android-pkg com.app.Eng -o libeng.so' }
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
          <h2 className="text-[#16202e] font-semibold">Automated Test Suite (axil-lang/tests + lesil-lang/tests)</h2>
          <span className="text-[#047857] font-semibold">107 / 107 passing</span>
        </div>

        <div className="neu-inset rounded-xl overflow-x-auto">
          <table className="w-full text-left text-xs font-mono border-collapse">
            <thead>
              <tr className="border-b border-slate-300/60 text-[#52637a]">
                <th scope="col" className="py-2.5 px-4 font-semibold">Release / Suite</th>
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

      {/* Dual 3-Stage Bootstrap Fixed Point */}
      <div className="neu-raised rounded-2xl p-5 space-y-3">
        <div className="flex items-center justify-between text-xs font-mono">
          <h2 className="text-[#16202e] font-semibold">Dual Reproducible Self-Hosting Bootstrap (Axil + Lesil)</h2>
          <span className="text-[#047857] font-semibold">stage2 == stage3 (bit-for-bit)</span>
        </div>
        <div className="neu-code-well rounded-xl p-4 font-mono text-xs text-slate-200 leading-relaxed space-y-1 overflow-x-auto">
          <div><span className="text-sky-400">Axil Native Win64:</span> ./axil-lang/bin/axilc.exe app.axil -o app.exe <span className="text-slate-400">(68,608 B compiler · zero Python)</span></div>
          <div><span className="text-sky-400">Axil Android .so :</span> ./axil-lang/bin/axilc.exe engine.axil --target android-arm64-so --android-pkg com.axil.Engine -o libengine.so</div>
          <div><span className="text-emerald-400">Lesil Native Win64:</span> ./lesil-lang/bin/lesilc.exe build app.lesil -o app.exe <span className="text-slate-400">(26,624 B compiler · zero Python)</span></div>
          <div><span className="text-emerald-400">Lesil Self-Host  :</span> lesilc.lesil → stage1 → stage2 → stage3 <span className="text-slate-400">(7,168 B · SHA256 stage2 == stage3)</span></div>
          <div className="pt-1 text-emerald-300">Verified: Dual stage2 == stage3 byte-for-byte fixed points · v5.1.0 (107/107 tests: 95 Axil + 12 Lesil)</div>
        </div>
      </div>

      {/* Layout & Flags */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="neu-raised rounded-2xl p-5 space-y-3">
          <h2 className="text-xs font-mono text-[#16202e] font-semibold">Monorepo Layout (v5.1.0)</h2>
          <div className="neu-code-well rounded-xl p-4 font-mono text-xs text-slate-200 leading-relaxed overflow-x-auto">
            <pre className="m-0">{`Axil/
├── studio/                   # Axil + Lesil Studio & Docs (Vite + React + TS)
├── axil-lang/
│   ├── src/axilc.axil        # 100% pure-Axil compiler (ELF64, .exe, .dll, Android .so)
│   ├── bootstrap/            # Stage 0 Python seed (axilc.py, targets.py, elf64_run.py)
│   ├── bin/                  # Zero-Python: axilc.exe (68.6 KB), axilfmt.exe, axillint.exe
│   ├── lib/                  # std.axil (Arena/RingBuf/io_uring), android.axil, android_ui.axil
│   └── tests/                # 95 automated Axil tests
├── lesil-lang/
│   ├── compiler/lesilc.axil  # Pure-Axil Lesil compiler -> bin/lesilc.exe (26.6 KB)
│   ├── compiler/lesilc.lesil # Self-hosted Lesil compiler (7.1 KB, stage2 == stage3)
│   ├── lsp/lesil_lsp.axil    # Pure-Axil LSP -> bin/lesil_lsp.exe (1.5 KB)
│   ├── std/                  # 10 stdlib modules (core, io, mem, table, net, json, pal, ui/*)
│   └── tests/                # 10 automated zero-Python Lesil tests
├── TRADEMARK.md              # Axil & Lesil Trademark & Logo Policy
└── LICENSE.md                # Apache License 2.0`}</pre>
          </div>
        </div>

        <div className="neu-raised rounded-2xl p-5 space-y-3">
          <h2 className="text-xs font-mono text-[#16202e] font-semibold">Compiler Flags &amp; CLI Commands</h2>
          <div className="neu-code-well rounded-xl p-4 font-mono text-xs text-slate-200 leading-relaxed space-y-1.5 overflow-x-auto">
            <div><span className="text-emerald-400">lesilc.exe build</span>  Single-command .lesil -&gt; .axil -&gt; native binary (zero Python)</div>
            <div><span className="text-sky-400">-o &lt;binary&gt;</span>       Specify output executable or shared library path</div>
            <div><span className="text-sky-400">--target &lt;t&gt;</span>      linux-x86_64 | windows-x86_64-native | windows-x86_64-dll | windows-x86_64 | android-arm64-so | android-x86_64-so | android-arm64 | android-dex | wasm32</div>
            <div><span className="text-sky-400">--android-pkg</span>     Emit automatic Java_* JNI trampolines for Android</div>
            <div><span className="text-sky-400">-O0 / -O2</span>         Unoptimized differential baseline vs full v4.0+ optimizations</div>
            <div><span className="text-sky-400">--safe / --strict</span> Zero-cost bounds elision + ud2 traps + borrow/UAF/div0 checks</div>
            <div><span className="text-sky-400">--pgo-gen / -use</span>  Hardware profile-guided branch layout optimization</div>
            <div><span className="text-sky-400">--dump-ir / -asm</span>  Inspect 32-bit V-ISA stream, regalloc, opt stats &amp; x86-64 ASM</div>
          </div>
        </div>
      </div>
    </div>
  );
}
