import React from 'react';
import { ArrowRight } from 'lucide-react';
import { PageId } from '../components/Navbar';
import { getPageHref } from '../utils/seo';

interface HomePageProps {
  onNavigate: (page: PageId) => void;
}

const FAQ_ITEMS = [
  {
    question: 'What is the Axil programming language?',
    answer:
      'Axil is an original, keyword-free, stream-directional systems language where values flow left-to-right through pipe operators (|) into arithmetic, bitwise, SIMD, conditional (?), loop (@), subroutine (::/->), and output ($) stages without operator precedence tables.'
  },
  {
    question: 'How does Axil compile native binaries without GCC, LLVM, NDK, or a linker?',
    answer:
      'Axil lowers source code into a verified 32-bit Linear Stream IR, runs optimizing passes (11-GPR Chaitin register allocation, SCEV, 8× AVX2, cmovcc, GPR-SROA, SPCDD, and middle-end constant folding), and emits standalone Linux W^X ELF64, Windows PE32+ (.exe & .dll), Android 16 KB-aligned ET_DYN .so (arm64-v8a & x86_64 with automatic JNI trampolines), macOS Mach-O 64-bit, or WASM+WASI binaries directly to disk.'
  },
  {
    question: 'How fast is Axil compared to Rust -O?',
    answer:
      'On 5 interleaved native Windows x86-64 runs against Rust 1.101.0 (rustc -O) with bit-for-bit identical outputs, Axil beats Rust across all 6 compute fronts: 500k × 9^81 (36.2 ms vs 250.7 ms — 6.93× faster), 2,000 × 1000! (263.8 ms vs 445.9 ms — 1.69×), 4-thread parallel 2,000 × 1000! (109.7 ms vs 156.4 ms — 1.43× in 3.5 KB), 2B i64 array sum (1.42×), 2B series (1.27×), and 10-live-var irregular kernel (1.03×).'
  },
  {
    question: 'What platforms, security controls, and developer tools are included in v3.3.0?',
    answer:
      'v3.3.0 ships a 100% pure-Axil compiler in axil-lang/src/ and native zero-Python axilc.exe (68.6 KB — directly emitting Linux W^X ELF64, Windows .exe & .dll, and Android 14–16 Bionic arm64-v8a & x86_64 .so with --android-pkg JNI mangling and blr x16 IP0 FFI), axilfmt.exe (3.1 KB), and axillint.exe (3.6 KB), plus 11 targets (including Dalvik classes.dex & direct 16 KB-aligned pack-apk), strict W^X, static borrow/UAF checks, 89 automated tests, axilpkg, LSP, and VS Code grammar.'
  }
];

