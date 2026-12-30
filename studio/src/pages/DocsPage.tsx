import React, { useState, useMemo, useEffect } from 'react';
import Prism from 'prismjs';
import '../utils/prism-axil';
import { Search, Copy, Check, Play } from 'lucide-react';
import { DOCUMENTATION_EXAMPLES } from '../data/documentationExamples';
import { SPEC_CHAPTERS } from '../data/specificationChapters';
import { OPERATOR_REFERENCE } from '../data/operatorReference';

interface DocsPageProps {
  onLoadExampleToPlayground: (code: string, title?: string) => void;
}

export function DocsPage({ onLoadExampleToPlayground }: DocsPageProps) {
  const [docView, setDocView] = useState<'examples' | 'spec' | 'operators'>('examples');
  const [selectedExampleId, setSelectedExampleId] = useState<string>(DOCUMENTATION_EXAMPLES[0].id);
  const [selectedChapterNum, setSelectedChapterNum] = useState<number>(1);
  const [opCategory, setOpCategory] = useState<string>('All');
  const [search, setSearch] = useState<string>('');
  const [copied, setCopied] = useState<boolean>(false);

  useEffect(() => {
    Prism.highlightAll();
  }, [selectedExampleId, selectedChapterNum, docView, opCategory]);

  const categories = ['Algorithms', 'Control Flow', 'Systems', 'Business Logic', 'Finance', 'Lesil'] as const;
  const opCategories = ['All', 'Stream & Sinks', 'Memory & Subroutines', 'Arithmetic & Power', 'Bitwise & Shifts', 'Unary Transforms', 'Control Flow'] as const;

  const currentExample = useMemo(() => {
    return DOCUMENTATION_EXAMPLES.find((ex) => ex.id === selectedExampleId) || DOCUMENTATION_EXAMPLES[0];
  }, [selectedExampleId]);

  const currentChapter = useMemo(() => {
    return SPEC_CHAPTERS.find((c) => c.num === selectedChapterNum) || SPEC_CHAPTERS[0];
  }, [selectedChapterNum]);

  const filteredExamples = useMemo(() => {
    const q = search.toLowerCase().trim();
    if (!q) return DOCUMENTATION_EXAMPLES;
    return DOCUMENTATION_EXAMPLES.filter(
      (item) =>
        item.title.toLowerCase().includes(q) ||
        item.category.toLowerCase().includes(q) ||
        item.problem.toLowerCase().includes(q) ||
        item.code.toLowerCase().includes(q)
    );
  }, [search]);

  const filteredOperators = useMemo(() => {
    if (opCategory === 'All') return OPERATOR_REFERENCE;
    return OPERATOR_REFERENCE.filter((o) => o.category === opCategory);
  }, [opCategory]);

  const handleCopyExample = () => {
    navigator.clipboard.writeText(currentExample.code);
    setCopied(true);
    setTimeout(() => setCopied(false), 2000);
  };

  return (
    <div className="flex-1 max-w-6xl mx-auto w-full px-4 sm:px-6 py-8 flex flex-col gap-6">
      {/* Header & View Switcher */}
      <div className="flex flex-col sm:flex-row sm:items-end justify-between gap-4 pb-4 border-b border-slate-300/50">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-[#16202e]">Documentation</h1>
          <p className="mt-1 text-xs sm:text-sm text-[#52637a]">
            Axil &amp; Lesil v10.4.0 specification, operator reference, and runnable examples.
          </p>
        </div>

        <div role="tablist" aria-label="Documentation section" className="neu-inset-sm p-1 rounded-xl flex items-center gap-1 shrink-0 text-xs font-medium">
          <button
            type="button"
            role="tab"
            id="docs-tab-examples"
            aria-selected={docView === 'examples'}
            onClick={() => setDocView('examples')}
            className={`px-3.5 py-1.5 rounded-lg transition cursor-pointer ${
              docView === 'examples' ? 'font-semibold' : 'text-[#52637a] hover:text-[#16202e]'
            }`}
          >
            Examples ({DOCUMENTATION_EXAMPLES.length})
          </button>
          <button
            type="button"
            role="tab"
            id="docs-tab-spec"
            aria-selected={docView === 'spec'}
            onClick={() => setDocView('spec')}
            className={`px-3.5 py-1.5 rounded-lg transition cursor-pointer ${
              docView === 'spec' ? 'font-semibold' : 'text-[#52637a] hover:text-[#16202e]'
            }`}
          >
            Specification ({SPEC_CHAPTERS.length})
          </button>
          <button
            type="button"
            role="tab"
            id="docs-tab-operators"
            aria-selected={docView === 'operators'}
            onClick={() => setDocView('operators')}
            className={`px-3.5 py-1.5 rounded-lg transition cursor-pointer ${
              docView === 'operators' ? 'font-semibold' : 'text-[#52637a] hover:text-[#16202e]'
            }`}
          >
            Operators ({OPERATOR_REFERENCE.length})
          </button>
        </div>
      </div>

      {/* EXAMPLES */}
      {docView === 'examples' && (
        <div role="tabpanel" aria-labelledby="docs-tab-examples" className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <aside className="lg:col-span-4 neu-raised rounded-2xl p-4 flex flex-col gap-3 lg:sticky lg:top-22 lg:max-h-[calc(100vh-7rem)] overflow-y-auto no-scrollbar">
            <div className="relative">
              <Search className="w-3.5 h-3.5 text-[#52637a] absolute left-3 top-1/2 -translate-y-1/2 pointer-events-none" aria-hidden="true" />
              <input
                type="search"
                aria-label="Search examples"
                value={search}
                onChange={(e) => setSearch(e.target.value)}
                placeholder="Filter examples..."
                className="w-full neu-inset-sm rounded-xl pl-9 pr-3 py-2 text-xs text-[#16202e] placeholder-[#52637a] font-mono"
              />
            </div>

            <div className="space-y-4 pt-1">
              {categories.map((cat) => {
                const catItems = filteredExamples.filter((item) => item.category === cat);
                if (catItems.length === 0) return null;

                return (
                  <div key={cat} className="space-y-1">
                    <div className="px-2 text-[11px] font-mono text-[#52637a] font-semibold uppercase tracking-wider">
                      {cat}
                    </div>
                    <div className="space-y-0.5">
                      {catItems.map((item) => {
                        const active = selectedExampleId === item.id;
                        return (
                          <button
                            key={item.id}
                            type="button"
                            onClick={() => setSelectedExampleId(item.id)}
                            className={`w-full text-left px-3 py-2 rounded-xl text-xs transition cursor-pointer truncate ${
                              active
                                ? 'neu-inset-sm text-[#0369a1] font-semibold'
                                : 'text-[#334155] hover:text-[#16202e]'
                            }`}
                          >
                            {item.title}
                          </button>
                        );
                      })}
                    </div>
                  </div>
                );
              })}

              {filteredExamples.length === 0 && (
                <p className="text-xs text-[#52637a] px-2 py-4 text-center font-mono">
                  No matches for &ldquo;{search}&rdquo;.
                </p>
              )}
            </div>
          </aside>

          <article className="lg:col-span-8 neu-raised rounded-2xl p-6 sm:p-8 space-y-6">
            <div className="space-y-2 pb-5 border-b border-slate-300/50">
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs font-mono text-[#52637a]">
                <span className="text-[#0369a1] font-semibold">{currentExample.category}</span>
                <span>{currentExample.complexity}</span>
              </div>
              <h2 className="text-xl sm:text-2xl font-bold tracking-tight text-[#16202e]">
                {currentExample.title}
              </h2>
              <p className="text-sm text-[#334155] leading-relaxed">
                {currentExample.problem}
              </p>
            </div>

            <div className="space-y-2.5">
              <div className="flex items-center justify-between text-xs font-mono">
                <span className="text-[#52637a]">Source</span>
                <div className="flex items-center gap-2">
                  <button
                    type="button"
                    onClick={handleCopyExample}
                    className="neu-btn px-3 py-1.5 rounded-xl text-xs flex items-center gap-1.5 cursor-pointer"
                  >
                    {copied ? <Check className="w-3.5 h-3.5" aria-hidden="true" /> : <Copy className="w-3.5 h-3.5" aria-hidden="true" />}
                    <span>{copied ? 'Copied' : 'Copy'}</span>
                  </button>
                  <button
                    type="button"
                    onClick={() => onLoadExampleToPlayground(currentExample.code, currentExample.id)}
                    className="neu-btn-primary px-3.5 py-1.5 rounded-xl font-semibold text-xs flex items-center gap-1.5 cursor-pointer"
                  >
                    <Play className="w-3 h-3 fill-current" aria-hidden="true" />
                    <span>Run in Studio</span>
                  </button>
                </div>
              </div>
              <div className="neu-code-well rounded-xl p-4 font-mono text-xs sm:text-[13px] overflow-x-auto leading-relaxed">
                <pre className="language-axil m-0"><code>{currentExample.code}</code></pre>
              </div>
            </div>

            <div className="space-y-2">
              <div className="text-xs font-mono text-[#52637a]">Expected stdout</div>
              <div className="neu-code-well rounded-xl p-3.5 font-mono text-xs text-emerald-300">
                <pre className="whitespace-pre-wrap m-0">{currentExample.expectedOutput}</pre>
              </div>
            </div>

            <p className="text-xs sm:text-[13px] text-[#52637a] leading-relaxed pt-1">
              {currentExample.description}
            </p>
          </article>
        </div>
      )}

      {/* SPECIFICATION */}
      {docView === 'spec' && (
        <div role="tabpanel" aria-labelledby="docs-tab-spec" className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-start">
          <aside className="lg:col-span-4 neu-raised rounded-2xl p-3.5 flex flex-col gap-1 lg:sticky lg:top-22 lg:max-h-[calc(100vh-7rem)] overflow-y-auto no-scrollbar">
            {SPEC_CHAPTERS.map((chap) => {
              const active = selectedChapterNum === chap.num;
              return (
                <button
                  key={chap.num}
                  type="button"
                  onClick={() => setSelectedChapterNum(chap.num)}
                  className={`w-full text-left px-3 py-2 rounded-xl transition flex items-center gap-2 text-xs cursor-pointer ${
                    active
                      ? 'neu-inset-sm text-[#0369a1] font-semibold'
                      : 'text-[#334155] hover:text-[#16202e]'
                  }`}
                >
                  <span className="font-mono text-[#52637a] text-[11px] shrink-0">
                    {String(chap.num).padStart(2, '0')}.
                  </span>
                  <span className="truncate">{chap.title}</span>
                </button>
              );
            })}
          </aside>

          <article className="lg:col-span-8 neu-raised rounded-2xl p-6 sm:p-8 space-y-6">
            <div className="space-y-2.5 pb-5 border-b border-slate-300/50">
              <div className="text-xs font-mono text-[#52637a]">
                Chapter {String(currentChapter.num).padStart(2, '0')}
              </div>
              <h2 className="text-xl sm:text-2xl font-bold tracking-tight text-[#16202e]">
                {currentChapter.title}
              </h2>
              <p className="text-sm text-[#334155] leading-relaxed">
                {currentChapter.body}
              </p>
            </div>

            {currentChapter.codeSnippet && (
              <div className="neu-code-well rounded-xl p-4 leading-relaxed overflow-x-auto text-xs font-mono">
                <pre className="language-axil m-0"><code>{currentChapter.codeSnippet}</code></pre>
              </div>
            )}

            {currentChapter.tableHeaders && currentChapter.tableRows && (
              <div className="neu-inset rounded-xl overflow-x-auto">
                <table className="w-full text-left text-xs font-mono border-collapse">
                  <thead>
                    <tr className="border-b border-slate-300/60 text-[#52637a]">
                      {currentChapter.tableHeaders.map((th, idx) => (
                        <th key={idx} scope="col" className="py-2.5 px-4 font-semibold whitespace-nowrap">
                          {th}
                        </th>
                      ))}
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-slate-300/40">
                    {currentChapter.tableRows.map((row, rIdx) => (
                      <tr key={rIdx}>
                        {row.map((cell, cIdx) => (
                          <td
                            key={cIdx}
                            className={`py-2.5 px-4 ${
                              cIdx === 0
                                ? 'text-[#0369a1] font-semibold whitespace-nowrap'
                                : cIdx === 1
                                ? 'text-[#16202e]'
                                : 'text-[#52637a]'
                            }`}
                          >
                            {cell}
                          </td>
                        ))}
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}

            {currentChapter.details && currentChapter.details.length > 0 && (
              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-1">
                {currentChapter.details.map((d, dIdx) => (
                  <div key={dIdx} className="neu-inset-sm p-4 rounded-xl space-y-1">
                    <div className="text-[#16202e] font-semibold text-xs">{d.label}</div>
                    <div className="text-[#52637a] text-xs leading-relaxed">{d.text}</div>
                  </div>
                ))}
              </div>
            )}
          </article>
        </div>
      )}

      {/* OPERATOR REFERENCE */}
      {docView === 'operators' && (
        <div role="tabpanel" aria-labelledby="docs-tab-operators" className="space-y-5">
          <div className="flex items-center flex-wrap gap-2">
            {opCategories.map((cat) => {
              const active = opCategory === cat;
              return (
                <button
                  key={cat}
                  type="button"
                  onClick={() => setOpCategory(cat)}
                  className={`px-3.5 py-1.5 rounded-xl text-xs font-mono transition cursor-pointer ${
                    active ? 'neu-inset-sm text-[#0369a1] font-semibold' : 'neu-btn'
                  }`}
                >
                  {cat}
                </button>
              );
            })}
          </div>

          <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
            {filteredOperators.map((op) => (
              <div key={`${op.category}-${op.symbol}`} className="neu-raised rounded-2xl p-5 flex flex-col justify-between gap-4">
                <div className="space-y-2">
                  <div className="flex items-center justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <code className="neu-inset-sm px-2.5 py-1 rounded-lg font-mono font-bold text-xs text-[#0369a1]">
                        {op.symbol}
                      </code>
                      <h2 className="font-semibold text-sm text-[#16202e]">{op.name}</h2>
                    </div>
                    <span className="text-[11px] font-mono text-[#52637a]">{op.x86}</span>
                  </div>

                  <p className="text-xs text-[#52637a] leading-relaxed">{op.description}</p>
                </div>

                <div className="space-y-2">
                  <div className="neu-code-well rounded-xl p-3 font-mono text-xs overflow-x-auto">
                    <pre className="language-axil m-0"><code>{op.example}</code></pre>
                  </div>
                  <div className="flex items-center justify-between text-[11px] font-mono text-[#52637a]">
                    <span>{op.syntax}</span>
                    <button
                      type="button"
                      onClick={() => onLoadExampleToPlayground(op.example, `op_${op.name}`)}
                      className="text-[#0369a1] hover:underline font-semibold inline-flex items-center gap-1 cursor-pointer"
                    >
                      <Play className="w-3 h-3 fill-current" aria-hidden="true" />
                      <span>Try</span>
                    </button>
                  </div>
                </div>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
