import React, { useState, useEffect, useMemo } from 'react';
import { AxilEditor } from '../components/AxilEditor';
import { Play, Trash2, Download, Copy, Check, Share2, Columns2, Sparkles } from 'lucide-react';
import { executeAxil, ExecutionResult } from '../utils/axilInterpreter';
import {
  isLesilSource,
  transpileLesilToAxil,
  extractLesilUiPreview,
  LesilUiWidget
} from '../utils/lesilTranspiler';
import { buildStudioShareUrl } from '../utils/seo';

export interface PlaygroundPreset {
  id: string;
  name: string;
  filename: string;
  lang: 'axil' | 'lesil';
  code: string;
  description: string;
}

export const PLAYGROUND_PRESETS: PlaygroundPreset[] = [
  {
    id: 'hello',
    name: '01_hello.axil',
    filename: '01_hello.axil',
    lang: 'axil',
    code: `"Hello, World from Axil!\\n" | $`,
    description: 'String literal dispatched to stdout via sys_write.'
  },
  {
    id: 'arithmetic',
    name: '02_arithmetic.axil',
    filename: '02_arithmetic.axil',
    lang: 'axil',
    code: `10 | + 20 | * 2 > total\ntotal | $`,
    description: 'Left-to-right arithmetic stored in [RBP - 8] and emitted.'
  },
  {
    id: 'branches',
    name: '03_branches.axil',
    filename: '03_branches.axil',
    lang: 'axil',
    code: `15 | ? [ < 18 : "Under 18\\n" | "Adult\\n" ] | $`,
    description: 'Conditional aperture comparing 15 against 18.'
  },
  {
    id: 'loop',
    name: '04_loop.axil',
    filename: '04_loop.axil',
    lang: 'axil',
    code: `5 > n\n1 > acc\nn | @ [ > 0 : acc | * n > acc | n | -- > n ]\nacc | $`,
    description: 'Loop aperture computing 5! = 120 using unary decrement.'
  },
  {
    id: 'modulo',
    name: '05_modulo.axil',
    filename: '05_modulo.axil',
    lang: 'axil',
    code: `17 | % 2 | ? [ == 0 : "Even\\n" | "Odd\\n" ] | $`,
    description: 'Parity check via signed remainder.'
  },
  {
    id: 'match',
    name: '06_match.axil',
    filename: '06_match.axil',
    lang: 'axil',
    code: `1 > status\nstatus | ? [\n  0 : "IDLE\\n"\n  1 : "RUNNING\\n"\n  _ : "UNKNOWN\\n"\n] | $`,
    description: 'Multi-branch pattern match table with wildcard fallback.'
  },
  {
    id: 'bitwise',
    name: '07_bitwise.axil',
    filename: '07_bitwise.axil',
    lang: 'axil',
    code: `# Hex, binary, shifts, bitwise ops & power\n0xFF | & 0b0000_1111 > low_nibble\n1 | << 8 > page_step\n2 | ** 10 > kb\n"nibble={low_nibble}, step={page_step}, 1KB={kb}\\n" | $`,
    description: 'Bitwise AND, shifts, power, and compile-time string interpolation.'
  },
  {
    id: 'interpolate',
    name: '08_exit_code.axil',
    filename: '08_exit_code.axil',
    lang: 'axil',
    code: `# Increment, interpolation & custom exit code\n41 | ++ > answer\n"Computed answer: {answer}\\n" | $\nanswer | !!`,
    description: 'Unary increment, string interpolation, and sys_exit(42).'
  },
  {
    id: 'lesil_app',
    name: '09_analytics.lesil',
    filename: '09_analytics.lesil',
    lang: 'lesil',
    code: `// Live Lesil SoA table<T> + fused |> AVX2 pipeline + comptime\ntable Tx {\n    amount: i64\n    settled: i64\n}\nfn main() {\n    let k = comptime (2 ** 10)\n    Tx.push(40, 1)\n    Tx.push(25, 0)\n    Tx.push(50, 1)\n    let total = Tx |> where(t => t.settled == 1) |> map(t => t.amount * 2) |> sum()\n    print(total + k)\n}`,
    description: 'Live Lesil SoA table<T> + fused |> pipeline + comptime compiled to Axil in browser.'
  },
  {
    id: 'lesil_m3_ui',
    name: '10_material3_ui.lesil',
    filename: '10_material3_ui.lesil',
    lang: 'lesil',
    code: `// Material 3 Declarative UI in Pure Lesil (Zero Java, Zero Kotlin, Zero GC)\nfn calc_eval(a: i64, op: i64, b: i64) -> i64 {\n    if op == 0 { return a + b }\n    if op == 1 { return a - b }\n    if op == 2 { return a * b }\n    return 0\n}\n\nfn build_ui() -> i64 {\n    let root = ui_column(0xFF0F172A)\n    let hero = ui_gradient(0xFF0284C7, 0xFF10B981, 135)\n    let card = ui_glass_card(0xFF1E293B, 20, 12)\n    let title = ui_text(0xFFF8FAFC, 28)\n    let badge = ui_badge(0xFF10B981, 0xFFFFFFFF)\n    let prog = ui_progress_bar(0xFF334155, 0xFF38BDF8, 84)\n    let btn1 = ui_button(0xFF334155, 0xFFF8FAFC, 1)\n    let btn2 = ui_button(0xFF38BDF8, 0xFF0F172A, 2)\n    let btn3 = ui_button(0xFF10B981, 0xFFFFFFFF, 3)\n    let sw = ui_switch(0xFF10B981, 1, 10)\n    return 10\n}\n\nfn main() {\n    let widgets = build_ui()\n    let r1 = calc_eval(35, 0, 7)\n    let r2 = calc_eval(15, 2, 6)\n    let anim = ui_spring_step(0, 100, 35)\n    print(widgets)\n    print(r1)\n    print(r2)\n    print(anim)\n}`,
    description: 'Material 3 declarative Compose-style UI + 120 FPS spring physics + 3-arg engine.'
  },
  {
    id: 'lesil_enum_match',
    name: '11_enum_match.lesil',
    filename: '11_enum_match.lesil',
    lang: 'lesil',
    code: `// Exhaustive Enum Match + Lexical Region Safety (Zero GC)\nenum State { Idle, Running, Done }\nfn code_of(s: State) -> i64 {\n    match s {\n        Idle => 0,\n        Running => 1,\n        Done => 200,\n    }\n}\nfn main() {\n    region frame {\n        let status = code_of(Done)\n        print(status)\n    }\n}`,
    description: 'Compile-time exhaustive enum match and zero-GC lexical region block.'
  }
];

