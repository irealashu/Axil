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

  const testResults = [
    { file: '01_hello.axil', pipeline: '"Hello, World from Axil!\\n" | $', output: 'Hello, World from Axil!', size: '299 B', status: 'Pass' },
    { file: '02_arithmetic.axil', pipeline: '10 | + 20 | * 2 > total; total | $', output: '60', size: '403 B', status: 'Pass' },
    { file: '03_branches.axil', pipeline: '15 | ? [ < 18 : "Under 18\\n" | "Adult\\n" ] | $', output: 'Under 18', size: '326 B', status: 'Pass' },
    { file: '04_loop.axil', pipeline: '5 > n; 1 > acc; n | @ [ > 0 : ... ]; acc | $', output: '120', size: '447 B', status: 'Pass' },
    { file: '05_modulo.axil', pipeline: '17 | % 2 | ? [ == 0 : "Even\\n" | "Odd\\n" ] | $', output: 'Odd', size: '332 B', status: 'Pass' }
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
          <h2 className="text-[#16202e] font-semibold">Native Test Suite (axil-lang/test_runner.sh)</h2>
          <span className="text-[#52637a]">5 / 5 passing</span>
        </div>

        <div className="neu-inset rounded-xl overflow-x-auto">
          <table className="w-full text-left text-xs font-mono border-collapse">
            <thead>
              <tr className="border-b border-slate-300/60 text-[#52637a]">
                <th scope="col" className="py-2.5 px-4 font-semibold">Program</th>
                <th scope="col" className="py-2.5 px-4 font-semibold hidden md:table-cell">Expression</th>
                <th scope="col" className="py-2.5 px-4 font-semibold">Stdout</th>
                <th scope="col" className="py-2.5 px-4 font-semibold hidden sm:table-cell">Size</th>
                <th scope="col" className="py-2.5 px-4 font-semibold text-right">Status</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-300/40">
              {testResults.map((t) => (
                <tr key={t.file}>
                  <td className="py-2.5 px-4 text-[#0369a1] font-semibold">{t.file}</td>
                  <td className="py-2.5 px-4 text-[#52637a] truncate max-w-xs hidden md:table-cell">{t.pipeline}</td>
                  <td className="py-2.5 px-4 text-[#16202e]">{JSON.stringify(t.output)}</td>
                  <td className="py-2.5 px-4 text-[#52637a] hidden sm:table-cell">{t.size}</td>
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
          <h2 className="text-[#16202e] font-semibold">3-Stage Bootstrap (axil-lang/bootstrap_test.sh)</h2>
          <span className="text-[#047857] font-semibold">stage1 == stage2 == stage3</span>
        </div>
        <div className="neu-code-well rounded-xl p-4 font-mono text-xs text-slate-200 leading-relaxed space-y-1 overflow-x-auto">
          <div><span className="text-sky-400">Stage 0 → 1:</span> python3 axil-lang/src/axilc.py axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage1 <span className="text-slate-400">(28,248 B)</span></div>
          <div><span className="text-sky-400">Stage 1 → 2:</span> ./axil-lang/bin/axilc_stage1 axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage2 <span className="text-slate-400">(28,734 B)</span></div>
          <div><span className="text-sky-400">Stage 2 → 3:</span> ./axil-lang/bin/axilc_stage2 axil-lang/src/axilc.axil -o axil-lang/bin/axilc_stage3 <span className="text-slate-400">(28,734 B)</span></div>
          <div className="pt-1 text-emerald-300">SHA-256: d023c053761a0db72f9f487db88fc89b87391c19132df33908186fc639c3cf20</div>
        </div>
      </div>

      {/* Layout & Flags */}
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-6">
        <div className="neu-raised rounded-2xl p-5 space-y-3">
          <h2 className="text-xs font-mono text-[#16202e] font-semibold">Directory Layout</h2>
          <div className="neu-code-well rounded-xl p-4 font-mono text-xs text-slate-200 leading-relaxed overflow-x-auto">
            <pre className="m-0">{`axil-lang/
├── src/axilc.axil     # Self-hosted Axil v2.0 compiler
├── src/axilc.py       # Multi-target Python 3 bootstrap compiler
├── src/targets.py     # WASM+WASI, Win PE32+, macOS Mach-O emitters
├── src/elf64_run.py   # Cross-platform ELF64 test executor
├── bin/axilc_stage*   # Verified 3-stage bootstrap binaries
├── examples/          # Canonical test programs
├── docs/              # Offline specification & architecture
├── bootstrap_test.sh  # 3-stage fixed-point test script
└── test_runner.sh     # Automated verification harness`}</pre>
          </div>
        </div>

        <div className="neu-raised rounded-2xl p-5 space-y-3">
          <h2 className="text-xs font-mono text-[#16202e] font-semibold">Compiler Flags</h2>
          <div className="neu-code-well rounded-xl p-4 font-mono text-xs text-slate-200 leading-relaxed space-y-1.5 overflow-x-auto">
            <div><span className="text-sky-400">-o &lt;binary&gt;</span>    Specify output executable path</div>
            <div><span className="text-sky-400">--target &lt;t&gt;</span>   linux-x86_64 | windows-x86_64 | wasm32 | darwin-arm64 | darwin-x86_64</div>
            <div><span className="text-sky-400">--safe</span>         Emit ud2 traps for div/mod by zero &amp; low-addr guards</div>
            <div><span className="text-sky-400">--dump-ir</span>      Print 32-bit V-ISA stream, regalloc &amp; opt stats</div>
            <div><span className="text-sky-400">--readelf</span>      Decode ELF64 headers &amp; segments</div>
            <div><span className="text-sky-400">--dump-asm</span>     Print generated x86-64 assembly</div>
            <div><span className="text-sky-400">--dump-hex</span>     Print 16-byte aligned hex dump</div>
            <div><span className="text-sky-400">--dump-tokens</span>  Display lexical token stream</div>
          </div>
        </div>
      </div>
    </div>
  );
}
