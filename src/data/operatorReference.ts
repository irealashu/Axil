export interface OperatorDoc {
  symbol: string;
  name: string;
  category: 'Stream & Sinks' | 'Memory & Subroutines' | 'Arithmetic & Power' | 'Bitwise & Shifts' | 'Unary Transforms' | 'Control Flow';
  syntax: string;
  x86: string;
  description: string;
  example: string;
}

export const OPERATOR_REFERENCE: OperatorDoc[] = [
  // Stream & Sinks
  {
    symbol: '|',
    name: 'Stream Pipe',
    category: 'Stream & Sinks',
    syntax: '<head> | <op>',
    x86: 'RAX pipeline handoff',
    description: 'Forwards the active stream head in RAX strictly left-to-right into the next operation, aperture, or sink.',
    example: '10 | + 20 | * 2 | $'
  },
  {
    symbol: '>',
    name: 'Non-Consuming Store',
    category: 'Stream & Sinks',
    syntax: '<expr> > <ident>',
    x86: 'mov [rbp - 8*N], rax',
    description: 'Copies RAX into a deterministic 8-byte stack slot without consuming the active stream value.',
    example: '10 > x | + 5 > y\n"x={x}, y={y}\\n" | $'
  },
  {
    symbol: '$',
    name: 'Stdout Sink (RAX-Preserving)',
    category: 'Stream & Sinks',
    syntax: '<expr> | $',
    x86: 'push rax; sys_write(1); pop rax',
    description: 'Emits strings (with compile-time {var} interpolation) or signed 64-bit ints to stdout while preserving RAX.',
    example: '10 | $ | * 2 | $ | + 5 | $'
  },
  {
    symbol: '!!',
    name: 'Custom Exit Sink',
    category: 'Stream & Sinks',
    syntax: '<int_expr> | !!',
    x86: 'mov rdi, rax; mov eax, 60; syscall',
    description: 'Terminates the Linux process immediately using the current stream head RAX as the exit status code.',
    example: '"Exiting with status 42\\n" | $\n42 | !!'
  },
  {
    symbol: '!$',
    name: 'Error Sink (stderr)',
    category: 'Stream & Sinks',
    syntax: '<str_expr> | !$',
    x86: 'sys_write(2, buf, len); sys_exit(1)',
    description: 'Writes the message to stderr (fd = 2) and terminates immediately with exit code 1.',
    example: '"Syntax error\\n" | !$'
  },
  {
    symbol: '$$ (a,b,c,d)',
    name: 'Raw Kernel Syscall Sink',
    category: 'Stream & Sinks',
    syntax: '<num> | $$ (rdi, rsi, rdx, r10)',
    x86: 'mov rdi..r10; syscall (0f 05)',
    description: 'Invokes any Linux x86-64 syscall using RAX as the syscall number and up to 4 arguments; return value lands in RAX.',
    example: '257 | $$ (-100, arg1, 0, 0) > fd\n0 | $$ (fd, 0x500000, 4096, 0) > n'
  },

  // Memory & Subroutines
  {
    symbol: '[1 / [4 / [8',
    name: 'Memory Read Aperture',
    category: 'Memory & Subroutines',
    syntax: '<addr> | [1  (or [4, [8)',
    x86: 'movzx rax, byte [rax] / mov eax, [rax] / mov rax, [rax]',
    description: 'Dereferences the address in RAX at 1-, 4-, or 8-byte width from the .bss arena (0x500000–0x6FFFFF) back into RAX.',
    example: '0x500000 | [1 | $'
  },
  {
    symbol: ']1 / ]4 / ]8',
    name: 'Memory Write Aperture',
    category: 'Memory & Subroutines',
    syntax: '<val> | ]1 <addr_or_slot>',
    x86: 'mov byte/dword/qword [rdi], al/eax/rax',
    description: 'Writes the low 8, 32, or 64 bits of RAX into the memory address held in a stack slot or immediate.',
    example: '0x500000 > ptr\n0x41 | ]1 ptr'
  },
  {
    symbol: '::name [ ... ]',
    name: 'Subroutine Definition',
    category: 'Memory & Subroutines',
    syntax: '::emit1 [ ]1 ptr; ptr | ++ > ptr ]',
    x86: 'jmp skip; sub_name: ...; ret',
    description: 'Defines a callable routine with a forward skip jump and ret. Supports forward calls and recursion.',
    example: '::double [ * 2 ]\n21 | -> double | $'
  },
  {
    symbol: '-> name',
    name: 'Subroutine Call',
    category: 'Memory & Subroutines',
    syntax: '<expr> | -> name',
    x86: 'call rel32 (e8 <rel32>)',
    description: 'Calls a subroutine passing RAX in and returning the updated RAX out.',
    example: '0x41 | -> emit1'
  },

  // Arithmetic & Power
  {
    symbol: '+',
    name: 'Signed Addition',
    category: 'Arithmetic & Power',
    syntax: '| + <operand>',
    x86: 'add rax, rbx (48 01 d8)',
    description: 'Adds a 64-bit signed integer literal or variable to RAX.',
    example: '1_000 | + 250 | $'
  },
  {
    symbol: '-',
    name: 'Signed Subtraction',
    category: 'Arithmetic & Power',
    syntax: '| - <operand>',
    x86: 'sub rax, rbx (48 29 d8)',
    description: 'Subtracts a 64-bit signed operand from RAX.',
    example: '100 | - 37 | $'
  },
  {
    symbol: '*',
    name: 'Signed Multiplication',
    category: 'Arithmetic & Power',
    syntax: '| * <operand>',
    x86: 'imul rax, rbx (48 0f af c3)',
    description: 'Multiplies RAX by a 64-bit signed operand.',
    example: '12 | * 12 | $'
  },
  {
    symbol: '/',
    name: 'Signed Integer Division',
    category: 'Arithmetic & Power',
    syntax: '| / <operand>',
    x86: 'cqo; idiv rbx (48 99 48 f7 fb)',
    description: 'Divides RAX by RBX, truncating toward zero. Dividing by 0 raises SIGFPE.',
    example: '-7 | / 2 | $'
  },
  {
    symbol: '%',
    name: 'Signed Modulo (Remainder)',
    category: 'Arithmetic & Power',
    syntax: '| % <operand>',
    x86: 'cqo; idiv rbx; mov rax, rdx',
    description: 'Computes the signed division remainder from RDX into RAX.',
    example: '17 | % 5 | $'
  },
  {
    symbol: '**',
    name: 'Integer Exponentiation',
    category: 'Arithmetic & Power',
    syntax: '| ** <operand>',
    x86: 'call pow_int (O(log exp))',
    description: 'Raises RAX to a non-negative integer exponent using fast binary exponentiation in pure x86-64 machine code.',
    example: '2 | ** 10 | $'
  },

  // Bitwise & Shifts
  {
    symbol: '&',
    name: 'Bitwise AND',
    category: 'Bitwise & Shifts',
    syntax: '| & <operand>',
    x86: 'and rax, rbx (48 21 d8)',
    description: 'Masks bits in RAX against RBX — ideal for flag checks and byte extraction.',
    example: '0xFF | & 0b0000_1111 | $'
  },
  {
    symbol: '||',
    name: 'Bitwise OR',
    category: 'Bitwise & Shifts',
    syntax: '| || <operand>',
    x86: 'or rax, rbx (48 09 d8)',
    description: 'Sets bits in RAX using RBX without conflicting with the single-pipe stream operator.',
    example: '0b1010 | || 0b0101 | $'
  },
  {
    symbol: '^',
    name: 'Bitwise XOR',
    category: 'Bitwise & Shifts',
    syntax: '| ^ <operand>',
    x86: 'xor rax, rbx (48 31 d8)',
    description: 'Toggles bits in RAX where RBX has 1 bits.',
    example: '0b1111 | ^ 0b0101 | $'
  },
  {
    symbol: '<<',
    name: 'Bitwise Left Shift',
    category: 'Bitwise & Shifts',
    syntax: '| << <operand>',
    x86: 'mov rcx, rbx; shl rax, cl',
    description: 'Shifts RAX left by the low 6 bits of RBX (fast multiply by 2^n).',
    example: '1 | << 8 | $'
  },
  {
    symbol: '>>',
    name: 'Arithmetic Right Shift',
    category: 'Bitwise & Shifts',
    syntax: '| >> <operand>',
    x86: 'mov rcx, rbx; sar rax, cl',
    description: 'Sign-preserving arithmetic right shift of RAX by RBX bits.',
    example: '256 | >> 3 | $'
  },

  // Unary Transforms
  {
    symbol: '++',
    name: 'Increment',
    category: 'Unary Transforms',
    syntax: '| ++',
    x86: 'inc rax (48 ff c0)',
    description: 'Increments RAX by 1 in a single 3-byte instruction with no operand.',
    example: '41 | ++ | $'
  },
  {
    symbol: '--',
    name: 'Decrement',
    category: 'Unary Transforms',
    syntax: '| --',
    x86: 'dec rax (48 ff c8)',
    description: 'Decrements RAX by 1 in a single 3-byte instruction with no operand.',
    example: '10 | -- | -- | $'
  },
  {
    symbol: '~',
    name: 'Bitwise NOT',
    category: 'Unary Transforms',
    syntax: '| ~',
    x86: 'not rax (48 f7 d0)',
    description: 'Inverts all 64 bits of RAX (one\'s complement: ~n == -(n + 1)).',
    example: '0 | ~ | $'
  },
  {
    symbol: '!',
    name: 'Logical NOT',
    category: 'Unary Transforms',
    syntax: '| !',
    x86: 'test rax, rax; sete al; movzx rax, al',
    description: 'Normalizes RAX into a boolean: 0 becomes 1, any non-zero value becomes 0.',
    example: '0 | ! | $; 99 | ! | $'
  },

  // Control Flow
  {
    symbol: '? [cmp : a | b]',
    name: 'Conditional Aperture',
    category: 'Control Flow',
    syntax: '| ? [ <cmp> <op> : <true> | <false> ]',
    x86: 'cmp rax, rbx; jcc lbl_true',
    description: 'Keyword-free branching supporting <, <=, >, >=, ==, != and full inline sub-pipelines in both arms.',
    example: '15 | ? [ < 18 : "Under 18\\n" | "Adult\\n" ] | $'
  },
  {
    symbol: '? [val : arm]',
    name: 'Pattern Match Table',
    category: 'Control Flow',
    syntax: '| ? [ 0 : ... \\n _ : ... ]',
    x86: 'cmp rax, rbx; jne match_next',
    description: 'Multi-branch value matching with _ acting as the wildcard catch-all arm.',
    example: '1 > s\ns | ? [\n  0 : "IDLE\\n"\n  1 : "RUNNING\\n"\n  _ : "OTHER\\n"\n] | $'
  },
  {
    symbol: '@ [cmp : body]',
    name: 'Loop Aperture',
    category: 'Control Flow',
    syntax: '| @ [ <cmp> <op> : <body> ]',
    x86: 'loop_top: cmp; jcc_inv exit; ... jmp',
    description: 'Pre-test Turing-complete loop supporting arithmetic, stores, $ sinks, and nested apertures.',
    example: '3 > i\ni | @ [ > 0 : i | $ | i | -- > i ]'
  }
];
