import React from 'react';
import { ArrowRight } from 'lucide-react';
import { PageId } from '../components/Navbar';

interface HomePageProps {
  onNavigate: (page: PageId) => void;
}

export function HomePage({ onNavigate }: HomePageProps) {
  return (
    <div className="flex-1 flex flex-col">
      {/* Hero */}
      <section className="pt-16 pb-16 sm:pt-22 sm:pb-20 px-4 sm:px-6 max-w-4xl mx-auto text-center">
        <p className="text-xs font-mono text-[#52637a] tracking-wide mb-4">
          v1.2 · Linux x86-64 ELF64 · Zero Dependencies
        </p>

        <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-[#16202e] leading-[1.12] text-balance">
          Keyword-free stream code, compiled directly to native ELF.
        </h1>

        <p className="mt-5 text-[#52637a] text-base sm:text-lg max-w-2xl mx-auto leading-relaxed">
          Axil compiles left-to-right data pipelines straight into standalone Linux x86-64 executables using pure Python 3 — no GCC, no assembler, no linker, and no libc.
        </p>

        <div className="mt-9 flex flex-wrap items-center justify-center gap-3.5">
          <button
            type="button"
            onClick={() => onNavigate('studio')}
            className="neu-btn-primary px-6 py-2.5 rounded-xl font-semibold text-sm inline-flex items-center gap-2 cursor-pointer"
          >
            <span>Open Studio</span>
            <ArrowRight className="w-4 h-4" aria-hidden="true" />
          </button>

          <button
            type="button"
            onClick={() => onNavigate('docs')}
            className="neu-btn px-6 py-2.5 rounded-xl font-medium text-sm cursor-pointer"
          >
            Documentation
          </button>

          <button
            type="button"
            onClick={() => onNavigate('toolkit')}
            className="neu-btn px-6 py-2.5 rounded-xl font-medium text-sm cursor-pointer"
          >
            Download Compiler
          </button>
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
      <section className="px-4 sm:px-6 max-w-6xl mx-auto w-full pb-20">
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <div className="neu-raised rounded-2xl p-6 space-y-2">
            <h2 className="text-sm font-bold text-[#16202e]">Linear Stream Evaluation</h2>
            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">
              No keywords and no operator precedence tables. Values flow left-to-right through <code className="font-mono text-[#16202e]">|</code> into arithmetic, bitwise, branch, and loop operators.
            </p>
          </div>

          <div className="neu-raised rounded-2xl p-6 space-y-2">
            <h2 className="text-sm font-bold text-[#16202e]">Direct Kernel Syscalls</h2>
            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">
              Output (<code className="font-mono text-[#16202e]">$</code>) and exit (<code className="font-mono text-[#16202e]">!!</code>) emit raw <code className="font-mono text-[#16202e]">0F 05</code> Linux syscalls with an inlined machine-code integer formatter.
            </p>
          </div>

          <div className="neu-raised rounded-2xl p-6 space-y-2">
            <h2 className="text-sm font-bold text-[#16202e]">Standalone ELF64 Output</h2>
            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">
              <code className="font-mono text-[#16202e]">axilc.py</code> packs the 64-byte Ehdr and 56-byte Phdr directly at <code className="font-mono text-[#16202e]">0x400000</code> into executables starting around 212 bytes.
            </p>
          </div>
        </div>
      </section>
    </div>
  );
}
