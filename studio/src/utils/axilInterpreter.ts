/**
 * Axil Stream Interpreter, Lexer & Machine Simulator (v1.2)
 * Strictly adheres to Axil Language Specification v1.2 and Linux System V AMD64 ABI
 */

export interface AsmLine {
  addr: string;
  instruction: string;
  comment?: string;
}

export interface TokenInfo {
  type: string;
  val: string;
  line: number;
  col: number;
}

export interface ExecutionResult {
  stdout: string;
  exitCode: number;
  binaryBytes: number;
  registers: {
    rax: string;
    rbx: string;
    rbp: string;
    rsp: string;
    rdi: string;
    rsi: string;
    rdx: string;
    rip: string;
    flags: string;
  };
  stack: { offset: string; name: string; val: string }[];
  asm: AsmLine[];
  tokens: TokenInfo[];
  hexdump: string;
  strace: string;
  elf: {
    entryPoint: string;
    fileSize: number;
    memSize: number;
    codeBytes: number;
    rodataBytes: number;
  };
}

type TokenType =
  | 'INT'
  | 'STRING'
  | 'IDENT'
  | 'CMP'
  | 'NEWLINE'
  | 'EOF'
  | '|'
  | '>'
  | '$'
  | '?'
  | '@'
  | '['
  | ']'
  | ':'
  | '+'
  | '-'
  | '*'
  | '/'
  | '%'
  | '&'
  | '^'
  | '~'
  | '!'
  | '||'
  | '<<'
  | '>>'
  | '**'
  | '++'
  | '--'
  | '!!';

interface Token {
  type: TokenType;
  val: string | number;
  line: number;
  col: number;
}

const SINGLE_CHAR_TOKENS = new Set<string>([
  '|', '>', '$', '?', '@', '[', ']', ':', '+', '-', '*', '/', '%', '&', '^', '~', '!'
]);

const TWO_CHAR_OPS = new Set<string>([
  '<<', '>>', '**', '||', '++', '--', '!!'
]);

const BINARY_OPS = new Set<TokenType>([
  '+', '-', '*', '/', '%', '&', '^', '||', '<<', '>>', '**'
]);

const UNARY_OPS = new Set<TokenType>([
  '~', '!', '++', '--'
]);

const NEGATIVE_ALLOWED_PREV = new Set<TokenType>([
  'NEWLINE', ':', '[', '|', 'CMP', '>', '+', '-', '*', '/', '%',
  '&', '^', '||', '<<', '>>', '**'
]);

class ExitSignal {
  constructor(public readonly code: number) {}
}

