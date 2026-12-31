import React from 'react';
import { ArrowRight } from 'lucide-react';
import { PageId } from '../components/Navbar';
import { AxilLogo } from '../components/AxilLogo';
import { LesilLogo } from '../components/LesilLogo';
import { getPageHref } from '../utils/seo';

interface HomePageProps {
  onNavigate: (page: PageId) => void;
}

const FAQ_ITEMS: { question: string; answer: string }[] = [
  {
    question: 'What are Axil and Lesil?',
    answer:
      'Axil (.axil) is a keyword-free, stream-directional systems language that compiles directly to standalone native machine code with zero external dependencies. Lesil (.lesil) is the high-level, zero-GC, data-oriented application language built directly on top of Axil — adding lexical region arenas, SoA table<T> pipelines, algebraic enums, exhaustive match, comptime, and monomorphized generics.'
  },
  {
    question: 'Do Axil and Lesil require Python, GCC, LLVM, or a linker?',
    answer:
      'No. Both compilers ship as standalone zero-Python native binaries: axilc.exe (68.6 KB) and lesilc.exe (26.6 KB), plus self-hosted lesilc.lesil (7.1 KB) and axilc.axil with bit-for-bit verified stage2 == stage3 SHA-256 fixed points. They emit Linux W^X ELF64, Windows PE32+ (.exe & .dll), Android 14–16 Bionic .so & Java-free Dalvik classes.dex, and WASM+WASI directly.'
  },
  {
    question: 'How fast are Axil and Lesil compared to Rust -O?',
    answer:
      'On 5 interleaved native Windows x86-64 runs against Rust 1.101.0 (rustc -O) with bit-for-bit identical outputs, Axil beats Rust across all 6 compute fronts: 500k × 9^81 (36.2 ms vs 250.7 ms — 6.93× faster), 2,000 × 1000! (263.8 ms vs 445.9 ms — 1.69×), 4-thread parallel 2,000 × 1000! (109.7 ms vs 156.4 ms — 1.43× in 3.5 KB), 2B i64 array sum (1.42×), 2B series (1.27×), and 10-live-var irregular kernel (1.03×), with 22.3× faster compile latency.'
  },
  {
    question: 'What is included in v11.0.0 across both Axil and Lesil?',
    answer:
      'v11.0.0 is 100% zero-Python across the entire monorepo (0 .py files), shipping self-compiled axilc.exe (61.4 KB), axilc_stage2 (58.9 KB Linux ELF64), lesilc.exe (25.6 KB), lesilpkg.exe, lesil_lsp.exe, 256-bit AVX2 SoA (1.92× vs Rust, 1.46× vs C++), 16-wide AVX2 array sum, O(1) 128-bit SCEV, Material 3 declarative UI (std/ui/compose.lesil), 18 KB Java-free Android APKs, and the Dual-Language Browser Studio.'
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
      <section className="pt-14 pb-16 sm:pt-20 sm:pb-20 px-4 sm:px-6 max-w-5xl mx-auto text-center">
        <div className="flex items-center justify-center gap-4 mb-5">
          <div className="neu-raised rounded-2xl p-2.5 flex items-center gap-2">
            <AxilLogo className="w-8 h-8" />
            <span className="font-mono text-xs font-bold text-[#16202e] pr-1">Axil</span>
          </div>
          <span className="font-mono text-xs text-[#52637a] font-semibold">+</span>
          <div className="neu-raised rounded-2xl p-2.5 flex items-center gap-2">
            <LesilLogo className="w-8 h-8" />
            <span className="font-mono text-xs font-bold text-[#047857] pr-1">Lesil</span>
          </div>
        </div>

        <p className="text-xs font-mono text-[#52637a] tracking-wide mb-4">
          v11.0.0 · Zero-Python Native Suite · Dual-Language Studio · Self-Compiled 61.4 KB axilc.exe + 25.6 KB lesilc.exe (Material 3 UI · AVX2 SoA: 1.92× vs Rust, 1.46× vs C++)
        </p>

        <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-[#16202e] leading-[1.12] text-balance">
          Two self-hosting languages. One zero-dependency native stack.
        </h1>

        <p className="mt-5 text-[#52637a] text-base sm:text-lg max-w-3xl mx-auto leading-relaxed">
          <strong className="text-[#16202e]">Axil</strong> gives you bare-metal, keyword-free stream pipelines and direct machine-code emission.{' '}
          <strong className="text-[#047857]">Lesil</strong> layers zero-GC lexical regions, SoA <code className="font-mono text-sm text-[#16202e]">table&lt;T&gt;</code> SIMD fusion, and algebraic types straight onto Axil — targeting Linux W^X ELF64, Windows PE32+ (.exe &amp; .dll), Android 14–16 Bionic .so &amp; Java-free Dalvik DEX, and WASM with zero GCC, LLVM, NDK, or libc.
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
            Docs &amp; Spec
          </a>

          <a
            href={getPageHref('toolkit')}
            onClick={(e) => handleLinkClick(e, 'toolkit')}
            className="neu-btn px-6 py-2.5 rounded-xl font-medium text-sm cursor-pointer"
          >
            Download Compilers
          </a>
        </div>

        {/* Dual-Language Code Examples: Axil + Lesil */}
        <div className="mt-14 grid grid-cols-1 lg:grid-cols-2 gap-6 text-left">
          <div className="neu-raised rounded-2xl p-4 flex flex-col">
            <div className="flex items-center justify-between px-1 pb-2.5 text-xs font-mono text-[#52637a]">
              <span className="inline-flex items-center gap-1.5 font-semibold text-[#16202e]">
                <AxilLogo className="w-4 h-4" />
                main.axil
              </span>
              <span>Systems Layer · 68.6 KB axilc.exe</span>
            </div>
            <div className="neu-code-well rounded-xl p-4 sm:p-5 font-mono text-xs sm:text-[13px] leading-relaxed space-y-1.5 overflow-x-auto flex-1">
              <p className="text-slate-400 italic"># Keyword-free stream pipeline &amp; direct syscalls</p>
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
              <p className="text-slate-400 italic pt-1"># 256-bit AVX2 / 19 zero-mem reg slots</p>
              <p>
                <span className="text-slate-100">5</span>{' '}
                <span className="text-sky-400">&gt;</span>{' '}
                <span className="text-slate-100">n; 1 &gt; acc</span>
              </p>
              <p>
                <span className="text-slate-100">n</span>{' '}
                <span className="text-sky-400">| @ [</span>{' '}
                <span className="text-amber-300">&gt; 0</span>{' '}
                <span className="text-sky-400">:</span>{' '}
                <span className="text-slate-100">acc | * n &gt; acc | n | -- &gt; n</span>{' '}
                <span className="text-sky-400">]</span>
              </p>
            </div>
          </div>

          <div className="neu-raised rounded-2xl p-4 flex flex-col">
            <div className="flex items-center justify-between px-1 pb-2.5 text-xs font-mono text-[#52637a]">
              <span className="inline-flex items-center gap-1.5 font-semibold text-[#047857]">
                <LesilLogo className="w-4 h-4" />
                app.lesil
              </span>
              <span>Application Layer · 26.6 KB lesilc.exe</span>
            </div>
            <div className="neu-code-well rounded-xl p-4 sm:p-5 font-mono text-xs sm:text-[13px] leading-relaxed space-y-1 overflow-x-auto flex-1">
              <p className="text-slate-400 italic">// SoA table&lt;T&gt;, fused |&gt; pipeline &amp; lexical region</p>
              <p><span className="text-emerald-300">table</span> <span className="text-sky-300">Tx</span> &#123; amount: i64, settled: i64 &#125;</p>
              <p><span className="text-emerald-300">fn</span> <span className="text-sky-300">main</span>() &#123;</p>
              <p className="pl-3"><span className="text-emerald-300">let</span> k = <span className="text-amber-300">comptime</span> (2 ** 10)</p>
              <p className="pl-3">Tx.push(40, 1); Tx.push(50, 1)</p>
              <p className="pl-3"><span className="text-emerald-300">let</span> sum = Tx <span className="text-sky-400">|&gt;</span> where(t =&gt; t.settled == 1) <span className="text-sky-400">|&gt;</span> map(t =&gt; t.amount * 2) <span className="text-sky-400">|&gt;</span> sum()</p>
              <p className="pl-3">print(sum + k)</p>
              <p>&#125;</p>
            </div>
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
              11 GPRs + <code className="font-mono text-[#16202e]">XMM8–XMM15</code> 1-cycle spilling, single-pass GVN/comptime, 8× AVX2 + <code className="font-mono text-[#16202e]">prefetcht0</code>, 64-token leaf inlining, SPCDD, and native OS threads beat Rust <code className="font-mono text-[#16202e]">-O</code> across all 6 compute fronts in <strong className="text-[#16202e]">1.5–3.5 KB</strong> binaries.
            </p>
          </article>

          <article className="neu-raised rounded-2xl p-6 space-y-2">
            <h3 className="text-sm font-bold text-[#047857]">Lesil: Zero-GC Regions &amp; SoA Fusion</h3>
            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">
              Lexical <code className="font-mono text-[#16202e]">region</code> bump arenas with compile-time <code className="font-mono text-[#16202e]">RegionEscapeError</code>, columnar <code className="font-mono text-[#16202e]">table&lt;T&gt;</code> fused <code className="font-mono text-[#16202e]">|&gt;</code> pipelines, exhaustive <code className="font-mono text-[#16202e]">match</code>, <code className="font-mono text-[#16202e]">comptime</code>, <code className="font-mono text-[#16202e]">&lt;T&gt;</code> generics, <code className="font-mono text-[#16202e]">@target</code>, and 10 stdlib modules.
            </p>
          </article>

          <article className="neu-raised rounded-2xl p-6 space-y-2">
            <h3 className="text-sm font-bold text-[#16202e]">Dual Self-Hosting &amp; 9 Targets</h3>
            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">
              Both <code className="font-mono text-[#16202e]">axilc.axil</code> and <code className="font-mono text-[#16202e]">lesilc.lesil</code> pass bit-for-bit <code className="font-mono text-[#16202e]">stage2 == stage3</code> SHA-256 verification. Emit Linux W^X ELF64, Windows <code className="font-mono text-[#16202e]">.exe</code>/<code className="font-mono text-[#16202e]">.dll</code>, Android 14–16 <code className="font-mono text-[#16202e]">.so</code> + Java-free Dalvik DEX, and WASM — <strong className="text-[#16202e]">105/105 tests passing</strong>.
            </p>
          </article>
        </div>
      </section>

      {/* Head-to-Head Verified Benchmarks */}
      <section aria-labelledby="benchmarks-heading" className="px-4 sm:px-6 max-w-6xl mx-auto w-full pb-16">
        <div className="neu-raised rounded-2xl p-6 space-y-4">
          <div className="flex flex-col sm:flex-row sm:items-baseline justify-between gap-2">
            <h2 id="benchmarks-heading" className="text-sm font-bold text-[#16202e]">
              Verified Head-to-Head: Axil &amp; Lesil v11.0.0 vs. Rust 1.101.0 (<code className="font-mono text-xs">-O</code>) &amp; C++ GCC 16.2.0 (<code className="font-mono text-xs">-O3 -march=native</code>)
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
                  <th scope="col" className="py-2.5 px-4 font-semibold">Axil / Lesil v11.0.0</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold">Rust 1.101.0 -O</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold">C++ GCC 16.2 -O3</th>
                  <th scope="col" className="py-2.5 px-4 font-semibold text-right">Binary Size</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-300/40">
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">Compile Latency (Axil .exe)</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">7.22 ms (axilc.exe)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">282.38 ms (39.1× slower)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">238.79 ms (33.1× slower)</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">2.5 KB vs 5.08 MB / 59.7 KB</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">Compile Latency (Lesil .exe)</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">62.76 ms (lesilc build)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">282.38 ms (4.5× slower)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">238.79 ms (3.8× slower)</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">2.5 KB vs 5.08 MB / 59.7 KB</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">2B Arithmetic Series (O(1) SCEV)</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">9.55 ms (27.1× vs Rust · 53.9× vs C++)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">259.03 ms</td>
                  <td className="py-2.5 px-4 text-[#52637a]">515.18 ms</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">2,560 B vs 5.08 MB / 59.7 KB</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">128M-Row SoA Analytics (256-bit AVX2)</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">8.36 ms (6.02× vs Rust · 16.0× vs C++)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">50.35 ms</td>
                  <td className="py-2.5 px-4 text-[#52637a]">133.45 ms</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">2,560 B vs 5.08 MB / 59.7 KB</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">500M General Scalar LCG (O(log N) jump)</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">11.76 ms (11.3× vs Rust · 53.4× vs C++)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">133.06 ms</td>
                  <td className="py-2.5 px-4 text-[#52637a]">627.78 ms</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">2,560 B vs 5.08 MB / 59.7 KB</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">500M Scalar Xorshift64 (r12–r15 pinned)</td>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">825.60 ms (1.33× vs Rust · ~1.0× C++)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">1,094.73 ms</td>
                  <td className="py-2.5 px-4 text-[#52637a]">820.78 ms</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">2,560 B vs 5.08 MB / 59.7 KB</td>
                </tr>
                <tr>
                  <td className="py-2.5 px-4 text-[#047857] font-semibold">Standalone Compiler + Android APK</td>
                  <td className="py-2.5 px-4 text-[#16202e] font-semibold">axilc 69 KB · lesilc 28 KB · APK 34.5 KB</td>
                  <td className="py-2.5 px-4 text-[#52637a]">rustc + LLVM (~1 GB+)</td>
                  <td className="py-2.5 px-4 text-[#52637a]">GCC + binutils (~400 MB)</td>
                  <td className="py-2.5 px-4 text-right text-[#16202e]">0 Python · 0 Java · 0 Gradle</td>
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
            or download the{' '}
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
