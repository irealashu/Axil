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
      'Axil is an original, keyword-free, stream-directional programming language where values flow left-to-right through pipe operators (|) into arithmetic, bitwise, conditional (?), loop (@), and output ($) stages without operator precedence tables.'
  },
  {
    question: 'How does Axil compile native Linux binaries without GCC or a linker?',
    answer:
      'The pure Python 3 compiler (axilc.py) lexes, parses, and encodes x86-64 machine instructions directly into bytes, then packs a 64-byte Elf64_Ehdr and 56-byte Elf64_Phdr at virtual address 0x400000 with direct 0F 05 Linux kernel syscalls.'
  },
  {
    question: 'What platforms and CPU architectures does Axil support?',
    answer:
      'Compiled Axil executables run natively on Linux x86-64 and Windows WSL2 without libc or dynamic linkers. You can also run, disassemble, and inspect Axil programs on any operating system inside the browser-based Axil Studio.'
  },
  {
    question: 'Can I run and share Axil code in the browser?',
    answer:
      'Yes. Axil Studio runs directly in the browser with live stdout, strace, ELF64 hexdump, x86-64 disassembly, register state, and one-click shareable links so anyone can open and execute your snippet immediately.'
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
          v2.0 · Multi-Target · Self-Hosting · ELF64 · PE32+ · WASM · Mach-O
        </p>

        <h1 className="text-4xl sm:text-5xl font-bold tracking-tight text-[#16202e] leading-[1.12] text-balance">
          Self-hosting stream code, compiled directly to native binaries.
        </h1>

        <p className="mt-5 text-[#52637a] text-base sm:text-lg max-w-2xl mx-auto leading-relaxed">
          Axil compiles keyword-free, left-to-right data pipelines straight into standalone Linux ELF64, Windows PE32+, macOS Mach-O, and WebAssembly+WASI binaries — no GCC, no assembler, no linker, and no libc.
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
      <section aria-labelledby="core-properties-heading" className="px-4 sm:px-6 max-w-6xl mx-auto w-full pb-16">
        <h2 id="core-properties-heading" className="sr-only">Core Compiler Properties</h2>
        <div className="grid grid-cols-1 md:grid-cols-3 gap-6">
          <article className="neu-raised rounded-2xl p-6 space-y-2">
            <h3 className="text-sm font-bold text-[#16202e]">Linear Stream Evaluation</h3>
            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">
              No keywords and no operator precedence tables. Values flow left-to-right through <code className="font-mono text-[#16202e]">|</code> into arithmetic, bitwise, branch, and loop operators.
            </p>
          </article>

          <article className="neu-raised rounded-2xl p-6 space-y-2">
            <h3 className="text-sm font-bold text-[#16202e]">Direct Kernel Syscalls</h3>
            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">
              Output (<code className="font-mono text-[#16202e]">$</code>), error (<code className="font-mono text-[#16202e]">!$</code>), exit (<code className="font-mono text-[#16202e]">!!</code>), and raw syscalls (<code className="font-mono text-[#16202e]">$$</code>) emit direct <code className="font-mono text-[#16202e]">0F 05</code> Linux syscalls.
            </p>
          </article>

          <article className="neu-raised rounded-2xl p-6 space-y-2">
            <h3 className="text-sm font-bold text-[#16202e]">Self-Hosting ELF64 Compiler</h3>
            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed">
              <code className="font-mono text-[#16202e]">axilc.axil</code> compiles itself into a 28,317-byte binary with optimizing x86-64 codegen, O(1) hash tables, and a verified 3-stage bootstrap fixed point.
            </p>
          </article>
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