export function tokenizeAxil(src: string): Token[] {
  const tokens: Token[] = [];
  let i = 0;
  let line = 1;
  let col = 1;
  const n = src.length;

  while (i < n) {
    const c = src[i];

    if (c === ' ' || c === '\t' || c === '\r') {
      i++;
      col++;
      continue;
    }

    if (c === '#') {
      while (i < n && src[i] !== '\n') i++;
      continue;
    }

    if (c === '\n') {
      tokens.push({ type: 'NEWLINE', val: '\n', line, col });
      i++;
      line++;
      col = 1;
      continue;
    }

    if (c === ';') {
      tokens.push({ type: 'NEWLINE', val: ';', line, col });
      i++;
      col++;
      continue;
    }

    if (c === '"') {
      const startCol = col;
      let val = '';
      i++;
      col++;
      while (i < n && src[i] !== '"') {
        if (src[i] === '\\' && i + 1 < n) {
          const nxt = src[i + 1];
          if (nxt === 'n') val += '\n';
          else if (nxt === 't') val += '\t';
          else if (nxt === 'r') val += '\r';
          else if (nxt === '\\') val += '\\';
          else if (nxt === '"') val += '"';
          else val += nxt;
          i += 2;
          col += 2;
        } else {
          val += src[i];
          i++;
          col++;
        }
      }
      if (i >= n) {
        throw new Error(`Unterminated string literal at line ${line}:${startCol}`);
      }
      i++;
      col++;
      tokens.push({ type: 'STRING', val, line, col: startCol });
      continue;
    }

    const two = src.slice(i, i + 2);
    if (two === '<=' || two === '>=' || two === '==' || two === '!=') {
      tokens.push({ type: 'CMP', val: two, line, col });
      i += 2;
      col += 2;
      continue;
    }

    if (TWO_CHAR_OPS.has(two)) {
      tokens.push({ type: two as TokenType, val: two, line, col });
      i += 2;
      col += 2;
      continue;
    }

    // Hex literals: 0xFF, 0x10_20
    if (c === '0' && i + 2 < n && (src[i + 1] === 'x' || src[i + 1] === 'X')) {
      const m = src.slice(i).match(/^0[xX][0-9a-fA-F_]+/);
      if (!m) throw new Error(`Invalid hex literal at line ${line}:${col}`);
      const raw = m[0];
      tokens.push({ type: 'INT', val: parseInt(raw.replace(/_/g, ''), 16), line, col });
      i += raw.length;
      col += raw.length;
      continue;
    }

    // Binary literals: 0b1010_0101
    if (c === '0' && i + 2 < n && (src[i + 1] === 'b' || src[i + 1] === 'B')) {
      const m = src.slice(i).match(/^0[bB][01_]+/);
      if (!m) throw new Error(`Invalid binary literal at line ${line}:${col}`);
      const raw = m[0];
      tokens.push({ type: 'INT', val: parseInt(raw.slice(2).replace(/_/g, ''), 2), line, col });
      i += raw.length;
      col += raw.length;
      continue;
    }

    // Signed decimal integer literals (with optional _ separators)
    const prevType = tokens.length > 0 ? tokens[tokens.length - 1].type : null;
    if (
      (c >= '0' && c <= '9') ||
      (c === '-' &&
        i + 1 < n &&
        src[i + 1] >= '0' &&
        src[i + 1] <= '9' &&
        (prevType === null || NEGATIVE_ALLOWED_PREV.has(prevType)))
    ) {
      const startCol = col;
      const m = src.slice(i).match(/^-?[0-9][0-9_]*/)!;
      const raw = m[0];
      tokens.push({ type: 'INT', val: Number(raw.replace(/_/g, '')), line, col: startCol });
      i += raw.length;
      col += raw.length;
      continue;
    }

    if (SINGLE_CHAR_TOKENS.has(c)) {
      tokens.push({ type: c as TokenType, val: c, line, col });
      i++;
      col++;
      continue;
    }

    if (c === '<') {
      tokens.push({ type: 'CMP', val: '<', line, col });
      i++;
      col++;
      continue;
    }

    if ((c >= 'a' && c <= 'z') || (c >= 'A' && c <= 'Z') || c === '_') {
      const startCol = col;
      let ident = c;
      i++;
      col++;
      while (
        i < n &&
        ((src[i] >= 'a' && src[i] <= 'z') ||
          (src[i] >= 'A' && src[i] <= 'Z') ||
          (src[i] >= '0' && src[i] <= '9') ||
          src[i] === '_')
      ) {
        ident += src[i];
        i++;
        col++;
      }
      tokens.push({ type: 'IDENT', val: ident, line, col: startCol });
      continue;
    }

    throw new Error(`Unexpected character '${c}' at line ${line}:${col}`);
  }

  tokens.push({ type: 'EOF', val: '', line, col });
  return tokens;
}

function evaluateCondition(left: number, cmp: string, right: number): boolean {
  switch (cmp) {
    case '<': return left < right;
    case '<=': return left <= right;
    case '>': return left > right;
    case '>=': return left >= right;
    case '==': return left === right;
    case '!=': return left !== right;
    default: return false;
  }
}

function formatHex64(val: number): string {
  const truncated = Math.trunc(val);
  if (truncated >= 0) {
    return '0x' + truncated.toString(16).padStart(16, '0');
  }
  return '0x' + BigInt.asUintN(64, BigInt(truncated)).toString(16).padStart(16, '0');
}

function formatShortHex(val: number): string {
  const truncated = Math.trunc(val);
  if (truncated >= 0) {
    return '0x' + truncated.toString(16);
  }
  return '-0x' + Math.abs(truncated).toString(16);
}

