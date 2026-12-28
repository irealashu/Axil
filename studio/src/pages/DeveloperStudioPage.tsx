import React, { useState, useEffect } from 'react';
import { AxilEditor } from '../components/AxilEditor';
import { Play, Trash2, Download, Copy, Check, Share2 } from 'lucide-react';
import { executeAxil, ExecutionResult } from '../utils/axilInterpreter';
import { isLesilSource, transpileLesilToAxil } from '../utils/lesilTranspiler';
import { buildStudioShareUrl } from '../utils/seo';

export interface PlaygroundPreset {
  id: string;
  name: string;
  filename: string;
  code: string;
  description: string;
}

export const PLAYGROUND_PRESETS: PlaygroundPreset[] = [
  {
    id: 'hello',
    name: '01_hello.axil',
    filename: '01_hello.axil',
    code: `"Hello, World from Axil!\\n" | $`,
    description: 'String literal dispatched to stdout via sys_write.'
  },
  {
    id: 'arithmetic',
    name: '02_arithmetic.axil',
    filename: '02_arithmetic.axil',
    code: `10 | + 20 | * 2 > total\ntotal | $`,
    description: 'Left-to-right arithmetic stored in [RBP - 8] and emitted.'
  },
  {
    id: 'branches',
    name: '03_branches.axil',
    filename: '03_branches.axil',
    code: `15 | ? [ < 18 : "Under 18\\n" | "Adult\\n" ] | $`,
    description: 'Conditional aperture comparing 15 against 18.'
  },
  {
    id: 'loop',
    name: '04_loop.axil',
    filename: '04_loop.axil',
    code: `5 > n\n1 > acc\nn | @ [ > 0 : acc | * n > acc | n | -- > n ]\nacc | $`,
    description: 'Loop aperture computing 5! = 120 using unary decrement.'
  },
  {
    id: 'modulo',
    name: '05_modulo.axil',
    filename: '05_modulo.axil',
    code: `17 | % 2 | ? [ == 0 : "Even\\n" | "Odd\\n" ] | $`,
    description: 'Parity check via signed remainder.'
  },
  {
    id: 'match',
    name: '06_match.axil',
    filename: '06_match.axil',
    code: `1 > status\nstatus | ? [\n  0 : "IDLE\\n"\n  1 : "RUNNING\\n"\n  _ : "UNKNOWN\\n"\n] | $`,
    description: 'Multi-branch pattern match table with wildcard fallback.'
  },
  {
    id: 'bitwise',
    name: '07_bitwise.axil',
    filename: '07_bitwise.axil',
    code: `# Hex, binary, shifts, bitwise ops & power\n0xFF | & 0b0000_1111 > low_nibble\n1 | << 8 > page_step\n2 | ** 10 > kb\n"nibble={low_nibble}, step={page_step}, 1KB={kb}\\n" | $`,
    description: 'Bitwise AND, shifts, power, and compile-time string interpolation.'
  },
  {
    id: 'interpolate',
    name: '08_exit_code.axil',
    filename: '08_exit_code.axil',
    code: `# Increment, interpolation & custom exit code\n41 | ++ > answer\n"Computed answer: {answer}\\n" | $\nanswer | !!`,
    description: 'Unary increment, string interpolation, and sys_exit(42).'
  },
  {
    id: 'lesil_app',
    name: '09_app.lesil',
    filename: '09_app.lesil',
    code: `// Live Lesil in Browser Studio -> lowered to Axil -> x86-64 ELF64\ntable Tx {\n    amount: i64\n    settled: i64\n}\nfn main() {\n    let k = comptime (2 ** 10)\n    Tx.push(40, 1)\n    Tx.push(25, 0)\n    Tx.push(50, 1)\n    let total = Tx |> where(t => t.settled == 1) |> map(t => t.amount * 2) |> sum()\n    print(total + k)\n}`,
    description: 'Live Lesil SoA table<T> + fused |> pipeline + comptime compiled to Axil in browser.'
  }
];

