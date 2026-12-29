import React, { useRef, useState } from 'react';
import Prism from 'prismjs';
import '../utils/prism-axil';

interface AxilEditorProps {
  value: string;
  onChange: (value: string) => void;
  onRun?: () => void;
  placeholder?: string;
  filename?: string;
}

export function AxilEditor({ value, onChange, onRun, placeholder }: AxilEditorProps) {
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const preRef = useRef<HTMLPreElement>(null);
  const lineNumbersRef = useRef<HTMLDivElement>(null);

  const [cursorPos, setCursorPos] = useState<{ line: number; col: number }>({ line: 1, col: 1 });
  const [scrollTop, setScrollTop] = useState<number>(0);

  const updateCursorPosition = () => {
    if (!textareaRef.current) return;
    const text = textareaRef.current.value;
    const selStart = textareaRef.current.selectionStart || 0;
    const linesUpToCursor = text.substring(0, selStart).split('\n');
    const line = linesUpToCursor.length;
    const col = linesUpToCursor[linesUpToCursor.length - 1].length + 1;
    setCursorPos({ line, col });
  };

  const handleScroll = () => {
    if (textareaRef.current) {
      const { scrollTop: st, scrollLeft: sl } = textareaRef.current;
      setScrollTop(st);
      if (preRef.current) {
        preRef.current.scrollTop = st;
        preRef.current.scrollLeft = sl;
      }
      if (lineNumbersRef.current) {
        lineNumbersRef.current.scrollTop = st;
      }
    }
  };

  const handleKeyDown = (e: React.KeyboardEvent<HTMLTextAreaElement>) => {
    if ((e.ctrlKey || e.metaKey) && e.key === 'Enter') {
      e.preventDefault();
      onRun?.();
      return;
    }

    const textarea = textareaRef.current;
    if (!textarea) return;

    if (e.key === 'Tab') {
      e.preventDefault();
      const start = textarea.selectionStart;
      const end = textarea.selectionEnd;
      const newValue = value.substring(0, start) + '  ' + value.substring(end);
      onChange(newValue);
      setTimeout(() => {
        if (textareaRef.current) {
          textareaRef.current.selectionStart = textareaRef.current.selectionEnd = start + 2;
          updateCursorPosition();
        }
      }, 0);
      return;
    }

    const pairs: Record<string, string> = {
      '[': ']',
      '(': ')',
      '{': '}',
      '"': '"'
    };

    if (pairs[e.key]) {
      const start = textarea.selectionStart;
      const end = textarea.selectionEnd;
      if (start === end) {
        const nextChar = value[start];
        if (e.key === '"' && nextChar === '"') {
          e.preventDefault();
          textarea.selectionStart = textarea.selectionEnd = start + 1;
          updateCursorPosition();
          return;
        }
        e.preventDefault();
        const closeChar = pairs[e.key];
        const newValue = value.substring(0, start) + e.key + closeChar + value.substring(end);
        onChange(newValue);
        setTimeout(() => {
          if (textareaRef.current) {
            textareaRef.current.selectionStart = textareaRef.current.selectionEnd = start + 1;
            updateCursorPosition();
          }
        }, 0);
        return;
      }
    }

    if (e.key === 'Backspace') {
      const start = textarea.selectionStart;
      const end = textarea.selectionEnd;
      if (start === end && start > 0) {
        const prev = value[start - 1];
        const next = value[start];
        if (
          (prev === '[' && next === ']') ||
          (prev === '(' && next === ')') ||
          (prev === '{' && next === '}') ||
          (prev === '"' && next === '"')
        ) {
          e.preventDefault();
          const newValue = value.substring(0, start - 1) + value.substring(start + 1);
          onChange(newValue);
          setTimeout(() => {
            if (textareaRef.current) {
              textareaRef.current.selectionStart = textareaRef.current.selectionEnd = start - 1;
              updateCursorPosition();
            }
          }, 0);
          return;
        }
      }
    }

    setTimeout(updateCursorPosition, 0);
  };

  const lines = (value || '').split('\n');
  const lineCount = Math.max(lines.length, 1);

  const highlightedHtml = Prism.highlight(
    value || '',
    Prism.languages.axil || Prism.languages.clike,
    'axil'
  );

  return (
    <div className="relative flex-1 w-full h-full min-h-0 flex flex-col bg-[#131c29] font-mono text-[13px] overflow-hidden select-text">
      <div className="relative flex-1 flex min-h-0 overflow-hidden">
        {/* Line Numbers (pixel-locked to 24px line height + 14px vertical padding) */}
        <div
          ref={lineNumbersRef}
          aria-hidden="true"
          className="w-11 select-none text-right pr-2.5 border-r border-slate-700/40 bg-[#0f1722] font-mono text-[12px] overflow-hidden shrink-0"
          style={{ paddingTop: '14px', paddingBottom: '14px', lineHeight: '24px' }}
        >
          {Array.from({ length: lineCount }).map((_, i) => {
            const lineNum = i + 1;
            const isCurrent = lineNum === cursorPos.line;
            return (
              <div
                key={i}
                style={{ height: '24px', lineHeight: '24px' }}
                className={`transition-colors ${
                  isCurrent ? 'text-sky-400 font-bold' : 'text-slate-500'
                }`}
              >
                {lineNum}
              </div>
            );
          })}
        </div>

        {/* Code Surface */}
        <div className="relative flex-1 h-full min-h-0 overflow-hidden bg-[#131c29]">
          {/* Active Line Highlight (pixel-locked to 14px padding + 24px/line!) */}
          <div
            aria-hidden="true"
            className="pointer-events-none absolute left-0 right-0 bg-sky-400/[0.08] border-y border-sky-400/15"
            style={{
              height: '24px',
              top: `${14 + (cursorPos.line - 1) * 24 - scrollTop}px`
            }}
          />

          <pre
            ref={preRef}
            aria-hidden="true"
            className="language-axil axil-editor-pre pointer-events-none absolute inset-0 whitespace-pre overflow-hidden"
            style={{
              tabSize: 2,
              margin: 0,
              padding: '14px',
              fontSize: '13px',
              lineHeight: '24px'
            }}
            dangerouslySetInnerHTML={{
              __html: highlightedHtml + (value.endsWith('\n') ? '\n ' : '')
            }}
          />

          <textarea
            ref={textareaRef}
            value={value}
            aria-label="Source code editor"
            onChange={(e) => {
              onChange(e.target.value);
              updateCursorPosition();
            }}
            onKeyDown={handleKeyDown}
            onKeyUp={updateCursorPosition}
            onClick={updateCursorPosition}
            onSelect={updateCursorPosition}
            onScroll={handleScroll}
            spellCheck={false}
            autoCapitalize="off"
            autoComplete="off"
            autoCorrect="off"
            placeholder={placeholder || 'Type Axil or Lesil code...'}
            className="dark-scroller absolute inset-0 w-full h-full resize-none font-mono whitespace-pre overflow-auto bg-transparent text-transparent caret-sky-400 focus:outline-none selection:bg-sky-400/25 selection:text-transparent placeholder:text-slate-500"
            style={{
              tabSize: 2,
              margin: 0,
              padding: '14px',
              fontSize: '13px',
              lineHeight: '24px'
            }}
          />
        </div>
      </div>

      {/* Status Bar */}
      <div className="h-7 shrink-0 border-t border-slate-700/40 bg-[#0f1722] px-3.5 flex items-center justify-between text-[11px] text-slate-400 font-mono select-none">
        <span>
          Ln {cursorPos.line}, Col {cursorPos.col}
        </span>
        <div className="flex items-center gap-3 text-[10px] text-slate-400">
          <span>UTF-8</span>
          <span aria-hidden="true">·</span>
          <span>Spaces: 2</span>
          <span aria-hidden="true">·</span>
          <span>Ctrl+Enter to Run</span>
        </div>
      </div>
    </div>
  );
}