function splitBranchArms(bodyTokens: Token[]): [Token[], Token[]] {
  let depth = 0;
  const pipePositions: number[] = [];

  for (let i = 0; i < bodyTokens.length; i++) {
    const t = bodyTokens[i];
    if (t.type === '[') depth++;
    else if (t.type === ']') depth--;
    else if (t.type === '|' && depth === 0) pipePositions.push(i);
  }

  if (pipePositions.length === 0) {
    return [bodyTokens, []];
  }

  let splitIdx = -1;
  for (const p of pipePositions) {
    const next = bodyTokens[p + 1];
    if (next && (next.type === 'INT' || next.type === 'STRING' || next.type === 'IDENT')) {
      splitIdx = p;
      break;
    }
  }
  if (splitIdx === -1) {
    splitIdx = pipePositions[pipePositions.length - 1];
  }

  return [bodyTokens.slice(0, splitIdx), bodyTokens.slice(splitIdx + 1)];
}

function buildSimulatedElfHex(totalFileSize: number, rodataStrings: string[]): string {
  const bytes: number[] = new Array(128).fill(0);

  const ehdrPrefix = [
    0x7f, 0x45, 0x4c, 0x46, 0x02, 0x01, 0x01, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x02, 0x00, 0x3e, 0x00, 0x01, 0x00, 0x00, 0x00,
    0x80, 0x00, 0x40, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x40, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
    0x00, 0x00, 0x00, 0x00, 0x40, 0x00, 0x38, 0x00,
    0x01, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00, 0x00,
  ];
  for (let i = 0; i < 64; i++) bytes[i] = ehdrPrefix[i];

  const memSize = totalFileSize + 0x10000;
  const writeU32 = (offset: number, v: number) => {
    bytes[offset] = v & 0xff;
    bytes[offset + 1] = (v >>> 8) & 0xff;
    bytes[offset + 2] = (v >>> 16) & 0xff;
    bytes[offset + 3] = (v >>> 24) & 0xff;
  };
  writeU32(64, 1);
  writeU32(68, 7);
  writeU32(80, 0x00400000);
  writeU32(88, 0x00400000);
  writeU32(96, totalFileSize);
  writeU32(104, memSize);
  writeU32(112, 0x1000);

  const prologue = [
    0x55, 0x48, 0x89, 0xe5, 0x48, 0x81, 0xec, 0x00,
    0x02, 0x00, 0x00, 0x48, 0xc7, 0xc7, 0x01, 0x00,
    0x00, 0x00, 0x48, 0xc7, 0xc0, 0x01, 0x00, 0x00,
    0x00, 0x0f, 0x05, 0xb8, 0x3c, 0x00, 0x00, 0x00,
    0x31, 0xff, 0x0f, 0x05
  ];
  bytes.push(...prologue);

  if (rodataStrings.length > 0) {
    const first = rodataStrings[0].slice(0, 28);
    bytes.push(first.length & 0xff, 0, 0, 0, 0, 0, 0, 0);
    for (let i = 0; i < first.length; i++) {
      bytes.push(first.charCodeAt(i) & 0xff);
    }
  }

  const lines: string[] = [];
  for (let off = 0; off < bytes.length; off += 16) {
    const chunk = bytes.slice(off, off + 16);
    const hexPart1 = chunk.slice(0, 8).map((b) => b.toString(16).padStart(2, '0')).join(' ');
    const hexPart2 = chunk.slice(8, 16).map((b) => b.toString(16).padStart(2, '0')).join(' ');
    const hexFull = `${hexPart1.padEnd(23, ' ')}  ${hexPart2.padEnd(23, ' ')}`;
    const ascii = chunk.map((b) => (b >= 32 && b <= 126 ? String.fromCharCode(b) : '.')).join('');
    lines.push(`${off.toString(16).padStart(8, '0')}  ${hexFull}  |${ascii}|`);
  }
  return lines.join('\n');
}

