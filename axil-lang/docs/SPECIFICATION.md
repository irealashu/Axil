# Axil Language Specification v1.1
**An Original, Keyword-Free, Stream-Directional Systems Programming Language**

---

## 1. Executive Summary & Design Principles

Axil is an original, keyword-free, stream-directional programming language designed for direct machine execution on Linux x86-64 architecture. Axil rejects the syntactic complexity of traditional imperative languages:

- **No English Keywords**: Keywords such as `if`, `else`, `while`, `for`, `let`, `var`, `def`, `fn`, and `return` do not exist.
- **Strict Left-to-Right Associativity**: All expressions evaluate strictly from left to right. There are no operator precedence hierarchies.
- **Direct Kernel Syscalls**: Code emits bare machine code targeting Linux System V AMD64 ABI kernel syscalls (`sys_write`, `sys_exit`). No C standard library (`libc`), runtime startup code (`crt1.o`), or dynamic linkers are required.
- **Deterministic Resource Footprint**: Local variables reside in fixed, statically allocated stack frame slots relative to the Base Pointer (`RBP`).

---

## 2. Lexical Structure

### 2.1 Character Set, Whitespace & Separators
Axil source files are encoded in standard UTF-8. Spaces, tabs, and carriage returns act purely as token delimiters. Statements are separated by newlines (`\n`) or semicolons (`;`).

### 2.2 Comments
Comments begin with a hash character (`#`) and continue to the end of the line:
```axil
# Full-line comment in Axil
10 | + 20 > total # Inline comment: sets total = 30
```

### 2.3 Literals
- **Signed 64-bit Integer Literals**: Standard decimal notation including negative literals (`0`, `42`, `-15`, `1000000`).
- **String Literals**: Enclosed in double quotes (`"..."`) with compile-time escape decoding:
  - `\n`: Line feed (`0x0A`)
  - `\t`: Horizontal tab (`0x09`)
  - `\r`: Carriage return (`0x0D`)
  - `\"`: Double quote (`0x22`)
  - `\\`: Backslash (`0x5C`)

### 2.4 Identifiers
Identifiers name local 8-byte stack slots. They begin with an ASCII letter (`a-z`, `A-Z`) or underscore (`_`), followed by letters, digits (`0-9`), and underscores.

---

## 3. Stream Pipeline Evaluation Model

Every statement begins with a **Stream Head** (integer literal, string literal, or identifier) loaded into CPU register `RAX`. The pipe operator (`|`) forwards `RAX` left-to-right into operations, apertures, or sinks:

```axil
# ((10 + 20) * 2) = 60
10 | + 20 | * 2 > total | $
```

---

## 4. State Management: The Store Operator (`>`)

The store operator (`>`) copies `RAX` into a named local stack slot without consuming the stream head:
```axil
# x = 10, y = 15, z = 35
10 > x | + 5 > y | + 20 > z
```
Each unique identifier receives a fixed quadword slot `[RBP - 8]`, `[RBP - 16]`, ..., up to 64 slots inside the 512-byte prologue frame (`sub rsp, 512`).

---

## 5. Output Sink: The System Out Sink (`$`)

The `$` sink drains `RAX` directly to Linux stdout (`fd = 1`) via `sys_write` (`syscall 1`, opcode `0F 05`):
- **Strings**: Reads the 8-byte length prefix from `[RAX]` and payload from `[RAX + 8]`.
- **Integers**: Invokes the compiler-emitted zero-libc `print_int` routine to format signed 64-bit decimal ASCII digits + `\n`.
- **RAX Preservation**: Both string and integer sinks preserve `RAX` across `sys_write`, enabling non-destructive tracing such as `10 | $ | * 2 | $ | + 5 | $`.

---

## 6. Arithmetic & Remainder Apertures

All arithmetic operates on signed 64-bit two's complement integers in `RAX` and `RBX`:

| Operator | Syntax | Native x86-64 Instruction | Semantics |
|---|---|---|---|
| Addition | `\| + [operand]` | `add rax, rbx` | Adds operand to active stream |
| Subtraction | `\| - [operand]` | `sub rax, rbx` | Subtracts operand from active stream |
| Multiplication | `\| * [operand]` | `imul rax, rbx` | Signed 64-bit multiplication |
| Division | `\| / [operand]` | `cqo; idiv rbx` | Signed quotient (truncated toward zero) |
| Remainder (Modulo) | `\| % [operand]` | `cqo; idiv rbx; mov rax, rdx` | Signed remainder from `RDX` |

---

## 7. Decision Apertures (`?`) & Pattern Matching

### 7.1 Conditional Branching
```axil
| ? [ <cmp> <operand> : <true_pipeline> | <false_pipeline> ]
```
Supported comparisons: `<`, `<=`, `>`, `>=`, `==`, `!=`. Both true and false arms support literals, variable recalls, arithmetic ops, and full inline sub-pipelines with `$`:
```axil
15 | ? [ < 18 : "Under 18\n" | "Adult\n" ] | $
7 > n
n | % 2 | ? [ == 0 : n | / 2 | $ | n | * 3 | + 1 | $ ]
```

### 7.2 Multi-Branch Pattern Match Tables
```axil
1 > status
status | ? [
  0 : "IDLE\n"
  1 : "RUNNING\n"
  2 : "DEGRADED\n"
  _ : "UNKNOWN\n"
] | $
```
`_` acts as the default catch-all arm when no earlier case matches `RAX`.

---

## 8. Repetitive Streams: The Loop Aperture (`@`)

Loops achieve Turing-completeness without `while`, `for`, or `goto`:
```axil
| @ [ <cmp> <operand> : <loop_body> ]
```
Loop bodies support arithmetic, variable stores (`>`), output sinks (`$`), and nested decision apertures (`?`):
```axil
# Factorial (5! = 120)
5 > n
1 > acc
n | @ [ > 0 : acc | * n > acc | n | - 1 > n ]
acc | $

# Streamed countdown
3 > i
i | @ [ > 0 : i | $ | i | - 1 > i ]
```

---

## 9. Formal EBNF Grammar

```ebnf
program         = { statement ( "\n" | ";" ) } ;
statement       = stream_head { pipe_op | store_op } ;
stream_head     = literal | IDENT ;

pipe_op         = "|" ( sink | arith_op | branch_op | match_op | loop_op ) ;
store_op        = ">" IDENT ;
sink            = "$" ;

arith_op        = ( "+" | "-" | "*" | "/" | "%" ) operand ;
branch_op       = "?" "[" cmp_op operand ":" inline_seq "|" inline_seq "]" ;
match_op        = "?" "[" { ( operand | "_" ) ":" inline_seq "\n" } "]" ;
loop_op         = "@" "[" cmp_op operand ":" loop_body "]" ;

inline_seq      = { stream_head | pipe_op | store_op | sink } ;
loop_body       = { stream_head | pipe_op | store_op | sink | branch_op } ;
cmp_op          = "<" | "<=" | ">" | ">=" | "==" | "!=" ;

operand         = INT | IDENT ;
literal         = INT | STRING ;
INT             = [ "-" ] digit { digit } ;
STRING          = '"' { string_char | escape_seq } '"' ;
IDENT           = ( letter | "_" ) { letter | digit | "_" } ;
```

---

## 10. Compiler CLI & Diagnostics

```bash
python3 axil-lang/src/axilc.py <source.axil> [-o <binary>] [--readelf] [--dump-asm] [--dump-hex] [--dump-tokens]
```
Flags may appear in any order relative to the input file. Undefined identifiers raise `NameError` with exact `line:col`; malformed syntax raises `SyntaxError` with exact `line:col`.