function runSafely(source: string, filename: string): ExecutionResult {
  try {
    const axilSource = isLesilSource(source) ? transpileLesilToAxil(source) : source;
    return executeAxil(axilSource, filename);
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : String(err);
    return {
      stdout: `Error: ${message}\n`,
      exitCode: 1,
      binaryBytes: 0,
      registers: {
        rax: '0x0000000000000000',
        rbx: '0x0000000000000000',
        rbp: '0x00007ffd5e39b400',
        rsp: '0x00007ffd5e39b200',
        rdi: '0x0000000000000001',
        rsi: '0x0000000000000000',
        rdx: '0x0000000000000000',
        rip: '0x0000000000400080',
        flags: 'IF | CF [Fault]'
      },
      stack: [],
      asm: [{ addr: '0x400080', instruction: '; compilation aborted', comment: message }],
      tokens: [],
      hexdump: '; No ELF binary emitted due to error.',
      strace: `axilc: error: ${message}\n+++ exited with 1 +++`,
      elf: {
        entryPoint: '0x0000000000400080',
        fileSize: 0,
        memSize: 0,
        codeBytes: 0,
        rodataBytes: 0
      }
    };
  }
}

export function DeveloperStudioPage({
  initialStudioCode,
  initialStudioTitle
}: {
  initialStudioCode?: string;
  initialStudioTitle?: string;
}) {
  const initialExt = initialStudioCode && isLesilSource(initialStudioCode) ? '.lesil' : '.axil';
  const initialFilename = initialStudioTitle
    ? `${initialStudioTitle.toLowerCase().replace(/[^a-z0-9]+/g, '_')}${initialExt}`
    : PLAYGROUND_PRESETS[0].filename;

  const [selectedPresetId, setSelectedPresetId] = useState<string>(initialStudioCode ? 'custom' : 'hello');
  const [activeFilename, setActiveFilename] = useState<string>(initialFilename);
  const [code, setCode] = useState<string>(initialStudioCode || PLAYGROUND_PRESETS[0].code);
  const [result, setResult] = useState<ExecutionResult>(() =>
    runSafely(initialStudioCode || PLAYGROUND_PRESETS[0].code, initialFilename)
  );
  const [isCompiling, setIsCompiling] = useState<boolean>(false);
  const [activeDockTab, setActiveDockTab] = useState<'asm' | 'tokens' | 'registers' | 'elf' | 'cli'>('asm');
  const [outputTab, setOutputTab] = useState<'stdout' | 'strace' | 'hexdump'>('stdout');
  const [executionTimeMs, setExecutionTimeMs] = useState<number>(0.24);
  const [copiedAsm, setCopiedAsm] = useState<boolean>(false);
  const [copiedShare, setCopiedShare] = useState<boolean>(false);

  useEffect(() => {
    if (initialStudioCode) {
      const ext = isLesilSource(initialStudioCode) ? '.lesil' : '.axil';
      const fname = initialStudioTitle
        ? `${initialStudioTitle.toLowerCase().replace(/[^a-z0-9]+/g, '_')}${ext}`
        : `example${ext}`;
      setSelectedPresetId('custom');
      setActiveFilename(fname);
      setCode(initialStudioCode);
      setResult(runSafely(initialStudioCode, fname));
    }
  }, [initialStudioCode, initialStudioTitle]);

  const handleSelectPreset = (preset: PlaygroundPreset) => {
    setSelectedPresetId(preset.id);
    setActiveFilename(preset.filename);
    setCode(preset.code);
    const start = performance.now();
    const res = runSafely(preset.code, preset.filename);
    setExecutionTimeMs(Math.max(0.08, Number((performance.now() - start).toFixed(2))));
    setResult(res);
  };

  const handleRun = () => {
    setIsCompiling(true);
    const start = performance.now();
    setTimeout(() => {
      const res = runSafely(code, activeFilename);
      setResult(res);
      setExecutionTimeMs(Math.max(0.08, Number((performance.now() - start).toFixed(2))));
      setIsCompiling(false);
    }, 50);
  };

  const handleClearOutput = () => {
    setResult((prev) => ({ ...prev, stdout: '' }));
  };

  const handleDownloadSource = () => {
    const blob = new Blob([code], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = activeFilename;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const handleCopyAsm = () => {
    const text = result.asm
      .map((l) => `${l.addr}  ${l.instruction}${l.comment ? `  ; ${l.comment}` : ''}`)
      .join('\n');
    navigator.clipboard.writeText(text);
    setCopiedAsm(true);
    setTimeout(() => setCopiedAsm(false), 1800);
  };

  const handleShareSnippet = () => {
    const shareUrl = buildStudioShareUrl(code);
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(shareUrl).catch(() => {});
    }
    window.history.replaceState(null, '', shareUrl);
    setCopiedShare(true);
    setTimeout(() => setCopiedShare(false), 2000);
  };

  return (
    <div className="py-8 px-4 sm:px-6 max-w-6xl mx-auto w-full flex flex-col gap-6">
      {/* Header & Presets */}
      <div className="flex flex-col gap-3">
        <div className="flex items-baseline justify-between gap-4">
          <h1 className="text-xl font-bold tracking-tight text-[#16202e]">Axil &amp; Lesil Studio</h1>
          <span className="text-xs font-mono text-[#52637a]">axilc + lesilc 5.3.0</span>
        </div>

        <div className="flex items-center flex-wrap gap-2">
          {PLAYGROUND_PRESETS.map((preset) => {
            const active = selectedPresetId === preset.id;
            return (
              <button
                key={preset.id}
                type="button"
                onClick={() => handleSelectPreset(preset)}
                className={`px-3 py-1.5 rounded-xl text-xs font-mono transition cursor-pointer ${
                  active
                    ? 'neu-inset-sm text-[#0369a1] font-semibold'
                    : 'neu-btn'
                }`}
              >
                {preset.filename}
              </button>
            );
          })}
        </div>
      </div>

      {/* Main Split Workspace */}
      <div className="neu-raised rounded-2xl p-4 sm:p-5 flex flex-col gap-5">
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5 min-h-[420px]">
          {/* Editor */}
          <div className="flex flex-col gap-2.5">
            <div className="flex items-center justify-between px-1 font-mono text-xs gap-2">
              <span className="font-semibold text-[#16202e] truncate">{activeFilename}</span>
              <div className="flex items-center gap-2 shrink-0">
                <button
                  type="button"
                  onClick={handleShareSnippet}
                  title="Copy shareable link to this snippet"
                  className="neu-btn px-2.5 py-1.5 rounded-xl text-xs flex items-center gap-1.5 cursor-pointer"
                >
                  {copiedShare ? (
                    <Check className="w-3.5 h-3.5 text-[#0369a1]" aria-hidden="true" />
                  ) : (
                    <Share2 className="w-3.5 h-3.5" aria-hidden="true" />
                  )}
                  <span className="hidden sm:inline">{copiedShare ? 'Copied' : 'Share'}</span>
                </button>
                <button
                  type="button"
                  onClick={handleDownloadSource}
                  title="Download .axil file"
                  className="neu-btn px-2.5 py-1.5 rounded-xl text-xs flex items-center gap-1.5 cursor-pointer"
                >
                  <Download className="w-3.5 h-3.5" aria-hidden="true" />
                  <span className="hidden sm:inline">Save</span>
                </button>
                <button
                  type="button"
                  onClick={handleRun}
                  disabled={isCompiling}
                  title="Run (Ctrl+Enter)"
                  className="neu-btn-primary px-4 py-1.5 rounded-xl font-semibold text-xs flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                >
                  <Play className="w-3 h-3 fill-current" aria-hidden="true" />
                  <span>{isCompiling ? 'Running' : 'Run'}</span>
                </button>
              </div>
            </div>

            <div className="neu-code-well rounded-xl overflow-hidden flex-1 flex flex-col min-h-[360px]">
              <AxilEditor
                value={code}
                onChange={(newCode) => setCode(newCode)}
                onRun={handleRun}
                filename={activeFilename}
                placeholder="Type Axil stream expression..."
              />
            </div>
          </div>

          {/* Output */}
          <div className="flex flex-col gap-2.5 font-mono text-xs">
            <div className="flex items-center justify-between px-1 select-none">
              <span className="font-semibold text-[#16202e]">Output</span>
              <div role="tablist" aria-label="Output view" className="neu-inset-sm p-1 rounded-xl flex items-center gap-1 text-[11px]">
                {(['stdout', 'strace', 'hexdump'] as const).map((tab) => (
                  <button
                    key={tab}
                    type="button"
                    role="tab"
                    id={`output-tab-${tab}`}
                    aria-selected={outputTab === tab}
                    onClick={() => setOutputTab(tab)}
                    className={`px-3 py-1 rounded-lg transition cursor-pointer ${
                      outputTab === tab ? 'font-semibold' : 'text-[#52637a] hover:text-[#16202e]'
                    }`}
                  >
                    {tab === 'hexdump' ? 'hex' : tab}
                  </button>
                ))}
              </div>
            </div>

            <div
              role="tabpanel"
              aria-labelledby={`output-tab-${outputTab}`}
              className="neu-code-well rounded-xl p-4 flex-1 flex flex-col justify-between overflow-y-auto no-scrollbar min-h-[360px]"
            >
              {outputTab === 'stdout' && (
                <div className="space-y-3">
                  <div className="flex items-center justify-between text-slate-400 text-[11px] pb-2 border-b border-slate-700/50">
                    <span>$ ./bin/{activeFilename.replace(/\.axil$/, '')}</span>
                    <span>{executionTimeMs} ms · {result.binaryBytes} B</span>
                  </div>
                  <div
                    className={`whitespace-pre-wrap text-sm leading-relaxed ${
                      result.stdout.startsWith('Error:') ? 'text-rose-300' : 'text-emerald-300'
                    }`}
                  >
                    {result.stdout || '(No output)'}
                  </div>
                </div>
              )}

              {outputTab === 'strace' && (
                <pre className="text-slate-200 whitespace-pre leading-relaxed text-xs overflow-x-auto">
                  {result.strace}
                </pre>
              )}

              {outputTab === 'hexdump' && (
                <pre className="text-slate-200 whitespace-pre leading-relaxed text-[11px] tracking-tight overflow-x-auto">
                  {result.hexdump}
                </pre>
              )}

              <div className="pt-3 mt-4 border-t border-slate-700/50 flex items-center justify-between text-[11px] text-slate-400 select-none">
                <span className={result.stdout.startsWith('Error:') ? 'text-rose-400' : 'text-emerald-400'}>
                  exit {result.exitCode}
                </span>
                <button
                  type="button"
                  onClick={handleClearOutput}
                  className="hover:text-slate-200 flex items-center gap-1 cursor-pointer transition"
                >
                  <Trash2 className="w-3 h-3" aria-hidden="true" />
                  <span>Clear</span>
                </button>
              </div>
            </div>
          </div>
        </div>

        {/* Inspection Dock */}
        <div className="pt-2 border-t border-slate-300/50 flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div role="tablist" aria-label="Inspection dock" className="flex items-center flex-wrap gap-1.5">
              {[
                { id: 'asm', label: 'Disassembly' },
                { id: 'tokens', label: `Tokens (${result.tokens.length})` },
                { id: 'registers', label: 'Registers' },
                { id: 'elf', label: 'ELF64' },
                { id: 'cli', label: 'CLI' }
              ].map((tab) => {
                const selected = activeDockTab === tab.id;
                return (
                  <button
                    key={tab.id}
                    type="button"
                    role="tab"
                    id={`dock-tab-${tab.id}`}
                    aria-selected={selected}
                    onClick={() => setActiveDockTab(tab.id as typeof activeDockTab)}
                    className={`px-3 py-1.5 text-xs font-mono rounded-xl transition cursor-pointer ${
                      selected ? 'font-semibold' : 'text-[#52637a] hover:text-[#16202e]'
                    }`}
                  >
                    {tab.label}
                  </button>
                );
              })}
            </div>

            {activeDockTab === 'asm' && (
              <button
                type="button"
                onClick={handleCopyAsm}
                className="neu-btn px-3 py-1.5 rounded-xl text-[11px] font-mono flex items-center gap-1.5 cursor-pointer"
              >
                {copiedAsm ? <Check className="w-3 h-3" aria-hidden="true" /> : <Copy className="w-3 h-3" aria-hidden="true" />}
                <span>{copiedAsm ? 'Copied' : 'Copy ASM'}</span>
              </button>
            )}
          </div>

          <div
            role="tabpanel"
            aria-labelledby={`dock-tab-${activeDockTab}`}
            className="font-mono text-xs max-h-56 overflow-y-auto"
          >
            {activeDockTab === 'asm' && (
              <div className="neu-code-well rounded-xl p-3.5 space-y-1 text-slate-200">
                {result.asm.map((line, i) => (
                  <div key={i} className="flex flex-wrap items-baseline gap-x-3">
                    <span className="text-sky-400 shrink-0">{line.addr}</span>
                    <span className="text-slate-100">{line.instruction}</span>
                    {line.comment && <span className="text-slate-400 italic">; {line.comment}</span>}
                  </div>
                ))}
              </div>
            )}

            {activeDockTab === 'tokens' && (
              <div className="flex flex-wrap gap-2 py-1">
                {result.tokens.length > 0 ? (
                  result.tokens.map((tok, i) => (
                    <span key={i} className="neu-inset-sm px-2.5 py-1 rounded-lg text-[11px] inline-flex items-center gap-1.5">
                      <span className="text-[#0369a1] font-semibold">{tok.type}</span>
                      <span className="text-[#16202e]">{tok.val}</span>
                      <span className="text-[#52637a] text-[10px]">{tok.line}:{tok.col}</span>
                    </span>
                  ))
                ) : (
                  <span className="text-[#52637a]">No tokens.</span>
                )}
              </div>
            )}

            {activeDockTab === 'registers' && (
              <div className="space-y-3">
                <div className="grid grid-cols-2 sm:grid-cols-4 gap-3">
                  {[
                    { name: 'RAX', val: result.registers.rax },
                    { name: 'RBX', val: result.registers.rbx },
                    { name: 'RBP', val: result.registers.rbp },
                    { name: 'RSP', val: result.registers.rsp }
                  ].map((reg) => (
                    <div key={reg.name} className="neu-inset-sm p-3 rounded-xl">
                      <div className="text-[#52637a] text-[10px] uppercase font-semibold">{reg.name}</div>
                      <div className="text-[#16202e] font-semibold truncate text-xs mt-1">{reg.val}</div>
                    </div>
                  ))}
                </div>

                {result.stack.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                    {result.stack.map((item, idx) => (
                      <div key={idx} className="neu-inset-sm px-3 py-2 rounded-xl flex items-center justify-between gap-2">
                        <span className="text-[#0369a1] font-semibold">{item.name}</span>
                        <span className="text-[#52637a]">{item.offset}</span>
                        <span className="text-[#16202e]">{item.val}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            )}

            {activeDockTab === 'elf' && (
              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div className="neu-inset-sm rounded-xl p-3.5 space-y-1">
                  <div className="text-[#16202e] font-semibold pb-1">Elf64_Ehdr (64 B)</div>
                  <div className="flex justify-between"><span className="text-[#52637a]">e_ident</span><span>\x7fELF (64-bit SysV)</span></div>
                  <div className="flex justify-between"><span className="text-[#52637a]">e_type</span><span>ET_EXEC (0x0002)</span></div>
                  <div className="flex justify-between"><span className="text-[#52637a]">e_entry</span><span>{result.elf.entryPoint}</span></div>
                </div>
                <div className="neu-inset-sm rounded-xl p-3.5 space-y-1">
                  <div className="text-[#16202e] font-semibold pb-1">Elf64_Phdr (56 B)</div>
                  <div className="flex justify-between"><span className="text-[#52637a]">p_type / flags</span><span>PT_LOAD · W^X (R-X / RW-)</span></div>
                  <div className="flex justify-between"><span className="text-[#52637a]">p_filesz</span><span>{result.elf.fileSize} B (.text {result.elf.codeBytes} B)</span></div>
                  <div className="flex justify-between"><span className="text-[#52637a]">p_memsz</span><span>0x{result.elf.memSize.toString(16)}</span></div>
                </div>
              </div>
            )}

            {activeDockTab === 'cli' && (
              <div className="neu-inset-sm rounded-xl p-3.5 space-y-2 text-[#334155]">
                <div className="text-[#047857] font-semibold">./lesil-lang/bin/lesilc.exe build &lt;app.lesil&gt; -o &lt;app.exe&gt; <span className="text-[#52637a] font-normal">(26.6 KB · zero Python)</span></div>
                <div className="text-[#16202e] font-semibold">./axil-lang/bin/axilc.exe &lt;source.axil&gt; -o &lt;out.exe|.dll|.so&gt; <span className="text-[#52637a] font-normal">(68.6 KB · zero Python)</span></div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-[11px]">
                  <div><span className="text-[#0369a1] font-semibold">-o &lt;binary&gt;</span> — output executable / .dll / .so / .dex</div>
                  <div><span className="text-[#0369a1] font-semibold">--target &lt;t&gt;</span> — Linux ELF64, Win64, Android .so/.dex, WASM</div>
                  <div><span className="text-[#0369a1] font-semibold">--android-pkg</span> — automatic Java_* JNI trampolines</div>
                  <div><span className="text-[#0369a1] font-semibold">--safe / --strict</span> — zero-cost bounds + borrow/UAF/div0</div>
                  <div><span className="text-[#0369a1] font-semibold">--pgo-gen / --pgo-use</span> — profile-guided branch layout</div>
                  <div><span className="text-[#0369a1] font-semibold">-v, --version</span> — print compiler version (5.3.0)</div>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