export function executeAxil(sourceCode: string, filename: string = 'main.axil'): ExecutionResult {
  const tokens = tokenizeAxil(sourceCode);
  const tokenInfos: TokenInfo[] = tokens
    .filter((t) => t.type !== 'NEWLINE' && t.type !== 'EOF')
    .map((t) => ({
      type: t.type,
      val: t.type === 'STRING' ? JSON.stringify(t.val) : String(t.val),
      line: t.line,
      col: t.col
    }));

  let stdout = '';
  let exitCode = 0;
  const vars: Record<string, string | number> = {};
  const varOrder: string[] = [];
  const varOffsets: Record<string, number> = {};
  const rodataStrings: string[] = [];
  const writeCalls: { text: string; len: number }[] = [];

  let stream: string | number = 0;
  let lastStringLiteral: string | null = null;
  let lastOperand = 0;
  let needsPrintInt = false;
  let needsPowInt = false;

  const asm: AsmLine[] = [];
  let pc = 0x400080;
  const emitAsm = (instruction: string, size: number, comment?: string) => {
    asm.push({
      addr: `0x${pc.toString(16).padStart(6, '0')}`,
      instruction,
      comment
    });
    pc += size;
  };

  emitAsm('push rbp', 1);
  emitAsm('mov rbp, rsp', 3);
  emitAsm('sub rsp, 512', 7, 'allocate stack frame');

  let pos = 0;
  const peek = (offset = 0): Token | undefined => tokens[pos + offset];
  const consume = (expected?: TokenType): Token => {
    const t = tokens[pos];
    if (!t) throw new Error('Unexpected end of input');
    if (expected && t.type !== expected) {
      throw new Error(`Expected ${expected} but got '${t.val}' at line ${t.line}:${t.col}`);
    }
    pos++;
    return t;
  };

  const getVarOffset = (name: string): number => {
    if (varOffsets[name] === undefined) {
      varOrder.push(name);
      varOffsets[name] = varOrder.length * 8;
    }
    return varOffsets[name];
  };

  const resolveOperand = (tok: Token, recordAsm = true): number => {
    if (tok.type === 'INT') {
      const v = tok.val as number;
      lastOperand = v;
      if (recordAsm) emitAsm(`mov rbx, ${v}`, 10);
      return v;
    }
    if (tok.type === 'IDENT') {
      const name = tok.val as string;
      if (vars[name] === undefined) {
        throw new Error(`Undefined identifier '${name}' at line ${tok.line}:${tok.col}`);
      }
      const v = vars[name];
      if (typeof v !== 'number') {
        throw new Error(`Expected numeric operand '${name}' at line ${tok.line}:${tok.col}`);
      }
      lastOperand = v;
      if (recordAsm) emitAsm(`mov rbx, [rbp - ${varOffsets[name]}]`, 7, name);
      return v;
    }
    throw new Error(`Invalid operand '${tok.val}' at line ${tok.line}:${tok.col}`);
  };

  const loadHead = (tok: Token, recordAsm = true) => {
    if (tok.type === 'INT') {
      stream = tok.val as number;
      lastStringLiteral = null;
      if (recordAsm) emitAsm(`mov rax, ${stream}`, 10);
    } else if (tok.type === 'STRING') {
      const s = tok.val as string;
      stream = s;
      lastStringLiteral = s;
      const idx = rodataStrings.length;
      rodataStrings.push(s);
      if (recordAsm) {
        const preview = s.replace(/\n/g, '\\n').slice(0, 22);
        emitAsm(`lea rax, [rip + rodata_${idx}]`, 7, `"${preview}"`);
      }
    } else if (tok.type === 'IDENT') {
      const name = tok.val as string;
      if (vars[name] === undefined) {
        throw new Error(`Undefined identifier '${name}' at line ${tok.line}:${tok.col}`);
      }
      stream = vars[name];
      lastStringLiteral = null;
      if (recordAsm) emitAsm(`mov rax, [rbp - ${varOffsets[name]}]`, 7, name);
    } else {
      throw new Error(`Expected expression, got '${tok.val}' at line ${tok.line}:${tok.col}`);
    }
  };

  const applyBinaryOp = (opTok: Token, valTok: Token, recordAsm = true) => {
    const rhs = resolveOperand(valTok, recordAsm);
    const lhs = typeof stream === 'number' ? stream : 0;
    lastStringLiteral = null;

    switch (opTok.type) {
      case '+':
        stream = lhs + rhs;
        if (recordAsm) emitAsm('add rax, rbx', 3);
        break;
      case '-':
        stream = lhs - rhs;
        if (recordAsm) emitAsm('sub rax, rbx', 3);
        break;
      case '*':
        stream = lhs * rhs;
        if (recordAsm) emitAsm('imul rax, rbx', 4);
        break;
      case '/':
        if (rhs === 0) throw new Error(`Division by zero (SIGFPE) at line ${opTok.line}:${opTok.col}`);
        stream = Math.trunc(lhs / rhs);
        if (recordAsm) emitAsm('cqo; idiv rbx', 5);
        break;
      case '%':
        if (rhs === 0) throw new Error(`Modulo by zero (SIGFPE) at line ${opTok.line}:${opTok.col}`);
        stream = lhs % rhs;
        if (recordAsm) emitAsm('cqo; idiv rbx; mov rax, rdx', 8, 'remainder');
        break;
      case '&':
        stream = Number(BigInt(Math.trunc(lhs)) & BigInt(Math.trunc(rhs)));
        if (recordAsm) emitAsm('and rax, rbx', 3, 'bitwise AND');
        break;
      case '||':
        stream = Number(BigInt(Math.trunc(lhs)) | BigInt(Math.trunc(rhs)));
        if (recordAsm) emitAsm('or rax, rbx', 3, 'bitwise OR');
        break;
      case '^':
        stream = Number(BigInt(Math.trunc(lhs)) ^ BigInt(Math.trunc(rhs)));
        if (recordAsm) emitAsm('xor rax, rbx', 3, 'bitwise XOR');
        break;
      case '<<':
        stream = Number(BigInt(Math.trunc(lhs)) << BigInt(Math.trunc(rhs) & 63));
        if (recordAsm) emitAsm('mov rcx, rbx; shl rax, cl', 6, 'left shift');
        break;
      case '>>':
        stream = Number(BigInt(Math.trunc(lhs)) >> BigInt(Math.trunc(rhs) & 63));
        if (recordAsm) emitAsm('mov rcx, rbx; sar rax, cl', 6, 'arithmetic right shift');
        break;
      case '**': {
        const exp = Math.trunc(rhs);
        stream = exp < 0 ? 0 : Math.trunc(Math.pow(lhs, exp));
        needsPowInt = true;
        if (recordAsm) emitAsm('call pow_int', 5, 'binary exponentiation');
        break;
      }
    }
  };

  const applyUnaryOp = (opTok: Token, recordAsm = true) => {
    const lhs = typeof stream === 'number' ? Math.trunc(stream) : 0;
    lastStringLiteral = null;

    switch (opTok.type) {
      case '~':
        stream = ~lhs;
        if (recordAsm) emitAsm('not rax', 3, 'bitwise NOT');
        break;
      case '!':
        stream = lhs === 0 ? 1 : 0;
        if (recordAsm) emitAsm('test rax, rax; sete al; movzx rax, al', 10, 'logical NOT');
        break;
      case '++':
        stream = lhs + 1;
        if (recordAsm) emitAsm('inc rax', 3, 'increment');
        break;
      case '--':
        stream = lhs - 1;
        if (recordAsm) emitAsm('dec rax', 3, 'decrement');
        break;
    }
  };

  const applyStore = (idTok: Token, recordAsm = true) => {
    const name = idTok.val as string;
    const off = getVarOffset(name);
    vars[name] = stream;
    if (recordAsm) emitAsm(`mov [rbp - ${off}], rax`, 7, `> ${name}`);
  };

  const applyExitSink = (recordAsm = true) => {
    const code = typeof stream === 'number' ? Math.trunc(stream) & 0xff : 0;
    if (recordAsm) {
      emitAsm('mov rdi, rax', 3, `custom exit code (${code})`);
      emitAsm('mov eax, 60', 5, 'sys_exit');
      emitAsm('syscall', 2, '0F 05');
    }
    throw new ExitSignal(code);
  };

  const applySink = (sinkTok: Token, recordAsm = true) => {
    if (typeof stream === 'string') {
      let outputText = stream;
      const hasInterp = lastStringLiteral !== null && /\{[a-zA-Z_][a-zA-Z0-9_]*\}/.test(lastStringLiteral);

      if (hasInterp && lastStringLiteral) {
        outputText = lastStringLiteral.replace(/\{([a-zA-Z_][a-zA-Z0-9_]*)\}/g, (_m, varName: string) => {
          if (vars[varName] === undefined) {
            throw new Error(`Undefined interpolated variable '${varName}' at line ${sinkTok.line}:${sinkTok.col}`);
          }
          if (typeof vars[varName] === 'number') needsPrintInt = true;
          return String(vars[varName]);
        });
        if (recordAsm) {
          emitAsm('call print_interpolated', 12, 'compile-time string interpolation');
        }
      } else if (recordAsm) {
        emitAsm('mov rdx, [rax]', 3, 'string len');
        emitAsm('lea rsi, [rax + 8]', 4, 'string buf');
        emitAsm('mov rdi, 1; mov rax, 1', 14, 'sys_write(stdout)');
        emitAsm('syscall', 2, '0F 05');
      }

      stdout += outputText;
      writeCalls.push({ text: outputText, len: outputText.length });
    } else {
      const rendered = `${stream}\n`;
      stdout += rendered;
      needsPrintInt = true;
      writeCalls.push({ text: rendered, len: rendered.length });
      if (recordAsm) {
        emitAsm('call print_int', 5, 'zero-libc itoa + sys_write');
      }
    }
  };

  const executeTokenSlice = (slice: Token[], recordAsm = true) => {
    let idx = 0;
    while (idx < slice.length) {
      const tok = slice[idx];
      if (tok.type === '|' || tok.type === 'NEWLINE') {
        idx++;
        continue;
      }
      if (tok.type === 'INT' || tok.type === 'STRING' || tok.type === 'IDENT') {
        loadHead(tok, recordAsm);
        idx++;
      } else if (BINARY_OPS.has(tok.type)) {
        if (idx + 1 >= slice.length) {
          throw new Error(`Missing operand after '${tok.val}' at line ${tok.line}:${tok.col}`);
        }
        applyBinaryOp(tok, slice[idx + 1], recordAsm);
        idx += 2;
      } else if (UNARY_OPS.has(tok.type)) {
        applyUnaryOp(tok, recordAsm);
        idx++;
      } else if (tok.type === '>') {
        if (idx + 1 >= slice.length || slice[idx + 1].type !== 'IDENT') {
          throw new Error(`Expected identifier after '>' at line ${tok.line}:${tok.col}`);
        }
        applyStore(slice[idx + 1], recordAsm);
        idx += 2;
      } else if (tok.type === '$') {
        applySink(tok, recordAsm);
        idx++;
      } else if (tok.type === '!!') {
        applyExitSink(recordAsm);
        idx++;
      } else {
        throw new Error(`Unexpected token '${tok.val}' at line ${tok.line}:${tok.col}`);
      }
    }
  };

  const executeBranch = (recordAsm = true) => {
    consume('?');
    consume('[');
    while (peek()?.type === 'NEWLINE') consume();

    const first = peek();
    if (!first) throw new Error('Unexpected end of branch aperture');

    if (first.type === 'CMP' || first.type === '>') {
      const cmpTok = consume();
      const rhsTok = consume();
      const rhsVal = resolveOperand(rhsTok, recordAsm);
      consume(':');

      const bodyTokens: Token[] = [];
      let depth = 0;
      while (peek()) {
        const cur = peek()!;
        if (cur.type === '[') {
          depth++;
          bodyTokens.push(consume());
        } else if (cur.type === ']') {
          if (depth === 0) break;
          depth--;
          bodyTokens.push(consume());
        } else if (cur.type === 'NEWLINE') {
          consume();
        } else {
          bodyTokens.push(consume());
        }
      }
      consume(']');

      const [trueTokens, falseTokens] = splitBranchArms(bodyTokens);
      if (trueTokens.length === 0 || falseTokens.length === 0) {
        throw new Error(`Branch requires both true and false arms separated by '|' at line ${cmpTok.line}`);
      }

      const condPassed = evaluateCondition(Number(stream), String(cmpTok.val), rhsVal);
      if (recordAsm) {
        emitAsm('cmp rax, rbx', 3, `branch ${cmpTok.val} ${rhsVal}`);
        emitAsm(condPassed ? 'jcc branch_true' : 'jcc branch_false', 6);
      }
      executeTokenSlice(condPassed ? trueTokens : falseTokens, recordAsm);
      return;
    }

    const cases: { keyTok: Token; arm: Token[] }[] = [];
    let defaultArm: Token[] | null = null;
    while (peek() && peek()!.type !== ']') {
      if (peek()!.type === 'NEWLINE') {
        consume();
        continue;
      }
      const keyTok = consume();
      consume(':');
      const arm: Token[] = [];
      while (peek() && peek()!.type !== 'NEWLINE' && peek()!.type !== ']') {
        arm.push(consume());
      }
      if (keyTok.type === 'IDENT' && keyTok.val === '_') {
        defaultArm = arm;
      } else {
        cases.push({ keyTok, arm });
      }
    }
    consume(']');

    let matched = false;
    for (const c of cases) {
      const targetVal = resolveOperand(c.keyTok, recordAsm);
      if (recordAsm) emitAsm('cmp rax, rbx', 3, `match ${targetVal}`);
      if (Number(stream) === targetVal) {
        executeTokenSlice(c.arm, recordAsm);
        matched = true;
        break;
      }
    }
    if (!matched && defaultArm) {
      executeTokenSlice(defaultArm, recordAsm);
    }
  };

  const executeLoop = () => {
    consume('@');
    consume('[');
    const cmpTok = consume();
    if (cmpTok.type !== 'CMP' && cmpTok.type !== '>') {
      throw new Error(`Expected comparison operator in loop at line ${cmpTok.line}:${cmpTok.col}`);
    }
    const rhsTok = consume();
    consume(':');

    const bodyTokens: Token[] = [];
    let depth = 0;
    while (peek()) {
      const cur = peek()!;
      if (cur.type === '[') {
        depth++;
        bodyTokens.push(consume());
      } else if (cur.type === ']') {
        if (depth === 0) break;
        depth--;
        bodyTokens.push(consume());
      } else {
        bodyTokens.push(consume());
      }
    }
    consume(']');

    emitAsm('loop_top:', 0);
    let iterations = 0;
    const MAX_ITER = 100000;
    while (iterations < MAX_ITER) {
      const recordThisIter = iterations === 0;
      const rhsVal = resolveOperand(rhsTok, recordThisIter);
      if (recordThisIter) {
        emitAsm('cmp rax, rbx', 3, `loop ${cmpTok.val} ${rhsVal}`);
        emitAsm('jcc loop_exit', 6);
      }
      if (!evaluateCondition(Number(stream), String(cmpTok.val), rhsVal)) {
        break;
      }
      executeTokenSlice(bodyTokens, recordThisIter);
      iterations++;
    }
    if (iterations >= MAX_ITER) {
      throw new Error(`Loop exceeded ${MAX_ITER} iterations (possible infinite loop) at line ${cmpTok.line}`);
    }
    emitAsm('jmp loop_top', 5, `${iterations} iterations executed`);
  };

  let exitedExplicitly = false;
  try {
    while (pos < tokens.length) {
      const t = peek();
      if (!t || t.type === 'EOF') break;
      if (t.type === 'NEWLINE') {
        consume();
        continue;
      }

      loadHead(consume(), true);

      while (true) {
        const cur = peek();
        if (!cur || cur.type === 'NEWLINE' || cur.type === 'EOF') break;

        if (cur.type === '>') {
          consume('>');
          const idTok = consume('IDENT');
          applyStore(idTok, true);
          continue;
        }

        if (cur.type === '|') {
          consume('|');
          const nxt = peek();
          if (!nxt || nxt.type === 'NEWLINE' || nxt.type === 'EOF') {
            throw new Error(`Unexpected end of statement after '|' at line ${cur.line}:${cur.col}`);
          }

          if (nxt.type === '$') {
            applySink(consume('$'), true);
            continue;
          }

          if (nxt.type === '!!') {
            consume('!!');
            applyExitSink(true);
            continue;
          }

          if (BINARY_OPS.has(nxt.type)) {
            const opTok = consume();
            const valTok = consume();
            applyBinaryOp(opTok, valTok, true);
            continue;
          }

          if (UNARY_OPS.has(nxt.type)) {
            applyUnaryOp(consume(), true);
            continue;
          }

          if (nxt.type === '?') {
            executeBranch(true);
            continue;
          }

          if (nxt.type === '@') {
            executeLoop();
            continue;
          }

          throw new Error(`Unexpected token '${nxt.val}' after pipe at line ${nxt.line}:${nxt.col}`);
        }

        throw new Error(`Unexpected token '${cur.val}' at line ${cur.line}:${cur.col}`);
      }
    }
  } catch (e) {
    if (e instanceof ExitSignal) {
      exitCode = e.code;
      exitedExplicitly = true;
    } else {
      throw e;
    }
  }

  if (!exitedExplicitly) {
    emitAsm('mov eax, 60', 5, 'sys_exit');
    emitAsm('xor edi, edi', 2, 'exit code 0');
    emitAsm('syscall', 2, '0F 05');
  }

  const codeBytes = (pc - 0x400080) + (needsPrintInt ? 104 : 0) + (needsPowInt ? 52 : 0);
  const rodataBytes = rodataStrings.reduce((acc, s) => acc + 8 + s.length, 0);
  const binaryBytes = 128 + codeBytes + rodataBytes;

  const stack = varOrder.map((name) => {
    const val = vars[name];
    const display =
      typeof val === 'number'
        ? `${val} (${formatShortHex(val)})`
        : `"${val.replace(/\n/g, '\\n')}"`;
    return {
      offset: `[RBP - ${varOffsets[name]}]`,
      name,
      val: display
    };
  });

  const numVal = typeof stream === 'number' && !Number.isNaN(stream) ? stream : 0;
  const binSlug = filename.replace(/\.axil$/, '');
  const straceLines = [
    `execve("./bin/${binSlug}", ["./bin/${binSlug}"], NULL) = 0`,
    ...writeCalls.map((w) => {
      const escaped = w.text.replace(/\\/g, '\\\\').replace(/\n/g, '\\n').replace(/"/g, '\\"').slice(0, 48);
      return `write(1, "${escaped}", ${w.len}) = ${w.len}`;
    }),
    `exit_group(${exitCode}) = ?`,
    `+++ exited with ${exitCode} +++`
  ];

  return {
    stdout,
    exitCode,
    binaryBytes,
    registers: {
      rax:
        typeof stream === 'string'
          ? `0x00000000004000${(0x80 + codeBytes).toString(16)} (rodata)`
          : `${formatHex64(numVal)} (${numVal})`,
      rbx: formatHex64(lastOperand),
      rbp: '0x00007ffd5e39b400',
      rsp: '0x00007ffd5e39b200',
      rdi: `0x${exitCode.toString(16).padStart(16, '0')} (${exitedExplicitly ? 'exit_code' : 'stdout'})`,
      rsi:
        typeof stream === 'string'
          ? '0x00000000004000d8 (rodata buf)'
          : '0x00007ffd5e39b1f7 (stack buf)',
      rdx: `0x${stdout.length.toString(16).padStart(16, '0')} (${stdout.length} bytes)`,
      rip: `0x${pc.toString(16).padStart(16, '0')}`,
      flags: numVal === 0 ? 'IF | ZF [Zero]' : numVal < 0 ? 'IF | SF [Negative]' : 'IF [Normal]'
    },
    stack,
    asm,
    tokens: tokenInfos,
    hexdump: buildSimulatedElfHex(binaryBytes, rodataStrings),
    strace: straceLines.join('\n'),
    elf: {
      entryPoint: '0x0000000000400080',
      fileSize: binaryBytes,
      memSize: binaryBytes + 0x10000,
      codeBytes,
      rodataBytes
    }
  };
}
