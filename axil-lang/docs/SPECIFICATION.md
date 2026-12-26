# Axil Language Specification (v2.1)
**A Keyword-Free, Stream-Directional Systems Programming Language**

---

## 1. Execution Model & Design Principles

Axil is a keyword-free, stream-directional systems language compiled directly to standalone native machine code (Linux ELF64, Windows PE32+, macOS Mach-O 64-bit, and WebAssembly WASI) with zero external linker or `libc` dependencies.

- **No English Keywords**: Control flow, definitions, and I/O use symbolic apertures (`?`, `@`, `::`, `->`, `$`, `!$`, `!!`, `$$`, `<<`).
- **Strict Left-to-Right Associativity**: Every pipeline evaluates strictly from left to right with **no operator precedence hierarchy**. For example, `2 | + 3 | * 4` always evaluates as `(2 + 3) * 4 = 20`.
- **64-Bit Stream Head (`ACC`)**: Every statement initializes the active stream head (`RAX` on x86-64, `X0` on ARM64, evaluation stack top in WASM) and threads it through `|` pipes.
- **Deterministic Memory Layout**: Local variables occupy pinned callee-saved registers (`V0..V7`) or fixed 8-byte stack slots (`[RBP - 8*N]`). Programs also receive a statically mapped 2 MB zero-initialized `.bss` arena (`0x500000`–`0x6FFFFF` on native x86-64 targets).

---

## 2. Lexical Structure

- **Encoding**: UTF-8. Spaces, tabs (`\t`), and `\r` are whitespace delimiters. Statements terminate at `\n` or `;`.
- **Comments**: `#` begins a line comment running to `\n`.
- **Integer Literals**: Decimal (`0`, `42`, `-15`, `9223372036854775807`) and hexadecimal (`0x500000`, `0xFF`).
- **String Literals**: Double-quoted `"..."` with escape decoding (`\n`, `\t`, `\r`, `\"`, `\\`) and optional `{ident}` variable interpolation when routed to `$`.
  - **Memory Representation**: Length-prefixed UTF-8 in `.rodata` — `[len: u64 (8 bytes)][utf8_bytes][0x00 NUL terminator]`.
- **Identifiers**: `[A-Za-z_][A-Za-z0-9_]*`. Predefined read-only CLI symbols: `argc`, `arg1`, `arg2`, `arg3`.

---

## 3. Types & Integer Overflow Semantics

- **Integers (`INT`)**: 64-bit two's-complement values. Addition (`+`), subtraction (`-`), and multiplication (`*`) wrap modulo $2^{64}$.
  - Signed division `/` and remainder `%` truncate toward zero (x86-64 `idiv` semantics).
  - Unsigned division `/+` and remainder `%+` treat both operands as unsigned 64-bit integers (`u64`).
- **Floating-Point (`f64`)**: Raw IEEE-754 double-precision bit patterns stored in 64-bit integer registers/slots, operated on with `+f`, `-f`, `*f`, `/f` (SSE2 `addsd`/`subsd`/`mulsd`/`divsd`).
- **Strings (`STRING`)**: 64-bit address pointing to a length-prefixed `.rodata` record.
- **Variable Initialization**: A variable is created on first store (`> name`) and holds a 64-bit value. Reading an undefined identifier is a compile-time `NameError` with exact `line:col`.

---

## 4. Complete Operator Reference

| Category | Operator | Semantics |
| :--- | :--- | :--- |
| **Pipeline / State** | `\|` | Forward stream head left-to-right |
| | `> ident` | Store stream head into `ident` without clobbering `ACC` |
| **Arithmetic** | `+`, `-`, `*` | 64-bit wrapping add, subtract, multiply |
| | `/`, `%` | Signed 64-bit division and remainder (truncating toward zero) |
| | `/+`, `%+` | Unsigned 64-bit division and remainder |
| | `**` | 64-bit integer exponentiation |
| **Bitwise & Unary** | `&`, `\|\|`, `^` | Bitwise AND, OR, XOR |
| | `<<`, `>>` | Logical left shift, arithmetic right shift |
| | `~`, `!`, `++`, `--` | Bitwise NOT, logical NOT (`0 -> 1`, nonzero `-> 0`), increment, decrement |
| **IEEE-754 Float** | `+f`, `-f`, `*f`, `/f` | Scalar `f64` add, sub, mul, div |
| **Atomics** | `+!` | Atomic fetch-and-add (`lock xadd [ACC], operand`) |
| **Memory Apertures** | `[1`, `[4`, `[8`, `[32` | Load 1-byte (`u8`), 4-byte (`u32`), 8-byte (`u64`), or 32-byte AVX2 vector from `[ACC]` |
| | `]1`, `]4`, `]8`, `]32` | Store 1/4/8/32 bytes from `ACC` (or `YMM0`) to `[addr_operand]` |
| **Control Flow** | `? [ cmp op : t \| f ]` | Conditional branch (`<`, `<=`, `>`, `>=`, `==`, `!=`); supports nested `?` |
| | `? [ k1 : a1 ... _ : d ]` | Multi-arm pattern match with `_` catch-all |
| | `@ [ cmp op : body ]` | Pre-test loop aperture |
| **Subroutines** | `::name [ body ]` | Define subroutine `name` (frameless if non-recursive; auto-saved vars if recursive) |
| | `-> name` | Invoke subroutine `name` (receives and returns value in `ACC`) |
| **I/O & OS** | `$` | Print `ACC` to stdout (preserves `ACC`) |
| | `!$` | Write error stream to stderr and exit with code 1 |
| | `!!` | Exit process immediately with exit code `ACC & 0xFF` |
| | `$$ (a, b, ...)` | Raw OS syscall (up to 6 ABI arguments; syscall number in `ACC`) |
| **Preprocessor** | `<< "file.axil"` | Cycle-guarded file import |
| | `::S { f: 0, ... }` | Compile-time struct field offset map (`S.f` expands to integer offset) |

---

## 5. Compact 32-Bit Linear Stream IR (V-ISA)

Every source program lowers into a contiguous Structure-of-Arrays 32-bit IR word stream before optimization and code generation:

```text
[ opcode : 8 bits ][ dst_vreg : 4 bits ][ src_vreg : 4 bits ][ imm16 : 16 bits ]
```

- `v0` represents `ACC` (stream head); `v1..v15` represent named variables.
- The mandatory **IR Verification Pass (`verify_ir`)** validates every opcode, virtual-register binding, word/line parity, and liveness interval (`first_def <= last_use`, `refs > 0`) before machine code emission.

---

## 6. Compilation Modes & CLI

| Mode / Flag | Semantics |
| :--- | :--- |
| `-O0` | Unoptimized baseline (all variables on stack, no unrolling/SPCDD/SROA/magic-div/DCE) for differential verification |
| `-O2` (default) | Full optimization pipeline (8-GPR regalloc, SCEV, AVX2, `cmovcc`, TCO, inlining, LICM, GPR-SROA, SPCDD) |
| `--safe` | Injects runtime hardware traps (`ud2` on x86-64) for division-by-zero and low-address (`< 4096`) null/arena dereferences |
| `--strict` | Runs static safety analysis (div-by-zero, string type errors, use-before-init, arena bounds, mixed atomic/non-atomic, use-after-close, raw syscall warnings) |
| `--unsafe` | Explicit opt-in for unrestricted raw pointer arithmetic and raw `$$` kernel syscalls |
| `--verify-ir` | Explicitly prints IR verification pass results |
| `--target <t>` | `linux-x86_64`, `windows-x86_64-native`, `windows-x86_64`, `darwin-arm64`, `darwin-x86_64`, `wasm32` |
