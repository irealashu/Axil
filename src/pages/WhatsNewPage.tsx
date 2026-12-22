import React from 'react';

export function WhatsNewPage() {
  const releases = [
    {
      version: '1.3',
      title: 'Self-Hosting Compiler, Optimizing Codegen & 3-Stage Bootstrap',
      items: [
        'Added self-hosted compiler (axil-lang/src/axilc.axil) compiling Axil v1.3 directly into standalone Linux x86-64 ELF64 executables with O(1) open-addressed djb2a hash tables.',
        'Extended PT_LOAD p_memsz to map a 2 MB zero-initialized .bss arena (0x500000–0x6FFFFF) and pre-bound CLI arguments arg1 (argv[1]), arg2, arg3, and argc at _start.',
        'Added memory read/write apertures ([1/[4/[8, ]1/]4/]8), subroutines (::name [ ... ], -> name), raw syscall sink ($$), and stderr error sink (!$).',
        'Implemented optimizing x86-64 codegen in both axilc.py and axilc.axil: xor eax, eax for 0, compact disp8/imm8/imm32 encodings, strength reductions (* 2 -> add, * 2^n -> shl), direct memory-operand ALU/compare, and test rax, rax macro-fusion.',
        'Shrank the compiled axilc binary from 35,804 B to 28,317 B and achieved a 2.6× speedup (5,798,527 x86-64 instructions) with a bit-for-bit 3-stage bootstrap fixed point (stage1 == stage2 == stage3, SHA-256 768592b2311d73ded3f4a3aa43998c2506328ca5ea8b08b08193e2b6391ce94a).'
      ]
    },
    {
      version: '1.2',
      title: 'Operators, Interpolation & Exit Sinks',
      items: [
        'Added native bitwise (&, ||, ^, ~), shift (<<, >>), binary power (**), and unary (++, --, !) operators in axilc.py and the browser interpreter.',
        'Added hexadecimal (0x...), binary (0b...), and underscore digit separator literals (1_000_000).',
        'Added compile-time string interpolation ("Total = {total}\\n" | $) using static .rodata slices and print_int_raw.',
        'Added custom process exit sink (status | !!) emitting direct sys_exit(rax).',
        'Added Tokens inspector, .axil source download, ASM copy, and interactive Operator Reference.'
      ]
    },
    {
      version: '1.1',
      title: 'Compiler & Interpreter Parity',
      items: [
        'Fixed negative integer literal lexing and added semicolon (;) statement separators matching the EBNF grammar.',
        'Added inline sub-pipeline branch arms, multi-branch pattern match tables (_ wildcard), and nested loop/branch apertures.',
        'Preserved RAX across $ output sinks so multi-sink pipelines work without corrupting stream values.',
        'Expanded the specification to 12 chapters and verified 38 runnable examples across both compiler and interpreter.'
      ]
    },
    {
      version: '1.0',
      title: 'Initial Release',
      items: [
        'Pure Python 3 compiler (axilc.py) emitting standalone Linux x86-64 ELF64 executables with zero libc or linker dependencies.',
        'Inlined machine-code integer-to-string formatter and automated verification harness.'
      ]
    }
  ];

  return (
    <div className="max-w-4xl mx-auto w-full px-4 sm:px-6 py-8 flex flex-col gap-6">
      <div className="pb-4 border-b border-slate-300/50">
        <h1 className="text-2xl font-bold tracking-tight text-[#16202e]">Changelog</h1>
        <p className="mt-1 text-xs sm:text-sm text-[#52637a]">
          Release history for the Axil language and compiler.
        </p>
      </div>

      <div className="space-y-5">
        {releases.map((rel) => (
          <section key={rel.version} className="neu-raised rounded-2xl p-6 space-y-3">
            <div className="flex items-baseline gap-3">
              <span className="font-mono text-xs font-bold text-[#0369a1]">v{rel.version}</span>
              <h2 className="text-base font-bold text-[#16202e]">{rel.title}</h2>
            </div>
            <ul className="space-y-2 text-xs sm:text-[13px] text-[#334155] leading-relaxed list-disc pl-5">
              {rel.items.map((item, idx) => (
                <li key={idx}>{item}</li>
              ))}
            </ul>
          </section>
        ))}
      </div>
    </div>
  );
}