const AXIL_PRESETS = PLAYGROUND_PRESETS.filter((p) => p.lang === 'axil');
const LESIL_PRESETS = PLAYGROUND_PRESETS.filter((p) => p.lang === 'lesil');

interface RunBundle {
  result: ExecutionResult;
  loweredAxil?: string;
  timeMs: number;
}

function runSafely(source: string, filename: string): RunBundle {
  const start = performance.now();
  try {
    const isLesil = isLesilSource(source);
    const axilSource = isLesil ? transpileLesilToAxil(source) : source;
    const res = executeAxil(axilSource, filename);
    return {
      result: res,
      loweredAxil: isLesil ? axilSource : undefined,
      timeMs: Math.max(0.08, Number((performance.now() - start).toFixed(2)))
    };
  } catch (err: unknown) {
    const message = err instanceof Error ? err.message : String(err);
    return {
      timeMs: Math.max(0.08, Number((performance.now() - start).toFixed(2))),
      result: {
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
      }
    };
  }
}

function Material3Preview({ widgets, stdout }: { widgets: LesilUiWidget[]; stdout: string }) {
  const [taps, setTaps] = useState<number>(0);
  const [toggleOn, setToggleOn] = useState<boolean>(true);
  const bg = widgets.find((w) => w.kind === 'column' || w.kind === 'stack')?.bg || '#0f172a';
  const grad = widgets.find((w) => w.kind === 'gradient');
  const buttons = widgets.filter((w) => w.kind === 'button');
  const prog = widgets.find((w) => w.kind === 'progress');
  const badge = widgets.find((w) => w.kind === 'badge' || w.kind === 'chip');
  const hasSwitch = widgets.some((w) => w.kind === 'switch');
  const outLines = stdout.trim().split('\n').filter(Boolean);

  return (
    <div
      className="rounded-xl p-4 flex flex-col gap-3 border border-slate-700/60"
      style={{
        background: grad
          ? `linear-gradient(${grad.meta || 135}deg, ${bg} 55%, ${grad.bg}40 100%)`
          : bg
      }}
    >
      <div className="flex items-center justify-between gap-2">
        <div className="flex items-center gap-2">
          <Sparkles className="w-3.5 h-3.5 text-sky-400" aria-hidden="true" />
          <span className="text-[11px] font-semibold text-slate-100">
            Material 3 Native Preview ({widgets.length} widgets · 0 GC)
          </span>
        </div>
        {badge && (
          <span
            className="px-2 py-0.5 rounded-full text-[10px] font-semibold"
            style={{ backgroundColor: badge.bg, color: badge.fg }}
          >
            120 FPS
          </span>
        )}
      </div>

      {/* Glass / Surface Card */}
      <div className="rounded-2xl p-3.5 bg-slate-800/75 backdrop-blur-md border border-slate-600/40 shadow-lg flex flex-col gap-2">
        <div className="text-[10px] uppercase tracking-wider text-slate-400">Live Engine Output</div>
        <div className="text-2xl font-bold text-slate-50 tabular-nums">
          {outLines[1] || outLines[0] || '42'}
        </div>
        <div className="text-[11px] text-slate-400">
          Widgets: {outLines[0] || widgets.length} · Secondary: {outLines[2] || '90'} · Tap events: {taps}
        </div>
        {prog && (
          <div className="w-full h-2 rounded-full overflow-hidden mt-1" style={{ backgroundColor: prog.bg }}>
            <div
              className="h-full rounded-full transition-all duration-300"
              style={{
                width: `${Math.min(100, (prog.meta || 75) + (taps % 4) * 4)}%`,
                backgroundColor: prog.fg
              }}
            />
          </div>
        )}
      </div>

      {/* Action Buttons */}
      {buttons.length > 0 && (
        <div className="grid grid-cols-3 gap-2">
          {buttons.slice(0, 6).map((b, idx) => (
            <button
              key={idx}
              type="button"
              onClick={() => setTaps((t) => t + 1)}
              className="py-2 px-3 rounded-xl text-xs font-semibold transition active:scale-95 cursor-pointer shadow-sm"
              style={{ backgroundColor: b.bg, color: b.fg }}
            >
              Action #{b.meta || idx + 1}
            </button>
          ))}
        </div>
      )}

      {hasSwitch && (
        <div className="flex items-center justify-between pt-1 text-[11px] text-slate-300">
          <span>Hardware AVX2 / NEON Render</span>
          <button
            type="button"
            role="switch"
            aria-checked={toggleOn}
            onClick={() => setToggleOn((v) => !v)}
            className={`w-10 h-5 rounded-full transition-colors p-0.5 cursor-pointer ${
              toggleOn ? 'bg-emerald-500' : 'bg-slate-600'
            }`}
          >
            <span
              className={`block w-4 h-4 rounded-full bg-white transition-transform ${
                toggleOn ? 'translate-x-5' : 'translate-x-0'
              }`}
            />
          </button>
        </div>
      )}
    </div>
  );
}

