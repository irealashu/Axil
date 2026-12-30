export interface SpecDetail {
  label: string;
  text: string;
}

export interface SpecChapter {
  num: number;
  title: string;
  summary: string;
  body: string;
  codeSnippet?: string;
  tableHeaders?: string[];
  tableRows?: string[][];
  details?: SpecDetail[];
}

export const SPEC_CHAPTERS: SpecChapter[] = [
  {
    num: 1,
    title: 'Stream Semantics & Directionality',
    summary: 'Linear left-to-right execution model without operator precedence hierarchies or English keywords.',
    body: 'Axil operates strictly left-to-right without operator precedence hierarchies, postfix stack inversion, or reserved English keywords. Computation is modeled as a continuous stream of state held in the AMD64 accumulator register (RAX), transformed by inline apertures, captured into stack slots, and drained into kernel sinks.',
    codeSnippet: `# Strict left-to-right evaluation: ((10 + 20) * 2) = 60
10 | + 20 | * 2 > total | $`,
    details: [
      { label: 'Stream Head', text: 'Every statement begins by loading an integer literal, string literal, or variable identifier into RAX.' },
      { label: 'Pipe Operator (|)', text: 'Forwards the active stream head from left to right into the next arithmetic, branch, loop, or sink stage.' },
      { label: 'Zero Precedence Ambiguity', text: 'Because evaluation is strictly linear, parentheses and operator precedence tables are never needed.' },
      { label: 'Mechanical Sympathy', text: 'Each pipeline stage maps 1-to-1 to a tiny sequence of native x86-64 machine instructions.' }
    ]
  },
  {
    num: 2,
    title: 'Lexical Grammar, Comments & Literals',
    summary: 'UTF-8 source, # comments, ; separators, decimal/hex/binary literals with _ separators, and escaped strings.',
    body: 'Axil source files are UTF-8 text. Whitespace separates tokens with no indentation semantics. Statements terminate on newlines or semicolons (;). Integer literals support signed decimal, hexadecimal (0x...), binary (0b...), and visual underscore separators (1_000_000, 0b1111_0000).',
    codeSnippet: `# Decimal, hex, binary, and underscore separators
-42 > offset; 0xFF | & 0b0000_1111 | $
1_000_000 | / 1_000 | $`,
    tableHeaders: ['Token Class', 'Syntax / Examples', 'Runtime Representation'],
    tableRows: [
      ['Decimal Integer', '0, 42, -15, 1_000_000', '64-bit signed two\'s complement immediate'],
      ['Hex / Binary Literal', '0xFF, 0x10_20, 0b1010_0101', 'Compiled directly to 64-bit imm64'],
      ['String Literal', '"Hello\\n", "Sum={total}\\n"', 'Length-prefixed UTF-8 descriptor in .rodata'],
      ['Identifier', 'total, _tmp, count_2', '8-byte quadword stack slot [RBP - 8*N]'],
      ['Comment / Separator', '# comment · \\n or ;', 'Discarded / terminates pipeline statement']
    ],
    details: [
      { label: 'Supported Escapes', text: 'String literals decode \\n (LF), \\t (TAB), \\r (CR), \\" (quote), and \\\\ (backslash) at compile time.' },
      { label: 'String Interpolation', text: 'Placeholders like {total} inside string literals routed to $ expand at compile time into static writes + print_int_raw.' }
    ]
  },
  {
    num: 3,
    title: 'State Storage & Stack Frame Allocation',
    summary: 'Non-consuming store operator (>) with deterministic Base Pointer (RBP) stack slots.',
    body: 'The store operator (>) copies the active stream head in RAX into a named local stack slot without consuming it. Every unique identifier receives a fixed 8-byte quadword offset relative to RBP inside the 512-byte prologue frame (up to 64 local variables per program).',
    codeSnippet: `# Non-consuming chain: x=10, y=15, z=35
10 > x | + 5 > y | + 20 > z
z | $`,
    tableHeaders: ['Stack Offset', 'Slot Assignment', 'Architectural Semantics'],
    tableRows: [
      ['[RBP + 0]', 'Saved Previous RBP', 'Standard SysV AMD64 frame pointer linkage'],
      ['[RBP - 8]', 'First Identifier (x)', '8-byte quadword local storage slot'],
      ['[RBP - 16]', 'Second Identifier (y)', '8-byte quadword local storage slot'],
      ['[RBP - 24]', 'Third Identifier (z)', '8-byte quadword local storage slot'],
      ['[RBP - 512]', 'Frame Base (RSP)', 'Static 512-byte stack frame allocated via sub rsp, 512']
    ],
    details: [
      { label: 'Non-Consuming Copy', text: 'Storing to a variable leaves RAX intact so subsequent pipes keep transforming the same value.' },
      { label: 'Zero Heap Allocation', text: 'All state lives in CPU registers and static stack slots — no malloc, free, or garbage collector.' },
      { label: 'Type Tracking', text: 'The compiler tracks whether each slot holds an INT or STRING descriptor and updates the type on reassignment.' }
    ]
  },
  {
    num: 4,
    title: 'Terminal Output Sink ($) & Integer Formatter',
    summary: 'Direct Linux sys_write dispatch with RAX preservation and zero-libc machine-code itoa.',
    body: 'The $ sink drains the active stream head directly to file descriptor 1 (stdout) via Linux sys_write (syscall 1). Both string and integer sinks preserve RAX across the syscall so pipelines can continue after emitting intermediate values.',
    codeSnippet: `# RAX is preserved across $ so intermediate tracing works seamlessly
10 | $ | * 2 | $ | + 5 | $

# Underlying machine code emitted for string sink:
; push rax          ; preserve stream head
; mov rdx, [rax]    ; load 8-byte length prefix
; lea rsi, [rax+8]  ; pointer to UTF-8 payload
; mov rdi, 1        ; fd = stdout
; mov rax, 1        ; __NR_sys_write
; syscall           ; 0F 05
; pop rax           ; restore stream head`,
    details: [
      { label: 'String Descriptors', text: 'Writes raw UTF-8 bytes directly from .rodata using the 8-byte little-endian length prefix.' },
      { label: 'Inlined print_int', text: 'Integer sinks call a compiler-emitted x86-64 routine that converts signed 64-bit integers to ASCII digits + newline.' },
      { label: 'Sign & Edge Handling', text: 'Detects negative values via test rax, rax / jns, negates, divides by 10 via div r8, and prepends ASCII "-".' },
      { label: 'Stream Preservation', text: 'Saving and restoring RAX ensures 10 | $ | + 5 evaluates to 15 instead of adding 5 to the byte count returned by sys_write.' }
    ]
  },
  {
    num: 5,
    title: 'Arithmetic, Bitwise, Shift & Unary Operators',
    summary: 'Signed 64-bit ALU, bitwise masks (&, ||, ^, ~), shifts (<<, >>), binary power (**), and unary ++/--/!.',
    body: 'All binary and unary operators execute directly in AMD64 registers. Binary operators load their right-hand operand into RBX and transform RAX; unary operators (++, --, ~, !) transform RAX in place with zero operand overhead.',
    codeSnippet: `0xFF | & 0b0000_1111 | << 4 | ++ > val
2 | ** 10 > kb
"val={val}, kb={kb}\\n" | $`,
    tableHeaders: ['Operator', 'Machine Bytes', 'Assembly Instruction', 'Semantics'],
    tableRows: [
      ['| + / - / *', '48 01 d8 / 29 d8 / 0f af c3', 'add / sub / imul rax, rbx', 'Signed 64-bit arithmetic'],
      ['| / and | %', '48 99 48 f7 fb', 'cqo; idiv rbx [; mov rax, rdx]', 'Signed quotient / remainder'],
      ['| ** [exp]', 'e8 <disp32>', 'call pow_int', 'Fast O(log exp) integer exponentiation'],
      ['| & / || / ^', '48 21 / 09 / 31 d8', 'and / or / xor rax, rbx', '64-bit bitwise AND, OR, XOR'],
      ['| << and | >>', '48 89 d9 48 d3 e0/f8', 'mov rcx, rbx; shl/sar rax, cl', 'Left / arithmetic right shift'],
      ['| ++ and | --', '48 ff c0 / 48 ff c8', 'inc rax / dec rax', 'In-place increment / decrement'],
      ['| ~ and | !', '48 f7 d0 / test; sete; movzx', 'not rax / logical invert', 'Bitwise NOT / boolean normalize (0↔1)']
    ],
    details: [
      { label: 'Zero-Division Safety', text: 'Dividing or taking modulo by 0 raises SIGFPE in native ELF binaries and an explicit Division by zero error in Studio.' },
      { label: 'Custom Exit Sink (!!)', text: 'Routing an integer to | !! invokes sys_exit(rax) immediately with that custom Linux exit code.' }
    ]
  },
  {
    num: 6,
    title: 'Decision Apertures (?) & Pattern Matching',
    summary: 'Keyword-free conditional branches, inline sub-pipelines, and multi-way pattern match tables.',
    body: 'Axil supports two forms of the ? decision aperture: a binary conditional branch comparing RAX against an operand with true/false arms, and a multi-branch pattern match table that dispatches against literal values with an optional _ wildcard catch-all.',
    codeSnippet: `# Form 1: Binary conditional with values or inline sub-pipelines
15 | ? [ < 18 : "Under 18\\n" | "Adult\\n" ] | $
7 > n
n | % 2 | ? [ == 0 : n | / 2 | $ | n | * 3 | + 1 | $ ]

# Form 2: Multi-branch pattern match table
1 > status
status | ? [
  0 : "IDLE\\n"
  1 : "RUNNING\\n"
  2 : "DEGRADED\\n"
  _ : "UNKNOWN\\n"
] | $`,
    tableHeaders: ['Operator', 'Signed Jump Opcode', 'Mnemonic', 'Condition'],
    tableRows: [
      ['<', '0F 8C', 'jl', 'Signed less than'],
      ['<=', '0F 8E', 'jle', 'Signed less than or equal'],
      ['>', '0F 8F', 'jg', 'Signed greater than'],
      ['>=', '0F 8D', 'jge', 'Signed greater than or equal'],
      ['==', '0F 84', 'je', 'Equal (ZF = 1)'],
      ['!=', '0F 85', 'jne', 'Not equal (ZF = 0)']
    ],
    details: [
      { label: 'Sub-Pipeline Arms', text: 'Both true and false arms may be literals, variable recalls, arithmetic ops, or complete multi-stage sub-pipelines with sinks.' },
      { label: 'Wildcard Fallback (_)', text: 'In pattern tables, _ matches when no earlier case equals the stream head.' }
    ]
  },
  {
    num: 7,
    title: 'Repetitive Streams & Loop Apertures (@)',
    summary: 'Turing-complete pre-test loops without while, for, or goto keywords.',
    body: 'The @ loop aperture repeatedly evaluates its comparison condition against the current stream head RAX. While true, the loop body executes sequentially — supporting arithmetic, stores, output sinks ($), and nested decision apertures (?) — then jumps unconditionally back to re-test RAX.',
    codeSnippet: `# Factorial (5! = 120)
5 > n
1 > acc
n | @ [ > 0 : acc | * n > acc | n | - 1 > n ]
acc | $

# Streaming countdown with $ sink inside loop body
3 > i
i | @ [ > 0 : i | $ | i | - 1 > i ]`,
    details: [
      { label: 'Loop Head Convention', text: 'The last expression in the loop body sets RAX for the next iteration\'s condition check (e.g., n | - 1 > n leaves updated n in RAX).' },
      { label: 'Inverse Branch Emission', text: 'The compiler emits the inverse conditional jump (e.g., jle for >) at loop_top to exit directly to loop_exit.' },
      { label: 'Full Aperture Nesting', text: 'Loop bodies may freely invoke $ sinks and ? conditional branches.' }
    ]
  },
  {
    num: 8,
    title: 'Complete Formal EBNF Grammar',
    summary: 'Concise formal EBNF production rules governing the core Axil v10.2.0 syntax.',
    body: 'Every valid Axil core pipeline conforms to the following Extended Backus-Naur Form (EBNF) grammar:',
    codeSnippet: `program         = { statement ( "\\n" | ";" ) } ;
statement       = stream_head { pipe_op | store_op } ;
stream_head     = literal | IDENT ;

pipe_op         = "|" ( sink | arith_op | branch_op | match_op | loop_op ) ;
store_op        = ">" IDENT ;
sink            = "$" ;

arith_op        = ( "+" | "-" | "*" | "/" | "%" ) operand ;
branch_op       = "?" "[" cmp_op operand ":" inline_seq "|" inline_seq "]" ;
match_op        = "?" "[" { ( operand | "_" ) ":" inline_seq "\\n" } "]" ;
loop_op         = "@" "[" cmp_op operand ":" loop_body "]" ;

inline_seq      = { stream_head | pipe_op | store_op | sink } ;
loop_body       = { stream_head | pipe_op | store_op | sink | branch_op } ;
cmp_op          = "<" | "<=" | ">" | ">=" | "==" | "!=" ;

operand         = INT | IDENT ;
literal         = INT | STRING ;
INT             = [ "-" ] digit { digit } ;
STRING          = '"' { string_char | escape_seq } '"' ;
IDENT           = ( letter | "_" ) { letter | digit | "_" } ;`
  },
  {
    num: 9,
    title: 'ELF64 Container & Virtual Memory Map',
    summary: '64-byte Ehdr and 56-byte Phdr packed directly into a standalone Linux ET_EXEC binary.',
    body: 'The Axil compiler emits self-contained Linux x86-64 ELF64 executables with zero external linkers (no ld, gold, or lld) and zero shared library dependencies. A single PT_LOAD segment maps the entire file at virtual address 0x400000 with execution entry at 0x400080.',
    tableHeaders: ['ELF Component', 'Size', 'File Offset', 'Key Header Fields'],
    tableRows: [
      ['Elf64_Ehdr', '64 B', '0x0000', 'e_ident: \\x7fELF (64-bit SysV), e_type: ET_EXEC (2), e_entry: 0x400080'],
      ['Elf64_Phdr', '56 B', '0x0040', 'p_type: PT_LOAD (1), p_flags: PF_R|PF_W|PF_X (7), p_vaddr: 0x400000'],
      ['Alignment Pad', '8 B', '0x0078', 'Zero bytes aligning .text entry point to 16-byte boundary (0x0080)'],
      ['.text Segment', 'Variable', '0x0080', 'x86-64 machine opcodes, stream pipelines, and inlined print_int'],
      ['.rodata Segment', 'Variable', 'Post-.text', 'Length-prefixed UTF-8 string descriptors ([uint64 len][bytes])']
    ],
    details: [
      { label: 'RIP-Relative Addressing', text: 'String literals are addressed via lea rax, [rip + disp32], resolved in a single fixup pass after .text sizing.' },
      { label: 'Minimal Footprint', text: 'A complete native "Hello, World!" ELF64 binary compiles to ~212 bytes on disk.' }
    ]
  },
  {
    num: 10,
    title: 'System V AMD64 Register Map & Kernel ABI',
    summary: 'Fixed hardware register roles and raw Linux kernel syscall calling convention.',
    body: 'Axil avoids complex register-allocation graph coloring by assigning fixed, deterministic architectural roles to AMD64 general-purpose registers, aligned with the Linux System V AMD64 syscall ABI.',
    tableHeaders: ['Register', 'Axil Role', 'Syscall / Hardware Usage'],
    tableRows: [
      ['RAX', 'Active Stream Head', 'Accumulator & Linux syscall number (1=write, 60=exit)'],
      ['RBX', 'Right-Hand Operand', 'Loaded prior to add, sub, imul, idiv, and cmp'],
      ['RBP', 'Stack Frame Base', 'Fixed anchor for local variable slots [RBP - 8*N]'],
      ['RSP', 'Stack Pointer', 'Decremented by 512 bytes in prologue; scratch buffer'],
      ['RDI / RSI / RDX', 'Syscall Arguments 1-3', 'fd (1), buffer pointer, byte count; RDX also holds idiv remainder'],
      ['R8 / R9D', 'Integer Formatter', 'Divisor constant (10) and negative sign flag inside print_int']
    ]
  },
  {
    num: 11,
    title: 'Compiler CLI, Diagnostics & Error Reference',
    summary: 'Command-line flags, binary introspection tools, and compile-time error diagnostics.',
    body: 'As of v10.2.0 (100% zero Python across the entire repository), the self-hosted native compilers axilc.exe (61.4 KB), axilc_stage2 (58.9 KB Linux ELF64), and lesilc.exe (25.6 KB) compile directly to Linux W^X ELF64, Windows PE32+ (.exe and .dll), and Android 14–16 Bionic arm64-v8a .so, Dalvik classes.dex, and 18 KB Material 3 APKs with zero Python, zero Java, zero Kotlin, and zero Gradle.',
    codeSnippet: `# Zero-Python native compiler (Win64 .exe, .dll, Android .so, or Linux ELF64)
./axil-lang/bin/axilc.exe program.axil -o program.exe
./axil-lang/bin/axilc.exe mathlib.axil -o mathlib.dll

# Stage 0 multi-target & inspection flags
python3 axil-lang/bootstrap/axilc.py program.axil --dump-tokens --dump-asm --readelf --dump-hex`,
    tableHeaders: ['Flag / Error', 'Type', 'Behavior / Cause'],
    tableRows: [
      ['-o <path>', 'CLI Option', 'Sets output ELF binary path (defaults to source basename)'],
      ['--readelf', 'CLI Flag', 'Decodes and prints Elf64_Ehdr and Elf64_Phdr fields'],
      ['--dump-asm', 'CLI Flag', 'Prints virtual-addressed x86-64 assembly log'],
      ['--dump-hex', 'CLI Flag', 'Prints 16-byte aligned hexadecimal + ASCII dump'],
      ['--dump-tokens', 'CLI Flag', 'Prints full lexical token stream with line:col positions'],
      ['NameError', 'Diagnostic', 'Thrown when referencing an identifier before storing to it with >'],
      ['SyntaxError', 'Diagnostic', 'Reports exact line:col for malformed tokens, strings, or apertures']
    ]
  },
  {
    num: 12,
    title: 'Axil v4.0+ Multi-Target & Optimizer Architecture',
    summary: '19 zero-memory register slots (11 GPRs + XMM8–15), GVN/comptime, AVX2 prefetcht0, Arena/RingBuf/io_uring, 9 targets, and zero-Python self-hosting.',
    body: 'Axil & Lesil v10.2.0 deliver a complete, 100% zero-Python self-hosting multi-target systems and mobile platform with pure-Axil/Lesil compiler sources and 21/21 native verification checks.',
    details: [
      { label: '19 Zero-Memory Register Slots', text: '11 pinned GPRs plus 1-cycle vmovq spilling to XMM8–XMM15, single-pass GVN/CSE, comptime stream folding, dead-branch elimination, 64-token leaf inlining, and AVX2 prefetcht0.' },
      { label: 'Zero-Python Native Toolchain', text: 'Standalone axilc.exe (68.6 KB), axilfmt.exe (3.1 KB), and axillint.exe (3.6 KB) compile and verify Axil programs without Python, GCC, LLVM, or NDK.' },
      { label: '9 Verified Binary Targets', text: 'Linux W^X ELF64, Windows PE32+ (.exe & .dll), Android 14–16 16 KB-aligned .so (arm64-v8a & x86_64) + arm64 PIE + 100% Java-free Dalvik classes.dex, and WASM+WASI.' },
      { label: 'Systems Runtime & Safety', text: 'Bump-Pointer Arena, Lock-Free RingBuf, Linux io_uring in lib/std.axil, zero-cost --safe bounds elision, --strict borrow/UAF checks, and --pgo-gen/--pgo-use.' }
    ]
  },
  {
    num: 13,
    title: 'Lesil Application Language Specification (v10.2.0)',
    summary: 'Zero-GC, data-oriented application language compiling directly onto Axil with lexical regions, SoA table<T> SIMD fusion, exhaustive match, and self-hosted lesilc.lesil.',
    body: 'Lesil (.lesil) is the high-level application language built directly on top of Axil. Its pure-Axil compiler (lesilc.exe, 26.6 KB) and self-hosted compiler (lesilc.lesil, 7.1 KB, stage2 == stage3 SHA-256 verified) lower ergonomic application code into register-friendly Axil pipelines with zero GC, zero runtime VM, and zero Python.',
    codeSnippet: `table Tx { amount: i64, settled: i64 }
enum Mode { Fast, Safe }
fn main() {
    let k = comptime (2 ** 10)
    Tx.push(40, 1); Tx.push(50, 1)
    let total = Tx |> where(t => t.settled == 1) |> map(t => t.amount * 2) |> sum()
    print(total + k)
}`,
    tableHeaders: ['Construct', 'Syntax', 'Lowering & Guarantee'],
    tableRows: [
      ['Lexical Region', 'region r { let p = region_alloc(64) }', '1-cycle bump-pointer arena; compile-time RegionEscapeError on leak'],
      ['SoA Table + Fusion', 'Tx |> where(...) |> map(...) |> sum()/count()', '32B-aligned columns fused into one flat Axil @ loop (zero intermediate allocs)'],
      ['Algebraic Enum & Match', 'enum Mode { Fast, Safe }; match m { ... }', 'Unboxed integer tags; compile-time ExhaustivenessError on missing variants'],
      ['Comptime & Generics', 'comptime (2 ** 10); fn add_t<T>(a: T, b: T)', 'Evaluated at compile time; zero-cost monomorphized subroutines'],
      ['Compile-Time PAL', '@target("linux"|"windows"|"android"|"wasm")', 'Dead targets pruned at compile time (zero runtime branch cost)'],
      ['Inline Axil Interop', 'axil { 7 | * 6 > raw }', 'Direct zero-overhead escape hatch to Axil registers, SIMD, and syscalls']
    ],
    details: [
      { label: 'Single-Command Native Build', text: 'Run lesilc.exe build app.lesil -o app.exe to compile .lesil -> .axil -> native binary in one step with zero Python.' },
      { label: '10-Module Zero-Dep Stdlib', text: 'Ships std/core, io, mem, table, net (io_uring / Win64 IOCP), json, pal, ui/android, ui/desktop (Win32 / Wayland), and ui/wasm.' },
      { label: 'Self-Hosted Fixed Point', text: 'lesil-lang/compiler/lesilc.lesil compiles itself to a 7,168 B native binary with bit-for-bit identical stage2 == stage3 SHA-256 hashes.' }
    ]
  }
];