export function HomePage({ onNavigate }: HomePageProps) {
  const handleLinkClick = (event: React.MouseEvent<HTMLAnchorElement>, page: PageId) => {
    if (event.metaKey || event.ctrlKey || event.shiftKey || event.altKey || event.button !== 0) {
      return;
    }
    event.preventDefault();
    onNavigate(page);
  };

  return (
    <div className="flex-1 flex flex-col">
      {/* Hero */}
      <section className="pt-16 pb-16 sm:pt-22 sm:pb-20 px-4 sm:px-6 max-w-4xl mx-auto text-center">
        <p className="text-xs font-mono text-[#52637a] tracking-wide mb-4">
          v3.3.0 · 89/89 Tests Passing · Zero-Python axilc.exe (arm64-v8a & x86_64 .so + --android-pkg, .exe, .dll, ELF64) · axilfmt.exe & axillint.exe
        </p>

        <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-[#16202e] leading-[1.12] text-balance">
          Self-hosting stream code, compiled directly to native binaries.
        </h1>

        <p className="mt-5 text-[#52637a] text-base sm:text-lg max-w-2xl mx-auto leading-relaxed">
          Axil compiles keyword-free, left-to-right data pipelines straight into standalone Linux ELF64, Windows PE32+ (.exe &amp; .dll), Android 16 KB-aligned JNI .so libraries, macOS Mach-O, and WebAssembly+WASI binaries — no GCC, no NDK, no linker, and no libc.
        </p>

        <div className="mt-9 flex flex-wrap items-center justify-center gap-3.5">
          <a
            href={getPageHref('studio')}
            onClick={(e) => handleLinkClick(e, 'studio')}
            className="neu-btn-primary px-6 py-2.5 rounded-xl font-semibold text-sm inline-flex items-center gap-2 cursor-pointer"
          >
            <span>Open Studio</span>
            <ArrowRight className="w-4 h-4" aria-hidden="true" />
          </a>

          <a
            href={getPageHref('docs')}
            onClick={(e) => handleLinkClick(e, 'docs')}
            className="neu-btn px-6 py-2.5 rounded-xl font-medium text-sm cursor-pointer"
          >
            Documentation
          </a>

          <a
            href={getPageHref('toolkit')}
            onClick={(e) => handleLinkClick(e, 'toolkit')}
            className="neu-btn px-6 py-2.5 rounded-xl font-medium text-sm cursor-pointer"
          >
            Download Compiler
          </a>
        </div>

        {/* Code Example */}
        <div className="mt-14 max-w-2xl mx-auto neu-raised rounded-2xl p-4 text-left">
          <div className="flex items-center justify-between px-1 pb-2.5 text-xs font-mono text-[#52637a]">
            <span>main.axil</span>
            <span>x86-64 ELF64</span>
          </div>
          <div className="neu-code-well rounded-xl p-4 sm:p-5 font-mono text-xs sm:text-[13px] leading-relaxed space-y-1.5 overflow-x-auto">
            <p className="text-slate-400 italic"># Left-to-right arithmetic, bitwise shifts, and compile-time interpolation</p>
            <p>
              <span className="text-amber-300">2</span>{' '}
              <span className="text-sky-400">|</span>{' '}
              <span className="text-sky-400">**</span>{' '}
              <span className="text-amber-300">10</span>{' '}
              <span className="text-sky-400">&gt;</span>{' '}
              <span className="text-slate-100">kb</span>
            </p>
            <p>
              <span className="text-emerald-300">&quot;1 KB = &#123;kb&#125; bytes\n&quot;</span>{' '}
              <span className="text-sky-400">|</span>{' '}
              <span className="text-amber-300">$</span>
            </p>
          </div>
        </div>
      </section>

      {/* Core Properties */}
      <section aria-labelledby="core-properties-heading" className="px-4 sm:px-6 max-w-6xl mx-auto w-full pb-12">
        <h2 id="core-properties-heading" className="sr-only">Core Compiler Properties</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <article className="neu-raised rounded-2xl p-6 space-y-2">
            <h3 className="text-sm font-bold text-[#16202e]">Up to 6.93× Faster Than Rust -O</h3>
            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">
              Outer-Loop Radix-Power Batching, <code className="font-mono text-[#16202e]">SPCDD</code>, 8×-unrolled 256-bit AVX2 (<code className="font-mono text-[#16202e]">ymm0–ymm7</code>), 11-GPR pinning, and native OS threads beat Rust <code className="font-mono text-[#16202e]">-O</code> across all 6 benchmark fronts in <strong className="text-[#16202e]">2–3.5 KB</strong> binaries.
            </p>
          </article>

          <article className="neu-raised rounded-2xl p-6 space-y-2">
            <h3 className="text-sm font-bold text-[#16202e]">W^X Security &amp; 11 Verified Targets</h3>
            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">
              Separate <code className="font-mono text-[#16202e]">R-X</code> / <code className="font-mono text-[#16202e]">RW-</code> segments (zero RWX), Windows <code className="font-mono text-[#16202e]">.exe</code> &amp; <code className="font-mono text-[#16202e]">.dll</code>, Android <code className="font-mono text-[#16202e]">arm64-v8a</code>/<code className="font-mono text-[#16202e]">x86_64</code> <code className="font-mono text-[#16202e]">.so</code> + native Dalvik <code className="font-mono text-[#16202e]">classes.dex</code>, SHA-256 Mach-O, WASM+WASI, and static borrow/UAF checks.
            </p>
          </article>

          <article className="neu-raised rounded-2xl p-6 space-y-2">
            <h3 className="text-sm font-bold text-[#16202e]">Self-Hosting &amp; Complete App Platform</h3>
            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">
              100% pure-Axil <code className="font-mono text-[#16202e]">src/</code> with native 68.6 KB zero-Python <code className="font-mono text-[#16202e]">axilc.exe</code> directly emitting Linux ELF64, Windows <code className="font-mono text-[#16202e]">.exe</code> &amp; <code className="font-mono text-[#16202e]">.dll</code>, and Android 14–16 <code className="font-mono text-[#16202e]">arm64-v8a</code>/<code className="font-mono text-[#16202e]">x86_64</code> <code className="font-mono text-[#16202e]">.so</code> with <code className="font-mono text-[#16202e]">--android-pkg</code> JNI mangling (<code className="font-mono text-[#16202e]">stage2 == stage3</code>), plus <code className="font-mono text-[#16202e]">axilfmt.exe</code>, <code className="font-mono text-[#16202e]">axillint.exe</code>, and 89 automated tests.
            </p>
          </article>
        </div>
      </section>

      {/* Head-to-Head Verified Benchmarks */}
      <section aria-labelledby="benchmarks-heading" className="px-4 sm:px-6 max-w-6xl mx-auto w-full pb-16">
        <div className="neu-raised rounded-2xl p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-baseline justify-between gap-2">
            <h2 id="benchmarks-heading" className="text-sm font-bold text-[#16202e]">
              Verified Head-to-Head vs. Rust 1.101.0 (<code className="font-mono text-xs">rustc -O</code>)
            </h2>
            <span className="text-xs font-mono text-[#047857] font-semibold">
              5 interleaved native Win64 runs · bit-for-bit identical stdout
            </span>
          </div>
          <div className="neu-inset rounded-xl overflow-x-auto">
            <table className="w-full text-left text-xs font-mono border-collapse">
              <thead>
                <tr className="border-b border-slate-300/60 text-[#52637a]">
                  <th scope="col" className="py-2.5 px-4 font-semibold">Workload</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold">Axil v3.3.0</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold">Rust 1.101.0 -O</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold">Speedup</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold text-right">Binary Size</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-300/40">
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">500,000 × 9^81 (78 digits)</td>
                  <td className="py-2.5 px-4 text-[#16202e] font-semibold">36.2 ms (Radix-Power SROA)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">250.7 ms</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">6.93× faster</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">3,072 B vs 5.08 MB (1,655×)</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">2,000 × 1000! (2,568 digits)</td>
                  <td className="py-2.5 px-4 text-[#16202e] font-semibold">263.8 ms (SPCDD)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">445.9 ms</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">1.69× faster</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">3,072 B vs 5.08 MB (1,655×)</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">4-Thread Parallel 2,000 × 1000!</td>
                  <td className="py-2.5 px-4 text-[#16202e] font-semibold">109.7 ms (CreateThread + SPCDD)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">156.4 ms (std::thread)</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">1.43× faster</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">3,584 B vs 5.10 MB (1,422×)</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">2B i64 Array Sum (16 GB)</td>
                  <td className="py-2.5 px-4 text-[#16202e] font-semibold">131.2 ms (8× AVX2 ymm0–7)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">186.5 ms</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">1.42× faster</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">2,560 B vs 5.08 MB (1,986×)</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">2B Arithmetic Series (O(1))</td>
                  <td className="py-2.5 px-4 text-[#16202e] font-semibold">5.8 ms (128-bit SCEV)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">7.4 ms</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">1.27× faster</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">2,048 B vs 5.08 MB (2,482×)</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">10-Live-Var Irregular Kernel</td>
                  <td className="py-2.5 px-4 text-[#16202e] font-semibold">65.7 ms (11-GPR + 2-addr ALU)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">68.0 ms</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">1.03× faster</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">2,560 B vs 5.08 MB (1,986×)</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">Compile Latency (Win64 .exe)</td>
                  <td className="py-2.5 px-4 text-[#16202e] font-semibold">7.74 ms (zero-Python axilc.exe)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">172.6 ms (rustc -O + lld)</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">22.3× faster</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">1,536 B vs 5.06 MB (3,297×)</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">Compile Latency (Win64 .dll / Android .so)</td>
                  <td className="py-2.5 px-4 text-[#16202e] font-semibold">7.82 ms (.dll) · 11.36 ms (.so)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">External linker / Android NDK</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">Zero SDK / Zero Linker</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">1,536 B (.dll) · 17,008 B (.so)</td>
                </tr>
              </tbody>
            </table>
          </div>
        </div>
      </section>

      {/* Common Questions (matches FAQPage structured data) */}
      <section aria-labelledby="faq-heading" className="px-4 sm:px-6 max-w-6xl mx-auto w-full pb-20">
        <div className="flex flex-col sm:flex-row sm:items-baseline justify-between gap-2 mb-6">
          <h2 id="faq-heading" className="text-base font-bold tracking-tight text-[#16202e]">
            Common Questions
          </h2>
          <p className="text-xs font-mono text-[#52637a]">
            Need the full spec? Read the{' '}
            <a
              href={getPageHref('docs')}
              onClick={(e) => handleLinkClick(e, 'docs')}
              className="text-[#0369a1] hover:underline underline-offset-2"
            >
              Documentation
            </a>{' '}
            or install the{' '}
            <a
              href={getPageHref('toolkit')}
              onClick={(e) => handleLinkClick(e, 'toolkit')}
              className="text-[#0369a1] hover:underline underline-offset-2"
            >
              Toolkit
            </a>
            .
          </p>
        </div>

        <dl className="grid grid-cols-1 md:grid-cols-2 gap-5">
          {FAQ_ITEMS.map((item) => (
            <div key={item.question} className="neu-raised rounded-2xl p-6 space-y-2">
              <dt className="text-sm font-bold text-[#16202e]">{item.question}</dt>
              <dd className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">{item.answer}</dd>
            </div>
          ))}
        </dl>
      </section>
    </div>
  );
}