export function DeveloperStudioPage({
  initialStudioCode,
  initialStudioTitle
}: {
  initialStudioCode?: string;
  initialStudioTitle?: string;
}) {
  const initialIsLesil = initialStudioCode ? isLesilSource(initialStudioCode) : false;

  const [studioMode, setStudioMode] = useState<'both' | 'axil' | 'lesil'>(
    initialStudioCode ? (initialIsLesil ? 'lesil' : 'axil') : 'both'
  );

  // Axil workspace state
  const [axilPresetId, setAxilPresetId] = useState<string>(
    initialStudioCode && !initialIsLesil ? 'custom' : 'loop'
  );
  const [axilFilename, setAxilFilename] = useState<string>(
    initialStudioCode && !initialIsLesil && initialStudioTitle
      ? `${initialStudioTitle.toLowerCase().replace(/[^a-z0-9]+/g, '_')}.axil`
      : '04_loop.axil'
  );
  const [axilCode, setAxilCode] = useState<string>(
    initialStudioCode && !initialIsLesil ? initialStudioCode : PLAYGROUND_PRESETS[3].code
  );
  const [axilRun, setAxilRun] = useState<RunBundle>(() =>
    runSafely(
      initialStudioCode && !initialIsLesil ? initialStudioCode : PLAYGROUND_PRESETS[3].code,
      '04_loop.axil'
    )
  );
  const [axilOutTab, setAxilOutTab] = useState<'stdout' | 'strace' | 'hexdump'>('stdout');

  // Lesil workspace state
  const [lesilPresetId, setLesilPresetId] = useState<string>(
    initialStudioCode && initialIsLesil ? 'custom' : 'lesil_m3_ui'
  );
  const [lesilFilename, setLesilFilename] = useState<string>(
    initialStudioCode && initialIsLesil && initialStudioTitle
      ? `${initialStudioTitle.toLowerCase().replace(/[^a-z0-9]+/g, '_')}.lesil`
      : '10_material3_ui.lesil'
  );
  const [lesilCode, setLesilCode] = useState<string>(
    initialStudioCode && initialIsLesil ? initialStudioCode : LESIL_PRESETS[1].code
  );
  const [lesilRun, setLesilRun] = useState<RunBundle>(() =>
    runSafely(
      initialStudioCode && initialIsLesil ? initialStudioCode : LESIL_PRESETS[1].code,
      '10_material3_ui.lesil'
    )
  );
  const [lesilOutTab, setLesilOutTab] = useState<'stdout' | 'ui' | 'lowered' | 'strace'>('stdout');

  const [isCompiling, setIsCompiling] = useState<boolean>(false);
  const [dockLang, setDockLang] = useState<'axil' | 'lesil'>(initialIsLesil ? 'lesil' : 'axil');
  const [activeDockTab, setActiveDockTab] = useState<'asm' | 'tokens' | 'registers' | 'elf' | 'cli'>('asm');
  const [copiedAsm, setCopiedAsm] = useState<boolean>(false);
  const [copiedShare, setCopiedShare] = useState<boolean>(false);

  const lesilWidgets = useMemo(() => extractLesilUiPreview(lesilCode), [lesilCode]);

  useEffect(() => {
    if (initialStudioCode) {
      const lesil = isLesilSource(initialStudioCode);
      const ext = lesil ? '.lesil' : '.axil';
      const fname = initialStudioTitle
        ? `${initialStudioTitle.toLowerCase().replace(/[^a-z0-9]+/g, '_')}${ext}`
        : `example${ext}`;
      if (lesil) {
        setStudioMode('lesil');
        setDockLang('lesil');
        setLesilPresetId('custom');
        setLesilFilename(fname);
        setLesilCode(initialStudioCode);
        setLesilRun(runSafely(initialStudioCode, fname));
      } else {
        setStudioMode('axil');
        setDockLang('axil');
        setAxilPresetId('custom');
        setAxilFilename(fname);
        setAxilCode(initialStudioCode);
        setAxilRun(runSafely(initialStudioCode, fname));
      }
    }
  }, [initialStudioCode, initialStudioTitle]);

  const handleSelectAxilPreset = (preset: PlaygroundPreset) => {
    setAxilPresetId(preset.id);
    setAxilFilename(preset.filename);
    setAxilCode(preset.code);
    setAxilOutTab('stdout');
    setAxilRun(runSafely(preset.code, preset.filename));
  };

  const handleSelectLesilPreset = (preset: PlaygroundPreset) => {
    setLesilPresetId(preset.id);
    setLesilFilename(preset.filename);
    setLesilCode(preset.code);
    setLesilOutTab('stdout');
    setLesilRun(runSafely(preset.code, preset.filename));
  };

  const handleRunAxil = () => {
    setIsCompiling(true);
    setTimeout(() => {
      setAxilRun(runSafely(axilCode, axilFilename));
      setIsCompiling(false);
    }, 30);
  };

  const handleRunLesil = () => {
    setIsCompiling(true);
    setTimeout(() => {
      setLesilRun(runSafely(lesilCode, lesilFilename));
      setIsCompiling(false);
    }, 30);
  };

  const handleRunBoth = () => {
    setIsCompiling(true);
    setTimeout(() => {
      setAxilRun(runSafely(axilCode, axilFilename));
      setLesilRun(runSafely(lesilCode, lesilFilename));
      setIsCompiling(false);
    }, 30);
  };

  const handleDownloadSource = (src: string, fname: string) => {
    const blob = new Blob([src], { type: 'text/plain;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = fname;
    document.body.appendChild(a);
    a.click();
    document.body.removeChild(a);
    URL.revokeObjectURL(url);
  };

  const dockBundle = studioMode === 'lesil' ? lesilRun : studioMode === 'axil' ? axilRun : dockLang === 'lesil' ? lesilRun : axilRun;
  const dockResult = dockBundle.result;

  const handleCopyAsm = () => {
    const text = dockResult.asm
      .map((l) => `${l.addr}  ${l.instruction}${l.comment ? `  ; ${l.comment}` : ''}`)
      .join('\n');
    navigator.clipboard.writeText(text);
    setCopiedAsm(true);
    setTimeout(() => setCopiedAsm(false), 1800);
  };

  const handleShareSnippet = (src: string) => {
    const shareUrl = buildStudioShareUrl(src);
    if (navigator.clipboard && navigator.clipboard.writeText) {
      navigator.clipboard.writeText(shareUrl).catch(() => {});
    }
    window.history.replaceState(null, '', shareUrl);
    setCopiedShare(true);
    setTimeout(() => setCopiedShare(false), 2000);
  };

  const showAxil = studioMode === 'both' || studioMode === 'axil';
  const showLesil = studioMode === 'both' || studioMode === 'lesil';

  return (
    <div className="py-8 px-4 sm:px-6 max-w-6xl mx-auto w-full flex flex-col gap-6">
      {/* Header & Mode Switcher */}
      <div className="flex flex-col gap-3">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-xl font-bold tracking-tight text-[#16202e]">Axil &amp; Lesil Studio</h1>
            <p className="text-xs text-[#52637a] mt-0.5">
              Test Axil and Lesil side-by-side in real time with live Material 3 UI preview and x86-64 disassembly.
            </p>
          </div>

          <div className="flex items-center gap-2.5 flex-wrap">
            <div role="tablist" aria-label="Studio language mode" className="neu-inset-sm p-1 rounded-xl flex items-center gap-1 text-xs font-mono">
              <button
                type="button"
                role="tab"
                aria-selected={studioMode === 'both'}
                onClick={() => setStudioMode('both')}
                className={`px-3 py-1.5 rounded-lg flex items-center gap-1.5 transition cursor-pointer ${
                  studioMode === 'both' ? 'font-semibold' : 'text-[#52637a] hover:text-[#16202e]'
                }`}
              >
                <Columns2 className="w-3.5 h-3.5" aria-hidden="true" />
                <span>Both</span>
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={studioMode === 'axil'}
                onClick={() => { setStudioMode('axil'); setDockLang('axil'); }}
                className={`px-3 py-1.5 rounded-lg transition cursor-pointer ${
                  studioMode === 'axil' ? 'font-semibold' : 'text-[#52637a] hover:text-[#16202e]'
                }`}
              >
                Axil
              </button>
              <button
                type="button"
                role="tab"
                aria-selected={studioMode === 'lesil'}
                onClick={() => { setStudioMode('lesil'); setDockLang('lesil'); }}
                className={`px-3 py-1.5 rounded-lg transition cursor-pointer ${
                  studioMode === 'lesil' ? 'font-semibold' : 'text-[#52637a] hover:text-[#16202e]'
                }`}
              >
                Lesil
              </button>
            </div>

            {studioMode === 'both' && (
              <button
                type="button"
                onClick={handleRunBoth}
                disabled={isCompiling}
                className="neu-btn-primary px-4 py-2 rounded-xl font-semibold text-xs font-mono flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
              >
                <Play className="w-3.5 h-3.5 fill-current" aria-hidden="true" />
                <span>{isCompiling ? 'Running...' : 'Run Both'}</span>
              </button>
            )}

            <span className="text-xs font-mono text-[#52637a]">axilc + lesilc 10.5.0</span>
          </div>
        </div>
      </div>

      {/* Main Workspace */}
      <div className="neu-raised rounded-2xl p-4 sm:p-5 flex flex-col gap-5">
        <div className={`grid grid-cols-1 ${studioMode === 'both' ? 'lg:grid-cols-2' : 'lg:grid-cols-2'} gap-5`}>
          {/* AXIL PANE */}
          {showAxil && (
            <div className="flex flex-col gap-3 min-w-0">
              {/* Uniform Single-Row Axil Header & Preset Selector */}
              <div className="flex items-center justify-between gap-2 h-9 font-mono text-xs">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="px-2 py-0.5 rounded-md bg-sky-100 text-[#0369a1] text-[10px] font-bold tracking-wider shrink-0">AXIL</span>
                  <select
                    aria-label="Select Axil example"
                    value={axilPresetId}
                    onChange={(e) => {
                      const p = AXIL_PRESETS.find((x) => x.id === e.target.value);
                      if (p) handleSelectAxilPreset(p);
                    }}
                    className="neu-inset-sm px-2.5 py-1.5 rounded-lg text-xs font-mono text-[#16202e] font-semibold bg-transparent focus:outline-none cursor-pointer truncate max-w-[180px]"
                  >
                    {AXIL_PRESETS.map((p) => (
                      <option key={p.id} value={p.id}>{p.filename}</option>
                    ))}
                    {axilPresetId === 'custom' && <option value="custom">{axilFilename}</option>}
                  </select>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => handleShareSnippet(axilCode)}
                    title="Copy shareable link"
                    className="neu-btn p-1.5 rounded-lg text-xs flex items-center cursor-pointer"
                  >
                    {copiedShare ? <Check className="w-3.5 h-3.5 text-[#0369a1]" aria-hidden="true" /> : <Share2 className="w-3.5 h-3.5" aria-hidden="true" />}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDownloadSource(axilCode, axilFilename)}
                    title="Download .axil"
                    className="neu-btn p-1.5 rounded-lg text-xs flex items-center cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    onClick={handleRunAxil}
                    disabled={isCompiling}
                    className="neu-btn-primary px-3 py-1.5 rounded-lg font-semibold text-xs flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                  >
                    <Play className="w-3 h-3 fill-current" aria-hidden="true" />
                    <span>Run</span>
                  </button>
                </div>
              </div>

              <div className={`neu-code-well rounded-xl overflow-hidden flex flex-col ${studioMode === 'both' ? 'h-[340px]' : 'h-[400px]'}`}>
                <AxilEditor
                  value={axilCode}
                  onChange={(v) => setAxilCode(v)}
                  onRun={handleRunAxil}
                  filename={axilFilename}
                  placeholder="Type Axil stream pipeline..."
                />
              </div>

              {/* Axil Output (shown underneath in Both mode) */}
              {studioMode === 'both' && (
                <div className="flex flex-col gap-2 font-mono text-xs">
                  <div className="flex items-center justify-between px-1 h-7">
                    <span className="font-semibold text-[#16202e]">Axil Output</span>
                    <div className="neu-inset-sm p-0.5 rounded-lg flex items-center gap-1 text-[11px]">
                      {(['stdout', 'strace', 'hexdump'] as const).map((tab) => (
                        <button
                          key={tab}
                          type="button"
                          onClick={() => setAxilOutTab(tab)}
                          className={`px-2.5 py-0.5 rounded-md transition cursor-pointer ${
                            axilOutTab === tab ? 'bg-white/70 text-[#0369a1] font-semibold' : 'text-[#52637a]'
                          }`}
                        >
                          {tab === 'hexdump' ? 'hex' : tab}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="neu-code-well dark-scroller rounded-xl p-3.5 h-[260px] flex flex-col justify-between overflow-auto">
                    {axilOutTab === 'stdout' && (
                      <div className="space-y-2">
                        <div className="flex items-center justify-between text-slate-400 text-[11px] pb-1.5 border-b border-slate-700/50">
                          <span>$ ./{axilFilename.replace(/\.axil$/, '')}</span>
                          <span>{axilRun.timeMs} ms · {axilRun.result.binaryBytes} B</span>
                        </div>
                        <div className={`whitespace-pre-wrap text-sm leading-relaxed ${axilRun.result.stdout.startsWith('Error:') ? 'text-rose-300' : 'text-emerald-300'}`}>
                          {axilRun.result.stdout || '(No output)'}
                        </div>
                      </div>
                    )}
                    {axilOutTab === 'strace' && (
                      <pre className="text-slate-200 whitespace-pre leading-relaxed text-[11px]">{axilRun.result.strace}</pre>
                    )}
                    {axilOutTab === 'hexdump' && (
                      <pre className="text-slate-200 whitespace-pre leading-relaxed text-[11px]">{axilRun.result.hexdump}</pre>
                    )}
                    <div className="pt-2 mt-2 border-t border-slate-700/50 flex items-center justify-between text-[11px] text-slate-400">
                      <span className={axilRun.result.exitCode !== 0 ? 'text-rose-400' : 'text-emerald-400'}>exit {axilRun.result.exitCode}</span>
                      <button
                        type="button"
                        onClick={() => setAxilRun((prev) => ({ ...prev, result: { ...prev.result, stdout: '' } }))}
                        className="hover:text-slate-200 flex items-center gap-1 cursor-pointer"
                      >
                        <Trash2 className="w-3 h-3" aria-hidden="true" />
                        <span>Clear</span>
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* SINGLE-MODE AXIL OUTPUT */}
          {studioMode === 'axil' && (
            <div className="flex flex-col gap-2.5 font-mono text-xs">
              <div className="flex items-center justify-between px-1 select-none">
                <span className="font-semibold text-[#16202e]">Axil Output</span>
                <div role="tablist" aria-label="Axil output view" className="neu-inset-sm p-1 rounded-xl flex items-center gap-1 text-[11px]">
                  {(['stdout', 'strace', 'hexdump'] as const).map((tab) => (
                    <button
                      key={tab}
                      type="button"
                      role="tab"
                      aria-selected={axilOutTab === tab}
                      onClick={() => setAxilOutTab(tab)}
                      className={`px-3 py-1 rounded-lg transition cursor-pointer ${
                        axilOutTab === tab ? 'font-semibold' : 'text-[#52637a] hover:text-[#16202e]'
                      }`}
                    >
                      {tab === 'hexdump' ? 'hex' : tab}
                    </button>
                  ))}
                </div>
              </div>
              <div className="neu-code-well dark-scroller rounded-xl p-4 flex-1 flex flex-col justify-between overflow-auto min-h-[340px]">
                {axilOutTab === 'stdout' && (
                  <div className="space-y-3">
                    <div className="flex items-center justify-between text-slate-400 text-[11px] pb-2 border-b border-slate-700/50">
                      <span>$ ./bin/{axilFilename.replace(/\.axil$/, '')}</span>
                      <span>{axilRun.timeMs} ms · {axilRun.result.binaryBytes} B</span>
                    </div>
                    <div className={`whitespace-pre-wrap text-sm leading-relaxed ${axilRun.result.stdout.startsWith('Error:') ? 'text-rose-300' : 'text-emerald-300'}`}>
                      {axilRun.result.stdout || '(No output)'}
                    </div>
                  </div>
                )}
                {axilOutTab === 'strace' && <pre className="text-slate-200 whitespace-pre leading-relaxed text-xs">{axilRun.result.strace}</pre>}
                {axilOutTab === 'hexdump' && <pre className="text-slate-200 whitespace-pre leading-relaxed text-[11px]">{axilRun.result.hexdump}</pre>}
                <div className="pt-3 mt-4 border-t border-slate-700/50 flex items-center justify-between text-[11px] text-slate-400">
                  <span className={axilRun.result.exitCode !== 0 ? 'text-rose-400' : 'text-emerald-400'}>exit {axilRun.result.exitCode}</span>
                  <button
                    type="button"
                    onClick={() => setAxilRun((prev) => ({ ...prev, result: { ...prev.result, stdout: '' } }))}
                    className="hover:text-slate-200 flex items-center gap-1 cursor-pointer"
                  >
                    <Trash2 className="w-3 h-3" aria-hidden="true" />
                    <span>Clear</span>
                  </button>
                </div>
              </div>
            </div>
          )}

          {/* LESIL PANE */}
          {showLesil && (
            <div className="flex flex-col gap-3 min-w-0">
              {/* Uniform Single-Row Lesil Header & Preset Selector (exact pixel parity with Axil!) */}
              <div className="flex items-center justify-between gap-2 h-9 font-mono text-xs">
                <div className="flex items-center gap-2 min-w-0">
                  <span className="px-2 py-0.5 rounded-md bg-emerald-100 text-[#047857] text-[10px] font-bold tracking-wider shrink-0">LESIL</span>
                  <select
                    aria-label="Select Lesil example"
                    value={lesilPresetId}
                    onChange={(e) => {
                      const p = LESIL_PRESETS.find((x) => x.id === e.target.value);
                      if (p) handleSelectLesilPreset(p);
                    }}
                    className="neu-inset-sm px-2.5 py-1.5 rounded-lg text-xs font-mono text-[#16202e] font-semibold bg-transparent focus:outline-none cursor-pointer truncate max-w-[180px]"
                  >
                    {LESIL_PRESETS.map((p) => (
                      <option key={p.id} value={p.id}>{p.filename}</option>
                    ))}
                    {lesilPresetId === 'custom' && <option value="custom">{lesilFilename}</option>}
                  </select>
                </div>
                <div className="flex items-center gap-1.5 shrink-0">
                  <button
                    type="button"
                    onClick={() => handleShareSnippet(lesilCode)}
                    title="Copy shareable link"
                    className="neu-btn p-1.5 rounded-lg text-xs flex items-center cursor-pointer"
                  >
                    {copiedShare ? <Check className="w-3.5 h-3.5 text-[#047857]" aria-hidden="true" /> : <Share2 className="w-3.5 h-3.5" aria-hidden="true" />}
                  </button>
                  <button
                    type="button"
                    onClick={() => handleDownloadSource(lesilCode, lesilFilename)}
                    title="Download .lesil"
                    className="neu-btn p-1.5 rounded-lg text-xs flex items-center cursor-pointer"
                  >
                    <Download className="w-3.5 h-3.5" aria-hidden="true" />
                  </button>
                  <button
                    type="button"
                    onClick={handleRunLesil}
                    disabled={isCompiling}
                    className="neu-btn-primary px-3 py-1.5 rounded-lg font-semibold text-xs flex items-center gap-1.5 cursor-pointer disabled:opacity-50"
                  >
                    <Play className="w-3 h-3 fill-current" aria-hidden="true" />
                    <span>Run</span>
                  </button>
                </div>
              </div>

              <div className={`neu-code-well rounded-xl overflow-hidden flex flex-col ${studioMode === 'both' ? 'h-[340px]' : 'h-[400px]'}`}>
                <AxilEditor
                  value={lesilCode}
                  onChange={(v) => setLesilCode(v)}
                  onRun={handleRunLesil}
                  filename={lesilFilename}
                  placeholder="Type Lesil application or Material 3 UI code..."
                />
              </div>

              {/* Lesil Output (shown underneath in Both mode) */}
              {studioMode === 'both' && (
                <div className="flex flex-col gap-2 font-mono text-xs">
                  <div className="flex items-center justify-between px-1 h-7">
                    <span className="font-semibold text-[#16202e]">Lesil Output</span>
                    <div className="neu-inset-sm p-0.5 rounded-lg flex items-center gap-1 text-[11px]">
                      {(['stdout', 'ui', 'lowered', 'strace'] as const).map((tab) => (
                        <button
                          key={tab}
                          type="button"
                          onClick={() => setLesilOutTab(tab)}
                          className={`px-2 py-0.5 rounded-md transition cursor-pointer ${
                            lesilOutTab === tab ? 'bg-white/70 text-[#047857] font-semibold' : 'text-[#52637a]'
                          }`}
                        >
                          {tab === 'ui' ? `UI (${lesilWidgets.length})` : tab === 'lowered' ? 'Axil IR' : tab}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="neu-code-well dark-scroller rounded-xl p-3.5 h-[260px] flex flex-col justify-between overflow-auto">
                    {lesilOutTab === 'stdout' && (
                      <div className="space-y-2">
                        <div className="flex items-center justify-between text-slate-400 text-[11px] pb-1.5 border-b border-slate-700/50">
                          <span>$ lesilc run {lesilFilename}</span>
                          <span>{lesilRun.timeMs} ms · {lesilRun.result.binaryBytes} B</span>
                        </div>
                        <div className={`whitespace-pre-wrap text-sm leading-relaxed ${lesilRun.result.stdout.startsWith('Error:') ? 'text-rose-300' : 'text-emerald-300'}`}>
                          {lesilRun.result.stdout || '(No output)'}
                        </div>
                        {lesilWidgets.length > 0 && (
                          <button
                            type="button"
                            onClick={() => setLesilOutTab('ui')}
                            className="mt-1 inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg bg-sky-500/20 text-sky-300 hover:bg-sky-500/30 text-[11px] cursor-pointer transition"
                          >
                            <Sparkles className="w-3 h-3" aria-hidden="true" />
                            <span>Open Live Material 3 UI Preview ({lesilWidgets.length} widgets)</span>
                          </button>
                        )}
                      </div>
                    )}
                    {lesilOutTab === 'ui' && (
                      lesilWidgets.length > 0 ? (
                        <Material3Preview widgets={lesilWidgets} stdout={lesilRun.result.stdout} />
                      ) : (
                        <div className="text-slate-400 text-xs">Add ui_column / ui_card / ui_button calls to preview Material 3 UI live.</div>
                      )
                    )}
                    {lesilOutTab === 'lowered' && (
                      <pre className="text-sky-200 whitespace-pre leading-relaxed text-[11px]">
                        {lesilRun.loweredAxil || '; Lowered Axil IR unavailable'}
                      </pre>
                    )}
                    {lesilOutTab === 'strace' && (
                      <pre className="text-slate-200 whitespace-pre leading-relaxed text-[11px]">{lesilRun.result.strace}</pre>
                    )}
                    <div className="pt-2 mt-2 border-t border-slate-700/50 flex items-center justify-between text-[11px] text-slate-400">
                      <span className={lesilRun.result.exitCode !== 0 ? 'text-rose-400' : 'text-emerald-400'}>exit {lesilRun.result.exitCode}</span>
                      <button
                        type="button"
                        onClick={() => setLesilRun((prev) => ({ ...prev, result: { ...prev.result, stdout: '' } }))}
                        className="hover:text-slate-200 flex items-center gap-1 cursor-pointer"
                      >
                        <Trash2 className="w-3 h-3" aria-hidden="true" />
                        <span>Clear</span>
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}

          {/* SINGLE-MODE LESIL OUTPUT */}
          {studioMode === 'lesil' && (
            <div className="flex flex-col gap-2.5 font-mono text-xs">
              <div className="flex items-center justify-between px-1 select-none">
                <span className="font-semibold text-[#16202e]">Lesil Output</span>
                <div role="tablist" aria-label="Lesil output view" className="neu-inset-sm p-1 rounded-xl flex items-center gap-1 text-[11px]">
                  {(['stdout', 'ui', 'lowered', 'strace'] as const).map((tab) => (
                    <button
                      key={tab}
                      type="button"
                      role="tab"
                      aria-selected={lesilOutTab === tab}
                      onClick={() => setLesilOutTab(tab)}
                      className={`px-2.5 py-1 rounded-lg transition cursor-pointer ${
                        lesilOutTab === tab ? 'font-semibold' : 'text-[#52637a] hover:text-[#16202e]'
                      }`}
                    >
                      {tab === 'ui' ? `UI (${lesilWidgets.length})` : tab === 'lowered' ? 'Axil IR' : tab}
                    </button>
                  ))}
                </div>
              </div>
              <div className="neu-code-well dark-scroller rounded-xl p-4 flex-1 flex flex-col justify-between overflow-auto min-h-[340px]">
                {lesilOutTab === 'stdout' && (
                  <div className="space-y-3">
                    <div className="flex items-center justify-between text-slate-400 text-[11px] pb-2 border-b border-slate-700/50">
                      <span>$ lesilc run {lesilFilename}</span>
                      <span>{lesilRun.timeMs} ms · {lesilRun.result.binaryBytes} B</span>
                    </div>
                    <div className={`whitespace-pre-wrap text-sm leading-relaxed ${lesilRun.result.stdout.startsWith('Error:') ? 'text-rose-300' : 'text-emerald-300'}`}>
                      {lesilRun.result.stdout || '(No output)'}
                    </div>
                    {lesilWidgets.length > 0 && (
                      <Material3Preview widgets={lesilWidgets} stdout={lesilRun.result.stdout} />
                    )}
                  </div>
                )}
                {lesilOutTab === 'ui' && (
                  lesilWidgets.length > 0 ? (
                    <Material3Preview widgets={lesilWidgets} stdout={lesilRun.result.stdout} />
                  ) : (
                    <div className="text-slate-400 text-xs">Select 10_material3_ui.lesil or add ui_* calls to preview Material 3 UI.</div>
                  )
                )}
                {lesilOutTab === 'lowered' && (
                  <pre className="text-sky-200 whitespace-pre leading-relaxed text-xs">{lesilRun.loweredAxil || '; Lowered Axil IR unavailable'}</pre>
                )}
                {lesilOutTab === 'strace' && (
                  <pre className="text-slate-200 whitespace-pre leading-relaxed text-xs">{lesilRun.result.strace}</pre>
                )}
                <div className="pt-3 mt-4 border-t border-slate-700/50 flex items-center justify-between text-[11px] text-slate-400">
                  <span className={lesilRun.result.exitCode !== 0 ? 'text-rose-400' : 'text-emerald-400'}>exit {lesilRun.result.exitCode}</span>
                  <button
                    type="button"
                    onClick={() => setLesilRun((prev) => ({ ...prev, result: { ...prev.result, stdout: '' } }))}
                    className="hover:text-slate-200 flex items-center gap-1 cursor-pointer"
                  >
                    <Trash2 className="w-3 h-3" aria-hidden="true" />
                    <span>Clear</span>
                  </button>
                </div>
              </div>
            </div>
          )}
        </div>

        {/* Inspection Dock */}
        <div className="pt-2 border-t border-slate-300/50 flex flex-col gap-3">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center flex-wrap gap-2">
              {studioMode === 'both' && (
                <div className="neu-inset-sm p-0.5 rounded-lg flex items-center gap-0.5 text-[11px] font-mono">
                  <button
                    type="button"
                    onClick={() => setDockLang('axil')}
                    className={`px-2 py-1 rounded-md cursor-pointer ${dockLang === 'axil' ? 'bg-white/80 text-[#0369a1] font-semibold' : 'text-[#52637a]'}`}
                  >
                    Axil
                  </button>
                  <button
                    type="button"
                    onClick={() => setDockLang('lesil')}
                    className={`px-2 py-1 rounded-md cursor-pointer ${dockLang === 'lesil' ? 'bg-white/80 text-[#047857] font-semibold' : 'text-[#52637a]'}`}
                  >
                    Lesil
                  </button>
                </div>
              )}

              <div role="tablist" aria-label="Inspection dock" className="flex items-center flex-wrap gap-1.5">
                {[
                  { id: 'asm', label: 'Disassembly' },
                  { id: 'tokens', label: `Tokens (${dockResult.tokens.length})` },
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
            className="font-mono text-xs max-h-56 overflow-y-auto dark-scroller"
          >
            {activeDockTab === 'asm' && (
              <div className="neu-code-well rounded-xl p-3.5 space-y-1 text-slate-200">
                {dockResult.asm.map((line, i) => (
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
                {dockResult.tokens.length > 0 ? (
                  dockResult.tokens.map((tok, i) => (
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
                    { name: 'RAX', val: dockResult.registers.rax },
                    { name: 'RBX', val: dockResult.registers.rbx },
                    { name: 'RBP', val: dockResult.registers.rbp },
                    { name: 'RSP', val: dockResult.registers.rsp }
                  ].map((reg) => (
                    <div key={reg.name} className="neu-inset-sm p-3 rounded-xl">
                      <div className="text-[#52637a] text-[10px] uppercase font-semibold">{reg.name}</div>
                      <div className="text-[#16202e] font-semibold truncate text-xs mt-1">{reg.val}</div>
                    </div>
                  ))}
                </div>

                {dockResult.stack.length > 0 && (
                  <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-2.5">
                    {dockResult.stack.map((item, idx) => (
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
                  <div className="flex justify-between"><span className="text-[#52637a]">e_entry</span><span>{dockResult.elf.entryPoint}</span></div>
                </div>
                <div className="neu-inset-sm rounded-xl p-3.5 space-y-1">
                  <div className="text-[#16202e] font-semibold pb-1">Elf64_Phdr (56 B)</div>
                  <div className="flex justify-between"><span className="text-[#52637a]">p_type / flags</span><span>PT_LOAD · W^X (R-X / RW-)</span></div>
                  <div className="flex justify-between"><span className="text-[#52637a]">p_filesz</span><span>{dockResult.elf.fileSize} B (.text {dockResult.elf.codeBytes} B)</span></div>
                  <div className="flex justify-between"><span className="text-[#52637a]">p_memsz</span><span>0x{dockResult.elf.memSize.toString(16)}</span></div>
                </div>
              </div>
            )}

            {activeDockTab === 'cli' && (
              <div className="neu-inset-sm rounded-xl p-3.5 space-y-2 text-[#334155]">
                <div className="text-[#047857] font-semibold">./lesil-lang/bin/lesilc.exe build &lt;app.lesil&gt; -o &lt;app.exe&gt; <span className="text-[#52637a] font-normal">(25.6 KB · zero Python)</span></div>
                <div className="text-[#047857] font-semibold">./lesil-lang/bin/lesilc.exe apk &lt;app.lesil&gt; -o &lt;app.apk&gt; <span className="text-[#52637a] font-normal">(18 KB Material 3 Android APK · zero Java/Kotlin/Gradle)</span></div>
                <div className="text-[#16202e] font-semibold">./axil-lang/bin/axilc.exe &lt;source.axil&gt; -o &lt;out.exe|.dll|.so|.dex|.apk&gt; <span className="text-[#52637a] font-normal">(61.4 KB · zero Python)</span></div>
                <div className="grid grid-cols-1 sm:grid-cols-2 gap-1.5 text-[11px]">
                  <div><span className="text-[#0369a1] font-semibold">-o &lt;binary&gt;</span> — output executable / .dll / .so / .dex / .apk</div>
                  <div><span className="text-[#0369a1] font-semibold">--target &lt;t&gt;</span> — linux-x86_64, windows-x86_64, android-arm64-so, android-dex, android-apk</div>
                  <div><span className="text-[#0369a1] font-semibold">--android-pkg</span> — automatic Java_* JNI trampolines</div>
                  <div><span className="text-[#0369a1] font-semibold">-v, --version</span> — print compiler version (10.5.0)</div>
                </div>
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
