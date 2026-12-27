"""
Zero-dependency multi-target binary emitters for Axil v1.4+:
  - wasm32          : Standalone WebAssembly + WASI (wasi_snapshot_preview1) .wasm
  - windows-x86_64  : Standalone Windows PE32+ console executable .exe (kernel32.dll IAT)

Uses only the Python standard library (struct).
"""

import struct

BINARY_OPS = {'+', '-', '*', '/', '%', '&', '||', '^', '<<', '>>', '**'}
UNARY_OPS = {'~', '!', '++', '--'}
MEM_READ_OPS = {'[1', '[4', '[8'}
MEM_WRITE_OPS = {']1', ']4', ']8'}


# =============================================================================
# WebAssembly (wasm32 + wasi_snapshot_preview1) Emitter
# =============================================================================

def _uleb128(val):
    out = bytearray()
    val &= 0xFFFFFFFFFFFFFFFF
    while True:
        b = val & 0x7F
        val >>= 7
        if val != 0:
            b |= 0x80
        out.append(b)
        if val == 0:
            break
    return bytes(out)


def _sleb128(val):
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if (val == 0 and (b & 0x40) == 0) or (val == -1 and (b & 0x40) != 0):
            out.append(b)
            break
        out.append(b | 0x80)
    return bytes(out)


def _wasm_section(sec_id, payload):
    return bytes([sec_id]) + _uleb128(len(payload)) + payload


def _wasm_vec(items):
    return _uleb128(len(items)) + b''.join(items)


def _wasm_str(s):
    b = s.encode('utf-8')
    return _uleb128(len(b)) + b


def _wasm_i32_const(v):
    return b'\x41' + _sleb128(v)


def _wasm_i64_const(v):
    return b'\x42' + _sleb128(v)


def _wasm_local_get(idx):
    return b'\x20' + _uleb128(idx)


def _wasm_local_set(idx):
    return b'\x21' + _uleb128(idx)


def _wasm_call(idx):
    return b'\x10' + _uleb128(idx)


# Value types
_I32 = 0x7F
_I64 = 0x7E
_VOID = 0x40


def _build_wasm_print_int():
    """
    WASM func print_int(val: i64):
      locals:
        0: val (i64 param)
        1: pos (i32)
        2: neg (i32)
        3: end (i32)
        4: digit (i32)
      Memory layout:
        0x000: iovec.buf (u32)
        0x004: iovec.len (u32)
        0x008: nwritten  (u32)
        0x100..0x13F: digit formatting buffer (64 bytes, end=0x13F has '\\n')
    """
    code = bytearray()
    # 4 extra i32 locals (pos, neg, end, digit)
    code.extend(_wasm_vec([_uleb128(4) + bytes([_I32])]))

    # end = 0x13F; mem[end] = 10 ('\n'); pos = end
    code.extend(_wasm_i32_const(0x13F))
    code.extend(_wasm_local_set(3))
    code.extend(_wasm_local_get(3))
    code.extend(_wasm_i32_const(10))
    code.extend(b'\x3A\x00\x00')  # i32.store8 offset=0
    code.extend(_wasm_local_get(3))
    code.extend(_wasm_local_set(1))

    # if val == 0: pos--; mem[pos] = '0'
    code.extend(_wasm_local_get(0))
    code.extend(b'\x50')  # i64.eqz
    code.extend(bytes([0x04, _VOID]))  # if
    code.extend(_wasm_local_get(1) + _wasm_i32_const(1) + b'\x6B' + _wasm_local_set(1))
    code.extend(_wasm_local_get(1) + _wasm_i32_const(48) + b'\x3A\x00\x00')
    code.extend(b'\x05')  # else
    # if val < 0: neg = 1; val = 0 - val
    code.extend(_wasm_local_get(0) + _wasm_i64_const(0) + b'\x53')  # i64.lt_s
    code.extend(bytes([0x04, _VOID]))
    code.extend(_wasm_i32_const(1) + _wasm_local_set(2))
    code.extend(_wasm_i64_const(0) + _wasm_local_get(0) + b'\x7D' + _wasm_local_set(0))  # i64.sub
    code.extend(b'\x0B')  # end if
    # block $done; loop $lp
    code.extend(bytes([0x02, _VOID, 0x03, _VOID]))
    code.extend(_wasm_local_get(0) + b'\x50' + b'\x0D\x01')  # br_if $done
    # digit = (val % 10) + 48
    code.extend(_wasm_local_get(0) + _wasm_i64_const(10) + b'\x82')  # i64.rem_u
    code.extend(b'\xA7')  # i32.wrap_i64
    code.extend(_wasm_i32_const(48) + b'\x6A' + _wasm_local_set(4))  # i32.add
    # pos--; mem[pos] = digit
    code.extend(_wasm_local_get(1) + _wasm_i32_const(1) + b'\x6B' + _wasm_local_set(1))
    code.extend(_wasm_local_get(1) + _wasm_local_get(4) + b'\x3A\x00\x00')
    # val = val / 10
    code.extend(_wasm_local_get(0) + _wasm_i64_const(10) + b'\x80' + _wasm_local_set(0))  # i64.div_u
    code.extend(b'\x0C\x00')  # br $lp
    code.extend(b'\x0B\x0B')  # end loop, end block
    # if neg: pos--; mem[pos] = '-'
    code.extend(_wasm_local_get(2))
    code.extend(bytes([0x04, _VOID]))
    code.extend(_wasm_local_get(1) + _wasm_i32_const(1) + b'\x6B' + _wasm_local_set(1))
    code.extend(_wasm_local_get(1) + _wasm_i32_const(45) + b'\x3A\x00\x00')
    code.extend(b'\x0B')  # end if
    code.extend(b'\x0B')  # end outer if

    # iovec.buf = pos; iovec.len = (end + 1) - pos
    code.extend(_wasm_i32_const(0) + _wasm_local_get(1) + b'\x36\x02\x00')  # i32.store
    code.extend(_wasm_i32_const(4))
    code.extend(_wasm_local_get(3) + _wasm_i32_const(1) + b'\x6A')
    code.extend(_wasm_local_get(1) + b'\x6B')  # i32.sub
    code.extend(b'\x36\x02\x00')  # i32.store
    # fd_write(1, 0, 1, 8); drop
    code.extend(_wasm_i32_const(1) + _wasm_i32_const(0) + _wasm_i32_const(1) + _wasm_i32_const(8))
    code.extend(_wasm_call(0) + b'\x1A')  # drop
    code.extend(b'\x0B')  # end func
    return _uleb128(len(code)) + bytes(code)


def _build_wasm_write_str():
    """
    WASM func write_str(ptr: i32, len: i32):
      iovec.buf = ptr; iovec.len = len; fd_write(1, 0, 1, 8); drop
    """
    code = bytearray()
    code.extend(_wasm_vec([]))  # no extra locals
    code.extend(_wasm_i32_const(0) + _wasm_local_get(0) + b'\x36\x02\x00')
    code.extend(_wasm_i32_const(4) + _wasm_local_get(1) + b'\x36\x02\x00')
    code.extend(_wasm_i32_const(1) + _wasm_i32_const(0) + _wasm_i32_const(1) + _wasm_i32_const(8))
    code.extend(_wasm_call(0) + b'\x1A')
    code.extend(b'\x0B')
    return _uleb128(len(code)) + bytes(code)


def compile_wasm32(tokens):
    """Compiles an Axil token stream directly to a standalone WASM+WASI binary."""
    data_buf = bytearray()
    data_base = 0x200
    # Map string offset -> byte length
    str_lens = {}

    def add_string(s_text):
        b = s_text.encode('utf-8')
        off = data_base + len(data_buf)
        data_buf.extend(b)
        str_lens[off] = len(b)
        return off, len(b)

    # local 0 is accumulator (i64), locals 1..N are user variables (i64)
    symbols = {}
    local_types = {}  # name -> 'INT' | 'STRING'
    next_local = [1]

    def get_or_alloc_local(name, typ='INT'):
        if name not in symbols:
            symbols[name] = next_local[0]
            next_local[0] += 1
        local_types[name] = typ
        return symbols[name]

    def lookup_local(tok):
        if tok.val not in symbols:
            raise NameError(f"Undefined identifier '{tok.val}' at line {tok.line}:{tok.col}")
        return symbols[tok.val]

    body = bytearray()
    stream_type = ['INT']
    pos = [0]

    def peek(off=0):
        idx = pos[0] + off
        return tokens[idx] if idx < len(tokens) else None

    def consume(expected=None):
        t = tokens[pos[0]]
        if expected and t.type != expected:
            raise SyntaxError(f"Expected {expected} but got {t.type} ({t.val!r}) at line {t.line}:{t.col}")
        pos[0] += 1
        return t

    def emit_val_i64(t):
        if t.type == 'INT':
            body.extend(_wasm_i64_const(t.val))
            stream_type[0] = 'INT'
        elif t.type == 'STRING':
            off, ln = add_string(t.val)
            # Pack (len << 32) | ptr into a single i64!
            body.extend(_wasm_i64_const((ln << 32) | off))
            stream_type[0] = 'STRING'
        elif t.type == 'IDENT':
            idx = lookup_local(t)
            body.extend(_wasm_local_get(idx))
            stream_type[0] = local_types.get(t.val, 'INT')
        else:
            raise SyntaxError(f"Unsupported WASM value '{t.val}' at line {t.line}:{t.col}")

    def emit_cmp_i64(cmp_op, rhs_tok):
        body.extend(_wasm_local_get(0))
        emit_val_i64(rhs_tok)
        cmp_map = {
            '==': b'\x51',  # i64.eq
            '!=': b'\x52',  # i64.ne
            '<':  b'\x53',  # i64.lt_s
            '>':  b'\x55',  # i64.gt_s
            '<=': b'\x57',  # i64.le_s
            '>=': b'\x59',  # i64.ge_s
        }
        body.extend(cmp_map[cmp_op])

    def emit_binop(op, rhs_tok):
        body.extend(_wasm_local_get(0))
        emit_val_i64(rhs_tok)
        op_map = {
            '+':  b'\x7C',  # i64.add
            '-':  b'\x7D',  # i64.sub
            '*':  b'\x7E',  # i64.mul
            '/':  b'\x7F',  # i64.div_s
            '%':  b'\x81',  # i64.rem_s
            '&':  b'\x83',  # i64.and
            '||': b'\x84',  # i64.or
            '^':  b'\x85',  # i64.xor
            '<<': b'\x86',  # i64.shl
            '>>': b'\x87',  # i64.shr_s
        }
        if op not in op_map:
            raise NotImplementedError(f"WASM backend does not yet support op '{op}'")
        body.extend(op_map[op])
        body.extend(_wasm_local_set(0))
        stream_type[0] = 'INT'

    def emit_unop(op):
        if op == '~':
            body.extend(_wasm_local_get(0) + _wasm_i64_const(-1) + b'\x85' + _wasm_local_set(0))
        elif op == '!':
            body.extend(_wasm_local_get(0) + b'\x50' + b'\xAD' + _wasm_local_set(0))  # i64.eqz; i64.extend_i32_u
        elif op == '++':
            body.extend(_wasm_local_get(0) + _wasm_i64_const(1) + b'\x7C' + _wasm_local_set(0))
        elif op == '--':
            body.extend(_wasm_local_get(0) + _wasm_i64_const(1) + b'\x7D' + _wasm_local_set(0))
        stream_type[0] = 'INT'

    def emit_mem_read(op):
        if op == '[1':
            emit(b'\x48\x0F\xB6\x00')
        elif op == '[4':
            emit(b'\x8B\x00')
        elif op == '[8':
            emit(b'\x48\x8B\x00')
        elif op == '[32':
            emit(b'\xC5\xFE\x6F\x00')
        stream_type[0] = 'INT'

    def emit_mem_write(op, addr_tok):
        # Use volatile rcx as write address so non-volatile rdi stays safe for pinned vars!
        if addr_tok.type == 'IDENT':
            load_var_to(1, addr_tok)  # rcx = reg_bits 1
        elif addr_tok.type == 'INT':
            v = addr_tok.val
            if 0 <= v <= 0xFFFFFFFF:
                emit(b'\xB9' + struct.pack('<I', v))
            else:
                emit(b'\x48\xB9' + struct.pack('<q', v))
        if op == ']1':
            emit(b'\x88\x01')
        elif op == ']4':
            emit(b'\x89\x01')
        elif op == ']8':
            emit(b'\x48\x89\x01')
        elif op == ']32':
            emit(b'\xC5\xFE\x7F\x01')

    def emit_win_syscall():
        # Portable lowering of Linux sys_mmap (9 | $$ (addr, len, ...)) -> Win32 VirtualAlloc!
        consume('$$')
        consume('(')
        args = []
        while peek() and peek().type != ')':
            if peek().type == ',':
                consume(',')
                continue
            args.append(consume())
        consume(')')
        if len(args) >= 2:
            # VirtualAlloc(NULL, dwSize=rdx, MEM_COMMIT|MEM_RESERVE=0x3000, PAGE_READWRITE=0x04)
            emit(b'\x31\xC9')  # xor ecx, ecx
            sz_tok = args[1]
            if sz_tok.type == 'INT':
                emit(b'\x48\xBA' + struct.pack('<q', sz_tok.val))
            elif sz_tok.type == 'IDENT':
                load_var_to(2, sz_tok)  # rdx = reg_bits 2
            emit(b'\x41\xB8\x00\x30\x00\x00')  # mov r8d, 0x3000
            emit(b'\x41\xB9\x04\x00\x00\x00')  # mov r9d, 0x04
            call_iat(IAT_VIRTUALALLOC_RVA)
            stream_type[0] = 'INT'

    def emit_sink():
        if stream_type[0] == 'STRING':
            # ptr = acc as i32, len = (acc >> 32) as i32
            body.extend(_wasm_local_get(0) + b'\xA7')
            body.extend(_wasm_local_get(0) + _wasm_i64_const(32) + b'\x88' + b'\xA7')  # i64.shr_u; i32.wrap_i64
            body.extend(_wasm_call(3))  # write_str
        else:
            body.extend(_wasm_local_get(0) + _wasm_call(2))  # print_int

    def emit_inline_tokens(seq):
        i = 0
        while i < len(seq):
            t = seq[i]
            if t.type == '|':
                i += 1
                continue
            if t.type in ('INT', 'STRING', 'IDENT'):
                emit_val_i64(t)
                body.extend(_wasm_local_set(0))
                i += 1
            elif t.type in BINARY_OPS:
                emit_binop(t.type, seq[i + 1])
                i += 2
            elif t.type in UNARY_OPS:
                emit_unop(t.type)
                i += 1
            elif t.type == '>':
                lid = get_or_alloc_local(seq[i + 1].val, stream_type[0])
                body.extend(_wasm_local_get(0) + _wasm_local_set(lid))
                i += 2
            elif t.type == '$':
                emit_sink()
                i += 1
            elif t.type == '!!':
                body.extend(_wasm_local_get(0) + b'\xA7' + _wasm_call(1))  # proc_exit
                i += 1
            else:
                raise NotImplementedError(f"WASM backend unsupported inline token {t.type} ({t.val!r})")

    def split_arms(b_toks):
        depth = 0
        pipes = []
        for idx, tok in enumerate(b_toks):
            if tok.type == '[':
                depth += 1
            elif tok.type == ']':
                depth -= 1
            elif tok.type == '|' and depth == 0:
                pipes.append(idx)
        if not pipes:
            return b_toks, []
        split_idx = None
        for p in pipes:
            if p + 1 < len(b_toks) and b_toks[p + 1].type in ('INT', 'STRING', 'IDENT', '->'):
                split_idx = p
                break
        if split_idx is None:
            split_idx = pipes[-1]
        return b_toks[:split_idx], b_toks[split_idx + 1:]

    def compile_branch():
        consume('?')
        consume('[')
        while peek() and peek().type == 'NEWLINE':
            consume()
        first = peek()
        if first and (first.type == 'CMP' or first.type == '>'):
            cmp_tok = consume('CMP') if first.type == 'CMP' else consume('>')
            cmp_val = consume()
            consume(':')
            b_toks = []
            depth = 0
            while peek():
                cur = peek()
                if cur.type == '[':
                    depth += 1
                    b_toks.append(consume())
                elif cur.type == ']':
                    if depth == 0:
                        break
                    depth -= 1
                    b_toks.append(consume())
                elif cur.type == 'NEWLINE':
                    consume()
                else:
                    b_toks.append(consume())
            consume(']')
            t_arm, f_arm = split_arms(b_toks)
            if not t_arm or not f_arm:
                raise SyntaxError(f"Conditional branch requires both true and false arms separated by '|' at line {cmp_tok.line}")
            # Pure single-value branchless WASM select (0x1B)!
            if len(t_arm) == 1 and len(f_arm) == 1 and t_arm[0].type in ('INT', 'STRING', 'IDENT') and f_arm[0].type in ('INT', 'STRING', 'IDENT'):
                saved_st = stream_type[0]
                emit_val_i64(t_arm[0])
                t_type = stream_type[0]
                emit_val_i64(f_arm[0])
                f_type = stream_type[0]
                emit_cmp_i64(cmp_tok.val, cmp_val)
                body.append(0x1B)  # select
                body.extend(_wasm_local_set(0))
                stream_type[0] = t_type or f_type or saved_st
                return

            emit_cmp_i64(cmp_tok.val, cmp_val)
            saved_st = stream_type[0]
            body.extend(bytes([0x04, _VOID]))  # if
            emit_inline_tokens(t_arm)
            t_type = stream_type[0]
            body.append(0x05)  # else
            stream_type[0] = saved_st
            emit_inline_tokens(f_arm)
            f_type = stream_type[0]
            body.append(0x0B)  # end
            stream_type[0] = t_type or f_type
        else:
            raise NotImplementedError("WASM backend currently supports conditional ? [ <cmp> ... ] blocks")

    def compile_loop():
        consume('@')
        consume('[')
        cmp_tok = consume('CMP') if peek().type == 'CMP' else consume('>')
        cmp_val = consume()
        consume(':')
        inv_map = {'<': '>=', '<=': '>', '>': '<=', '>=': '<', '==': '!=', '!=': '=='}
        body.extend(bytes([0x02, _VOID, 0x03, _VOID]))  # block; loop
        emit_cmp_i64(inv_map[cmp_tok.val], cmp_val)
        body.extend(b'\x0D\x01')  # br_if $exit
        while peek() and peek().type != ']':
            bt = peek()
            if bt.type in ('|', 'NEWLINE'):
                consume()
                continue
            if bt.type in ('INT', 'STRING', 'IDENT'):
                emit_val_i64(consume())
                body.extend(_wasm_local_set(0))
            elif bt.type in BINARY_OPS:
                op_t = consume()
                emit_binop(op_t.type, consume())
            elif bt.type in UNARY_OPS:
                emit_unop(consume().type)
            elif bt.type == '>':
                consume('>')
                id_t = consume('IDENT')
                lid = get_or_alloc_local(id_t.val, stream_type[0])
                body.extend(_wasm_local_get(0) + _wasm_local_set(lid))
            elif bt.type == '$':
                consume('$')
                emit_sink()
            elif bt.type == '?':
                compile_branch()
            elif bt.type == '@':
                compile_loop()
            else:
                raise NotImplementedError(f"WASM backend unsupported token {bt.type} in loop")
        consume(']')
        body.extend(b'\x0C\x00')  # br $loop
        body.extend(b'\x0B\x0B')  # end loop, end block

    while pos[0] < len(tokens):
        t = peek()
        if t.type == 'EOF':
            break
        if t.type == 'NEWLINE':
            consume()
            continue
        emit_val_i64(consume())
        body.extend(_wasm_local_set(0))
        while True:
            t = peek()
            if not t or t.type in ('NEWLINE', 'EOF'):
                break
            if t.type == '>':
                consume('>')
                id_t = consume('IDENT')
                lid = get_or_alloc_local(id_t.val, stream_type[0])
                body.extend(_wasm_local_get(0) + _wasm_local_set(lid))
            elif t.type == '|':
                consume('|')
                nxt = peek()
                if nxt.type == '$':
                    consume('$')
                    emit_sink()
                elif nxt.type == '!!':
                    consume('!!')
                    body.extend(_wasm_local_get(0) + b'\xA7' + _wasm_call(1))
                elif nxt.type in BINARY_OPS:
                    op_t = consume()
                    emit_binop(op_t.type, consume())
                elif nxt.type in UNARY_OPS:
                    emit_unop(consume().type)
                elif nxt.type in MEM_READ_OPS:
                    op = consume().type
                    body.extend(_wasm_local_get(0) + b'\xA7')  # addr as i32
                    if op == '[1':
                        body.extend(b'\x30\x00\x00')  # i64.load8_u
                    elif op == '[4':
                        body.extend(b'\x34\x02\x00')  # i64.load32_u
                    elif op == '[8':
                        body.extend(b'\x29\x03\x00')  # i64.load
                    body.extend(_wasm_local_set(0))
                elif nxt.type in MEM_WRITE_OPS:
                    op = consume().type
                    addr_t = consume()
                    if addr_t.type == 'INT':
                        body.extend(_wasm_i32_const(addr_t.val))
                    else:
                        body.extend(_wasm_local_get(lookup_local(addr_t)) + b'\xA7')
                    body.extend(_wasm_local_get(0))
                    if op == ']1':
                        body.extend(b'\x3A\x00\x00')  # i64.store8
                    elif op == ']4':
                        body.extend(b'\x3E\x02\x00')  # i64.store32
                    elif op == ']8':
                        body.extend(b'\x37\x03\x00')  # i64.store
                elif nxt.type == '?':
                    compile_branch()
                elif nxt.type == '@':
                    compile_loop()
                else:
                    raise NotImplementedError(f"WASM backend unsupported pipe op '{nxt.val}' at line {nxt.line}")
            else:
                raise SyntaxError(f"Unexpected token '{t.val}' at line {t.line}:{t.col}")

    # Build _start function body
    n_locals = next_local[0]  # includes local 0 (acc)
    start_code = bytearray()
    start_code.extend(_wasm_vec([_uleb128(n_locals) + bytes([_I64])]))
    start_code.extend(body)
    start_code.append(0x0B)  # end func
    start_entry = _uleb128(len(start_code)) + bytes(start_code)

    # Type section:
    #   0: (i32, i32, i32, i32) -> (i32)  [fd_write]
    #   1: (i32) -> ()                    [proc_exit]
    #   2: (i64) -> ()                    [print_int]
    #   3: (i32, i32) -> ()               [write_str]
    #   4: () -> ()                       [_start]
    type_sec = _wasm_section(1, _wasm_vec([
        b'\x60' + _wasm_vec([bytes([_I32])] * 4) + _wasm_vec([bytes([_I32])]),
        b'\x60' + _wasm_vec([bytes([_I32])]) + _wasm_vec([]),
        b'\x60' + _wasm_vec([bytes([_I64])]) + _wasm_vec([]),
        b'\x60' + _wasm_vec([bytes([_I32]), bytes([_I32])]) + _wasm_vec([]),
        b'\x60' + _wasm_vec([]) + _wasm_vec([]),
    ]))

    # Import section: func 0 = fd_write, func 1 = proc_exit
    import_sec = _wasm_section(2, _wasm_vec([
        _wasm_str('wasi_snapshot_preview1') + _wasm_str('fd_write') + b'\x00' + _uleb128(0),
        _wasm_str('wasi_snapshot_preview1') + _wasm_str('proc_exit') + b'\x00' + _uleb128(1),
    ]))

    # Function section: func 2 = print_int, func 3 = write_str, func 4 = _start
    func_sec = _wasm_section(3, _wasm_vec([_uleb128(2), _uleb128(3), _uleb128(4)]))

    # Memory section: 32 pages (2 MB)
    mem_sec = _wasm_section(5, _wasm_vec([b'\x00' + _uleb128(32)]))

    # Export section: memory + _start
    export_sec = _wasm_section(7, _wasm_vec([
        _wasm_str('memory') + b'\x02' + _uleb128(0),
        _wasm_str('_start') + b'\x00' + _uleb128(4),
    ]))

    # Code section
    code_sec = _wasm_section(10, _wasm_vec([
        _build_wasm_print_int(),
        _build_wasm_write_str(),
        start_entry,
    ]))

    # Data section (optional, only if strings were used)
    data_sec = b''
    if data_buf:
        seg = b'\x00' + _wasm_i32_const(data_base) + b'\x0B' + _uleb128(len(data_buf)) + bytes(data_buf)
        data_sec = _wasm_section(11, _wasm_vec([seg]))

    wasm_bytes = b'\x00asm\x01\x00\x00\x00' + type_sec + import_sec + func_sec + mem_sec + export_sec + code_sec + data_sec
    meta = {
        'target': 'wasm32',
        'locals': symbols,
        'data_bytes': len(data_buf),
        'size': len(wasm_bytes),
    }
    return wasm_bytes, meta


# =============================================================================
# Windows x86-64 PE32+ (.exe) Emitter (Zero External Linker)
# =============================================================================

def _align_up(v, align):
    return (v + align - 1) & ~(align - 1)


def compile_windows_pe32plus(tokens):
    """
    Compiles an Axil token stream directly to a standalone Windows x64 PE32+ .exe.
    Imports only kernel32.dll: GetStdHandle, WriteFile, ExitProcess.
    """
    IMAGE_BASE = 0x140000000
    TEXT_RVA = 0x1000
    RDATA_RVA = 0x2000
    FILE_ALIGN = 0x200
    SECT_ALIGN = 0x1000

    # --- Build .rdata layout (Import Table + strings) ---
    # 0x00: IDT[0] (kernel32.dll, 20B) + IDT[1] null (20B) = 40B
    # 0x28: ILT (5 * 8 = 40B: GetStdHandle, WriteFile, ExitProcess, VirtualAlloc, 0)
    # 0x50: IAT (5 * 8 = 40B: patched by Windows loader)
    # 0x78: Hint/Name table + "kernel32.dll\0"
    ILT_OFF = 0x28
    IAT_OFF = 0x50
    IAT_GETSTDHANDLE_RVA = RDATA_RVA + IAT_OFF + 0
    IAT_WRITEFILE_RVA = RDATA_RVA + IAT_OFF + 8
    IAT_EXITPROCESS_RVA = RDATA_RVA + IAT_OFF + 16
    IAT_VIRTUALALLOC_RVA = RDATA_RVA + IAT_OFF + 24

    rdata = bytearray(0x78)
    hn_rvas = []
    for name in ('GetStdHandle', 'WriteFile', 'ExitProcess', 'VirtualAlloc'):
        hn_rvas.append(RDATA_RVA + len(rdata))
        rdata.extend(struct.pack('<H', 0))  # Hint
        rdata.extend(name.encode('ascii') + b'\x00')
        if len(rdata) & 1:
            rdata.append(0)
    dll_name_rva = RDATA_RVA + len(rdata)
    rdata.extend(b'kernel32.dll\x00')

    # Fill IDT[0]: OriginalFirstThunk, TimeDateStamp, ForwarderChain, Name, FirstThunk
    struct.pack_into('<IIIII', rdata, 0, RDATA_RVA + ILT_OFF, 0, 0, dll_name_rva, RDATA_RVA + IAT_OFF)
    # Fill ILT & IAT identically with Hint/Name RVAs
    for idx, hn_rva in enumerate(hn_rvas):
        struct.pack_into('<Q', rdata, ILT_OFF + idx * 8, hn_rva)
        struct.pack_into('<Q', rdata, IAT_OFF + idx * 8, hn_rva)

    def add_rodata_str(s_text):
        b = s_text.encode('utf-8')
        off = len(rdata)
        rdata.extend(struct.pack('<Q', len(b)))
        rdata.extend(b)
        rdata.append(0)
        return RDATA_RVA + off  # returns RVA of descriptor

    # --- Mini x86-64 assembler targeting TEXT_RVA ---
    code = bytearray()
    labels = {}
    fixups = []  # (pos, kind, target)

    def label(name):
        labels[name] = len(code)

    def emit(b):
        code.extend(b)

    def jmp(name):
        code.append(0xE9)
        fixups.append((len(code), 'label', name))
        code.extend(b'\x00\x00\x00\x00')

    def j_cond(cc_byte, name):
        code.extend(bytes([0x0F, cc_byte]))
        fixups.append((len(code), 'label', name))
        code.extend(b'\x00\x00\x00\x00')

    def call_label(name):
        code.append(0xE8)
        fixups.append((len(code), 'label', name))
        code.extend(b'\x00\x00\x00\x00')

    def call_iat(iat_rva):
        code.extend(b'\xFF\x15')
        fixups.append((len(code), 'rva', iat_rva))
        code.extend(b'\x00\x00\x00\x00')

    def lea_rax_rva(target_rva):
        code.extend(b'\x48\x8D\x05')
        fixups.append((len(code), 'rva', target_rva))
        code.extend(b'\x00\x00\x00\x00')

    # Frame layout:
    #   push rbp; mov rbp, rsp; sub rsp, 0x430
    #   [rsp + 0x20] = 5th arg to WriteFile (lpOverlapped = 0)
    #   [rbp - 8]    = hStdout (cached from GetStdHandle(-11))
    #   [rbp - 16]   = bytesWritten (u32)
    #   [rbp - 24..] = user variables
    emit(b'\x55\x48\x89\xE5\x48\x81\xEC\x30\x04\x00\x00')
    # GetStdHandle(STD_OUTPUT_HANDLE = -11)
    emit(b'\xB9\xF5\xFF\xFF\xFF')  # mov ecx, -11
    call_iat(IAT_GETSTDHANDLE_RVA)
    emit(b'\x48\x89\x45\xF8')      # mov [rbp - 8], rax  ; hStdout

    symbols = {}  # name -> (stk_off, type)
    next_off = [24]
    lbl_id = [0]
    stream_type = ['INT']
    needs_print_int = [False]
    needs_write_str = [False]

    # Pin the 6 hottest variables to Microsoft x64 non-volatile registers:
    # R12 (12), R13 (13), R14 (14), R15 (15), RSI (6), RDI (7).
    # All 6 are non-volatile in Win64 ABI (preserved across kernel32.dll calls).
    WIN64_PIN_POOL = [12, 13, 14, 15, 6, 7]
    ref_counts = {}
    for ti, tk in enumerate(tokens):
        if tk.type == 'IDENT':
            ref_counts[tk.val] = ref_counts.get(tk.val, 0) + 1
    hot_vars = [k for k, _ in sorted(ref_counts.items(), key=lambda kv: (-kv[1], kv[0]))[:len(WIN64_PIN_POOL)]]
    pinned = {name: WIN64_PIN_POOL[idx] for idx, name in enumerate(hot_vars)}

    def gen_lbl(pfx='L'):
        lbl_id[0] += 1
        return f'{pfx}_{lbl_id[0]}'

    def store_var(name, typ):
        if name not in symbols:
            symbols[name] = (next_off[0], typ)
            next_off[0] += 8
        else:
            symbols[name] = (symbols[name][0], typ)
        if name in pinned:
            rn = pinned[name]
            if rn >= 8:
                emit(bytes([0x49, 0x89, 0xC0 | (rn - 8)]))  # mov r12..r15, rax
            else:
                emit(bytes([0x48, 0x89, 0xC0 | rn]))        # mov rsi/rdi, rax
        else:
            off = symbols[name][0]
            emit(b'\x48\x89\x85' + struct.pack('<i', -off))  # mov [rbp - off], rax

    def load_var_to(reg_bits, tok):
        if tok.val not in symbols:
            raise NameError(f"Undefined identifier '{tok.val}' at line {tok.line}:{tok.col}")
        off, typ = symbols[tok.val]
        if tok.val in pinned:
            rn = pinned[tok.val]
            if rn >= 8:
                emit(bytes([0x4C, 0x89, 0xC0 | ((rn - 8) << 3) | reg_bits]))
            else:
                emit(bytes([0x48, 0x89, 0xC0 | (rn << 3) | reg_bits]))
        else:
            emit(bytes([0x48, 0x8B, 0x85 | (reg_bits << 3)]) + struct.pack('<i', -off))
        return typ

    def emit_val_rax(tok):
        if tok.type == 'INT':
            v = tok.val
            if v == 0:
                emit(b'\x31\xC0')  # xor eax, eax
            elif 0 < v <= 0xFFFFFFFF:
                emit(b'\xB8' + struct.pack('<I', v))
            elif -0x80000000 <= v < 0:
                emit(b'\x48\xC7\xC0' + struct.pack('<i', v))
            else:
                emit(b'\x48\xB8' + struct.pack('<q', v))
            stream_type[0] = 'INT'
        elif tok.type == 'STRING':
            lea_rax_rva(add_rodata_str(tok.val))
            stream_type[0] = 'STRING'
        elif tok.type == 'IDENT':
            stream_type[0] = load_var_to(0, tok)
        else:
            raise SyntaxError(f"Unsupported Win64 value '{tok.val}' at line {tok.line}:{tok.col}")

    def emit_val_rax_keep_flags(tok):
        if tok.type == 'INT':
            v = tok.val
            if 0 <= v <= 0xFFFFFFFF:
                emit(b'\xB8' + struct.pack('<I', v))
            elif -0x80000000 <= v < 0:
                emit(b'\x48\xC7\xC0' + struct.pack('<i', v))
            else:
                emit(b'\x48\xB8' + struct.pack('<q', v))
            stream_type[0] = 'INT'
        else:
            emit_val_rax(tok)

    def emit_val_rbx(tok):
        if tok.type == 'INT':
            v = tok.val
            if 0 <= v <= 0xFFFFFFFF:
                emit(b'\xBB' + struct.pack('<I', v))
            elif -0x80000000 <= v < 0:
                emit(b'\x48\xC7\xC3' + struct.pack('<i', v))
            else:
                emit(b'\x48\xBB' + struct.pack('<q', v))
        elif tok.type == 'STRING':
            emit(b'\x50')  # push rax
            lea_rax_rva(add_rodata_str(tok.val))
            emit(b'\x48\x89\xC3\x58')  # mov rbx, rax; pop rax
        elif tok.type == 'IDENT':
            load_var_to(3, tok)

    def emit_cmp_rax(tok):
        if tok.type == 'INT':
            v = tok.val
            if v == 0:
                emit(b'\x48\x85\xC0')  # test rax, rax
            elif -128 <= v <= 127:
                emit(b'\x48\x83\xF8' + struct.pack('<b', v))
            elif -0x80000000 <= v <= 0x7FFFFFFF:
                emit(b'\x48\x3D' + struct.pack('<i', v))
            else:
                emit_val_rbx(tok)
                emit(b'\x48\x39\xD8')
        elif tok.type == 'IDENT':
            if tok.val in pinned:
                rn = pinned[tok.val]
                if rn >= 8:
                    emit(bytes([0x4C, 0x39, 0xC0 | ((rn - 8) << 3)]))
                else:
                    emit(bytes([0x48, 0x39, 0xC0 | (rn << 3)]))
            else:
                load_var_to(3, tok)
                emit(b'\x48\x39\xD8')

    def emit_binop(op, tok):
        # Fast immediate encodings
        if tok.type == 'INT':
            v = tok.val
            if op == '+':
                if v == 0:
                    pass
                elif v == 1:
                    emit(b'\x48\xFF\xC0')
                elif v == -1:
                    emit(b'\x48\xFF\xC8')
                elif -128 <= v <= 127:
                    emit(b'\x48\x83\xC0' + struct.pack('<b', v))
                elif -0x80000000 <= v <= 0x7FFFFFFF:
                    emit(b'\x48\x05' + struct.pack('<i', v))
                else:
                    emit_val_rbx(tok); emit(b'\x48\x01\xD8')
                stream_type[0] = 'INT'; return
            elif op == '-':
                if v == 0:
                    pass
                elif v == 1:
                    emit(b'\x48\xFF\xC8')
                elif v == -1:
                    emit(b'\x48\xFF\xC0')
                elif -128 <= v <= 127:
                    emit(b'\x48\x83\xE8' + struct.pack('<b', v))
                elif -0x80000000 <= v <= 0x7FFFFFFF:
                    emit(b'\x48\x2D' + struct.pack('<i', v))
                else:
                    emit_val_rbx(tok); emit(b'\x48\x29\xD8')
                stream_type[0] = 'INT'; return
            elif op == '*':
                if v == 1:
                    pass
                elif v == 0:
                    emit(b'\x31\xC0')
                elif v == 2:
                    emit(b'\x48\x01\xC0')
                elif v in (4, 8, 16, 32, 64):
                    emit(bytes([0x48, 0xC1, 0xE0, {4:2,8:3,16:4,32:5,64:6}[v]]))
                elif -128 <= v <= 127:
                    emit(b'\x48\x6B\xC0' + struct.pack('<b', v))
                elif -0x80000000 <= v <= 0x7FFFFFFF:
                    emit(b'\x48\x69\xC0' + struct.pack('<i', v))
                else:
                    emit_val_rbx(tok); emit(b'\x48\x0F\xAF\xC3')
                stream_type[0] = 'INT'; return
            elif op == '&' and -128 <= v <= 127:
                emit(b'\x48\x83\xE0' + struct.pack('<b', v)); stream_type[0] = 'INT'; return
            elif op == '||' and -128 <= v <= 127:
                emit(b'\x48\x83\xC8' + struct.pack('<b', v)); stream_type[0] = 'INT'; return
            elif op == '^' and -128 <= v <= 127:
                emit(b'\x48\x83\xF0' + struct.pack('<b', v)); stream_type[0] = 'INT'; return
            elif op == '<<' and 0 <= v <= 63:
                emit(bytes([0x48, 0xC1, 0xE0, v])); stream_type[0] = 'INT'; return
            elif op == '>>' and 0 <= v <= 63:
                emit(bytes([0x48, 0xC1, 0xF8, v])); stream_type[0] = 'INT'; return
        # Fast direct reg-to-reg encodings for pinned R12..R15, RSI, RDI
        if tok.type == 'IDENT' and tok.val in pinned and op in ('+', '-', '*', '&', '||', '^'):
            rn = pinned[tok.val]
            if rn >= 8:
                ext = rn - 8
                if op == '+':
                    emit(bytes([0x4C, 0x01, 0xC0 | (ext << 3)]))
                elif op == '-':
                    emit(bytes([0x4C, 0x29, 0xC0 | (ext << 3)]))
                elif op == '*':
                    emit(bytes([0x49, 0x0F, 0xAF, 0xC0 | ext]))
                elif op == '&':
                    emit(bytes([0x4C, 0x21, 0xC0 | (ext << 3)]))
                elif op == '||':
                    emit(bytes([0x4C, 0x09, 0xC0 | (ext << 3)]))
                elif op == '^':
                    emit(bytes([0x4C, 0x31, 0xC0 | (ext << 3)]))
            else:
                if op == '+':
                    emit(bytes([0x48, 0x01, 0xC0 | (rn << 3)]))
                elif op == '-':
                    emit(bytes([0x48, 0x29, 0xC0 | (rn << 3)]))
                elif op == '*':
                    emit(bytes([0x48, 0x0F, 0xAF, 0xC0 | rn]))
                elif op == '&':
                    emit(bytes([0x48, 0x21, 0xC0 | (rn << 3)]))
                elif op == '||':
                    emit(bytes([0x48, 0x09, 0xC0 | (rn << 3)]))
                elif op == '^':
                    emit(bytes([0x48, 0x31, 0xC0 | (rn << 3)]))
            stream_type[0] = 'INT'
            return
        emit_val_rbx(tok)
        if op == '+':
            emit(b'\x48\x01\xD8')
        elif op == '-':
            emit(b'\x48\x29\xD8')
        elif op == '*':
            emit(b'\x48\x0F\xAF\xC3')
        elif op == '/':
            emit(b'\x48\x99\x48\xF7\xFB')
        elif op == '%':
            emit(b'\x48\x99\x48\xF7\xFB\x48\x89\xD0')
        elif op == '&':
            emit(b'\x48\x21\xD8')
        elif op == '||':
            emit(b'\x48\x09\xD8')
        elif op == '^':
            emit(b'\x48\x31\xD8')
        elif op == '<<':
            emit(b'\x48\x89\xD9\x48\xD3\xE0')
        elif op == '>>':
            emit(b'\x48\x89\xD9\x48\xD3\xF8')
        else:
            raise NotImplementedError(f"Win64 backend unsupported op '{op}'")
        stream_type[0] = 'INT'

    def emit_unop(op):
        if op == '~':
            emit(b'\x48\xF7\xD0')
        elif op == '!':
            emit(b'\x48\x85\xC0\x0F\x94\xC0\x48\x0F\xB6\xC0')
        elif op == '++':
            emit(b'\x48\xFF\xC0')
        elif op == '--':
            emit(b'\x48\xFF\xC8')
        stream_type[0] = 'INT'

    def emit_mem_read(op):
        if op == '[1':
            emit(b'\x48\x0F\xB6\x00')
        elif op == '[4':
            emit(b'\x8B\x00')
        elif op == '[8':
            emit(b'\x48\x8B\x00')
        elif op == '[32':
            emit(b'\xC5\xFE\x6F\x00')
        stream_type[0] = 'INT'

    def emit_mem_write(op, addr_tok):
        # Use volatile rcx as write address so non-volatile rdi stays safe for pinned vars!
        if addr_tok.type == 'IDENT':
            load_var_to(1, addr_tok)  # rcx = reg_bits 1
        elif addr_tok.type == 'INT':
            v = addr_tok.val
            if 0 <= v <= 0xFFFFFFFF:
                emit(b'\xB9' + struct.pack('<I', v))
            else:
                emit(b'\x48\xB9' + struct.pack('<q', v))
        if op == ']1':
            emit(b'\x88\x01')
        elif op == ']4':
            emit(b'\x89\x01')
        elif op == ']8':
            emit(b'\x48\x89\x01')
        elif op == ']32':
            emit(b'\xC5\xFE\x7F\x01')

    def emit_win_syscall():
        # Portable lowering of Linux sys_mmap (9 | $$ (addr, len, ...)) -> Win32 VirtualAlloc!
        consume('$$')
        consume('(')
        args = []
        while peek() and peek().type != ')':
            if peek().type == ',':
                consume(',')
                continue
            args.append(consume())
        consume(')')
        if len(args) >= 2:
            # VirtualAlloc(NULL, dwSize=rdx, MEM_COMMIT|MEM_RESERVE=0x3000, PAGE_READWRITE=0x04)
            emit(b'\x31\xC9')  # xor ecx, ecx
            sz_tok = args[1]
            if sz_tok.type == 'INT':
                emit(b'\x48\xBA' + struct.pack('<q', sz_tok.val))
            elif sz_tok.type == 'IDENT':
                load_var_to(2, sz_tok)  # rdx = reg_bits 2
            emit(b'\x41\xB8\x00\x30\x00\x00')  # mov r8d, 0x3000
            emit(b'\x41\xB9\x04\x00\x00\x00')  # mov r9d, 0x04
            call_iat(IAT_VIRTUALALLOC_RVA)
            stream_type[0] = 'INT'

    def emit_sink():
        if stream_type[0] == 'STRING':
            call_label('write_str')
            needs_write_str[0] = True
        else:
            call_label('print_int')
            needs_print_int[0] = True

    def emit_inline(seq):
        i = 0
        while i < len(seq):
            t = seq[i]
            if t.type == '|':
                i += 1
                continue
            if t.type in ('INT', 'STRING', 'IDENT'):
                emit_val_rax(t)
                i += 1
            elif t.type in BINARY_OPS:
                emit_binop(t.type, seq[i + 1])
                i += 2
            elif t.type in UNARY_OPS:
                emit_unop(t.type)
                i += 1
            elif t.type == '>':
                store_var(seq[i + 1].val, stream_type[0])
                i += 2
            elif t.type == '$':
                emit_sink()
                i += 1
            elif t.type == '!!':
                emit(b'\x48\x89\xC1')  # mov rcx, rax
                call_iat(IAT_EXITPROCESS_RVA)
                i += 1
            else:
                raise NotImplementedError(f"Win64 backend unsupported token {t.type} in branch")

    def split_arms(b_toks):
        depth = 0
        pipes = []
        for idx, tok in enumerate(b_toks):
            if tok.type == '[':
                depth += 1
            elif tok.type == ']':
                depth -= 1
            elif tok.type == '|' and depth == 0:
                pipes.append(idx)
        if not pipes:
            return b_toks, []
        split_idx = None
        for p in pipes:
            if p + 1 < len(b_toks) and b_toks[p + 1].type in ('INT', 'STRING', 'IDENT', '->'):
                split_idx = p
                break
        if split_idx is None:
            split_idx = pipes[-1]
        return b_toks[:split_idx], b_toks[split_idx + 1:]

    pos = [0]

    def peek():
        return tokens[pos[0]] if pos[0] < len(tokens) else None

    def consume(expected=None):
        t = tokens[pos[0]]
        if expected and t.type != expected:
            raise SyntaxError(f"Expected {expected}, got {t.type}")
        pos[0] += 1
        return t

    def compile_branch():
        consume('?')
        consume('[')
        while peek() and peek().type == 'NEWLINE':
            consume()
        cmp_tok = consume('CMP') if peek().type == 'CMP' else consume('>')
        cmp_val = consume()
        emit_cmp_rax(cmp_val)
        consume(':')
        b_toks = []
        depth = 0
        while peek():
            cur = peek()
            if cur.type == '[':
                depth += 1
                b_toks.append(consume())
            elif cur.type == ']':
                if depth == 0:
                    break
                depth -= 1
                b_toks.append(consume())
            elif cur.type == 'NEWLINE':
                consume()
            else:
                b_toks.append(consume())
        consume(']')
        t_arm, f_arm = split_arms(b_toks)
        cmov_map = {'<': 0x4C, '<=': 0x4E, '>': 0x4F, '>=': 0x4D, '==': 0x44, '!=': 0x45}
        if len(t_arm) == 1 and len(f_arm) == 1 and t_arm[0].type == 'INT' and f_arm[0].type == 'INT':
            emit_val_rax_keep_flags(f_arm[0])
            emit_val_rbx(t_arm[0])
            emit(bytes([0x48, 0x0F, cmov_map[cmp_tok.val], 0xC3]))
            stream_type[0] = 'INT'
            return
        jcc_map = {'<': 0x8C, '<=': 0x8E, '>': 0x8F, '>=': 0x8D, '==': 0x84, '!=': 0x85}
        lbl_t = gen_lbl('bt')
        lbl_e = gen_lbl('be')
        j_cond(jcc_map[cmp_tok.val], lbl_t)
        saved_st = stream_type[0]
        emit_inline(f_arm)
        f_st = stream_type[0]
        jmp(lbl_e)
        label(lbl_t)
        stream_type[0] = saved_st
        emit_inline(t_arm)
        t_st = stream_type[0]
        label(lbl_e)
        stream_type[0] = t_st or f_st

    def compile_loop():
        consume('@')
        consume('[')
        cmp_tok = consume('CMP') if peek().type == 'CMP' else consume('>')
        cmp_val = consume()
        consume(':')

        # Collect raw loop body tokens (supporting nested blocks) so we can apply
        # SCEV closed-form folding and 4x superscalar unrolling!
        body_toks = []
        depth = 0
        has_nested = False
        while peek():
            bt = peek()
            if bt.type == '[':
                depth += 1
                has_nested = True
                body_toks.append(consume())
            elif bt.type == ']':
                if depth == 0:
                    break
                depth -= 1
                body_toks.append(consume())
            else:
                if bt.type in ('?', '@', '$', '!!'):
                    has_nested = True
                body_toks.append(consume())
        consume(']')

        flat = [bt for bt in body_toks if bt.type not in ('|', 'NEWLINE')]

        # 1. SCEV Closed-Form Induction Folding:
        #    @ [ > 0 : s | + n > s | n | - 1 > n ]  ->  O(1): s += n*(n+1)/2; n = 0
        #    @ [ > 0 : s | + K > s | n | - 1 > n ]  ->  O(1): s += n*K;       n = 0
        if (
            not has_nested
            and cmp_tok.val == '>' and cmp_val.type == 'INT' and cmp_val.val == 0
            and len(flat) == 10
            and flat[0].type == 'IDENT' and flat[1].type == '+'
            and flat[3].type == '>' and flat[4].type == 'IDENT' and flat[4].val == flat[0].val
            and flat[5].type == 'IDENT' and flat[6].type == '-' and flat[7].type == 'INT' and flat[7].val == 1
            and flat[8].type == '>' and flat[9].type == 'IDENT' and flat[9].val == flat[5].val
            and flat[0].val != flat[5].val
            and flat[0].val in symbols and flat[5].val in symbols
        ):
            acc_tok, rhs_tok, n_tok = flat[0], flat[2], flat[5]
            if rhs_tok.type == 'IDENT' and rhs_tok.val == n_tok.val:
                lbl_skip = gen_lbl('scev_skip')
                emit(b'\x48\x85\xC0')  # test rax, rax
                j_cond(0x8E, lbl_skip)  # jle skip
                emit(b'\x48\x8D\x58\x01')  # lea rbx, [rax + 1]
                emit(b'\x48\xF7\xE3')      # mul rbx ; 128-bit rdx:rax = n*(n+1)
                emit(b'\x48\x0F\xAC\xD0\x01')  # shrd rax, rdx, 1 ; exact n*(n+1)/2 without 64-bit overflow
                emit_binop('+', acc_tok)   # rax += acc
                store_var(acc_tok.val, 'INT')
                emit(b'\x31\xC0')          # xor eax, eax
                store_var(n_tok.val, 'INT')
                label(lbl_skip)
                return
            elif rhs_tok.type == 'INT':
                lbl_skip = gen_lbl('scev_skip')
                emit(b'\x48\x85\xC0')
                j_cond(0x8E, lbl_skip)
                emit_binop('*', rhs_tok)
                emit_binop('+', acc_tok)
                store_var(acc_tok.val, 'INT')
                emit(b'\x31\xC0')
                store_var(n_tok.val, 'INT')
                label(lbl_skip)
                return

        # 1b. General AVX2 256-Bit Auto-Vectorization for Contiguous 64-Bit Array Reductions:
        #     Supports +, ^, ||, &, and +f (IEEE-754 f64) at 4 x 64-bit elements per clock cycle!
        #     Pattern: @ [ > 0 : ptr | [8 | <op> s > s | ptr | + 8 > ptr | n | - 1 > n ]
        if (
            not has_nested
            and cmp_tok.val == '>' and cmp_val.type == 'INT' and cmp_val.val == 0
            and len(flat) == 16
            and flat[0].type == 'IDENT' and flat[1].type == '[8'
            and flat[2].type in ('+', '^', '||', '&', '+f') and flat[3].type == 'IDENT'
            and flat[4].type == '>' and flat[5].type == 'IDENT' and flat[5].val == flat[3].val
            and flat[6].type == 'IDENT' and flat[6].val == flat[0].val
            and flat[7].type == '+' and flat[8].type == 'INT' and flat[8].val == 8
            and flat[9].type == '>' and flat[10].type == 'IDENT' and flat[10].val == flat[0].val
            and flat[11].type == 'IDENT' and flat[12].type == '-' and flat[13].type == 'INT' and flat[13].val == 1
            and flat[14].type == '>' and flat[15].type == 'IDENT' and flat[15].val == flat[11].val
            and len({flat[0].val, flat[3].val, flat[11].val}) == 3
            and flat[0].val in symbols and flat[3].val in symbols and flat[11].val in symbols
        ):
            ptr_tok, red_op, sum_tok, n_tok = flat[0], flat[2].type, flat[3], flat[11]
            lbl_avx_top = gen_lbl('avx_top')
            lbl_avx_red = gen_lbl('avx_red')
            lbl_avx_tail = gen_lbl('avx_tail')
            lbl_avx_tcond = gen_lbl('avx_tcond')
            # Check count >= 4 BEFORE touching ymm0 to avoid AVX transition penalty on tiny tails
            emit(b'\x48\x83\xF8\x04')           # cmp rax, 4
            j_cond(0x8C, lbl_avx_tcond)         # jl tail_cond
            load_var_to(1, ptr_tok)
            if red_op == '&':
                emit(b'\xC5\xFD\x76\xC0')       # vpcmpeqd ymm0, ymm0, ymm0 (all 1s identity)
            elif red_op == '+f':
                emit(b'\xC5\xFD\x57\xC0')       # vxorpd ymm0, ymm0, ymm0 (0.0)
            else:
                emit(b'\xC5\xFD\xEF\xC0')       # vpxor ymm0, ymm0, ymm0 (0)
            label(lbl_avx_top)
            vec_opc = {
                '+':  b'\xC5\xFD\xD4\x01',      # vpaddq ymm0, ymm0, [rcx]
                '^':  b'\xC5\xFD\xEF\x01',      # vpxor  ymm0, ymm0, [rcx]
                '||': b'\xC5\xFD\xEB\x01',      # vpor   ymm0, ymm0, [rcx]
                '&':  b'\xC5\xFD\xDB\x01',      # vpand  ymm0, ymm0, [rcx]
                '+f': b'\xC5\xFD\x58\x01',      # vaddpd ymm0, ymm0, [rcx]
            }[red_op]
            emit(vec_opc)
            emit(b'\x48\x83\xC1\x20')           # add rcx, 32
            emit(b'\x48\x83\xE8\x04')           # sub rax, 4
            emit(b'\x48\x83\xF8\x04')           # cmp rax, 4
            j_cond(0x8D, lbl_avx_top)           # jge avx_top
            # Horizontal reduction of 4 x 64-bit lanes in ymm0 -> rax
            label(lbl_avx_red)
            emit(b'\x50')                       # push rax (remaining count)
            if red_op == '+f':
                emit(b'\xC4\xE3\x7D\x19\xC1\x01')  # vextractf128 xmm1, ymm0, 1
                emit(b'\xC5\xF9\x58\xC1')          # vaddpd xmm0, xmm0, xmm1
                emit(b'\xC5\xF9\x7C\xC0')          # vhaddpd xmm0, xmm0, xmm0
                emit(b'\xC4\xE1\xF9\x7E\xC0')      # vmovq rax, xmm0
                emit(b'\xC5\xF8\x77')              # vzeroupper
                # Scalar SSE2 addsd with sum_tok
                load_var_to(3, sum_tok)
                emit(b'\x66\x48\x0F\x6E\xC0\x66\x48\x0F\x6E\xCB\xF2\x0F\x58\xC1\x66\x48\x0F\x7E\xC0')
            else:
                emit(b'\xC4\xE3\x7D\x39\xC1\x01')  # vextracti128 xmm1, ymm0, 1
                red128 = {
                    '+':  b'\xC5\xF9\xD4\xC1',     # vpaddq xmm0, xmm0, xmm1
                    '^':  b'\xC5\xF9\xEF\xC1',     # vpxor  xmm0, xmm0, xmm1
                    '||': b'\xC5\xF9\xEB\xC1',     # vpor   xmm0, xmm0, xmm1
                    '&':  b'\xC5\xF9\xDB\xC1',     # vpand  xmm0, xmm0, xmm1
                }[red_op]
                emit(red128)
                emit(b'\xC5\xF9\x70\xC8\x4E')      # vpshufd xmm1, xmm0, 0x4E
                emit(red128)
                emit(b'\xC4\xE1\xF9\x7E\xC0')      # vmovq rax, xmm0
                emit(b'\xC5\xF8\x77')              # vzeroupper
                emit_binop(red_op, sum_tok)
            store_var(sum_tok.val, 'INT')
            emit(b'\x48\x89\xC8')               # mov rax, rcx
            store_var(ptr_tok.val, 'INT')
            emit(b'\x58')                       # pop rax (remaining count)
            store_var(n_tok.val, 'INT')
            jmp(lbl_avx_tcond)
            # Scalar tail for remaining 0..3 elements
            label(lbl_avx_tail)
            load_var_to(0, ptr_tok)
            emit_mem_read('[8')
            if red_op == '+f':
                load_var_to(3, sum_tok)
                emit(b'\x66\x48\x0F\x6E\xC0\x66\x48\x0F\x6E\xCB\xF2\x0F\x58\xC1\x66\x48\x0F\x7E\xC0')
            else:
                emit_binop(red_op, sum_tok)
            store_var(sum_tok.val, 'INT')
            load_var_to(0, ptr_tok)
            emit(b'\x48\x83\xC0\x08')
            store_var(ptr_tok.val, 'INT')
            load_var_to(0, n_tok)
            emit(b'\x48\xFF\xC8')
            store_var(n_tok.val, 'INT')
            label(lbl_avx_tcond)
            emit(b'\x48\x85\xC0')
            j_cond(0x8F, lbl_avx_tail)
            return

        def emit_flat_body(seq):
            fi = 0
            while fi < len(seq):
                bt = seq[fi]
                if bt.type in ('INT', 'STRING', 'IDENT'):
                    emit_val_rax(bt); fi += 1
                elif bt.type in BINARY_OPS:
                    emit_binop(bt.type, seq[fi + 1]); fi += 2
                elif bt.type in UNARY_OPS:
                    emit_unop(bt.type); fi += 1
                elif bt.type in MEM_READ_OPS:
                    emit_mem_read(bt.type); fi += 1
                elif bt.type in MEM_WRITE_OPS:
                    emit_mem_write(bt.type, seq[fi + 1]); fi += 2
                elif bt.type == '>':
                    store_var(seq[fi + 1].val, stream_type[0]); fi += 2
                else:
                    raise NotImplementedError(f"Win64 backend unsupported token {bt.type} in loop")

        # 2. 4x Superscalar Loop Unrolling for tight countdown loops (> 0, ends with n - 1 > n)
        if (
            not has_nested
            and cmp_tok.val == '>' and cmp_val.type == 'INT' and cmp_val.val == 0
            and len(flat) >= 5
            and flat[-5].type == 'IDENT' and flat[-4].type == '-'
            and flat[-3].type == 'INT' and flat[-3].val == 1
            and flat[-2].type == '>' and flat[-1].type == 'IDENT' and flat[-1].val == flat[-5].val
        ):
            lbl_u4_top = gen_lbl('u4_top')
            lbl_u4_tail = gen_lbl('u4_tail')
            lbl_u4_tcond = gen_lbl('u4_tcond')
            emit(b'\x48\x83\xF8\x04')  # cmp rax, 4
            j_cond(0x8C, lbl_u4_tcond)  # jl tail_cond
            label(lbl_u4_top)
            for _ in range(4):
                emit_flat_body(flat)
            emit(b'\x48\x83\xF8\x04')  # cmp rax, 4
            j_cond(0x8D, lbl_u4_top)   # jge u4_top
            jmp(lbl_u4_tcond)
            label(lbl_u4_tail)
            emit_flat_body(flat)
            label(lbl_u4_tcond)
            emit(b'\x48\x85\xC0')      # test rax, rax
            j_cond(0x8F, lbl_u4_tail)  # jg u4_tail
            return

        # 3. General inverted loop
        jcc_map = {'<': 0x8C, '<=': 0x8E, '>': 0x8F, '>=': 0x8D, '==': 0x84, '!=': 0x85}
        lbl_body = gen_lbl('lb')
        lbl_cond = gen_lbl('lc')
        jmp(lbl_cond)
        label(lbl_body)
        if not has_nested:
            emit_flat_body(flat)
        else:
            # Re-parse nested body tokens using temporary cursor
            saved_tokens_pos = pos[0]
            saved_tokens = tokens[:]
            # Fallback: replay body_toks via nested handler
            sub_idx = [0]
            def _run_nested():
                while sub_idx[0] < len(body_toks):
                    bt = body_toks[sub_idx[0]]
                    if bt.type in ('|', 'NEWLINE'):
                        sub_idx[0] += 1; continue
                    if bt.type in ('INT', 'STRING', 'IDENT'):
                        emit_val_rax(bt); sub_idx[0] += 1
                    elif bt.type in BINARY_OPS:
                        emit_binop(bt.type, body_toks[sub_idx[0] + 1]); sub_idx[0] += 2
                    elif bt.type in UNARY_OPS:
                        emit_unop(bt.type); sub_idx[0] += 1
                    elif bt.type == '>':
                        store_var(body_toks[sub_idx[0] + 1].val, stream_type[0]); sub_idx[0] += 2
                    elif bt.type == '$':
                        emit_sink(); sub_idx[0] += 1
                    else:
                        raise NotImplementedError(f"Win64 backend unsupported nested token {bt.type} in loop")
            _run_nested()
        label(lbl_cond)
        emit_cmp_rax(cmp_val)
        j_cond(jcc_map[cmp_tok.val], lbl_body)

    while pos[0] < len(tokens):
        t = peek()
        if t.type == 'EOF':
            break
        if t.type == 'NEWLINE':
            consume()
            continue
        emit_val_rax(consume())
        while True:
            t = peek()
            if not t or t.type in ('NEWLINE', 'EOF'):
                break
            if t.type == '>':
                consume('>')
                store_var(consume('IDENT').val, stream_type[0])
            elif t.type == '|':
                consume('|')
                nxt = peek()
                if nxt.type == '$':
                    consume('$')
                    emit_sink()
                elif nxt.type == '!!':
                    consume('!!')
                    emit(b'\x48\x89\xC1')
                    call_iat(IAT_EXITPROCESS_RVA)
                elif nxt.type in BINARY_OPS:
                    op_t = consume()
                    emit_binop(op_t.type, consume())
                elif nxt.type in UNARY_OPS:
                    emit_unop(consume().type)
                elif nxt.type in MEM_READ_OPS:
                    emit_mem_read(consume().type)
                elif nxt.type in MEM_WRITE_OPS:
                    op_t = consume()
                    emit_mem_write(op_t.type, consume())
                elif nxt.type == '$$':
                    emit_win_syscall()
                elif nxt.type == '?':
                    compile_branch()
                elif nxt.type == '@':
                    compile_loop()
                else:
                    raise NotImplementedError(f"Win64 backend unsupported pipe op '{nxt.val}'")
            else:
                raise SyntaxError(f"Unexpected token '{t.val}'")

    # ExitProcess(0)
    emit(b'\x31\xC9')  # xor ecx, ecx
    call_iat(IAT_EXITPROCESS_RVA)

    # Helper: write_str(rax = descriptor ptr [u64 len][bytes])
    # Uses caller's [rbp - 8] (hStdout) and [rbp - 16] (written).
    # Maintains strict 16-byte RSP alignment before call WriteFile.
    if needs_write_str[0]:
        label('write_str')
        emit(b'\x50')                          # push rax (8+8=16B aligned)
        emit(b'\x4C\x8B\x00')                  # mov r8, [rax]      ; nNumberOfBytesToWrite
        emit(b'\x48\x8D\x50\x08')              # lea rdx, [rax + 8] ; lpBuffer
        emit(b'\x48\x8B\x4D\xF8')              # mov rcx, [rbp - 8] ; hStdout
        emit(b'\x4C\x8D\x4D\xF0')              # lea r9, [rbp - 16] ; lpNumberOfBytesWritten
        emit(b'\x48\x83\xEC\x30')              # sub rsp, 0x30      ; 32B shadow + 8B arg5 + 8B align
        emit(b'\x48\xC7\x44\x24\x20\x00\x00\x00\x00')  # mov qword [rsp+0x20], 0
        call_iat(IAT_WRITEFILE_RVA)
        emit(b'\x48\x83\xC4\x30')              # add rsp, 0x30
        emit(b'\x58\xC3')                      # pop rax; ret

    # Helper: print_int(rax = signed i64)
    # Preserves non-volatile rbx & rsi and keeps RSP 16-byte aligned before WriteFile.
    if needs_print_int[0]:
        label('print_int')
        emit(b'\x53\x56\x50')                  # push rbx; push rsi; push rax (8+24=32B aligned)
        emit(b'\x48\x83\xEC\x50')              # sub rsp, 0x50 (0x28 ABI + 0x28 buffer, 16B aligned)
        # Buffer at [rsp + 0x28 .. rsp + 0x4F], end at [rsp + 0x4E] = '\n'
        emit(b'\x48\x8D\x74\x24\x4E')          # lea rsi, [rsp + 0x4E]
        emit(b'\xC6\x06\x0A')                  # mov byte [rsi], 0x0A
        emit(b'\x49\xC7\xC0\x0A\x00\x00\x00')  # mov r8, 10
        emit(b'\x48\x85\xC0')                  # test rax, rax
        j_cond(0x85, 'pi_nz')                  # jnz pi_nz
        emit(b'\x48\xFF\xCE\xC6\x06\x30')      # dec rsi; mov byte [rsi], '0'
        jmp('pi_write')
        label('pi_nz')
        emit(b'\x41\xB9\x00\x00\x00\x00')      # mov r9d, 0
        emit(b'\x48\x85\xC0')                  # test rax, rax
        j_cond(0x89, 'pi_loop')                # jns pi_loop
        emit(b'\x48\xF7\xD8')                  # neg rax
        emit(b'\x41\xB9\x01\x00\x00\x00')      # mov r9d, 1
        label('pi_loop')
        emit(b'\x48\x85\xC0')                  # test rax, rax
        j_cond(0x84, 'pi_sign')                # jz pi_sign
        emit(b'\x48\x31\xD2\x49\xF7\xF0')      # xor rdx, rdx; div r8
        emit(b'\x80\xC2\x30')                  # add dl, '0'
        emit(b'\x48\xFF\xCE\x88\x16')          # dec rsi; mov [rsi], dl
        jmp('pi_loop')
        label('pi_sign')
        emit(b'\x45\x85\xC9')                  # test r9d, r9d
        j_cond(0x84, 'pi_write')               # jz pi_write
        emit(b'\x48\xFF\xCE\xC6\x06\x2D')      # dec rsi; mov byte [rsi], '-'
        label('pi_write')
        emit(b'\x48\x8D\x44\x24\x4F')          # lea rax, [rsp + 0x4F]
        emit(b'\x48\x29\xF0')                  # sub rax, rsi  ; length
        emit(b'\x49\x89\xC0')                  # mov r8, rax
        emit(b'\x48\x89\xF2')                  # mov rdx, rsi
        emit(b'\x48\x8B\x4D\xF8')              # mov rcx, [rbp - 8] ; hStdout
        emit(b'\x4C\x8D\x4D\xF0')              # lea r9, [rbp - 16] ; written
        emit(b'\x48\xC7\x44\x24\x20\x00\x00\x00\x00')  # lpOverlapped = 0
        call_iat(IAT_WRITEFILE_RVA)
        emit(b'\x48\x83\xC4\x50')              # add rsp, 0x50
        emit(b'\x58\x5E\x5B\xC3')              # pop rax; pop rsi; pop rbx; ret

    if len(code) > SECT_ALIGN:
        raise MemoryError(f"Win64 .text section ({len(code)}B) exceeds single-page RDATA_RVA boundary ({SECT_ALIGN}B)")

    # Resolve fixups
    for fpos, kind, target in fixups:
        cur_rva = TEXT_RVA + fpos + 4
        target_rva = (TEXT_RVA + labels[target]) if kind == 'label' else target
        struct.pack_into('<i', code, fpos, target_rva - cur_rva)

    # --- Assemble PE32+ headers + sections ---
    text_raw_size = _align_up(len(code), FILE_ALIGN)
    rdata_raw_size = _align_up(len(rdata), FILE_ALIGN)
    text_file_off = FILE_ALIGN  # 0x200
    rdata_file_off = text_file_off + text_raw_size
    size_of_image = RDATA_RVA + _align_up(len(rdata), SECT_ALIGN)

    # DOS Header (64B)
    dos = bytearray(64)
    dos[0:2] = b'MZ'
    struct.pack_into('<I', dos, 0x3C, 64)  # e_lfanew = 64

    # PE Signature (4B) + COFF File Header (20B)
    pe_sig = b'PE\x00\x00'
    coff = struct.pack('<HHIIIHH',
        0x8664,  # Machine: AMD64
        2,       # NumberOfSections
        0, 0, 0,
        240,     # SizeOfOptionalHeader (PE32+)
        0x0022,  # Characteristics: EXECUTABLE_IMAGE | LARGE_ADDRESS_AWARE
    )

    # Optional Header PE32+ (240B)
    opt = bytearray(240)
    struct.pack_into('<H', opt, 0, 0x020B)            # Magic: PE32+
    struct.pack_into('<I', opt, 4, text_raw_size)     # SizeOfCode
    struct.pack_into('<I', opt, 16, TEXT_RVA)         # AddressOfEntryPoint
    struct.pack_into('<I', opt, 20, TEXT_RVA)         # BaseOfCode
    struct.pack_into('<Q', opt, 24, IMAGE_BASE)       # ImageBase
    struct.pack_into('<I', opt, 32, SECT_ALIGN)       # SectionAlignment
    struct.pack_into('<I', opt, 36, FILE_ALIGN)       # FileAlignment
    struct.pack_into('<H', opt, 40, 6)                # MajorOSVersion
    struct.pack_into('<H', opt, 48, 6)                # MajorSubsystemVersion
    struct.pack_into('<I', opt, 56, size_of_image)    # SizeOfImage
    struct.pack_into('<I', opt, 60, FILE_ALIGN)       # SizeOfHeaders
    struct.pack_into('<H', opt, 68, 3)                # Subsystem: WINDOWS_CUI
    struct.pack_into('<Q', opt, 72, 0x100000)         # SizeOfStackReserve
    struct.pack_into('<Q', opt, 80, 0x1000)           # SizeOfStackCommit
    struct.pack_into('<Q', opt, 88, 0x100000)         # SizeOfHeapReserve
    struct.pack_into('<Q', opt, 96, 0x1000)           # SizeOfHeapCommit
    struct.pack_into('<I', opt, 108, 16)              # NumberOfRvaAndSizes
    # DataDirectory[1] = Import Table (offset 112 + 8 = 120)
    struct.pack_into('<II', opt, 120, RDATA_RVA, 40)
    # DataDirectory[12] = IAT (offset 112 + 12*8 = 208)
    struct.pack_into('<II', opt, 208, RDATA_RVA + IAT_OFF, 40)

    # Section Headers (40B each)
    sec_text = struct.pack('<8sIIIIIIHHI',
        b'.text\x00\x00\x00', len(code), TEXT_RVA, text_raw_size, text_file_off,
        0, 0, 0, 0, 0x60000020)  # CODE | EXECUTE | READ
    sec_rdata = struct.pack('<8sIIIIIIHHI',
        b'.rdata\x00\x00', len(rdata), RDATA_RVA, rdata_raw_size, rdata_file_off,
        0, 0, 0, 0, 0x40000040)  # INITIALIZED_DATA | READ

    headers = bytes(dos) + pe_sig + coff + bytes(opt) + sec_text + sec_rdata
    headers_padded = headers.ljust(FILE_ALIGN, b'\x00')
    text_padded = bytes(code).ljust(text_raw_size, b'\x00')
    rdata_padded = bytes(rdata).ljust(rdata_raw_size, b'\x00')

    pe_bytes = headers_padded + text_padded + rdata_padded
    meta = {
        'target': 'windows-x86_64',
        'symbols': symbols,
        'text_size': len(code),
        'rdata_size': len(rdata),
        'size': len(pe_bytes),
    }
    return pe_bytes, meta


# =============================================================================
# macOS Mach-O 64-bit Emitter (arm64 Apple Silicon & x86_64)
# Includes embedded SHA-256 ad-hoc LC_CODE_SIGNATURE (zero codesign needed)
# =============================================================================

import hashlib


def _a64_movz(rd, imm16, hw=0):
    return struct.pack('<I', 0xD2800000 | (hw << 21) | ((imm16 & 0xFFFF) << 5) | (rd & 31))


def _a64_movk(rd, imm16, hw=0):
    return struct.pack('<I', 0xF2800000 | (hw << 21) | ((imm16 & 0xFFFF) << 5) | (rd & 31))


def _a64_mov_imm64(rd, val):
    val &= 0xFFFFFFFFFFFFFFFF
    out = bytearray(_a64_movz(rd, val & 0xFFFF, 0))
    for hw in (1, 2, 3):
        chunk = (val >> (hw * 16)) & 0xFFFF
        if chunk:
            out.extend(_a64_movk(rd, chunk, hw))
    return bytes(out)


def _a64_add_reg(rd, rn, rm):
    return struct.pack('<I', 0x8B000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31))


def _a64_sub_reg(rd, rn, rm):
    return struct.pack('<I', 0xCB000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31))


def _a64_mul_reg(rd, rn, rm):
    return struct.pack('<I', 0x9B007C00 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31))


def _a64_sdiv_reg(rd, rn, rm):
    return struct.pack('<I', 0x9AC00C00 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31))


def _a64_cmp_reg(rn, rm):
    return struct.pack('<I', 0xEB00001F | ((rm & 31) << 16) | ((rn & 31) << 5))


def _a64_csel(rd, rn, rm, cond):
    return struct.pack('<I', 0x9A800000 | ((rm & 31) << 16) | ((cond & 15) << 12) | ((rn & 31) << 5) | (rd & 31))


def _a64_svc(imm16=0x80):
    return struct.pack('<I', 0xD4000001 | ((imm16 & 0xFFFF) << 5))


def _a64_ret():
    return struct.pack('<I', 0xD65F03C0)


def _build_macho_adhoc_signature(macho_prefix, identifier='axil.out'):
    """
    Constructs a real ad-hoc LC_CODE_SIGNATURE SuperBlob containing a
    SHA-256 CodeDirectory (CSMAGIC_CODEDIRECTORY = 0xFADE0C02) hashing
    every 4096-byte page of `macho_prefix`.
    """
    PAGE_SIZE = 4096
    page_shift = 12
    code_limit = len(macho_prefix)
    n_code_slots = (code_limit + PAGE_SIZE - 1) // PAGE_SIZE
    ident_bytes = identifier.encode('utf-8') + b'\x00'

    # CodeDirectory header (version 0x20400, 88 bytes)
    cd_header_len = 88
    ident_off = cd_header_len
    hash_off = ident_off + len(ident_bytes)
    hashes = bytearray()
    for p in range(n_code_slots):
        chunk = macho_prefix[p * PAGE_SIZE:(p + 1) * PAGE_SIZE]
        hashes.extend(hashlib.sha256(chunk).digest())
    cd_len = hash_off + len(hashes)

    cd_header = struct.pack(
        '>IIIIIIIIIIIIQQIIII',
        0xFADE0C02,     # magic: CSMAGIC_CODEDIRECTORY
        cd_len,         # length
        0x00020400,     # version
        0x00000002,     # flags: CS_ADHOC
        hash_off,       # hashOffset
        ident_off,      # identOffset
        0,              # nSpecialSlots
        n_code_slots,   # nCodeSlots
        code_limit,     # codeLimit
        32,             # hashSize (SHA-256)
        2,              # hashType (CS_HASHTYPE_SHA256)
        0,              # platform
        page_shift,     # pageSize (2^12 = 4096)
        0,              # spare2
        0,              # scatterOffset (unused, packed in Q)
        0,              # teamOffset / spare3
        0,              # execSegBase
        0,              # execSegLimit
    )
    # Trim to exact 88 bytes (struct above is 80; pad 8 bytes for execSegFlags)
    cd_header = cd_header.ljust(cd_header_len, b'\x00')
    code_dir = cd_header + ident_bytes + bytes(hashes)

    # SuperBlob (CSMAGIC_EMBEDDED_SIGNATURE = 0xFADE0CC0)
    sb_header_len = 12 + 8  # header + 1 BlobIndex
    sb_len = sb_header_len + len(code_dir)
    superblob = struct.pack('>IIIII', 0xFADE0CC0, sb_len, 1, 0, sb_header_len) + code_dir
    return superblob


def _a64_udiv_reg(rd, rn, rm):
    return struct.pack('<I', 0x9AC00800 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31))


def _a64_msub(rd, rn, rm, ra):
    return struct.pack('<I', 0x9B008000 | ((rm & 31) << 16) | ((ra & 31) << 10) | ((rn & 31) << 5) | (rd & 31))


def _a64_and_reg(rd, rn, rm):
    return struct.pack('<I', 0x8A000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31))


def _a64_orr_reg(rd, rn, rm):
    return struct.pack('<I', 0xAA000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31))


def _a64_eor_reg(rd, rn, rm):
    return struct.pack('<I', 0xCA000000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31))


def _a64_lslv(rd, rn, rm):
    return struct.pack('<I', 0x9AC02000 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31))


def _a64_asrv(rd, rn, rm):
    return struct.pack('<I', 0x9AC02800 | ((rm & 31) << 16) | ((rn & 31) << 5) | (rd & 31))


def _a64_ldur(rt, rn, simm9):
    return struct.pack('<I', 0xF8400000 | ((simm9 & 0x1FF) << 12) | ((rn & 31) << 5) | (rt & 31))


def _a64_stur(rt, rn, simm9):
    return struct.pack('<I', 0xF8000000 | ((simm9 & 0x1FF) << 12) | ((rn & 31) << 5) | (rt & 31))


def _a64_add_imm(rd, rn, imm12):
    return struct.pack('<I', 0x91000000 | ((imm12 & 0xFFF) << 10) | ((rn & 31) << 5) | (rd & 31))


def _a64_sub_imm(rd, rn, imm12):
    return struct.pack('<I', 0xD1000000 | ((imm12 & 0xFFF) << 10) | ((rn & 31) << 5) | (rd & 31))


def _a64_adr(rd, rel_bytes):
    immlo = rel_bytes & 0x3
    immhi = (rel_bytes >> 2) & 0x7FFFF
    return struct.pack('<I', 0x10000000 | (immlo << 29) | (immhi << 5) | (rd & 31))


def _a64_b(rel_insns):
    return struct.pack('<I', 0x14000000 | (rel_insns & 0x03FFFFFF))


def _a64_bl(rel_insns):
    return struct.pack('<I', 0x94000000 | (rel_insns & 0x03FFFFFF))


def _a64_bcond(cond, rel_insns):
    return struct.pack('<I', 0x54000000 | ((rel_insns & 0x7FFFF) << 5) | (cond & 15))


def _compile_darwin_arm64_code(tokens):
    """General-purpose AArch64 code generator for macOS Apple Silicon (Mach-O 64-bit)."""
    code = bytearray()
    rodata = bytearray()
    labels = {}
    fixups = []  # (code_off, kind, target)
    symbols = {}
    lbl_id = [0]
    stream_type = ['INT']
    needs_print_int = [False]

    def gen_lbl(p='L'):
        lbl_id[0] += 1
        return f'{p}_{lbl_id[0]}'

    def ensure_sym(name, stype='INT'):
        if name not in symbols:
            symbols[name] = (8 * (len(symbols) + 1), stype)
        return symbols[name]

    def add_str(s):
        b = s.encode('utf-8')
        off = len(rodata)
        rodata.extend(b)
        return off, len(b)

    # Prologue: stp x29, x30, [sp, #-16]!; mov x29, sp; sub sp, sp, #512
    code.extend(struct.pack('<I', 0xA9BF7BFD))  # stp x29, x30, [sp, #-16]!
    code.extend(struct.pack('<I', 0x910003FD))  # mov x29, sp
    code.extend(_a64_sub_imm(31, 31, 512))      # sub sp, sp, #512

    def emit_load_reg(reg, tok):
        if tok.type == 'INT':
            code.extend(_a64_mov_imm64(reg, tok.val))
            return 'INT'
        elif tok.type == 'STRING':
            off, slen = add_str(tok.val)
            fixups.append((len(code), 'adr_rodata', (reg, off)))
            code.extend(struct.pack('<I', 0xD503201F))  # nop placeholder for adr
            code.extend(_a64_mov_imm64(2, slen))  # x2 = length
            return 'STRING'
        elif tok.type == 'IDENT':
            if tok.val not in symbols:
                raise NameError(f"Undefined identifier '{tok.val}' at line {tok.line}:{tok.col}")
            off, stype = symbols[tok.val]
            code.extend(_a64_ldur(reg, 29, -off))
            return stype
        raise SyntaxError(f"Unexpected token {tok.type} at line {tok.line}:{tok.col}")

    def emit_store(id_tok):
        off, _ = ensure_sym(id_tok.val, stream_type[0])
        symbols[id_tok.val] = (off, stream_type[0])
        code.extend(_a64_stur(0, 29, -off))

    def emit_binop(op, val_tok):
        emit_load_reg(1, val_tok)
        if op == '+': code.extend(_a64_add_reg(0, 0, 1))
        elif op == '-': code.extend(_a64_sub_reg(0, 0, 1))
        elif op == '*': code.extend(_a64_mul_reg(0, 0, 1))
        elif op == '/': code.extend(_a64_sdiv_reg(0, 0, 1))
        elif op == '%':
            code.extend(_a64_sdiv_reg(3, 0, 1))
            code.extend(_a64_msub(0, 3, 1, 0))
        elif op == '/+': code.extend(_a64_udiv_reg(0, 0, 1))
        elif op == '%+':
            code.extend(_a64_udiv_reg(3, 0, 1))
            code.extend(_a64_msub(0, 3, 1, 0))
        elif op == '&': code.extend(_a64_and_reg(0, 0, 1))
        elif op == '||': code.extend(_a64_orr_reg(0, 0, 1))
        elif op == '^': code.extend(_a64_eor_reg(0, 0, 1))
        elif op == '<<': code.extend(_a64_lslv(0, 0, 1))
        elif op == '>>': code.extend(_a64_asrv(0, 0, 1))
        stream_type[0] = 'INT'

    def emit_sink():
        if stream_type[0] == 'STRING':
            # x0 = ptr, x2 = len -> write(1, x0, x2)
            code.extend(struct.pack('<I', 0xAA0003E1))  # mov x1, x0
            code.extend(_a64_movz(0, 1))                # fd = 1
            code.extend(_a64_movz(16, 4))               # SYS_write
            code.extend(_a64_svc(0x80))
            code.extend(struct.pack('<I', 0xAA0103E0))  # restore x0 = ptr
        else:
            needs_print_int[0] = True
            fixups.append((len(code), 'bl', 'print_int'))
            code.extend(struct.pack('<I', 0xD503201F))

    cond_a64 = {'==': 0, '!=': 1, '>=': 10, '<': 11, '>': 12, '<=': 13}
    pos = [0]

    def peek(o=0):
        idx = pos[0] + o
        return tokens[idx] if idx < len(tokens) else None

    def consume(exp=None):
        t = tokens[pos[0]]
        if exp and t.type != exp:
            raise SyntaxError(f"Expected {exp}, got {t.type} at {t.line}:{t.col}")
        pos[0] += 1
        return t

    def emit_seq(seq):
        i = 0
        while i < len(seq):
            tk = seq[i]
            if tk.type in ('|', 'NEWLINE'):
                i += 1; continue
            if tk.type in ('INT', 'STRING', 'IDENT'):
                stream_type[0] = emit_load_reg(0, tk); i += 1
            elif tk.type == '>':
                emit_store(seq[i + 1]); i += 2
            elif tk.type == '$':
                emit_sink(); i += 1
            elif tk.type == '!!':
                code.extend(_a64_movz(16, 1)); code.extend(_a64_svc(0x80)); i += 1
            elif tk.type == '->':
                fixups.append((len(code), 'bl', f'sub_{seq[i + 1].val}'))
                code.extend(struct.pack('<I', 0xD503201F)); i += 2
            elif tk.type in ('+', '-', '*', '/', '%', '/+', '%+', '&', '||', '^', '<<', '>>'):
                emit_binop(tk.type, seq[i + 1]); i += 2
            elif tk.type == '++':
                code.extend(_a64_add_imm(0, 0, 1)); i += 1
            elif tk.type == '--':
                code.extend(_a64_sub_imm(0, 0, 1)); i += 1
            elif tk.type == '~':
                code.extend(struct.pack('<I', 0xAA2003E0)); i += 1  # mvn x0, x0
            elif tk.type == '!':
                code.extend(struct.pack('<I', 0xF100001F))          # cmp x0, #0
                code.extend(struct.pack('<I', 0x9A9F17E0)); i += 1  # cset x0, eq
            elif tk.type == '$$':
                # Android ARM64 raw Linux syscall: x8=num (current x0), x0..x5=args, svc #0
                code.extend(struct.pack('<I', 0xAA0003E8))  # mov x8, x0
                i += 2  # skip $$ (
                s_args = []
                while i < len(seq) and seq[i].type != ')':
                    if seq[i].type != ',':
                        s_args.append(seq[i])
                    i += 1
                i += 1  # skip )
                for aidx, at in enumerate(s_args[:6]):
                    emit_load_reg(aidx, at)
                code.extend(_a64_svc(0))
                stream_type[0] = 'INT'
            else:
                i += 1

    def compile_block(stop_at_bracket=False):
        while pos[0] < len(tokens):
            t = peek()
            if not t or t.type == 'EOF':
                break
            if stop_at_bracket and t.type == ']':
                break
            if t.type in ('NEWLINE', '|'):
                consume(); continue
            if t.type == '::':
                consume('::')
                nm = consume('IDENT').val
                consume('[')
                lskip = gen_lbl('sub_skip')
                fixups.append((len(code), 'b', lskip))
                code.extend(struct.pack('<I', 0xD503201F))
                labels[f'sub_{nm}'] = len(code)
                code.extend(struct.pack('<I', 0xA9BF7BFD))  # stp x29, x30, [sp, #-16]!
                compile_block(stop_at_bracket=True)
                consume(']')
                code.extend(struct.pack('<I', 0xA8C17BFD))  # ldp x29, x30, [sp], #16
                code.extend(_a64_ret())
                labels[lskip] = len(code)
                continue
            if t.type == '->':
                consume('->')
                nm = consume('IDENT').val
                fixups.append((len(code), 'bl', f'sub_{nm}'))
                code.extend(struct.pack('<I', 0xD503201F))
                continue
            if t.type in ('INT', 'STRING', 'IDENT'):
                stream_type[0] = emit_load_reg(0, consume())
            elif t.type == '>':
                consume('>')
                emit_store(consume('IDENT'))
            elif t.type == '$':
                consume('$'); emit_sink()
            elif t.type == '!!':
                consume('!!'); code.extend(_a64_movz(16, 1)); code.extend(_a64_svc(0x80))
            elif t.type in ('+', '-', '*', '/', '%', '/+', '%+', '&', '||', '^', '<<', '>>'):
                op = consume().type
                emit_binop(op, consume())
            elif t.type == '++':
                consume(); code.extend(_a64_add_imm(0, 0, 1))
            elif t.type == '--':
                consume(); code.extend(_a64_sub_imm(0, 0, 1))
            elif t.type == '?':
                consume('?'); consume('[')
                while peek() and peek().type == 'NEWLINE': consume()
                cmp_t = consume()
                val_t = consume()
                consume(':')
                body = []
                dep = 0
                while peek():
                    c = consume()
                    if c.type == '[': dep += 1; body.append(c)
                    elif c.type == ']':
                        if dep == 0: break
                        dep -= 1; body.append(c)
                    else: body.append(c)
                pipes = [idx for idx, bt in enumerate(body) if bt.type == '|']
                sp = pipes[0] if pipes else len(body)
                t_arm, f_arm = body[:sp], body[sp + 1:]
                emit_load_reg(1, val_t)
                code.extend(_a64_cmp_reg(0, 1))
                lt = gen_lbl('br_t'); le = gen_lbl('br_e')
                fixups.append((len(code), ('bcond', cond_a64[cmp_t.val]), lt))
                code.extend(struct.pack('<I', 0xD503201F))
                emit_seq(f_arm)
                fixups.append((len(code), 'b', le))
                code.extend(struct.pack('<I', 0xD503201F))
                labels[lt] = len(code)
                emit_seq(t_arm)
                labels[le] = len(code)
            elif t.type == '@':
                consume('@'); consume('[')
                cmp_t = consume()
                val_t = consume()
                consume(':')
                lb = gen_lbl('lp_b'); lc = gen_lbl('lp_c')
                fixups.append((len(code), 'b', lc))
                code.extend(struct.pack('<I', 0xD503201F))
                labels[lb] = len(code)
                compile_block(stop_at_bracket=True)
                consume(']')
                labels[lc] = len(code)
                emit_load_reg(1, val_t)
                code.extend(_a64_cmp_reg(0, 1))
                fixups.append((len(code), ('bcond', cond_a64[cmp_t.val]), lb))
                code.extend(struct.pack('<I', 0xD503201F))
            else:
                consume()

    compile_block(stop_at_bracket=False)
    # Exit(0)
    code.extend(_a64_movz(0, 0))
    code.extend(_a64_movz(16, 1))
    code.extend(_a64_svc(0x80))
    code.extend(_a64_ret())

    if needs_print_int[0]:
        labels['print_int'] = len(code)
        # Preserve x0, x19..x22, lr; convert signed x0 to decimal on stack, write(1, ptr, len)
        code.extend(struct.pack('<I', 0xA9BF7BFD))  # stp x29, x30, [sp, #-16]!
        code.extend(struct.pack('<I', 0xF81F0FE0))  # str x0, [sp, #-16]!
        code.extend(_a64_sub_imm(31, 31, 64))       # sub sp, sp, #64
        code.extend(_a64_add_imm(9, 31, 63))        # x9 = end of buf
        code.extend(_a64_movz(10, 10))              # '\n' & divisor 10
        code.extend(struct.pack('<I', 0x3900012A))  # strb w10, [x9]
        code.extend(_a64_movz(11, 0))               # is_neg = 0
        code.extend(_a64_cmp_reg(0, 31))            # Wait: cmp x0, #0 -> 0xF100001F
        code[-4:] = struct.pack('<I', 0xF100001F)   # cmp x0, #0
        l_pos = gen_lbl('pi_pos'); l_loop = gen_lbl('pi_lp'); l_done = gen_lbl('pi_dn'); l_wr = gen_lbl('pi_wr')
        fixups.append((len(code), ('bcond', 10), l_pos))  # b.ge l_pos
        code.extend(struct.pack('<I', 0xD503201F))
        code.extend(struct.pack('<I', 0xCB0003E0))  # neg x0, x0
        code.extend(_a64_movz(11, 1))
        labels[l_pos] = len(code)
        code.extend(struct.pack('<I', 0xF100001F))  # cmp x0, #0
        fixups.append((len(code), ('bcond', 1), l_loop))  # b.ne l_loop
        code.extend(struct.pack('<I', 0xD503201F))
        code.extend(_a64_sub_imm(9, 9, 1))
        code.extend(_a64_movz(12, ord('0')))
        code.extend(struct.pack('<I', 0x3900012C))  # strb w12, [x9]
        fixups.append((len(code), 'b', l_wr))
        code.extend(struct.pack('<I', 0xD503201F))
        labels[l_loop] = len(code)
        code.extend(struct.pack('<I', 0xF100001F))  # cmp x0, #0
        fixups.append((len(code), ('bcond', 0), l_done))  # b.eq l_done
        code.extend(struct.pack('<I', 0xD503201F))
        code.extend(_a64_udiv_reg(12, 0, 10))       # x12 = x0 / 10
        code.extend(_a64_msub(13, 12, 10, 0))       # x13 = x0 % 10
        code.extend(_a64_add_imm(13, 13, ord('0')))
        code.extend(_a64_sub_imm(9, 9, 1))
        code.extend(struct.pack('<I', 0x3900012D))  # strb w13, [x9]
        code.extend(struct.pack('<I', 0xAA0C03E0))  # mov x0, x12
        fixups.append((len(code), 'b', l_loop))
        code.extend(struct.pack('<I', 0xD503201F))
        labels[l_done] = len(code)
        code.extend(struct.pack('<I', 0xF100017F))  # cmp x11, #0
        fixups.append((len(code), ('bcond', 0), l_wr))
        code.extend(struct.pack('<I', 0xD503201F))
        code.extend(_a64_sub_imm(9, 9, 1))
        code.extend(_a64_movz(12, ord('-')))
        code.extend(struct.pack('<I', 0x3900012C))
        labels[l_wr] = len(code)
        code.extend(_a64_add_imm(2, 31, 64))
        code.extend(_a64_sub_reg(2, 2, 9))          # x2 = len
        code.extend(struct.pack('<I', 0xAA0903E1))  # mov x1, x9
        code.extend(_a64_movz(0, 1))                # fd = 1
        code.extend(_a64_movz(16, 4))               # SYS_write
        code.extend(_a64_svc(0x80))
        code.extend(_a64_add_imm(31, 31, 64))
        code.extend(struct.pack('<I', 0xF84107E0))  # ldr x0, [sp], #16
        code.extend(struct.pack('<I', 0xA8C17BFD))  # ldp x29, x30, [sp], #16
        code.extend(_a64_ret())

    # Resolve AArch64 fixups (rodata placed immediately after 16-byte-aligned code)
    rodata_rel_base = _align_up(len(code), 16)
    for off, kind, target in fixups:
        if kind == 'adr_rodata':
            reg, roff = target
            rel = (rodata_rel_base + roff) - off
            code[off:off + 4] = _a64_adr(reg, rel)
        elif kind == 'b':
            rel = (labels[target] - off) // 4
            code[off:off + 4] = _a64_b(rel)
        elif kind == 'bl':
            rel = (labels[target] - off) // 4
            code[off:off + 4] = _a64_bl(rel)
        elif isinstance(kind, tuple) and kind[0] == 'bcond':
            rel = (labels[target] - off) // 4
            code[off:off + 4] = _a64_bcond(kind[1], rel)

    return bytes(code), bytes(rodata), rodata_rel_base, symbols


def _compile_darwin_x86_64_code(tokens):
    """General-purpose x86-64 code generator for macOS Intel (Mach-O 64-bit)."""
    code = bytearray()
    rodata = bytearray()
    labels = {}
    fixups = []
    symbols = {}
    lbl_id = [0]
    stream_type = ['INT']
    needs_print_int = [False]

    def gen_lbl(p='L'):
        lbl_id[0] += 1
        return f'{p}_{lbl_id[0]}'

    def ensure_sym(name, stype='INT'):
        if name not in symbols:
            symbols[name] = (8 * (len(symbols) + 1), stype)
        return symbols[name]

    def add_str(s):
        b = s.encode('utf-8')
        off = len(rodata)
        rodata.extend(b)
        return off, len(b)

    # Prologue: push rbp; mov rbp, rsp; sub rsp, 512
    code.extend(b'\x55\x48\x89\xe5\x48\x81\xec\x00\x02\x00\x00')

    def emit_load(reg_rax, tok):
        if tok.type == 'INT':
            v = tok.val
            if reg_rax:
                code.extend(b'\x48\xb8' + struct.pack('<q', v))
            else:
                code.extend(b'\x48\xbb' + struct.pack('<q', v))
            return 'INT'
        elif tok.type == 'STRING':
            off, slen = add_str(tok.val)
            # lea rax, [rip + rel32]; mov rdx, slen
            code.extend(b'\x48\x8d\x05')
            fixups.append((len(code), 'rodata_rel32', off))
            code.extend(b'\x00\x00\x00\x00')
            code.extend(b'\xba' + struct.pack('<I', slen))
            return 'STRING'
        elif tok.type == 'IDENT':
            if tok.val not in symbols:
                raise NameError(f"Undefined identifier '{tok.val}' at line {tok.line}:{tok.col}")
            off, stype = symbols[tok.val]
            opc = b'\x48\x8b\x85' if reg_rax else b'\x48\x8b\x9d'
            code.extend(opc + struct.pack('<i', -off))
            return stype
        raise SyntaxError(f"Unexpected token {tok.type} at line {tok.line}:{tok.col}")

    def emit_store(id_tok):
        off, _ = ensure_sym(id_tok.val, stream_type[0])
        symbols[id_tok.val] = (off, stream_type[0])
        code.extend(b'\x48\x89\x85' + struct.pack('<i', -off))

    def emit_binop(op, val_tok):
        emit_load(False, val_tok)
        if op == '+': code.extend(b'\x48\x01\xd8')
        elif op == '-': code.extend(b'\x48\x29\xd8')
        elif op == '*': code.extend(b'\x48\x0f\xaf\xc3')
        elif op == '/': code.extend(b'\x48\x99\x48\xf7\xfb')
        elif op == '%': code.extend(b'\x48\x99\x48\xf7\xfb\x48\x89\xd0')
        elif op == '/+': code.extend(b'\x48\x31\xd2\x48\xf7\xf3')
        elif op == '%+': code.extend(b'\x48\x31\xd2\x48\xf7\xf3\x48\x89\xd0')
        elif op == '&': code.extend(b'\x48\x21\xd8')
        elif op == '||': code.extend(b'\x48\x09\xd8')
        elif op == '^': code.extend(b'\x48\x31\xd8')
        elif op == '<<': code.extend(b'\x48\x89\xd9\x48\xd3\xe0')
        elif op == '>>': code.extend(b'\x48\x89\xd9\x48\xd3\xf8')
        stream_type[0] = 'INT'

    def emit_sink():
        if stream_type[0] == 'STRING':
            code.extend(b'\x50\x48\x89\xc6\xbf\x01\x00\x00\x00\xb8\x04\x00\x00\x02\x0f\x05\x58')
        else:
            needs_print_int[0] = True
            code.extend(b'\xe8')
            fixups.append((len(code), 'rel32', 'print_int'))
            code.extend(b'\x00\x00\x00\x00')

    cond_x64 = {'<': 0x8C, '<=': 0x8E, '>': 0x8F, '>=': 0x8D, '==': 0x84, '!=': 0x85}
    pos = [0]

    def peek(o=0):
        idx = pos[0] + o
        return tokens[idx] if idx < len(tokens) else None

    def consume(exp=None):
        t = tokens[pos[0]]
        if exp and t.type != exp:
            raise SyntaxError(f"Expected {exp}, got {t.type} at {t.line}:{t.col}")
        pos[0] += 1
        return t

    def emit_seq(seq):
        i = 0
        while i < len(seq):
            tk = seq[i]
            if tk.type in ('|', 'NEWLINE'):
                i += 1; continue
            if tk.type in ('INT', 'STRING', 'IDENT'):
                stream_type[0] = emit_load(True, tk); i += 1
            elif tk.type == '>':
                emit_store(seq[i + 1]); i += 2
            elif tk.type == '$':
                emit_sink(); i += 1
            elif tk.type == '!!':
                code.extend(b'\x48\x89\xc7\xb8\x01\x00\x00\x02\x0f\x05'); i += 1
            elif tk.type == '->':
                code.extend(b'\xe8'); fixups.append((len(code), 'rel32', f'sub_{seq[i + 1].val}')); code.extend(b'\x00\x00\x00\x00'); i += 2
            elif tk.type in ('+', '-', '*', '/', '%', '/+', '%+', '&', '||', '^', '<<', '>>'):
                emit_binop(tk.type, seq[i + 1]); i += 2
            elif tk.type == '++':
                code.extend(b'\x48\xff\xc0'); i += 1
            elif tk.type == '--':
                code.extend(b'\x48\xff\xc8'); i += 1
            else:
                i += 1

    def compile_block(stop_at_bracket=False):
        while pos[0] < len(tokens):
            t = peek()
            if not t or t.type == 'EOF': break
            if stop_at_bracket and t.type == ']': break
            if t.type in ('NEWLINE', '|'): consume(); continue
            if t.type == '::':
                consume('::'); nm = consume('IDENT').val; consume('[')
                lskip = gen_lbl('sub_skip')
                code.extend(b'\xe9'); fixups.append((len(code), 'rel32', lskip)); code.extend(b'\x00\x00\x00\x00')
                labels[f'sub_{nm}'] = len(code)
                compile_block(stop_at_bracket=True)
                consume(']')
                code.extend(b'\xc3')
                labels[lskip] = len(code)
                continue
            if t.type == '->':
                consume('->'); nm = consume('IDENT').val
                code.extend(b'\xe8'); fixups.append((len(code), 'rel32', f'sub_{nm}')); code.extend(b'\x00\x00\x00\x00')
                continue
            if t.type in ('INT', 'STRING', 'IDENT'):
                stream_type[0] = emit_load(True, consume())
            elif t.type == '>':
                consume('>'); emit_store(consume('IDENT'))
            elif t.type == '$':
                consume('$'); emit_sink()
            elif t.type == '!!':
                consume('!!'); code.extend(b'\x48\x89\xc7\xb8\x01\x00\x00\x02\x0f\x05')
            elif t.type in ('+', '-', '*', '/', '%', '/+', '%+', '&', '||', '^', '<<', '>>'):
                op = consume().type; emit_binop(op, consume())
            elif t.type == '++': consume(); code.extend(b'\x48\xff\xc0')
            elif t.type == '--': consume(); code.extend(b'\x48\xff\xc8')
            elif t.type == '?':
                consume('?'); consume('[')
                while peek() and peek().type == 'NEWLINE': consume()
                cmp_t = consume(); val_t = consume(); consume(':')
                body = []; dep = 0
                while peek():
                    c = consume()
                    if c.type == '[': dep += 1; body.append(c)
                    elif c.type == ']':
                        if dep == 0: break
                        dep -= 1; body.append(c)
                    else: body.append(c)
                pipes = [idx for idx, bt in enumerate(body) if bt.type == '|']
                sp = pipes[0] if pipes else len(body)
                t_arm, f_arm = body[:sp], body[sp + 1:]
                emit_load(False, val_t)
                code.extend(b'\x48\x39\xd8')
                lt = gen_lbl('br_t'); le = gen_lbl('br_e')
                code.extend(bytes([0x0F, cond_x64[cmp_t.val]])); fixups.append((len(code), 'rel32', lt)); code.extend(b'\x00\x00\x00\x00')
                emit_seq(f_arm)
                code.extend(b'\xe9'); fixups.append((len(code), 'rel32', le)); code.extend(b'\x00\x00\x00\x00')
                labels[lt] = len(code)
                emit_seq(t_arm)
                labels[le] = len(code)
            elif t.type == '@':
                consume('@'); consume('[')
                cmp_t = consume(); val_t = consume(); consume(':')
                lb = gen_lbl('lp_b'); lc = gen_lbl('lp_c')
                code.extend(b'\xe9'); fixups.append((len(code), 'rel32', lc)); code.extend(b'\x00\x00\x00\x00')
                labels[lb] = len(code)
                compile_block(stop_at_bracket=True)
                consume(']')
                labels[lc] = len(code)
                emit_load(False, val_t)
                code.extend(b'\x48\x39\xd8')
                code.extend(bytes([0x0F, cond_x64[cmp_t.val]])); fixups.append((len(code), 'rel32', lb)); code.extend(b'\x00\x00\x00\x00')
            else:
                consume()

    compile_block(stop_at_bracket=False)
    code.extend(b'\x31\xff\xb8\x01\x00\x00\x02\x0f\x05')  # exit(0)

    if needs_print_int[0]:
        labels['print_int'] = len(code)
        # Darwin x86-64 print_int (SYS_write = 0x2000004)
        code.extend(b'\x55\x48\x89\xe5\x50\x48\x83\xec\x40\xc6\x45\xf7\x0a\x48\x8d\x75\xf7\x41\xb8\x0a\x00\x00\x00')
        code.extend(b'\x48\x85\xc0\x75\x0b\x48\xff\xce\xc6\x06\x30\xe9\x37\x00\x00\x00')
        code.extend(b'\x41\xb9\x00\x00\x00\x00\x48\x85\xc0\x79\x09\x48\xf7\xd8\x41\xb9\x01\x00\x00\x00')
        code.extend(b'\x48\x85\xc0\x74\x12\x48\x31\xd2\x49\xf7\xf0\x80\xc2\x30\x48\xff\xce\x88\x16\xeb\xea')
        code.extend(b'\x45\x85\xc9\x74\x06\x48\xff\xce\xc6\x06\x2d')
        code.extend(b'\x48\x8d\x45\xf8\x48\x29\xf0\x48\x89\xc2\xb8\x04\x00\x00\x02\xbf\x01\x00\x00\x00\x0f\x05')
        code.extend(b'\x48\x83\xc4\x40\x58\x5d\xc3')

    rodata_rel_base = _align_up(len(code), 16)
    for off, kind, target in fixups:
        if kind == 'rel32':
            rel = labels[target] - (off + 4)
            struct.pack_into('<i', code, off, rel)
        elif kind == 'rodata_rel32':
            rel = (rodata_rel_base + target) - (off + 4)
            struct.pack_into('<i', code, off, rel)

    return bytes(code), bytes(rodata), rodata_rel_base, symbols


def compile_darwin_macho64(tokens, arch='arm64'):
    """
    General-purpose 64-bit Mach-O compiler backend for macOS (arm64 Apple Silicon & x86_64)
    with __PAGEZERO, page-aligned __TEXT (__text), __LINKEDIT, LC_MAIN, LC_LOAD_DYLIB
    (/usr/lib/libSystem.B.dylib), and an embedded SHA-256 ad-hoc LC_CODE_SIGNATURE.
    """
    if arch not in ('arm64', 'x86_64'):
        raise ValueError(f"Unsupported Darwin arch: {arch}")

    PAGE = 0x1000
    is_arm = (arch == 'arm64')
    cpu_type = 0x0100000C if is_arm else 0x01000007
    cpu_subtype = 0 if is_arm else 3

    if is_arm:
        code, rodata, rodata_rel_base, symbols = _compile_darwin_arm64_code(tokens)
    else:
        code, rodata, rodata_rel_base, symbols = _compile_darwin_x86_64_code(tokens)

    code_offset = 0x400
    payload = code.ljust(rodata_rel_base, b'\x00') + rodata
    text_seg_size = _align_up(code_offset + len(payload), PAGE)
    linkedit_offset = text_seg_size

    # Build load commands
    # 1. LC_SEGMENT_64 __PAGEZERO (72B)
    lc_pagezero = struct.pack('<II16sQQQQIIII',
        0x19, 72, b'__PAGEZERO', 0, 0x100000000, 0, 0, 0, 0, 0, 0)

    # 2. LC_SEGMENT_64 __TEXT (72B) + section_64 __text (80B) = 152B (R-X, no W!)
    lc_text_hdr = struct.pack('<II16sQQQQIIII',
        0x19, 152, b'__TEXT', 0x100000000, text_seg_size, 0, text_seg_size, 5, 5, 1, 0)
    sec_text = struct.pack('<16s16sQQIIIIIIII',
        b'__text', b'__TEXT', 0x100000000 + code_offset, len(code),
        code_offset, 2, 0, 0, 0x80000400, 0, 0, 0)
    lc_text = lc_text_hdr + sec_text

    # 3. LC_SEGMENT_64 __LINKEDIT (72B) - size patched after signature generation
    # 4. LC_MAIN (24B)
    lc_main = struct.pack('<IIQQ', 0x80000028, 24, code_offset, 0)
    # 5. LC_LOAD_DYLIB /usr/lib/libSystem.B.dylib
    dylib_path = b'/usr/lib/libSystem.B.dylib\x00'
    dylib_cmdsize = _align_up(24 + len(dylib_path), 8)
    lc_dylib = struct.pack('<IIIIII', 0x0C, dylib_cmdsize, 24, 0, 0x051F0000, 0x00010000) + dylib_path.ljust(dylib_cmdsize - 24, b'\x00')
    # 6. LC_CODE_SIGNATURE (16B)
    ncmds = 6

    def _assemble(sig_bytes):
        linkedit_size = _align_up(len(sig_bytes), PAGE)
        lc_linkedit = struct.pack('<II16sQQQQIIII',
            0x19, 72, b'__LINKEDIT', 0x100000000 + text_seg_size, linkedit_size,
            linkedit_offset, len(sig_bytes), 1, 1, 0, 0)
        lc_codesig = struct.pack('<IIII', 0x1D, 16, linkedit_offset, len(sig_bytes))
        all_cmds = lc_pagezero + lc_text + lc_linkedit + lc_main + lc_dylib + lc_codesig
        hdr = struct.pack('<IIIIIIII',
            0xFEEDFACF, cpu_type, cpu_subtype, 2, ncmds, len(all_cmds), 0x00200085, 0)
        prefix = (hdr + all_cmds).ljust(code_offset, b'\x00')
        prefix = (prefix + payload).ljust(text_seg_size, b'\x00')
        return prefix, prefix + sig_bytes

    dummy_prefix, _ = _assemble(b'')
    real_sig = _build_macho_adhoc_signature(dummy_prefix, 'axil.out')
    final_prefix, macho_bytes = _assemble(real_sig)
    real_sig = _build_macho_adhoc_signature(final_prefix, 'axil.out')
    _, macho_bytes = _assemble(real_sig)

    meta = {
        'target': f'darwin-{arch}',
        'symbols': symbols,
        'code_size': len(code),
        'rodata_size': len(rodata),
        'sig_size': len(real_sig),
        'size': len(macho_bytes),
    }
    return macho_bytes, meta


# =============================================================================
# Stage 2: Target Capability Registry & Independent Binary Format Validators
# =============================================================================

def validate_elf64(data, require_wx=False):
    """Independently validates an ELF64 executable binary."""
    if len(data) < 64 or data[:4] != b'\x7fELF':
        raise ValueError("Invalid ELF64 magic")
    if data[4] != 2 or data[5] != 1:
        raise ValueError("Not 64-bit little-endian ELF")
    e_type, e_machine = struct.unpack_from('<HH', data, 16)
    if e_type != 2 or e_machine != 0x3E:
        raise ValueError(f"Expected ET_EXEC/EM_X86_64, got type={e_type} machine={e_machine}")
    e_entry, e_phoff = struct.unpack_from('<QQ', data, 24)
    e_phentsize, e_phnum = struct.unpack_from('<HH', data, 54)
    if e_phnum < 1 or e_phoff + e_phnum * e_phentsize > len(data):
        raise ValueError("Invalid ELF64 program header table bounds")
    segments = []
    for i in range(e_phnum):
        p_type, p_flags, p_off, p_vaddr, _, p_filesz, p_memsz, _ = struct.unpack_from(
            '<IIQQQQQQ', data, e_phoff + i * e_phentsize
        )
        if p_type == 1:  # PT_LOAD
            if p_off + p_filesz > len(data):
                raise ValueError(f"PT_LOAD[{i}] exceeds file size")
            if require_wx and (p_flags & 2) and (p_flags & 1):
                raise ValueError(f"W^X violation: PT_LOAD[{i}] has RWX flags (0x{p_flags:x})")
            segments.append({'vaddr': p_vaddr, 'filesz': p_filesz, 'memsz': p_memsz, 'flags': p_flags})
    return {'format': 'ELF64', 'entry': e_entry, 'segments': segments}


def validate_pe32plus(data):
    """Independently validates a Windows PE32+ executable binary."""
    if len(data) < 256 or data[:2] != b'MZ':
        raise ValueError("Invalid DOS MZ header")
    pe_off = struct.unpack_from('<I', data, 60)[0]
    if pe_off + 24 > len(data) or data[pe_off:pe_off + 4] != b'PE\x00\x00':
        raise ValueError("Invalid PE signature")
    machine, nsec = struct.unpack_from('<HH', data, pe_off + 4)
    if machine != 0x8664:
        raise ValueError(f"Expected AMD64 (0x8664), got 0x{machine:x}")
    opt_magic = struct.unpack_from('<H', data, pe_off + 24)[0]
    if opt_magic != 0x20B:
        raise ValueError(f"Expected PE32+ optional header (0x20B), got 0x{opt_magic:x}")
    entry_rva = struct.unpack_from('<I', data, pe_off + 40)[0]
    return {'format': 'PE32+', 'sections': nsec, 'entry_rva': entry_rva}


def validate_macho64(data, expected_arch=None):
    """Independently validates a macOS Mach-O 64-bit binary & its SHA-256 CodeDirectory."""
    if len(data) < 0x1000:
        raise ValueError("Mach-O binary smaller than 1 page")
    magic, cpu, _, filetype, ncmds, sizeofcmds, _ = struct.unpack_from('<IIIIIII', data, 0)
    if magic != 0xFEEDFACF or filetype != 2:
        raise ValueError(f"Invalid Mach-O 64-bit header: magic=0x{magic:x} type={filetype}")
    arch = 'arm64' if cpu == 0x0100000C else ('x86_64' if cpu == 0x01000007 else f'0x{cpu:x}')
    if expected_arch and arch != expected_arch:
        raise ValueError(f"Expected arch {expected_arch}, got {arch}")
    off = 32
    found_cmds = set()
    sig_off = sig_size = 0
    for _ in range(ncmds):
        cmd, cmdsize = struct.unpack_from('<II', data, off)
        found_cmds.add(cmd)
        if cmd == 0x1D:
            sig_off, sig_size = struct.unpack_from('<II', data, off + 8)
        off += cmdsize
    for req in (0x19, 0x80000028, 0x0C, 0x1D):
        if req not in found_cmds:
            raise ValueError(f"Missing required Mach-O load command 0x{req:x}")
    # Verify embedded SuperBlob + SHA-256 CodeDirectory page hashes
    sb_magic, sb_len = struct.unpack_from('>II', data, sig_off)
    if sb_magic != 0xFADE0CC0 or sb_len != sig_size:
        raise ValueError("Invalid Mach-O LC_CODE_SIGNATURE SuperBlob")
    cd_rel = struct.unpack_from('>I', data, sig_off + 16)[0]
    cd_off = sig_off + cd_rel
    cd_magic, _, _, _, hash_off, _, _, n_code_slots, code_limit = struct.unpack_from('>IIIIIIIII', data, cd_off)
    if cd_magic != 0xFADE0C02 or code_limit != sig_off:
        raise ValueError("Invalid Mach-O CodeDirectory")
    for p in range(n_code_slots):
        expected_h = hashlib.sha256(data[p * 0x1000:min((p + 1) * 0x1000, code_limit)]).digest()
        stored_h = data[cd_off + hash_off + p * 32:cd_off + hash_off + (p + 1) * 32]
        if expected_h != stored_h:
            raise ValueError(f"Mach-O CodeDirectory SHA-256 mismatch on page {p}")
    return {'format': 'Mach-O64', 'arch': arch, 'pages_signed': n_code_slots}


def validate_wasm32(data):
    """Independently validates a WebAssembly binary module."""
    if len(data) < 8 or data[:4] != b'\x00asm' or data[4:8] != b'\x01\x00\x00\x00':
        raise ValueError("Invalid WASM magic or version")
    pos = 8
    sections = []
    while pos < len(data):
        sec_id = data[pos]; pos += 1
        # Decode unsigned LEB128 section size
        sec_len = 0; shift = 0
        while True:
            b = data[pos]; pos += 1
            sec_len |= (b & 0x7F) << shift
            if not (b & 0x80):
                break
            shift += 7
        if pos + sec_len > len(data):
            raise ValueError(f"WASM section {sec_id} truncated")
        sections.append(sec_id)
        pos += sec_len
    return {'format': 'WASM32', 'sections': sections}


TARGET_REGISTRY = {
    'linux-x86_64': {
        'format': 'ELF64', 'arch': 'x86_64', 'os': 'linux', 'general_purpose': True,
        'validator': validate_elf64,
    },
    'windows-x86_64-native': {
        'format': 'PE32+', 'arch': 'x86_64', 'os': 'windows', 'general_purpose': True,
        'validator': validate_pe32plus,
    },
    'windows-x86_64-dll': {
        'format': 'PE32+ DLL', 'arch': 'x86_64', 'os': 'windows', 'general_purpose': True,
        'validator': validate_pe32plus,
    },
    'windows-x86_64': {
        'format': 'PE32+', 'arch': 'x86_64', 'os': 'windows', 'general_purpose': True,
        'validator': validate_pe32plus,
    },
    'darwin-arm64': {
        'format': 'Mach-O64', 'arch': 'arm64', 'os': 'macos', 'general_purpose': True,
        'validator': lambda d: validate_macho64(d, 'arm64'),
    },
    'darwin-x86_64': {
        'format': 'Mach-O64', 'arch': 'x86_64', 'os': 'macos', 'general_purpose': True,
        'validator': lambda d: validate_macho64(d, 'x86_64'),
    },
    'wasm32': {
        'format': 'WASM32', 'arch': 'wasm32', 'os': 'wasi', 'general_purpose': True,
        'validator': validate_wasm32,
    },
    'android-arm64-so': {
        'format': 'ELF64 ET_DYN (.so)', 'arch': 'arm64', 'os': 'android', 'general_purpose': True,
        'validator': lambda d: validate_android_elf_so(d, arch='arm64'),
    },
    'android-x86_64-so': {
        'format': 'ELF64 ET_DYN (.so)', 'arch': 'x86_64', 'os': 'android', 'general_purpose': True,
        'validator': lambda d: validate_android_elf_so(d, arch='x86_64'),
    },
    'android-arm64': {
        'format': 'ELF64 PIE', 'arch': 'arm64', 'os': 'android', 'general_purpose': True,
        'validator': lambda d: validate_android_elf_so(d, arch='arm64', is_pie_exe=True),
    },
    'android-dex': {
        'format': 'Dalvik DEX (035)', 'arch': 'dalvik', 'os': 'android', 'general_purpose': True,
        'validator': lambda d: validate_dex(d),
    },
}


# =============================================================================
# Full-Featured Windows PE32+ Native Compiler Builder (for axilc.exe)
# Wraps full Axil x86-64 machine code + 2 MB .bss arena (0x500000..0x6FFFFF)
# with a zero-dependency Win32 kernel32.dll syscall & argv shim.
# =============================================================================

WIN32_SHIM_IMPORTS = (
    'GetStdHandle',
    'WriteFile',
    'ReadFile',
    'CreateFileA',
    'CloseHandle',
    'ExitProcess',
    'GetCommandLineW',
    'WideCharToMultiByte',
    'CreateThread',
    'WaitForSingleObject',
    'LoadLibraryA',
    'GetProcAddress',
)


def emit_win32_runtime_helpers(asm, iat_rva_map, base_vaddr=0x400000):
    """
    Emits `_win_init_args` and `_win_syscall` directly into `asm` (Assembler).
    Uses RIP-relative indirect calls (`FF 15 rel32`) to the PE32+ IAT at RVA 0x20000.
    """
    def call_iat(name):
        target_va = base_vaddr + iat_rva_map[name]
        asm.log(f"call [{name}]")
        asm.code.extend(b'\xFF\x15')
        asm.fixups.append((len(asm.code), ('abs_va', target_va), 4))
        asm.code.extend(b'\x00\x00\x00\x00')

    # ------------------------------------------------------------------
    # _win_init_args:
    #   Calls GetCommandLineW() -> WideCharToMultiByte(CP_UTF8) into 0x69E000,
    #   splits UTF-8 argv[0..3] into 0x69F000 (handling double-quoted paths):
    #     r12 = argc, r13 = argv[1], r14 = argv[2], r15 = argv[3]
    # ------------------------------------------------------------------
    asm.label('_win_init_args')
    asm.emit(b'\x55\x48\x89\xE5\x48\x83\xE4\xF0\x48\x83\xEC\x40', 'push rbp; mov rbp, rsp; and rsp, -16; sub rsp, 0x40')
    call_iat('GetCommandLineW')
    # WideCharToMultiByte(CP_UTF8=65001, 0, lpWideCharStr=rax, -1, 0x69E000, 4096, NULL, NULL)
    asm.emit(b'\xB9\xE9\xFD\x00\x00', 'mov ecx, 65001 ; CP_UTF8')
    asm.emit(b'\x31\xD2', 'xor edx, edx ; dwFlags = 0')
    asm.emit(b'\x49\x89\xC0', 'mov r8, rax ; lpWideCharStr')
    asm.emit(b'\x41\xB9\xFF\xFF\xFF\xFF', 'mov r9d, -1 ; cchWideChar = -1')
    asm.emit(b'\x48\xC7\x44\x24\x20\x00\xE0\x69\x00', 'mov qword [rsp+0x20], 0x69E000 ; UTF-8 buf')
    asm.emit(b'\x48\xC7\x44\x24\x28\xFF\x0F\x00\x00', 'mov qword [rsp+0x28], 4095 ; cbMultiByte (guarantees NUL)')
    asm.emit(b'\x48\xC7\x44\x24\x30\x00\x00\x00\x00', 'mov qword [rsp+0x30], 0 ; lpDefaultChar')
    asm.emit(b'\x48\xC7\x44\x24\x38\x00\x00\x00\x00', 'mov qword [rsp+0x38], 0 ; lpUsedDefaultChar')
    call_iat('WideCharToMultiByte')
    # rsi = UTF-8 cmdline (0x69E000), rdi = dst (0x69F000), rbx = argv_slots (0x69FE00)
    asm.emit(b'\xBE\x00\xE0\x69\x00', 'mov esi, 0x69E000')
    asm.emit(b'\xBF\x00\xF0\x69\x00', 'mov edi, 0x69F000')
    asm.emit(b'\xBB\x00\xFE\x69\x00', 'mov ebx, 0x69FE00')
    asm.emit(b'\x4D\x31\xE4', 'xor r12, r12 ; argc = 0')
    asm.emit(b'\x4D\x31\xED', 'xor r13, r13')
    asm.emit(b'\x4D\x31\xF6', 'xor r14, r14')
    asm.emit(b'\x4D\x31\xFF', 'xor r15, r15')

    asm.label('_wia_skip_ws')
    asm.emit(b'\x0F\xB6\x06', 'movzx eax, byte [rsi]')
    asm.emit(b'\x84\xC0', 'test al, al')
    asm.j_cond(0x84, '_wia_done', 'jz')
    asm.emit(b'\x3C\x20', "cmp al, ' '")
    asm.j_cond(0x84, '_wia_ws_inc', 'je')
    asm.emit(b'\x3C\x09', "cmp al, '\\t'")
    asm.j_cond(0x85, '_wia_tok_start', 'jne')
    asm.label('_wia_ws_inc')
    asm.emit(b'\x48\xFF\xC6', 'inc rsi')
    asm.jmp('_wia_skip_ws')

    asm.label('_wia_tok_start')
    # Store token ptr (rdi) into argv_slots[r12] if r12 < 8
    asm.emit(b'\x49\x83\xFC\x08', 'cmp r12, 8')
    asm.j_cond(0x8D, '_wia_no_slot', 'jge')
    asm.emit(b'\x4A\x89\x3C\xE3', 'mov [rbx + r12*8], rdi')
    asm.label('_wia_no_slot')
    asm.emit(b'\x49\xFF\xC4', 'inc r12')
    # Check if quoted token
    asm.emit(b'\x3C\x22', 'cmp al, 0x22')
    asm.j_cond(0x85, '_wia_unquoted', 'jne')
    asm.emit(b'\x48\xFF\xC6', 'inc rsi ; skip opening quote')
    asm.label('_wia_q_loop')
    asm.emit(b'\x0F\xB6\x06', 'movzx eax, byte [rsi]')
    asm.emit(b'\x84\xC0', 'test al, al')
    asm.j_cond(0x84, '_wia_tok_end', 'jz')
    asm.emit(b'\x3C\x22', 'cmp al, 0x22')
    asm.j_cond(0x84, '_wia_q_close', 'je')
    asm.emit(b'\x88\x07\x48\xFF\xC7\x48\xFF\xC6', 'mov [rdi], al; inc rdi; inc rsi')
    asm.jmp('_wia_q_loop')
    asm.label('_wia_q_close')
    asm.emit(b'\x48\xFF\xC6', 'inc rsi ; skip closing quote')
    asm.jmp('_wia_tok_end')

    asm.label('_wia_unquoted')
    asm.emit(b'\x0F\xB6\x06', 'movzx eax, byte [rsi]')
    asm.emit(b'\x84\xC0', 'test al, al')
    asm.j_cond(0x84, '_wia_tok_end', 'jz')
    asm.emit(b'\x3C\x20', "cmp al, ' '")
    asm.j_cond(0x84, '_wia_tok_end', 'je')
    asm.emit(b'\x3C\x09', "cmp al, '\\t'")
    asm.j_cond(0x84, '_wia_tok_end', 'je')
    asm.emit(b'\x88\x07\x48\xFF\xC7\x48\xFF\xC6', 'mov [rdi], al; inc rdi; inc rsi')
    asm.jmp('_wia_unquoted')

    asm.label('_wia_tok_end')
    asm.emit(b'\xC6\x07\x00\x48\xFF\xC7', 'mov byte [rdi], 0; inc rdi')
    asm.jmp('_wia_skip_ws')

    asm.label('_wia_done')
    asm.emit(b'\x49\x83\xFC\x01', 'cmp r12, 1')
    asm.j_cond(0x8E, '_wia_ret', 'jle')
    asm.emit(b'\x4C\x8B\x6B\x08', 'mov r13, [rbx + 8]')
    asm.emit(b'\x49\x83\xFC\x02', 'cmp r12, 2')
    asm.j_cond(0x8E, '_wia_ret', 'jle')
    asm.emit(b'\x4C\x8B\x73\x10', 'mov r14, [rbx + 16]')
    asm.emit(b'\x49\x83\xFC\x03', 'cmp r12, 3')
    asm.j_cond(0x8E, '_wia_ret', 'jle')
    asm.emit(b'\x4C\x8B\x7B\x18', 'mov r15, [rbx + 24]')
    asm.label('_wia_ret')
    asm.emit(b'\x48\x89\xEC\x5D\xC3', 'mov rsp, rbp; pop rbp; ret')

    # ------------------------------------------------------------------
    # _win_syscall:
    #   Linux x86-64 syscall shim:
    #     rax=num, rdi=a1, rsi=a2, rdx=a3, r10=a4
    #   Preserves rbx, rbp, rdi, rsi, rdx, r8, r9, r10, r12..r15.
    #   Supports: 0=read, 1=write, 3=close, 60=exit, 257=openat.
    # ------------------------------------------------------------------
    asm.label('_win_syscall')
    asm.emit(b'\x53\x55\x56\x57\x52\x41\x50\x41\x51\x41\x52', 'push rbx,rbp,rsi,rdi,rdx,r8,r9,r10')
    asm.emit(b'\x48\x89\xE5\x48\x83\xE4\xF0\x48\x83\xEC\x60', 'mov rbp, rsp; and rsp, -16; sub rsp, 0x60')
    # Save original Linux args into [rsp+0x38..0x58]
    # [rsp+0x38] = rdi (a1), [rsp+0x40] = rsi (a2), [rsp+0x48] = rdx (a3), [rsp+0x50] = r10 (a4), [rsp+0x58] = r8 (a5)
    asm.emit(b'\x48\x89\x7C\x24\x38', 'mov [rsp+0x38], rdi')
    asm.emit(b'\x48\x89\x74\x24\x40', 'mov [rsp+0x40], rsi')
    asm.emit(b'\x48\x89\x54\x24\x48', 'mov [rsp+0x48], rdx')
    asm.emit(b'\x4C\x89\x54\x24\x50', 'mov [rsp+0x50], r10')
    asm.emit(b'\x4C\x89\x44\x24\x58', 'mov [rsp+0x58], r8')

    asm.emit(b'\x48\x83\xF8\x00', 'cmp rax, 0 ; sys_read')
    asm.j_cond(0x84, '_ws_read', 'je')
    asm.emit(b'\x48\x83\xF8\x01', 'cmp rax, 1 ; sys_write')
    asm.j_cond(0x84, '_ws_write', 'je')
    asm.emit(b'\x48\x83\xF8\x03', 'cmp rax, 3 ; sys_close')
    asm.j_cond(0x84, '_ws_close', 'je')
    asm.emit(b'\x48\x83\xF8\x38', 'cmp rax, 56 ; sys_clone / CreateThread')
    asm.j_cond(0x84, '_ws_thread_spawn', 'je')
    asm.emit(b'\x48\x83\xF8\x3D', 'cmp rax, 61 ; sys_wait4 / WaitForSingleObject')
    asm.j_cond(0x84, '_ws_thread_join', 'je')
    asm.emit(b'\x48\x83\xF8\x3C', 'cmp rax, 60 ; sys_exit')
    asm.j_cond(0x84, '_ws_exit', 'je')
    asm.emit(b'\x48\x3D\x01\x01\x00\x00', 'cmp rax, 257 ; sys_openat')
    asm.j_cond(0x84, '_ws_openat', 'je')
    asm.emit(b'\x48\x3D\x2C\x01\x00\x00', 'cmp rax, 300 ; ffi_open (LoadLibraryA)')
    asm.j_cond(0x84, '_ws_ffi_open', 'je')
    asm.emit(b'\x48\x3D\x2D\x01\x00\x00', 'cmp rax, 301 ; ffi_sym (GetProcAddress)')
    asm.j_cond(0x84, '_ws_ffi_sym', 'je')
    asm.emit(b'\x48\x3D\x2E\x01\x00\x00', 'cmp rax, 302 ; ffi_call (extern C ABI)')
    asm.j_cond(0x84, '_ws_ffi_call', 'je')
    asm.emit(b'\x48\xC7\xC0\xDA\xFF\xFF\xFF', 'mov rax, -38 ; ENOSYS')
    asm.jmp('_ws_ret')

    # sys_exit(rdi)
    asm.label('_ws_exit')
    asm.emit(b'\x48\x8B\x4C\x24\x38', 'mov rcx, [rsp+0x38]')
    call_iat('ExitProcess')

    # sys_close(rdi)
    asm.label('_ws_close')
    asm.emit(b'\x48\x8B\x4C\x24\x38', 'mov rcx, [rsp+0x38]')
    call_iat('CloseHandle')
    asm.emit(b'\x31\xC0', 'xor eax, eax')
    asm.jmp('_ws_ret')

    # sys_clone / CreateThread(fn_ptr=rdi, arg_val=rsi) -> HANDLE in rax
    asm.label('_ws_thread_spawn')
    asm.emit(b'\x31\xC9', 'xor ecx, ecx ; lpThreadAttributes = NULL')
    asm.emit(b'\x31\xD2', 'xor edx, edx ; dwStackSize = 0')
    asm.emit(b'\x4C\x8B\x44\x24\x38', 'mov r8, [rsp+0x38] ; lpStartAddress')
    asm.emit(b'\x4C\x8B\x4C\x24\x40', 'mov r9, [rsp+0x40] ; lpParameter')
    asm.emit(b'\x48\xC7\x44\x24\x20\x00\x00\x00\x00', 'mov qword [rsp+0x20], 0 ; flags = 0')
    asm.emit(b'\x48\xC7\x44\x24\x28\x00\x00\x00\x00', 'mov qword [rsp+0x28], 0 ; lpThreadId = NULL')
    call_iat('CreateThread')
    asm.jmp('_ws_ret')

    # sys_wait4 / thread join(handle=rdi) -> WaitForSingleObject(h, INFINITE); CloseHandle(h)
    asm.label('_ws_thread_join')
    asm.emit(b'\x48\x8B\x4C\x24\x38', 'mov rcx, [rsp+0x38] ; hHandle')
    asm.emit(b'\xBA\xFF\xFF\xFF\xFF', 'mov edx, 0xFFFFFFFF ; INFINITE')
    call_iat('WaitForSingleObject')
    asm.emit(b'\x48\x8B\x4C\x24\x38', 'mov rcx, [rsp+0x38] ; hHandle')
    call_iat('CloseHandle')
    asm.emit(b'\x31\xC0', 'xor eax, eax')
    asm.jmp('_ws_ret')

    # ffi_open(dll_cstr=rdi) -> HMODULE in rax
    asm.label('_ws_ffi_open')
    asm.emit(b'\x48\x8B\x4C\x24\x38', 'mov rcx, [rsp+0x38] ; lpLibFileName')
    call_iat('LoadLibraryA')
    asm.jmp('_ws_ret')

    # ffi_sym(hModule=rdi, sym_cstr=rsi) -> FARPROC in rax
    asm.label('_ws_ffi_sym')
    asm.emit(b'\x48\x8B\x4C\x24\x38', 'mov rcx, [rsp+0x38] ; hModule')
    asm.emit(b'\x48\x8B\x54\x24\x40', 'mov rdx, [rsp+0x40] ; lpProcName')
    call_iat('GetProcAddress')
    asm.jmp('_ws_ret')

    # ffi_call(fn_ptr=rdi, a1=rsi, a2=rdx, a3=r10, a4=r8) -> Win64 C ABI call -> ret in rax
    asm.label('_ws_ffi_call')
    asm.emit(b'\x48\x8B\x44\x24\x38', 'mov rax, [rsp+0x38] ; fn_ptr')
    asm.emit(b'\x48\x8B\x4C\x24\x40', 'mov rcx, [rsp+0x40] ; arg1')
    asm.emit(b'\x48\x8B\x54\x24\x48', 'mov rdx, [rsp+0x48] ; arg2')
    asm.emit(b'\x4C\x8B\x44\x24\x50', 'mov r8,  [rsp+0x50] ; arg3')
    asm.emit(b'\x4C\x8B\x4C\x24\x58', 'mov r9,  [rsp+0x58] ; arg4')
    asm.emit(b'\xFF\xD0', 'call rax ; extern "C" call')
    asm.jmp('_ws_ret')

    # sys_read(fd=rdi, buf=rsi, count=rdx)
    asm.label('_ws_read')
    asm.emit(b'\xC7\x44\x24\x30\x00\x00\x00\x00', 'mov dword [rsp+0x30], 0')
    asm.emit(b'\x48\x8B\x4C\x24\x38', 'mov rcx, [rsp+0x38] ; hFile')
    asm.emit(b'\x48\x8B\x54\x24\x40', 'mov rdx, [rsp+0x40] ; lpBuffer')
    asm.emit(b'\x44\x8B\x44\x24\x48', 'mov r8d, [rsp+0x48] ; nBytes')
    asm.emit(b'\x4C\x8D\x4C\x24\x30', 'lea r9, [rsp+0x30]  ; &nRead')
    asm.emit(b'\x48\xC7\x44\x24\x20\x00\x00\x00\x00', 'mov qword [rsp+0x20], 0')
    call_iat('ReadFile')
    asm.emit(b'\x8B\x44\x24\x30', 'mov eax, [rsp+0x30]')
    asm.jmp('_ws_ret')

    # sys_write(fd=rdi, buf=rsi, count=rdx)
    asm.label('_ws_write')
    asm.emit(b'\x48\x8B\x4C\x24\x38', 'mov rcx, [rsp+0x38]')
    asm.emit(b'\x48\x83\xF9\x01', 'cmp rcx, 1')
    asm.j_cond(0x85, '_ws_w_chk2', 'jne')
    asm.emit(b'\xB9\xF5\xFF\xFF\xFF', 'mov ecx, -11 ; STD_OUTPUT_HANDLE')
    call_iat('GetStdHandle')
    asm.emit(b'\x48\x89\xC1', 'mov rcx, rax')
    asm.jmp('_ws_w_go')
    asm.label('_ws_w_chk2')
    asm.emit(b'\x48\x83\xF9\x02', 'cmp rcx, 2')
    asm.j_cond(0x85, '_ws_w_go', 'jne')
    asm.emit(b'\xB9\xF4\xFF\xFF\xFF', 'mov ecx, -12 ; STD_ERROR_HANDLE')
    call_iat('GetStdHandle')
    asm.emit(b'\x48\x89\xC1', 'mov rcx, rax')
    asm.label('_ws_w_go')
    asm.emit(b'\xC7\x44\x24\x30\x00\x00\x00\x00', 'mov dword [rsp+0x30], 0')
    asm.emit(b'\x48\x8B\x54\x24\x40', 'mov rdx, [rsp+0x40] ; lpBuffer')
    asm.emit(b'\x44\x8B\x44\x24\x48', 'mov r8d, [rsp+0x48] ; nBytes')
    asm.emit(b'\x4C\x8D\x4C\x24\x30', 'lea r9, [rsp+0x30]  ; &nWritten')
    asm.emit(b'\x48\xC7\x44\x24\x20\x00\x00\x00\x00', 'mov qword [rsp+0x20], 0')
    call_iat('WriteFile')
    asm.emit(b'\x8B\x44\x24\x30', 'mov eax, [rsp+0x30]')
    asm.jmp('_ws_ret')

    # sys_openat(dirfd=rdi, path=rsi, flags=rdx, mode=r10)
    asm.label('_ws_openat')
    asm.emit(b'\x48\x8B\x4C\x24\x40', 'mov rcx, [rsp+0x40] ; lpFileName')
    asm.emit(b'\x8B\x44\x24\x48', 'mov eax, [rsp+0x48] ; flags')
    asm.emit(b'\x83\xE0\x03', 'and eax, 3')
    asm.j_cond(0x85, '_ws_open_w', 'jnz')
    # Read-only: GENERIC_READ=0x80000000, SHARE_READ=1, OPEN_EXISTING=3
    asm.emit(b'\xBA\x00\x00\x00\x80', 'mov edx, 0x80000000')
    asm.emit(b'\x41\xB8\x01\x00\x00\x00', 'mov r8d, 1')
    asm.emit(b'\x45\x31\xC9', 'xor r9d, r9d')
    asm.emit(b'\x48\xC7\x44\x24\x20\x03\x00\x00\x00', 'mov qword [rsp+0x20], 3 ; OPEN_EXISTING')
    asm.jmp('_ws_open_call')
    asm.label('_ws_open_w')
    # Write/create: GENERIC_WRITE=0x40000000, SHARE=0, CREATE_ALWAYS=2
    asm.emit(b'\xBA\x00\x00\x00\x40', 'mov edx, 0x40000000')
    asm.emit(b'\x45\x31\xC0', 'xor r8d, r8d')
    asm.emit(b'\x45\x31\xC9', 'xor r9d, r9d')
    asm.emit(b'\x48\xC7\x44\x24\x20\x02\x00\x00\x00', 'mov qword [rsp+0x20], 2 ; CREATE_ALWAYS')
    asm.label('_ws_open_call')
    asm.emit(b'\x48\xC7\x44\x24\x28\x80\x00\x00\x00', 'mov qword [rsp+0x28], 0x80 ; FILE_ATTRIBUTE_NORMAL')
    asm.emit(b'\x48\xC7\x44\x24\x30\x00\x00\x00\x00', 'mov qword [rsp+0x30], 0')
    call_iat('CreateFileA')
    asm.emit(b'\x48\x83\xF8\xFF', 'cmp rax, -1 ; INVALID_HANDLE_VALUE')
    asm.j_cond(0x85, '_ws_ret', 'jne')
    asm.emit(b'\x48\xC7\xC0\xFE\xFF\xFF\xFF', 'mov rax, -2 ; ENOENT')

    asm.label('_ws_ret')
    asm.emit(b'\x48\x89\xEC', 'mov rsp, rbp')
    asm.emit(b'\x41\x5A\x41\x59\x41\x58\x5A\x5F\x5E\x5D\x5B\xC3', 'pop r10,r9,r8,rdx,rdi,rsi,rbp,rbx; ret')


def build_win32_pe_image(code_bytes, rodata_bytes):
    """
    Packs full Axil x86-64 code+rodata into a fixed-base (0x400000) Windows PE32+
    executable with contiguous virtual layout:
      .text  RVA 0x001000 (VA 0x401000), VSize 0x01F000
      .rdata RVA 0x020000 (VA 0x420000), VSize 0x0E0000 (kernel32.dll IAT)
      .bss   RVA 0x100000 (VA 0x500000), VSize 0x200000 (0B on disk, 2 MB RAM!)
    """
    IMAGE_BASE = 0x400000
    TEXT_RVA = 0x1000
    TEXT_VSIZE = 0x1F000
    RDATA_RVA = 0x20000
    RDATA_VSIZE = 0xE0000
    BSS_RVA = 0x100000
    BSS_VSIZE = 0x200000
    FILE_ALIGN = 0x200
    SECT_ALIGN = 0x1000

    n_imp = len(WIN32_SHIM_IMPORTS)
    ILT_OFF = 0x28
    IAT_OFF = ILT_OFF + (n_imp + 1) * 8
    HN_START = IAT_OFF + (n_imp + 1) * 8

    rdata = bytearray(HN_START)
    hn_rvas = []
    for name in WIN32_SHIM_IMPORTS:
        hn_rvas.append(RDATA_RVA + len(rdata))
        rdata.extend(struct.pack('<H', 0))
        rdata.extend(name.encode('ascii') + b'\x00')
        if len(rdata) & 1:
            rdata.append(0)
    dll_rva = RDATA_RVA + len(rdata)
    rdata.extend(b'kernel32.dll\x00')

    struct.pack_into('<IIIII', rdata, 0, RDATA_RVA + ILT_OFF, 0, 0, dll_rva, RDATA_RVA + IAT_OFF)
    for idx, hrva in enumerate(hn_rvas):
        struct.pack_into('<Q', rdata, ILT_OFF + idx * 8, hrva)
        struct.pack_into('<Q', rdata, IAT_OFF + idx * 8, hrva)

    text_payload = code_bytes + rodata_bytes
    if len(text_payload) > TEXT_VSIZE:
        raise MemoryError(f"PE .text+rodata ({len(text_payload)}B) exceeds {TEXT_VSIZE}B")

    text_raw_size = _align_up(len(text_payload), FILE_ALIGN)
    rdata_raw_size = _align_up(len(rdata), FILE_ALIGN)
    text_file_off = FILE_ALIGN
    rdata_file_off = text_file_off + text_raw_size
    size_of_image = BSS_RVA + BSS_VSIZE  # 0x300000

    dos = bytearray(64)
    dos[0:2] = b'MZ'
    struct.pack_into('<I', dos, 0x3C, 64)

    pe_sig = b'PE\x00\x00'
    coff = struct.pack('<HHIIIHH', 0x8664, 3, 0, 0, 0, 240, 0x0023)  # RELOCS_STRIPPED | EXEC | LARGE_ADDR

    opt = bytearray(240)
    struct.pack_into('<H', opt, 0, 0x020B)
    struct.pack_into('<I', opt, 4, text_raw_size)
    struct.pack_into('<I', opt, 16, TEXT_RVA)
    struct.pack_into('<I', opt, 20, TEXT_RVA)
    struct.pack_into('<Q', opt, 24, IMAGE_BASE)
    struct.pack_into('<I', opt, 32, SECT_ALIGN)
    struct.pack_into('<I', opt, 36, FILE_ALIGN)
    struct.pack_into('<H', opt, 40, 6)
    struct.pack_into('<H', opt, 48, 6)
    struct.pack_into('<I', opt, 56, size_of_image)
    struct.pack_into('<I', opt, 60, FILE_ALIGN)
    struct.pack_into('<H', opt, 68, 3)            # WINDOWS_CUI
    struct.pack_into('<H', opt, 70, 0)            # DllCharacteristics = 0 (fixed ImageBase 0x400000)
    struct.pack_into('<Q', opt, 72, 0x100000)
    struct.pack_into('<Q', opt, 80, 0x1000)
    struct.pack_into('<Q', opt, 88, 0x100000)
    struct.pack_into('<Q', opt, 96, 0x1000)
    struct.pack_into('<I', opt, 108, 16)
    struct.pack_into('<II', opt, 120, RDATA_RVA, 40)
    struct.pack_into('<II', opt, 208, RDATA_RVA + IAT_OFF, (n_imp + 1) * 8)

    sec_text = struct.pack('<8sIIIIIIHHI',
        b'.text\x00\x00\x00', TEXT_VSIZE, TEXT_RVA, text_raw_size, text_file_off,
        0, 0, 0, 0, 0xE0000020)
    sec_rdata = struct.pack('<8sIIIIIIHHI',
        b'.rdata\x00\x00', RDATA_VSIZE, RDATA_RVA, rdata_raw_size, rdata_file_off,
        0, 0, 0, 0, 0x40000040)
    sec_bss = struct.pack('<8sIIIIIIHHI',
        b'.bss\x00\x00\x00\x00', BSS_VSIZE, BSS_RVA, 0, 0,
        0, 0, 0, 0, 0xC0000080)  # UNINITIALIZED_DATA | READ | WRITE

    headers = (bytes(dos) + pe_sig + coff + bytes(opt) + sec_text + sec_rdata + sec_bss).ljust(FILE_ALIGN, b'\x00')
    return headers + text_payload.ljust(text_raw_size, b'\x00') + bytes(rdata).ljust(rdata_raw_size, b'\x00')


def get_win32_shim_iat_rvas():
    RDATA_RVA = 0x20000
    n_imp = len(WIN32_SHIM_IMPORTS)
    IAT_OFF = 0x28 + (n_imp + 1) * 8
    return {name: RDATA_RVA + IAT_OFF + idx * 8 for idx, name in enumerate(WIN32_SHIM_IMPORTS)}


def build_win32_pe_dll(code_bytes, rodata_bytes, exports_map, dll_name='axil.dll'):
    """
    Packs full Axil x86-64 code+rodata into a Windows PE32+ Shared Library (.dll)
    with a standard PE Export Directory (.edata in .rdata) and kernel32.dll IAT,
    enabling ~2 ns in-process calls from C# P/Invoke, Python ctypes, or C/C++.
      .text  RVA 0x001000, VSize 0x01F000 (RIP-relative PIC code + rodata)
      .rdata RVA 0x020000, VSize 0x0E0000 (IAT + Export Directory)
      .bss   RVA 0x100000, VSize 0x200000 (2 MB zero-init scratch arena)
    """
    IMAGE_BASE = 0x10000000
    TEXT_RVA = 0x1000
    TEXT_VSIZE = 0x1F000
    RDATA_RVA = 0x20000
    RDATA_VSIZE = 0xE0000
    BSS_RVA = 0x100000
    BSS_VSIZE = 0x200000
    FILE_ALIGN = 0x200
    SECT_ALIGN = 0x1000

    n_imp = len(WIN32_SHIM_IMPORTS)
    ILT_OFF = 0x28
    IAT_OFF = ILT_OFF + (n_imp + 1) * 8
    HN_START = IAT_OFF + (n_imp + 1) * 8

    rdata = bytearray(HN_START)
    hn_rvas = []
    for name in WIN32_SHIM_IMPORTS:
        hn_rvas.append(RDATA_RVA + len(rdata))
        rdata.extend(struct.pack('<H', 0))
        rdata.extend(name.encode('ascii') + b'\x00')
        if len(rdata) & 1:
            rdata.append(0)
    k32_rva = RDATA_RVA + len(rdata)
    rdata.extend(b'kernel32.dll\x00')
    while len(rdata) & 3:
        rdata.append(0)

    struct.pack_into('<IIIII', rdata, 0, RDATA_RVA + ILT_OFF, 0, 0, k32_rva, RDATA_RVA + IAT_OFF)
    for idx, hrva in enumerate(hn_rvas):
        struct.pack_into('<Q', rdata, ILT_OFF + idx * 8, hrva)
        struct.pack_into('<Q', rdata, IAT_OFF + idx * 8, hrva)

    # Build PE32+ Export Directory (sorted by ASCII name for GetProcAddress binary search)
    sorted_names = sorted(exports_map.keys())
    n_exp = len(sorted_names)
    exp_dir_off = len(rdata)
    exp_dir_rva = RDATA_RVA + exp_dir_off
    rdata.extend(b'\x00' * 40)  # IMAGE_EXPORT_DIRECTORY (40 bytes)
    eat_off = len(rdata)
    rdata.extend(b'\x00' * (n_exp * 4))
    enpt_off = len(rdata)
    rdata.extend(b'\x00' * (n_exp * 4))
    eot_off = len(rdata)
    rdata.extend(b'\x00' * (n_exp * 2))
    while len(rdata) & 3:
        rdata.append(0)
    dll_name_rva = RDATA_RVA + len(rdata)
    rdata.extend(dll_name.encode('ascii') + b'\x00')
    name_rvas = []
    for ename in sorted_names:
        name_rvas.append(RDATA_RVA + len(rdata))
        rdata.extend(ename.encode('ascii') + b'\x00')
    exp_dir_size = len(rdata) - exp_dir_off

    # Fill IMAGE_EXPORT_DIRECTORY
    struct.pack_into(
        '<IIHHIIIIIII', rdata, exp_dir_off,
        0, 0, 0, 0,
        dll_name_rva,
        1,                      # Ordinal Base = 1
        n_exp,                  # NumberOfFunctions
        n_exp,                  # NumberOfNames
        RDATA_RVA + eat_off,    # AddressOfFunctions
        RDATA_RVA + enpt_off,   # AddressOfNames
        RDATA_RVA + eot_off,    # AddressOfNameOrdinals
    )
    for idx, ename in enumerate(sorted_names):
        struct.pack_into('<I', rdata, eat_off + idx * 4, exports_map[ename])
        struct.pack_into('<I', rdata, enpt_off + idx * 4, name_rvas[idx])
        struct.pack_into('<H', rdata, eot_off + idx * 2, idx)

    text_payload = code_bytes + rodata_bytes
    if len(text_payload) > TEXT_VSIZE:
        raise MemoryError(f"PE DLL .text+rodata ({len(text_payload)}B) exceeds {TEXT_VSIZE}B")

    text_raw_size = _align_up(len(text_payload), FILE_ALIGN)
    rdata_raw_size = _align_up(len(rdata), FILE_ALIGN)
    text_file_off = FILE_ALIGN
    rdata_file_off = text_file_off + text_raw_size
    size_of_image = BSS_RVA + BSS_VSIZE

    dos = bytearray(64)
    dos[0:2] = b'MZ'
    struct.pack_into('<I', dos, 0x3C, 64)

    pe_sig = b'PE\x00\x00'
    # Characteristics: IMAGE_FILE_EXECUTABLE_IMAGE (0x0002) | LARGE_ADDRESS_AWARE (0x0020) | IMAGE_FILE_DLL (0x2000)
    coff = struct.pack('<HHIIIHH', 0x8664, 3, 0, 0, 0, 240, 0x2022)

    opt = bytearray(240)
    struct.pack_into('<H', opt, 0, 0x020B)
    struct.pack_into('<I', opt, 4, text_raw_size)
    struct.pack_into('<I', opt, 16, TEXT_RVA)       # AddressOfEntryPoint -> DllMain
    struct.pack_into('<I', opt, 20, TEXT_RVA)
    struct.pack_into('<Q', opt, 24, IMAGE_BASE)
    struct.pack_into('<I', opt, 32, SECT_ALIGN)
    struct.pack_into('<I', opt, 36, FILE_ALIGN)
    struct.pack_into('<H', opt, 40, 6)
    struct.pack_into('<H', opt, 48, 6)
    struct.pack_into('<I', opt, 56, size_of_image)
    struct.pack_into('<I', opt, 60, FILE_ALIGN)
    struct.pack_into('<H', opt, 68, 3)              # WINDOWS_CUI
    struct.pack_into('<H', opt, 70, 0x0000)         # PIC RIP-relative code (relocatable cleanly)
    struct.pack_into('<Q', opt, 72, 0x100000)
    struct.pack_into('<Q', opt, 80, 0x1000)
    struct.pack_into('<Q', opt, 88, 0x100000)
    struct.pack_into('<Q', opt, 96, 0x1000)
    struct.pack_into('<I', opt, 108, 16)
    struct.pack_into('<II', opt, 112, exp_dir_rva, exp_dir_size)  # DataDirectory[0]: Export Table
    struct.pack_into('<II', opt, 120, RDATA_RVA, 40)              # DataDirectory[1]: Import Table
    struct.pack_into('<II', opt, 208, RDATA_RVA + IAT_OFF, (n_imp + 1) * 8)

    sec_text = struct.pack('<8sIIIIIIHHI',
        b'.text\x00\x00\x00', TEXT_VSIZE, TEXT_RVA, text_raw_size, text_file_off,
        0, 0, 0, 0, 0x60000020)  # CODE | EXECUTE | READ (strict W^X!)
    sec_rdata = struct.pack('<8sIIIIIIHHI',
        b'.rdata\x00\x00', RDATA_VSIZE, RDATA_RVA, rdata_raw_size, rdata_file_off,
        0, 0, 0, 0, 0x40000040)
    sec_bss = struct.pack('<8sIIIIIIHHI',
        b'.bss\x00\x00\x00\x00', BSS_VSIZE, BSS_RVA, 0, 0,
        0, 0, 0, 0, 0xC0000080)

    headers = (bytes(dos) + pe_sig + coff + bytes(opt) + sec_text + sec_rdata + sec_bss).ljust(FILE_ALIGN, b'\x00')
    return headers + text_payload.ljust(text_raw_size, b'\x00') + bytes(rdata).ljust(rdata_raw_size, b'\x00')


# =============================================================================
# Stage 9: Complete Android Native Support (NDK-Free, Zero External Linker)
#   - android-arm64-so  : Android arm64-v8a ELF64 ET_DYN .so (16 KB aligned + JNI)
#   - android-x86_64-so : Android x86_64 ELF64 ET_DYN .so (16 KB aligned + JNI)
#   - android-arm64     : Android arm64-v8a PIE CLI executable (adb push ready)
# =============================================================================

def _elf_sysv_hash(name_bytes):
    h = 0
    for b in name_bytes:
        h = ((h << 4) + b) & 0xFFFFFFFF
        g = h & 0xF0000000
        if g:
            h ^= (g >> 24)
        h &= ~g & 0xFFFFFFFF
    return h


def jni_mangle_name(android_pkg, method_name):
    """Mangles (com.example.app.AxilNative, fast_add) -> Java_com_example_app_AxilNative_fast_1add."""
    def _esc(s):
        return s.replace('_', '_1').replace('.', '_')
    return f"Java_{_esc(android_pkg)}_{_esc(method_name)}"


def build_android_elf64_so(code_bytes, rodata_bytes, exports_map, arch='arm64', soname='libaxil.so', is_pie_exe=False):
    """
    Emits an Android Bionic linker64-compliant, Android 15+ 16 KB page-aligned (p_align=0x4000)
    ELF64 ET_DYN shared library (.so) or PIE executable with:
      - PT_LOAD[0] (R-X): ELF headers, SysV .hash, .dynsym, .dynstr, .text, .rodata
      - PT_LOAD[1] (RW-): .dynamic + 2 MB .bss arena (0 bytes on disk)
      - PT_DYNAMIC (RW-): DT_SONAME, DT_HASH, DT_STRTAB, DT_SYMTAB, DT_STRSZ, DT_SYMENT, DT_FLAGS_1
      - PT_GNU_STACK (RW-): Non-executable stack (required by Android SELinux/Bionic)
    `exports_map` maps export_name -> offset_within_code_bytes.
    """
    PAGE = 0x4000  # 16 KB page alignment (Android 15+ requirement, backward-compatible with 4 KB)
    e_machine = 183 if arch == 'arm64' else 62  # EM_AARCH64 or EM_X86_64

    # 1. Build .dynstr and symbol list
    sorted_exports = sorted(exports_map.items())
    dynstr = bytearray(b'\x00')
    soname_off = len(dynstr)
    dynstr.extend(soname.encode('ascii') + b'\x00')
    sym_name_offs = []
    for sname, _ in sorted_exports:
        sym_name_offs.append(len(dynstr))
        dynstr.extend(sname.encode('ascii') + b'\x00')

    n_syms = 1 + len(sorted_exports)  # index 0 = STN_UNDEF
    nbucket = max(1, len(sorted_exports))
    buckets = [0] * nbucket
    chains = [0] * n_syms
    for idx, (sname, _) in enumerate(sorted_exports, start=1):
        b = _elf_sysv_hash(sname.encode('ascii')) % nbucket
        chains[idx] = buckets[b]
        buckets[b] = idx

    hash_bytes = bytearray()
    hash_bytes.extend(struct.pack('<II', nbucket, n_syms))
    for v in buckets:
        hash_bytes.extend(struct.pack('<I', v))
    for v in chains:
        hash_bytes.extend(struct.pack('<I', v))

    # 2. Layout within PT_LOAD[0] (starts at file offset 0, vaddr 0)
    ehdr_size = 64
    phnum = 4
    phdr_table_size = phnum * 56
    hash_off = _align_up(ehdr_size + phdr_table_size, 8)
    dynsym_off = _align_up(hash_off + len(hash_bytes), 8)
    dynsym_size = n_syms * 24
    dynstr_off = _align_up(dynsym_off + dynsym_size, 8)
    text_off = _align_up(dynstr_off + len(dynstr), 16)
    rodata_off = text_off + len(code_bytes)
    rx_end = rodata_off + len(rodata_bytes)

    # 3. Build .dynsym with resolved RVAs (text_off + func_off_in_code; st_shndx=4 -> .text)
    dynsym_bytes = bytearray(24)  # STN_UNDEF
    for idx, (sname, code_off) in enumerate(sorted_exports):
        st_name = sym_name_offs[idx]
        st_info = 0x12  # (STB_GLOBAL << 4) | STT_FUNC
        st_other = 0
        st_shndx = 4    # .text section index
        st_value = text_off + code_off
        st_size = 16
        dynsym_bytes.extend(struct.pack('<IBBHQQ', st_name, st_info, st_other, st_shndx, st_value, st_size))

    # 4. Layout PT_LOAD[1] (RW-) at next 16 KB boundary
    rw_off = _align_up(rx_end, PAGE)
    dynamic_entries = [
        (14, soname_off),          # DT_SONAME
        (4, hash_off),             # DT_HASH
        (5, dynstr_off),           # DT_STRTAB
        (6, dynsym_off),           # DT_SYMTAB
        (10, len(dynstr)),         # DT_STRSZ
        (11, 24),                  # DT_SYMENT
        (0x6FFFFFFB, 0x08000000 if is_pie_exe else 0),  # DT_FLAGS_1 (DF_1_PIE)
        (0, 0),                    # DT_NULL
    ]
    dynamic_bytes = b''.join(struct.pack('<qQ', tag, val) for tag, val in dynamic_entries)
    rw_filesz = len(dynamic_bytes)
    rw_memsz = _align_up(rw_filesz, PAGE) + 0x200000  # 2 MB .bss arena

    # 5. Build Bionic / Android 14-16 compliant .shstrtab + 7-entry Section Header Table
    #    Sections: [0] NULL, [1] .hash, [2] .dynsym, [3] .dynstr, [4] .text, [5] .dynamic, [6] .shstrtab
    shstrtab = bytearray(b'\x00')
    sh_name_offs = {}
    for sec_name in ('.hash', '.dynsym', '.dynstr', '.text', '.dynamic', '.shstrtab'):
        sh_name_offs[sec_name] = len(shstrtab)
        shstrtab.extend(sec_name.encode('ascii') + b'\x00')

    shstrtab_off = _align_up(rw_off + rw_filesz, 8)
    shoff = _align_up(shstrtab_off + len(shstrtab), 8)
    shnum = 7
    shstrndx = 6

    def _shdr(name_off, sh_type, sh_flags, sh_addr, sh_offset, sh_size, sh_link, sh_info, sh_addralign, sh_entsize):
        return struct.pack(
            '<IIQQQQIIQQ',
            name_off, sh_type, sh_flags, sh_addr, sh_offset, sh_size,
            sh_link, sh_info, sh_addralign, sh_entsize,
        )

    shdrs = b''.join([
        _shdr(0, 0, 0, 0, 0, 0, 0, 0, 0, 0),
        _shdr(sh_name_offs['.hash'], 5, 2, hash_off, hash_off, len(hash_bytes), 2, 0, 8, 4),
        _shdr(sh_name_offs['.dynsym'], 11, 2, dynsym_off, dynsym_off, len(dynsym_bytes), 3, 1, 8, 24),
        _shdr(sh_name_offs['.dynstr'], 3, 2, dynstr_off, dynstr_off, len(dynstr), 0, 0, 1, 0),
        _shdr(sh_name_offs['.text'], 1, 6, text_off, text_off, len(code_bytes) + len(rodata_bytes), 0, 0, 16, 0),
        _shdr(sh_name_offs['.dynamic'], 6, 3, rw_off, rw_off, rw_filesz, 3, 0, 8, 16),
        _shdr(sh_name_offs['.shstrtab'], 3, 0, 0, shstrtab_off, len(shstrtab), 0, 0, 1, 0),
    ])

    # 6. ELF64 Header (ET_DYN = 3, e_shentsize = 64, valid e_shoff/e_shnum/e_shstrndx)
    e_entry = text_off if is_pie_exe else 0
    ehdr = struct.pack(
        '<16sHHIQQQIHHHHHH',
        b'\x7fELF\x02\x01\x01\x00' + b'\x00' * 8,
        3,          # ET_DYN
        e_machine,
        1,
        e_entry,
        64,         # e_phoff
        shoff,      # e_shoff (Android 14-16 Bionic & Gradle stripDebugSymbols compliant!)
        0,
        64,         # e_ehsize
        56,         # e_phentsize
        phnum,
        64,         # e_shentsize
        shnum,      # e_shnum
        shstrndx,   # e_shstrndx
    )

    # 7. Program Headers
    ph_rx = struct.pack('<IIQQQQQQ', 1, 5, 0, 0, 0, rx_end, rx_end, PAGE)
    ph_rw = struct.pack('<IIQQQQQQ', 1, 6, rw_off, rw_off, rw_off, rw_filesz, rw_memsz, PAGE)
    ph_dyn = struct.pack('<IIQQQQQQ', 2, 6, rw_off, rw_off, rw_off, rw_filesz, rw_filesz, 8)
    ph_stack = struct.pack('<IIQQQQQQ', 0x6474E551, 6, 0, 0, 0, 0, 0, 16)

    out = bytearray(ehdr + ph_rx + ph_rw + ph_dyn + ph_stack)
    out.extend(b'\x00' * (hash_off - len(out)))
    out.extend(hash_bytes)
    out.extend(b'\x00' * (dynsym_off - len(out)))
    out.extend(dynsym_bytes)
    out.extend(b'\x00' * (dynstr_off - len(out)))
    out.extend(dynstr)
    out.extend(b'\x00' * (text_off - len(out)))
    out.extend(code_bytes)
    out.extend(rodata_bytes)
    out.extend(b'\x00' * (rw_off - len(out)))
    out.extend(dynamic_bytes)
    out.extend(b'\x00' * (shstrtab_off - len(out)))
    out.extend(shstrtab)
    out.extend(b'\x00' * (shoff - len(out)))
    out.extend(shdrs)
    return bytes(out), text_off


def validate_android_elf_so(data, arch='arm64', is_pie_exe=False):
    """
    Independently validates an Android ELF64 ET_DYN (.so or PIE) binary against
    Android Bionic linker64 and Android 15+ 16 KB page-alignment requirements.
    """
    if len(data) < 64 or data[:4] != b'\x7fELF':
        raise ValueError("Invalid ELF64 magic")
    if data[4] != 2 or data[5] != 1:
        raise ValueError("Not 64-bit little-endian ELF")
    e_type, e_machine = struct.unpack_from('<HH', data, 16)
    expected_mach = 183 if arch == 'arm64' else 62
    if e_type != 3 or e_machine != expected_mach:
        raise ValueError(f"Expected ET_DYN(3)/machine({expected_mach}), got type={e_type} machine={e_machine}")
    e_entry, e_phoff, e_shoff = struct.unpack_from('<QQQ', data, 24)
    e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('<HHHHH', data, 54)
    if is_pie_exe and e_entry == 0:
        raise ValueError("Android PIE executable must have non-zero e_entry")
    if e_shentsize != 64 or e_shoff == 0 or e_shnum < 7 or e_shstrndx >= e_shnum:
        raise ValueError(
            f"Android 14-16 Bionic requires valid ELF64 section headers (e_shentsize=64, e_shoff>0, e_shnum>=7), "
            f"got shentsize={e_shentsize} shoff={e_shoff} shnum={e_shnum} shstrndx={e_shstrndx}"
        )
    # Parse section header names from .shstrtab
    shstr_off = struct.unpack_from('<Q', data, e_shoff + e_shstrndx * 64 + 24)[0]
    sec_names = []
    for s_i in range(e_shnum):
        sname_off = struct.unpack_from('<I', data, e_shoff + s_i * 64)[0]
        if sname_off == 0:
            sec_names.append('')
        else:
            s_end = data.index(b'\x00', shstr_off + sname_off)
            sec_names.append(data[shstr_off + sname_off:s_end].decode('ascii'))
    for req_sec in ('.hash', '.dynsym', '.dynstr', '.text', '.dynamic', '.shstrtab'):
        if req_sec not in sec_names:
            raise ValueError(f"Missing required ELF64 section header '{req_sec}'")

    has_dynamic = False
    has_gnu_stack_nx = False
    dyn_off = dyn_sz = 0
    rx_filesz = 0
    load_count = 0
    for idx in range(e_phnum):
        p_type, p_flags, p_off, p_vaddr, _paddr, p_filesz, p_memsz, p_align = struct.unpack_from(
            '<IIQQQQQQ', data, e_phoff + idx * e_phentsize
        )
        if p_type == 1:  # PT_LOAD
            load_count += 1
            if (p_flags & 2) and (p_flags & 1):
                raise ValueError("Android W^X violation: RWX PT_LOAD segment forbidden")
            if p_align < 0x4000:
                raise ValueError(f"Android 15+ requires 16 KB (0x4000) p_align, got 0x{p_align:x}")
            if (p_off % 0x4000) != (p_vaddr % 0x4000):
                raise ValueError("PT_LOAD p_offset and p_vaddr misaligned mod 16 KB")
            if p_flags & 1:
                rx_filesz = p_filesz
        elif p_type == 2:  # PT_DYNAMIC
            has_dynamic = True
            dyn_off, dyn_sz = p_off, p_filesz
        elif p_type == 0x6474E551:  # PT_GNU_STACK
            if not (p_flags & 1):
                has_gnu_stack_nx = True

    if load_count < 2:
        raise ValueError("Expected separate R-X and RW- PT_LOAD segments")
    if not has_dynamic:
        raise ValueError("Missing PT_DYNAMIC segment")
    if not has_gnu_stack_nx:
        raise ValueError("Missing non-executable PT_GNU_STACK segment")

    # Parse PT_DYNAMIC and verify SysV hash lookup for every exported symbol
    dt = {}
    for off in range(dyn_off, dyn_off + dyn_sz, 16):
        tag, val = struct.unpack_from('<qQ', data, off)
        if tag == 0:
            break
        dt[tag] = val
    for req in (4, 5, 6, 10, 11):
        if req not in dt:
            raise ValueError(f"Missing required DT tag {req} in PT_DYNAMIC")
    hash_off, strtab_off, symtab_off, strsz = dt[4], dt[5], dt[6], dt[10]
    nbucket, nchain = struct.unpack_from('<II', data, hash_off)
    buckets = struct.unpack_from(f'<{nbucket}I', data, hash_off + 8)
    chains = struct.unpack_from(f'<{nchain}I', data, hash_off + 8 + nbucket * 4)

    exports = {}
    for sidx in range(1, nchain):
        st_name, st_info, _other, _shndx, st_value, _size = struct.unpack_from('<IBBHQQ', data, symtab_off + sidx * 24)
        end = data.index(b'\x00', strtab_off + st_name)
        name = data[strtab_off + st_name:end].decode('ascii')
        # Verify SysV hash lookup resolves this exact symbol
        b = _elf_sysv_hash(name.encode('ascii')) % nbucket
        cur = buckets[b]
        found = False
        while cur != 0:
            if cur == sidx:
                found = True
                break
            cur = chains[cur]
        if not found:
            raise ValueError(f"ELF .hash failed to resolve exported symbol '{name}'")
        if rx_filesz and not (0 < st_value < rx_filesz):
            raise ValueError(f"Exported symbol '{name}' st_value 0x{st_value:x} outside R-X segment (0..0x{rx_filesz:x})")
        exports[name] = st_value

    return {
        'format': 'ELF64 PIE' if is_pie_exe else 'ELF64 ET_DYN (.so)',
        'arch': arch,
        'page_align': 0x4000,
        'sections': sec_names,
        'exports': exports,
    }


def _compile_android_arm64_code(tokens, param_map=None, sig_map=None, android_pkg=None, is_pie_exe=False):
    """
    General-purpose AArch64 (ARM64) compiler for Android arm64-v8a:
      - Full arithmetic, [1/[2/[4/[8 & ]1/]2/]4/]8 memory apertures, ? [ ... ] with { ... }
        scoped sub-blocks, @ loops, multi-arg & recursive ::sub, and Linux ARM64 svc #0 syscalls.
      - Emits AAPCS64 C ABI wrappers (`c_exp_<name>`) and optional JNI trampolines
        (`Java_<pkg>_<method>`) shifting x2..x7 -> x0..x5.
    """
    param_map = param_map or {}
    sig_map = sig_map or {}
    code = bytearray()
    rodata = bytearray()
    labels = {}
    fixups = []  # (byte_off, kind, target)
    symbols = {}  # name -> (stack_off, type)
    defined_subs = []
    stream_type = ['INT']
    last_int_const = [None]
    needs_print_int = [False]
    lbl_id = [0]

    # Frequency-based ARM64 callee-saved GPR allocator (x19..x25, 7 hot pinned registers!)
    var_freq = {}
    sub_names_all = set()
    for ti, tk in enumerate(tokens):
        if tk.type == '::' and ti + 1 < len(tokens) and tokens[ti + 1].type == 'IDENT':
            sub_names_all.add(tokens[ti + 1].val)
        elif tk.type == 'IDENT' and tk.val not in sub_names_all:
            if not (ti > 0 and tokens[ti - 1].type in ('::', '->')):
                var_freq[tk.val] = var_freq.get(tk.val, 0) + 1
    hot_vars = [v for v, _ in sorted(var_freq.items(), key=lambda kv: (-kv[1], kv[0]))[:7]]
    arm64_pinned = {v: 19 + idx for idx, v in enumerate(hot_vars)}  # x19..x25

    def gen_lbl(p='L'):
        lbl_id[0] += 1
        return f'{p}_{lbl_id[0]}'

    def ensure_sym(name, stype='INT'):
        if name not in symbols:
            symbols[name] = (8 * (len(symbols) + 1), stype)
        return symbols[name]

    def add_str(s):
        b = s.encode('utf-8')
        off = len(rodata)
        rodata.extend(b)
        rodata.append(0)
        return off, len(b)

    def _emit_ldur_any(reg, off):
        if off <= 255:
            code.extend(_a64_ldur(reg, 29, -off))
        else:
            code.extend(_a64_mov_imm64(9, off))
            code.extend(_a64_sub_reg(9, 29, 9))
            code.extend(struct.pack('<I', 0xF9400120 | reg))  # ldr x_reg, [x9]

    def _emit_stur_any(reg, off):
        if off <= 255:
            code.extend(_a64_stur(reg, 29, -off))
        else:
            code.extend(_a64_mov_imm64(9, off))
            code.extend(_a64_sub_reg(9, 29, 9))
            code.extend(struct.pack('<I', 0xF9000120 | reg))  # str x_reg, [x9]

    # Entry prologue (only runs for PIE CLI; .so callers jump straight to c_exp_ / jni_exp_)
    if is_pie_exe:
        code.extend(struct.pack('<I', 0xA9BF7BFD))  # stp x29, x30, [sp, #-16]!
        code.extend(struct.pack('<I', 0x910003FD))  # mov x29, sp
        code.extend(_a64_sub_imm(31, 31, 1024))     # sub sp, sp, #1024

    def emit_load_reg(reg, tok):
        if tok.type == 'INT':
            code.extend(_a64_mov_imm64(reg, tok.val))
            if reg == 0:
                last_int_const[0] = tok.val
            return 'INT'
        elif tok.type == 'STRING':
            off, slen = add_str(tok.val)
            fixups.append((len(code), 'adr_rodata', (reg, off)))
            code.extend(struct.pack('<I', 0xD503201F))
            if reg == 0:
                code.extend(_a64_mov_imm64(2, slen))
                last_int_const[0] = None
            return 'STRING'
        elif tok.type == 'IDENT':
            if tok.val not in symbols:
                raise NameError(f"Undefined identifier '{tok.val}' at line {tok.line}:{tok.col}")
            off, stype = symbols[tok.val]
            if tok.val in arm64_pinned:
                pin = arm64_pinned[tok.val]
                if pin != reg:
                    code.extend(struct.pack('<I', 0xAA0003E0 | (pin << 16) | reg))  # mov x_reg, x_pin
            else:
                _emit_ldur_any(reg, off)
            if reg == 0:
                last_int_const[0] = None
            return stype
        raise SyntaxError(f"Unexpected token {tok.type} at line {tok.line}:{tok.col}")

    def emit_store(id_tok):
        off, _ = ensure_sym(id_tok.val, stream_type[0])
        symbols[id_tok.val] = (off, stream_type[0])
        if id_tok.val in arm64_pinned:
            pin = arm64_pinned[id_tok.val]
            code.extend(struct.pack('<I', 0xAA0003E0 | pin))  # mov x_pin, x0
        else:
            _emit_stur_any(0, off)

    def emit_binop(op, val_tok):
        last_int_const[0] = None
        # Direct 3-operand ALU when RHS is pinned in x19..x25 (0 load instructions!)
        if val_tok.type == 'IDENT' and val_tok.val in arm64_pinned and val_tok.val in symbols and op in ('+', '-', '*', '&', '||', '^'):
            rhs = arm64_pinned[val_tok.val]
        else:
            emit_load_reg(1, val_tok)
            rhs = 1
        if op == '+': code.extend(_a64_add_reg(0, 0, rhs))
        elif op == '-': code.extend(_a64_sub_reg(0, 0, rhs))
        elif op == '*': code.extend(_a64_mul_reg(0, 0, rhs))
        elif op == '/': code.extend(_a64_sdiv_reg(0, 0, rhs))
        elif op == '%':
            code.extend(_a64_sdiv_reg(3, 0, rhs))
            code.extend(_a64_msub(0, 3, rhs, 0))
        elif op == '/+': code.extend(_a64_udiv_reg(0, 0, rhs))
        elif op == '%+':
            code.extend(_a64_udiv_reg(3, 0, rhs))
            code.extend(_a64_msub(0, 3, rhs, 0))
        elif op == '&': code.extend(_a64_and_reg(0, 0, rhs))
        elif op == '||': code.extend(_a64_orr_reg(0, 0, rhs))
        elif op == '^': code.extend(_a64_eor_reg(0, 0, rhs))
        elif op == '<<': code.extend(_a64_lslv(0, 0, rhs))
        elif op == '>>': code.extend(_a64_asrv(0, 0, rhs))
        elif op in ('+f', '-f', '*f', '/f'):
            # Hardware IEEE-754 f64 arithmetic on AArch64 d0 / d1
            code.extend(struct.pack('<I', 0x9E670000))  # fmov d0, x0
            code.extend(struct.pack('<I', 0x9E670021))  # fmov d1, x1
            fp_op = {'+f': 0x1E612800, '-f': 0x1E613800, '*f': 0x1E610800, '/f': 0x1E611800}[op]
            code.extend(struct.pack('<I', fp_op))
            code.extend(struct.pack('<I', 0x9E660000))  # fmov x0, d0
        elif op in ('+v', '+vf'):
            # Hardware ARM64 NEON 128-bit vector op: v0 = v0 op [x1]
            code.extend(struct.pack('<I', 0x3DC00021))  # ldr q1, [x1]
            vec_op = 0x4EE18400 if op == '+v' else 0x4E21D400  # add.2d / fadd.4s
            code.extend(struct.pack('<I', vec_op))
        stream_type[0] = 'INT'

    def emit_mem_read(op):
        last_int_const[0] = None
        if op == '[1': code.extend(struct.pack('<I', 0x39400000))    # ldrb w0, [x0]
        elif op == '[2': code.extend(struct.pack('<I', 0x79400000))  # ldrh w0, [x0]
        elif op == '[4': code.extend(struct.pack('<I', 0xB9400000))  # ldr  w0, [x0]
        elif op == '[8': code.extend(struct.pack('<I', 0xF9400000))  # ldr  x0, [x0]
        elif op == '[16': code.extend(struct.pack('<I', 0x3DC00000)) # ldr  q0, [x0] (NEON 128-bit)
        elif op == '[32': code.extend(struct.pack('<I', 0xAD400400)) # ldp  q0, q1, [x0] (NEON 256-bit)
        stream_type[0] = 'INT'

    def emit_mem_write(op, addr_tok):
        emit_load_reg(1, addr_tok)
        if op == ']1': code.extend(struct.pack('<I', 0x39000020))    # strb w0, [x1]
        elif op == ']2': code.extend(struct.pack('<I', 0x79000020))  # strh w0, [x1]
        elif op == ']4': code.extend(struct.pack('<I', 0xB9000020))  # str  w0, [x1]
        elif op == ']8': code.extend(struct.pack('<I', 0xF9000020))  # str  x0, [x1]
        elif op == ']16': code.extend(struct.pack('<I', 0x3D800020)) # str  q0, [x1] (NEON 128-bit)
        elif op == ']32': code.extend(struct.pack('<I', 0xAD000420)) # stp  q0, q1, [x1] (NEON 256-bit)

    def emit_arm64_syscall_or_ffi(s_args):
        if last_int_const[0] == 302 and len(s_args) >= 1:
            # Direct AAPCS64 indirect C ABI / JNI vtable / dlopen-dlsym FFI call: `302 | $$ (fn_ptr, a1..a8)`
            emit_load_reg(16, s_args[0])  # x16 (IP0) = fn_ptr (never clobbered by emit_load_reg's x9 addr scratch)
            for aidx, at in enumerate(s_args[1:9]):
                emit_load_reg(aidx, at)  # x0..x7
            code.extend(struct.pack('<I', 0xD63F0200))  # blr x16
        else:
            # Android ARM64 raw Linux syscall: x8=num (current x0), x0..x5=args, svc #0
            code.extend(struct.pack('<I', 0xAA0003E8))  # mov x8, x0
            for aidx, at in enumerate(s_args[:6]):
                emit_load_reg(aidx, at)
            code.extend(_a64_svc(0))
        last_int_const[0] = None
        stream_type[0] = 'INT'

    def emit_sink():
        if stream_type[0] == 'STRING':
            # Linux ARM64 SYS_write = 64: x8=64, x0=1, x1=ptr, x2=len
            code.extend(struct.pack('<I', 0xAA0003E1))  # mov x1, x0
            code.extend(_a64_movz(0, 1))
            code.extend(_a64_movz(8, 64))
            code.extend(_a64_svc(0))
            code.extend(struct.pack('<I', 0xAA0103E0))  # restore x0 = ptr
        else:
            needs_print_int[0] = True
            fixups.append((len(code), 'bl', 'print_int'))
            code.extend(struct.pack('<I', 0xD503201F))

    cond_a64 = {'==': 0, '!=': 1, '>=': 10, '<': 11, '>': 12, '<=': 13}
    pos = [0]

    def peek(o=0):
        idx = pos[0] + o
        return tokens[idx] if idx < len(tokens) else None

    def consume(exp=None):
        t = tokens[pos[0]]
        if exp and t.type != exp:
            raise SyntaxError(f"Expected {exp}, got {t.type} at {t.line}:{t.col}")
        pos[0] += 1
        return t

    def split_arms(body):
        d = 0
        pipes = []
        for idx, tk in enumerate(body):
            if tk.type in ('[', '{'): d += 1
            elif tk.type in (']', '}'): d -= 1
            elif tk.type == '|' and d == 0: pipes.append(idx)
        if not pipes:
            return body, []
        sp = None
        for p in pipes:
            if p + 1 < len(body) and body[p + 1].type in ('INT', 'STRING', 'IDENT', '->', '{'):
                sp = p; break
        if sp is None:
            sp = pipes[-1]
        return body[:sp], body[sp + 1:]

    def emit_seq(seq):
        i = 0
        while i < len(seq):
            tk = seq[i]
            if tk.type in ('|', 'NEWLINE', '{', '}'):
                i += 1; continue
            if tk.type in ('INT', 'STRING', 'IDENT'):
                stream_type[0] = emit_load_reg(0, tk); i += 1
            elif tk.type == '>':
                emit_store(seq[i + 1]); i += 2
            elif tk.type == '$':
                emit_sink(); i += 1
            elif tk.type == '!!':
                code.extend(_a64_movz(8, 93)); code.extend(_a64_svc(0)); i += 1
            elif tk.type == '->':
                fixups.append((len(code), 'bl', f'sub_{seq[i + 1].val}'))
                code.extend(struct.pack('<I', 0xD503201F)); i += 2
            elif tk.type in ('[1', '[2', '[4', '[8', '[16', '[32'):
                emit_mem_read(tk.type); i += 1
            elif tk.type in (']1', ']2', ']4', ']8', ']16', ']32'):
                emit_mem_write(tk.type, seq[i + 1]); i += 2
            elif tk.type in ('+', '-', '*', '/', '%', '/+', '%+', '&', '||', '^', '<<', '>>', '+f', '-f', '*f', '/f', '+v', '+vf'):
                emit_binop(tk.type, seq[i + 1]); i += 2
            elif tk.type == '++':
                code.extend(_a64_add_imm(0, 0, 1)); i += 1
            elif tk.type == '--':
                code.extend(_a64_sub_imm(0, 0, 1)); i += 1
            elif tk.type == '~':
                code.extend(struct.pack('<I', 0xAA2003E0)); i += 1  # mvn x0, x0
            elif tk.type == '!':
                code.extend(struct.pack('<I', 0xF100001F))          # cmp x0, #0
                code.extend(struct.pack('<I', 0x9A9F17E0)); i += 1  # cset x0, eq
            elif tk.type == '$$':
                i += 2  # skip $$ (
                s_args = []
                while i < len(seq) and seq[i].type != ')':
                    if seq[i].type != ',':
                        s_args.append(seq[i])
                    i += 1
                i += 1  # skip )
                emit_arm64_syscall_or_ffi(s_args)
            elif tk.type == '?':
                # Nested ? inside seq
                i += 2  # skip ? [
                while i < len(seq) and seq[i].type == 'NEWLINE': i += 1
                ncmp, nval = seq[i], seq[i + 1]; i += 3  # cmp val :
                nbody, nd = [], 0
                while i < len(seq):
                    nt = seq[i]; i += 1
                    if nt.type == '[': nd += 1; nbody.append(nt)
                    elif nt.type == ']':
                        if nd == 0: break
                        nd -= 1; nbody.append(nt)
                    else: nbody.append(nt)
                ntrue, nfalse = split_arms(nbody)
                emit_load_reg(1, nval)
                code.extend(_a64_cmp_reg(0, 1))
                lt, le = gen_lbl('nt'), gen_lbl('ne')
                fixups.append((len(code), 'b.cond', (cond_a64[ncmp.val], lt)))
                code.extend(struct.pack('<I', 0xD503201F))
                emit_seq(nfalse)
                fixups.append((len(code), 'b', le))
                code.extend(struct.pack('<I', 0xD503201F))
                labels[lt] = len(code)
                emit_seq(ntrue)
                labels[le] = len(code)
            else:
                i += 1

    def compile_block(stop_at_bracket=False):
        while pos[0] < len(tokens):
            t = peek()
            if not t or t.type == 'EOF':
                break
            if stop_at_bracket and t.type == ']':
                break
            if t.type in ('NEWLINE', '|', '{', '}'):
                consume(); continue
            if t.type == '::':
                consume('::')
                nm = consume('IDENT').val
                defined_subs.append(nm)
                consume('[')
                lskip = gen_lbl('sub_skip')
                fixups.append((len(code), 'b', lskip))
                code.extend(struct.pack('<I', 0xD503201F))
                labels[f'sub_{nm}'] = len(code)
                code.extend(struct.pack('<I', 0xA9BF7BFD))  # stp x29, x30, [sp, #-16]!
                compile_block(stop_at_bracket=True)
                consume(']')
                code.extend(struct.pack('<I', 0xA8C17BFD))  # ldp x29, x30, [sp], #16
                code.extend(struct.pack('<I', 0xD65F03C0))  # ret
                labels[lskip] = len(code)
                continue
            if t.type == '->':
                consume('->'); nm = consume('IDENT').val
                fixups.append((len(code), 'bl', f'sub_{nm}'))
                code.extend(struct.pack('<I', 0xD503201F))
                stream_type[0] = 'INT'
                continue
            if t.type in ('INT', 'STRING', 'IDENT'):
                stream_type[0] = emit_load_reg(0, consume()); continue
            if t.type == '>':
                consume('>'); emit_store(consume('IDENT')); continue
            if t.type == '$':
                consume('$'); emit_sink(); continue
            if t.type == '!!':
                consume('!!'); code.extend(_a64_movz(8, 93)); code.extend(_a64_svc(0)); continue
            if t.type in ('[1', '[2', '[4', '[8', '[16', '[32'):
                emit_mem_read(consume().type); continue
            if t.type in (']1', ']2', ']4', ']8', ']16', ']32'):
                op_t = consume().type; emit_mem_write(op_t, consume()); continue
            if t.type in ('+', '-', '*', '/', '%', '/+', '%+', '&', '||', '^', '<<', '>>', '+f', '-f', '*f', '/f', '+v', '+vf'):
                op_t = consume().type; emit_binop(op_t, consume()); continue
            if t.type == '++':
                consume(); code.extend(_a64_add_imm(0, 0, 1)); continue
            if t.type == '--':
                consume(); code.extend(_a64_sub_imm(0, 0, 1)); continue
            if t.type == '~':
                consume(); code.extend(struct.pack('<I', 0xAA2003E0)); continue  # mvn x0, x0
            if t.type == '!':
                consume()
                code.extend(struct.pack('<I', 0xF100001F))  # cmp x0, #0
                code.extend(struct.pack('<I', 0x9A9F17E0))  # cset x0, eq
                continue
            if t.type == '$$':
                consume('$$'); consume('(')
                s_args = []
                while peek() and peek().type != ')':
                    if peek().type == ',': consume(',')
                    else: s_args.append(consume())
                consume(')')
                emit_arm64_syscall_or_ffi(s_args)
                continue
            if t.type == '?':
                consume('?'); consume('[')
                while peek() and peek().type == 'NEWLINE': consume()
                ctok = consume()
                vtok = consume()
                emit_load_reg(1, vtok)
                code.extend(_a64_cmp_reg(0, 1))
                consume(':')
                body, d = [], 0
                while peek():
                    cur = peek()
                    if cur.type == '[': d += 1; body.append(consume())
                    elif cur.type == ']':
                        if d == 0: break
                        d -= 1; body.append(consume())
                    elif cur.type == 'NEWLINE': consume()
                    else: body.append(consume())
                consume(']')
                t_arm, f_arm = split_arms(body)
                lt, le = gen_lbl('br_t'), gen_lbl('br_e')
                fixups.append((len(code), 'b.cond', (cond_a64[ctok.val], lt)))
                code.extend(struct.pack('<I', 0xD503201F))
                emit_seq(f_arm)
                fixups.append((len(code), 'b', le))
                code.extend(struct.pack('<I', 0xD503201F))
                labels[lt] = len(code)
                emit_seq(t_arm)
                labels[le] = len(code)
                continue
            if t.type == '@':
                consume('@'); consume('[')
                while peek() and peek().type == 'NEWLINE': consume()
                ctok = consume()
                vtok = consume()
                consume(':')
                ls, lb, le = gen_lbl('lp_s'), gen_lbl('lp_b'), gen_lbl('lp_e')
                labels[ls] = len(code)
                emit_load_reg(1, vtok)
                code.extend(_a64_cmp_reg(0, 1))
                fixups.append((len(code), 'b.cond', (cond_a64[ctok.val], lb)))
                code.extend(struct.pack('<I', 0xD503201F))
                fixups.append((len(code), 'b', le))
                code.extend(struct.pack('<I', 0xD503201F))
                labels[lb] = len(code)
                compile_block(stop_at_bracket=True)
                consume(']')
                fixups.append((len(code), 'b', ls))
                code.extend(struct.pack('<I', 0xD503201F))
                labels[le] = len(code)
                continue
            consume()

    compile_block(stop_at_bracket=False)
    if is_pie_exe:
        code.extend(_a64_movz(0, 0))
        code.extend(_a64_movz(8, 93))  # Linux ARM64 SYS_exit
        code.extend(_a64_svc(0))

    # Emit AAPCS64 C ABI export wrappers + JNI trampolines for .so libraries
    exports_map = {}
    if not is_pie_exe:
        a64_frame = max(1024, ((len(symbols) * 8 + 15) // 16) * 16)
        used_pins = sorted(set(arm64_pinned.values()))
        for sname in defined_subs:
            c_lbl = f'c_exp_{sname}'
            labels[c_lbl] = len(code)
            exports_map[sname] = labels[c_lbl]
            # Preserve AAPCS64 callee-saved GPRs x19..x26 + frame pointer x29/x30
            if used_pins:
                code.extend(struct.pack('<I', 0xA9BF53F3))  # stp x19, x20, [sp, #-16]!
                code.extend(struct.pack('<I', 0xA9BF5BF5))  # stp x21, x22, [sp, #-16]!
                code.extend(struct.pack('<I', 0xA9BF63F7))  # stp x23, x24, [sp, #-16]!
                code.extend(struct.pack('<I', 0xA9BF6BF9))  # stp x25, x26, [sp, #-16]!
            code.extend(struct.pack('<I', 0xA9BF7BFD))      # stp x29, x30, [sp, #-16]!
            code.extend(struct.pack('<I', 0x910003FD))      # mov x29, sp
            if a64_frame <= 4080:
                code.extend(_a64_sub_imm(31, 31, a64_frame))
            else:
                code.extend(_a64_mov_imm64(9, a64_frame))
                code.extend(struct.pack('<I', 0xCB2963FF))  # sub sp, sp, x9
            params = param_map.get(sname)
            ptypes_sig = sig_map.get(sname, ([], 'i64'))[0]
            if params:
                int_i = 0
                fp_i = 0
                for pidx, pname in enumerate(params):
                    if pname not in symbols:
                        continue
                    ptype = ptypes_sig[pidx] if pidx < len(ptypes_sig) else 'i64'
                    if ptype == 'f64' and fp_i < 8:
                        # AAPCS64 passes f64 params in d0..d7 -> fmov x9, d<fp_i>
                        code.extend(struct.pack('<I', 0x9E660009 | (fp_i << 5)))
                        fp_i += 1
                        if pname in arm64_pinned:
                            pin = arm64_pinned[pname]
                            code.extend(struct.pack('<I', 0xAA0003E0 | (9 << 16) | pin))
                        else:
                            _emit_stur_any(9, symbols[pname][0])
                    elif int_i < 8:
                        if pname in arm64_pinned:
                            pin = arm64_pinned[pname]
                            code.extend(struct.pack('<I', 0xAA0003E0 | (int_i << 16) | pin))  # mov x_pin, x_int_i
                        else:
                            _emit_stur_any(int_i, symbols[pname][0])
                        int_i += 1
                    else:
                        # AAPCS64 stack arguments (>8 regs, or >6 JNI args): load from caller stack above saved regs
                        stk_base_off = (80 if used_pins else 16) + (int_i - 8) * 8
                        code.extend(_a64_mov_imm64(9, stk_base_off))
                        code.extend(_a64_add_reg(9, 29, 9))
                        code.extend(struct.pack('<I', 0xF9400129))  # ldr x9, [x9]
                        if pname in arm64_pinned:
                            pin = arm64_pinned[pname]
                            code.extend(struct.pack('<I', 0xAA0003E0 | (9 << 16) | pin))
                        else:
                            _emit_stur_any(9, symbols[pname][0])
                        int_i += 1
            fixups.append((len(code), 'bl', f'sub_{sname}'))
            code.extend(struct.pack('<I', 0xD503201F))
            # If function returns f64, also move x0 -> d0 (AAPCS64 FP return register!)
            if sig_map.get(sname, ([], 'i64'))[1] == 'f64':
                code.extend(struct.pack('<I', 0x9E670000))  # fmov d0, x0
            if a64_frame <= 4080:
                code.extend(_a64_add_imm(31, 31, a64_frame))
            else:
                code.extend(struct.pack('<I', 0x910003BF))  # mov sp, x29
            code.extend(struct.pack('<I', 0xA8C17BFD))      # ldp x29, x30, [sp], #16
            if used_pins:
                code.extend(struct.pack('<I', 0xA8C16BF9))  # ldp x25, x26, [sp], #16
                code.extend(struct.pack('<I', 0xA8C163F7))  # ldp x23, x24, [sp], #16
                code.extend(struct.pack('<I', 0xA8C15BF5))  # ldp x21, x22, [sp], #16
                code.extend(struct.pack('<I', 0xA8C153F3))  # ldp x19, x20, [sp], #16
            code.extend(struct.pack('<I', 0xD65F03C0))      # ret (result in x0)

            if android_pkg:
                jni_name = jni_mangle_name(android_pkg, sname)
                exports_map[jni_name] = len(code)
                # Raw JNI passthrough when first parameter is `env` (passes JNIEnv*, jclass/jobject, args... intact!)
                if params and params[0] == 'env':
                    fixups.append((len(code), 'b', c_lbl))
                    code.extend(struct.pack('<I', 0xD503201F))
                else:
                    # Standard JNI AAPCS64 trampoline: skip x0 (JNIEnv*) & x1 (jclass/jobject) -> shift x2..x7 to x0..x5
                    code.extend(struct.pack('<I', 0xAA0203E0))  # mov x0, x2
                    code.extend(struct.pack('<I', 0xAA0303E1))  # mov x1, x3
                    code.extend(struct.pack('<I', 0xAA0403E2))  # mov x2, x4
                    code.extend(struct.pack('<I', 0xAA0503E3))  # mov x3, x5
                    code.extend(struct.pack('<I', 0xAA0603E4))  # mov x4, x6
                    code.extend(struct.pack('<I', 0xAA0703E5))  # mov x5, x7
                    fixups.append((len(code), 'b', c_lbl))
                    code.extend(struct.pack('<I', 0xD503201F))

    if needs_print_int[0]:
        labels['print_int'] = len(code)
        code.extend(struct.pack('<I', 0xA9BF7BFD))
        code.extend(_a64_sub_imm(31, 31, 48))
        code.extend(struct.pack('<I', 0xAA0003E9))  # mov x9, x0
        code.extend(_a64_add_imm(10, 31, 47))
        code.extend(_a64_movz(11, 10))
        code.extend(struct.pack('<I', 0x3900014B))  # strb w11, [x10]
        code.extend(_a64_movz(12, 0))
        code.extend(struct.pack('<I', 0xF100013F))  # cmp x9, #0
        l_pos, l_dig, l_sign, l_wr = gen_lbl('pi_p'), gen_lbl('pi_d'), gen_lbl('pi_s'), gen_lbl('pi_w')
        fixups.append((len(code), 'b.cond', (10, l_pos)))
        code.extend(struct.pack('<I', 0xD503201F))
        code.extend(_a64_movz(12, 1))
        code.extend(struct.pack('<I', 0xCB0903E9))  # neg x9, x9
        labels[l_pos] = len(code)
        code.extend(_a64_movz(13, 10))
        labels[l_dig] = len(code)
        code.extend(_a64_udiv_reg(14, 9, 13))
        code.extend(_a64_msub(15, 14, 13, 9))
        code.extend(_a64_add_imm(15, 15, 48))
        code.extend(_a64_sub_imm(10, 10, 1))
        code.extend(struct.pack('<I', 0x3900014F))
        code.extend(struct.pack('<I', 0xAA0E03E9))
        code.extend(struct.pack('<I', 0xF100013F))
        fixups.append((len(code), 'b.cond', (1, l_dig)))
        code.extend(struct.pack('<I', 0xD503201F))
        labels[l_sign] = len(code)
        code.extend(struct.pack('<I', 0xF100019F))
        fixups.append((len(code), 'b.cond', (0, l_wr)))
        code.extend(struct.pack('<I', 0xD503201F))
        code.extend(_a64_movz(15, 45))
        code.extend(_a64_sub_imm(10, 10, 1))
        code.extend(struct.pack('<I', 0x3900014F))
        labels[l_wr] = len(code)
        code.extend(_a64_add_imm(2, 31, 48))
        code.extend(_a64_sub_reg(2, 2, 10))
        code.extend(struct.pack('<I', 0xAA0A03E1))
        code.extend(_a64_movz(0, 1))
        code.extend(_a64_movz(8, 64))  # Linux ARM64 SYS_write
        code.extend(_a64_svc(0))
        code.extend(_a64_add_imm(31, 31, 48))
        code.extend(struct.pack('<I', 0xA8C17BFD))
        code.extend(struct.pack('<I', 0xD65F03C0))

    rodata_base = _align_up(len(code), 8)
    for off, kind, target in fixups:
        if kind == 'b':
            disp = (labels[target] - off) >> 2
            struct.pack_into('<I', code, off, 0x14000000 | (disp & 0x03FFFFFF))
        elif kind == 'bl':
            disp = (labels[target] - off) >> 2
            struct.pack_into('<I', code, off, 0x94000000 | (disp & 0x03FFFFFF))
        elif kind == 'b.cond':
            cond, lbl = target
            disp = (labels[lbl] - off) >> 2
            struct.pack_into('<I', code, off, 0x54000000 | ((disp & 0x7FFFF) << 5) | cond)
        elif kind == 'adr_rodata':
            reg, roff = target
            rel = (rodata_base + roff) - off
            immlo = rel & 3
            immhi = (rel >> 2) & 0x7FFFF
            struct.pack_into('<I', code, off, (immlo << 29) | (0x10 << 24) | (immhi << 5) | reg)

    return bytes(code).ljust(rodata_base, b'\x00'), bytes(rodata), exports_map, symbols


def compile_android_arm64(tokens, param_map=None, sig_map=None, android_pkg=None, soname='libaxil.so', is_pie_exe=False):
    code_bytes, rodata_bytes, exports_map, symbols = _compile_android_arm64_code(
        tokens, param_map=param_map, sig_map=sig_map, android_pkg=android_pkg, is_pie_exe=is_pie_exe
    )
    so_bytes, text_off = build_android_elf64_so(
        code_bytes, rodata_bytes, exports_map, arch='arm64', soname=soname, is_pie_exe=is_pie_exe
    )
    meta = {
        'target': 'android-arm64' if is_pie_exe else 'android-arm64-so',
        'abi': 'arm64-v8a',
        'exports': sorted(exports_map.keys()),
        'symbols': symbols,
        'text_off': text_off,
        'size': len(so_bytes),
    }
    return so_bytes, meta


# =============================================================================
# Stage 12: Native Android Dalvik Executable Emitter (--target android-dex)
# Emits a valid `classes.dex` (dex\n035\0) directly from `.axil` with ZERO
# javac, ZERO kotlinc, and ZERO Android SDK — including `<clinit>()` calling
# `System.loadLibrary(lib_name)` and typed `ACC_NATIVE` JNI declarations.
# =============================================================================

def _dex_uleb128(v):
    out = bytearray()
    while True:
        b = v & 0x7F
        v >>= 7
        if v:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def _axil_type_to_jni(tname):
    return {
        'i64': 'J', 'long': 'J',
        'i32': 'I', 'int': 'I',
        'f64': 'D', 'double': 'D',
        'f32': 'F', 'float': 'F',
        'bool': 'Z',
        'void': 'V',
        'str': 'Ljava/lang/String;',
        'buf': 'Ljava/nio/ByteBuffer;',
        'arr': '[B',
    }.get(tname, 'J')


def _jni_shorty(desc):
    return desc if len(desc) == 1 else 'L'


def compile_android_dex(source_code, android_pkg='com.axil.app.AxilNative', lib_name='axil_engine'):
    """
    Compiles `.axil` source directly into a Dalvik Executable (`classes.dex`, magic `dex\\n035\\0`)
    with ZERO Java, ZERO Kotlin, and ZERO Android SDK.

    - Always emits `<android_pkg>` with `<clinit>()` calling `System.loadLibrary(lib_name)` and
      `public static native` declarations for all exported `::fn(...)` subroutines.
    - When Android UI lifecycle hooks (`nativeOnCreate`, `nativeOnDestroy`, `nativeOnBack`) or
      an `*Activity` class name are present, `<android_pkg>` automatically subclasses
      `android.app.Activity` with real Dalvik bytecode for `<init>()`, `onCreate(Bundle)`,
      `onDestroy()`, and `onBackPressed()` forwarding directly to native Axil `.so` code!
    - When WebView hooks (`nativeShouldOverrideUrl`, `nativeOnPageFinished`) are present,
      emits `<pkg>.AxilWebViewClient extends android.webkit.WebViewClient` in the same DEX.
    - When WebChrome hooks (`nativeOnProgressChanged`, `nativeOnReceivedTitle`) are present,
      emits `<pkg>.AxilWebChromeClient extends android.webkit.WebChromeClient` in the same DEX.
    """
    import re
    import zlib
    import hashlib

    pkg_parts = android_pkg.split('.')
    pkg_slash = '/'.join(pkg_parts[:-1]) if len(pkg_parts) > 1 else 'com/axil/app'
    cls_desc = 'L' + android_pkg.replace('.', '/') + ';'
    wvc_desc = f'L{pkg_slash}/AxilWebViewClient;'
    wcc_desc = f'L{pkg_slash}/AxilWebChromeClient;'

    # Collect subroutine signatures (preferring @axil_sig from preprocess_source, fallback to regex)
    sig_map = {}
    for sm in re.finditer(r'#\s*@axil_sig\s+([A-Za-z_][A-Za-z0-9_]*):([A-Za-z0-9_,]*)->([A-Za-z0-9_]+)', source_code):
        sig_map[sm.group(1)] = ([p for p in sm.group(2).split(',') if p], sm.group(3))
    param_names_map = {}
    for pm in re.finditer(r'#\s*@axil_params\s+([A-Za-z_][A-Za-z0-9_]*):([A-Za-z0-9_,]+)', source_code):
        param_names_map[pm.group(1)] = [p for p in pm.group(2).split(',') if p]

    # Well-known Java-free UI hook JNI signatures (overriding default J params when defined in .axil)
    UI_HOOK_SIGS = {
        'nativeOnCreate': (['Landroid/app/Activity;', 'Landroid/os/Bundle;'], 'V'),
        'nativeOnDestroy': (['Landroid/app/Activity;'], 'V'),
        'nativeOnBack': (['Landroid/app/Activity;'], 'I'),
        'nativeShouldOverrideUrl': (['Landroid/webkit/WebView;', 'Ljava/lang/String;'], 'Z'),
        'nativeOnPageFinished': (['Landroid/webkit/WebView;', 'Ljava/lang/String;'], 'V'),
        'nativeOnProgressChanged': (['Landroid/webkit/WebView;', 'I'], 'V'),
        'nativeOnReceivedTitle': (['Landroid/webkit/WebView;', 'Ljava/lang/String;'], 'V'),
    }

    native_methods = []  # list of (name, [jni_param_descs], jni_ret_desc)
    seen = set()
    for m in re.finditer(r'::([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(([^)]*)\))?\s*(?:->\s*([A-Za-z0-9_]+)\s*)?\[', source_code):
        fn = m.group(1)
        if fn.startswith('_') or fn in seen:
            continue
        seen.add(fn)
        if fn in UI_HOOK_SIGS:
            jni_params, jni_ret = UI_HOOK_SIGS[fn]
        elif fn in sig_map:
            ptypes, rtype = sig_map[fn]
            pnames = param_names_map.get(fn, [])
            if pnames and pnames[0] == 'env':
                ptypes = ptypes[2:]
            jni_params = [_axil_type_to_jni(t) for t in ptypes]
            jni_ret = _axil_type_to_jni(rtype)
        elif m.group(2) is not None:
            raw_p = [p.strip() for p in m.group(2).split(',') if p.strip()]
            rtype = (m.group(3) or 'i64').strip()
            pnames = []
            ptypes = []
            for rp in raw_p:
                if ':' in rp:
                    pn, pt = rp.split(':', 1)
                    pnames.append(pn.strip()); ptypes.append(pt.strip())
                else:
                    pnames.append(rp); ptypes.append('i64')
            if pnames and pnames[0] == 'env':
                ptypes = ptypes[2:]
            jni_params = [_axil_type_to_jni(t) for t in ptypes]
            jni_ret = _axil_type_to_jni(rtype)
        else:
            jni_params = ['J']
            jni_ret = 'J'
        native_methods.append((fn, jni_params, jni_ret))

    has_activity = (
        android_pkg.endswith('Activity')
        or any(fn in seen for fn in ('nativeOnCreate', 'nativeOnDestroy', 'nativeOnBack'))
    )
    has_webview_client = any(fn in seen for fn in ('nativeShouldOverrideUrl', 'nativeOnPageFinished'))
    has_webchrome_client = any(fn in seen for fn in ('nativeOnProgressChanged', 'nativeOnReceivedTitle'))

    # Collect strings, types, protos, methods across all emitted classes
    strings = {
        cls_desc,
        'Ljava/lang/Object;',
        'Ljava/lang/System;',
        'Ljava/lang/String;',
        'V',
        'VL',
        '<clinit>',
        'loadLibrary',
        lib_name,
    }
    types = {cls_desc, 'Ljava/lang/Object;', 'Ljava/lang/System;', 'Ljava/lang/String;', 'V'}
    protos = {('V', (), 'V'), ('V', ('Ljava/lang/String;',), 'VL')}
    method_tuples = [
        ('Ljava/lang/System;', 'loadLibrary', ('V', ('Ljava/lang/String;',))),
        (cls_desc, '<clinit>', ('V', ())),
    ]

    def _reg_proto(ret_d, param_ds):
        types.add(ret_d)
        strings.add(ret_d)
        for pd in param_ds:
            types.add(pd)
            strings.add(pd)
        shorty = _jni_shorty(ret_d) + ''.join(_jni_shorty(pd) for pd in param_ds)
        strings.add(shorty)
        p = (ret_d, tuple(param_ds), shorty)
        protos.add(p)
        return (ret_d, tuple(param_ds))

    def _reg_method(c_d, m_n, ret_d, param_ds):
        types.add(c_d)
        strings.add(c_d)
        strings.add(m_n)
        pk = _reg_proto(ret_d, param_ds)
        mt = (c_d, m_n, pk)
        method_tuples.append(mt)
        return mt

    for fn, jp, jr in native_methods:
        _reg_method(cls_desc, fn, jr, jp)

    if has_activity:
        _reg_method('Landroid/app/Activity;', '<init>', 'V', ())
        _reg_method(cls_desc, '<init>', 'V', ())
        if 'nativeOnCreate' in seen:
            _reg_method('Landroid/app/Activity;', 'onCreate', 'V', ('Landroid/os/Bundle;',))
            _reg_method(cls_desc, 'onCreate', 'V', ('Landroid/os/Bundle;',))
        if 'nativeOnDestroy' in seen:
            _reg_method('Landroid/app/Activity;', 'onDestroy', 'V', ())
            _reg_method(cls_desc, 'onDestroy', 'V', ())
        if 'nativeOnBack' in seen:
            _reg_method('Landroid/app/Activity;', 'onBackPressed', 'V', ())
            _reg_method(cls_desc, 'onBackPressed', 'V', ())

    if has_webview_client:
        _reg_method('Landroid/webkit/WebViewClient;', '<init>', 'V', ())
        _reg_method(wvc_desc, '<init>', 'V', ())
        if 'nativeShouldOverrideUrl' in seen:
            _reg_method(wvc_desc, 'shouldOverrideUrlLoading', 'Z', ('Landroid/webkit/WebView;', 'Ljava/lang/String;'))
        if 'nativeOnPageFinished' in seen:
            _reg_method(wvc_desc, 'onPageFinished', 'V', ('Landroid/webkit/WebView;', 'Ljava/lang/String;'))

    if has_webchrome_client:
        _reg_method('Landroid/webkit/WebChromeClient;', '<init>', 'V', ())
        _reg_method(wcc_desc, '<init>', 'V', ())
        if 'nativeOnProgressChanged' in seen:
            _reg_method(wcc_desc, 'onProgressChanged', 'V', ('Landroid/webkit/WebView;', 'I'))
        if 'nativeOnReceivedTitle' in seen:
            _reg_method(wcc_desc, 'onReceivedTitle', 'V', ('Landroid/webkit/WebView;', 'Ljava/lang/String;'))

    sorted_strings = sorted(strings, key=lambda s: s.encode('utf-8'))
    str_idx = {s: i for i, s in enumerate(sorted_strings)}

    sorted_types = sorted(types, key=lambda t: str_idx[t])
    type_idx = {t: i for i, t in enumerate(sorted_types)}

    sorted_protos = sorted(
        protos,
        key=lambda p: (type_idx[p[0]], tuple(type_idx[x] for x in p[1]))
    )
    proto_idx = {(p[0], p[1]): i for i, p in enumerate(sorted_protos)}

    sorted_methods = sorted(
        set(method_tuples),
        key=lambda mt: (type_idx[mt[0]], str_idx[mt[1]], proto_idx[mt[2]])
    )
    method_idx = {mt: i for i, mt in enumerate(sorted_methods)}

    class_count = 1 + (1 if has_webview_client else 0) + (1 if has_webchrome_client else 0)

    # Calculate header & ID table offsets
    HEADER_SIZE = 0x70
    str_ids_off = HEADER_SIZE
    type_ids_off = str_ids_off + len(sorted_strings) * 4
    proto_ids_off = type_ids_off + len(sorted_types) * 4
    method_ids_off = proto_ids_off + len(sorted_protos) * 12
    class_defs_off = method_ids_off + len(sorted_methods) * 8
    data_off = class_defs_off + class_count * 32

    data_buf = bytearray()

    def _align_data(a):
        while (data_off + len(data_buf)) % a != 0:
            data_buf.append(0)

    # 1. type_list items (4-byte aligned) for protos with parameters
    type_list_offs = {}
    type_list_start = None
    type_list_count = 0
    for ret_d, p_descs, _shorty in sorted_protos:
        if p_descs:
            _align_data(4)
            off = data_off + len(data_buf)
            if type_list_start is None:
                type_list_start = off
            type_list_count += 1
            type_list_offs[(ret_d, p_descs)] = off
            data_buf.extend(struct.pack('<I', len(p_descs)))
            for pd in p_descs:
                data_buf.extend(struct.pack('<H', type_idx[pd]))

    # 2. code_item section (4-byte aligned)
    code_items_start = None
    code_items_count = 0

    def _emit_code_item(regs, ins_cnt, outs_cnt, insns_bytes):
        nonlocal code_items_start, code_items_count
        _align_data(4)
        off = data_off + len(data_buf)
        if code_items_start is None:
            code_items_start = off
        code_items_count += 1
        data_buf.extend(struct.pack('<HHHHII', regs, ins_cnt, outs_cnt, 0, 0, len(insns_bytes) // 2))
        data_buf.extend(insns_bytes)
        return off

    # <clinit>(): const-string v0, lib_name; invoke-static {v0}, System.loadLibrary; return-void
    lib_sidx = str_idx[lib_name]
    loadlib_midx = method_idx[('Ljava/lang/System;', 'loadLibrary', ('V', ('Ljava/lang/String;',)))]
    clinit_code_off = _emit_code_item(
        1, 0, 1,
        struct.pack('<HHHHHH', 0x001A, lib_sidx, 0x1071, loadlib_midx, 0x0000, 0x000E),
    )

    act_direct = [(method_idx[(cls_desc, '<clinit>', ('V', ()))], 0x10008, clinit_code_off)]
    act_virtual = []

    if has_activity:
        super_init = method_idx[('Landroid/app/Activity;', '<init>', ('V', ()))]
        init_off = _emit_code_item(1, 1, 1, struct.pack('<HHHH', 0x1070, super_init, 0x0000, 0x000E))
        act_direct.append((method_idx[(cls_desc, '<init>', ('V', ()))], 0x10001, init_off))

        if 'nativeOnCreate' in seen:
            sup_oc = method_idx[('Landroid/app/Activity;', 'onCreate', ('V', ('Landroid/os/Bundle;',)))]
            nat_oc = method_idx[(cls_desc, 'nativeOnCreate', ('V', ('Landroid/app/Activity;', 'Landroid/os/Bundle;')))]
            oc_off = _emit_code_item(
                2, 2, 2,
                struct.pack('<HHHHHHH', 0x206F, sup_oc, 0x0010, 0x2071, nat_oc, 0x0010, 0x000E),
            )
            act_virtual.append((method_idx[(cls_desc, 'onCreate', ('V', ('Landroid/os/Bundle;',)))], 0x0004, oc_off))

        if 'nativeOnDestroy' in seen:
            nat_od = method_idx[(cls_desc, 'nativeOnDestroy', ('V', ('Landroid/app/Activity;',)))]
            sup_od = method_idx[('Landroid/app/Activity;', 'onDestroy', ('V', ()))]
            od_off = _emit_code_item(
                1, 1, 1,
                struct.pack('<HHHHHHH', 0x1071, nat_od, 0x0000, 0x106F, sup_od, 0x0000, 0x000E),
            )
            act_virtual.append((method_idx[(cls_desc, 'onDestroy', ('V', ()))], 0x0004, od_off))

        if 'nativeOnBack' in seen:
            nat_ob = method_idx[(cls_desc, 'nativeOnBack', ('I', ('Landroid/app/Activity;',)))]
            sup_ob = method_idx[('Landroid/app/Activity;', 'onBackPressed', ('V', ()))]
            # invoke-static {v1}, nativeOnBack; move-result v0; if-nez v0, +5; invoke-super {v1}, onBackPressed; return-void
            ob_off = _emit_code_item(
                2, 1, 1,
                struct.pack('<HHHHHHHHHH', 0x1071, nat_ob, 0x0001, 0x000A, 0x0039, 0x0005, 0x106F, sup_ob, 0x0001, 0x000E),
            )
            act_virtual.append((method_idx[(cls_desc, 'onBackPressed', ('V', ()))], 0x0001, ob_off))

    for fn, jp, jr in native_methods:
        mid = method_idx[(cls_desc, fn, (jr, tuple(jp)))]
        act_direct.append((mid, 0x0109, 0))  # ACC_PUBLIC | ACC_STATIC | ACC_NATIVE

    wvc_direct, wvc_virtual = [], []
    if has_webview_client:
        sup_wvc = method_idx[('Landroid/webkit/WebViewClient;', '<init>', ('V', ()))]
        wvc_init = _emit_code_item(1, 1, 1, struct.pack('<HHHH', 0x1070, sup_wvc, 0x0000, 0x000E))
        wvc_direct.append((method_idx[(wvc_desc, '<init>', ('V', ()))], 0x10001, wvc_init))
        if 'nativeShouldOverrideUrl' in seen:
            nat_su = method_idx[(cls_desc, 'nativeShouldOverrideUrl', ('Z', ('Landroid/webkit/WebView;', 'Ljava/lang/String;')))]
            su_off = _emit_code_item(
                4, 3, 2,
                struct.pack('<HHHHH', 0x2071, nat_su, 0x0032, 0x000A, 0x000F),
            )
            wvc_virtual.append((method_idx[(wvc_desc, 'shouldOverrideUrlLoading', ('Z', ('Landroid/webkit/WebView;', 'Ljava/lang/String;')))], 0x0001, su_off))
        if 'nativeOnPageFinished' in seen:
            nat_pf = method_idx[(cls_desc, 'nativeOnPageFinished', ('V', ('Landroid/webkit/WebView;', 'Ljava/lang/String;')))]
            pf_off = _emit_code_item(
                3, 3, 2,
                struct.pack('<HHHH', 0x2071, nat_pf, 0x0021, 0x000E),
            )
            wvc_virtual.append((method_idx[(wvc_desc, 'onPageFinished', ('V', ('Landroid/webkit/WebView;', 'Ljava/lang/String;')))], 0x0001, pf_off))

    wcc_direct, wcc_virtual = [], []
    if has_webchrome_client:
        sup_wcc = method_idx[('Landroid/webkit/WebChromeClient;', '<init>', ('V', ()))]
        wcc_init = _emit_code_item(1, 1, 1, struct.pack('<HHHH', 0x1070, sup_wcc, 0x0000, 0x000E))
        wcc_direct.append((method_idx[(wcc_desc, '<init>', ('V', ()))], 0x10001, wcc_init))
        if 'nativeOnProgressChanged' in seen:
            nat_pc = method_idx[(cls_desc, 'nativeOnProgressChanged', ('V', ('Landroid/webkit/WebView;', 'I')))]
            pc_off = _emit_code_item(
                3, 3, 2,
                struct.pack('<HHHH', 0x2071, nat_pc, 0x0021, 0x000E),
            )
            wcc_virtual.append((method_idx[(wcc_desc, 'onProgressChanged', ('V', ('Landroid/webkit/WebView;', 'I')))], 0x0001, pc_off))
        if 'nativeOnReceivedTitle' in seen:
            nat_rt = method_idx[(cls_desc, 'nativeOnReceivedTitle', ('V', ('Landroid/webkit/WebView;', 'Ljava/lang/String;')))]
            rt_off = _emit_code_item(
                3, 3, 2,
                struct.pack('<HHHH', 0x2071, nat_rt, 0x0021, 0x000E),
            )
            wcc_virtual.append((method_idx[(wcc_desc, 'onReceivedTitle', ('V', ('Landroid/webkit/WebView;', 'Ljava/lang/String;')))], 0x0001, rt_off))

    # 3. string_data_item section
    str_data_start = data_off + len(data_buf)
    str_data_offs = []
    for s in sorted_strings:
        str_data_offs.append(data_off + len(data_buf))
        b = s.encode('utf-8')
        utf16_len = len(s.encode('utf-16-le')) // 2
        data_buf.extend(_dex_uleb128(utf16_len))
        data_buf.extend(b)
        data_buf.append(0)

    # 4. class_data_item section (1 per emitted class)
    class_data_start = data_off + len(data_buf)

    def _emit_class_data(direct_ms, virtual_ms):
        off = data_off + len(data_buf)
        direct_ms = sorted(direct_ms, key=lambda x: x[0])
        virtual_ms = sorted(virtual_ms, key=lambda x: x[0])
        data_buf.extend(_dex_uleb128(0))
        data_buf.extend(_dex_uleb128(0))
        data_buf.extend(_dex_uleb128(len(direct_ms)))
        data_buf.extend(_dex_uleb128(len(virtual_ms)))
        for mlist in (direct_ms, virtual_ms):
            prev = 0
            for mid, acc, coff in mlist:
                data_buf.extend(_dex_uleb128(mid - prev))
                data_buf.extend(_dex_uleb128(acc))
                data_buf.extend(_dex_uleb128(coff))
                prev = mid
        return off

    act_cd_off = _emit_class_data(act_direct, act_virtual)
    wvc_cd_off = _emit_class_data(wvc_direct, wvc_virtual) if has_webview_client else 0
    wcc_cd_off = _emit_class_data(wcc_direct, wcc_virtual) if has_webchrome_client else 0

    # 5. map_list (4-byte aligned)
    _align_data(4)
    map_off = data_off + len(data_buf)
    map_items = [
        (0x0000, 1, 0),
        (0x0001, len(sorted_strings), str_ids_off),
        (0x0002, len(sorted_types), type_ids_off),
        (0x0003, len(sorted_protos), proto_ids_off),
        (0x0005, len(sorted_methods), method_ids_off),
        (0x0006, class_count, class_defs_off),
    ]
    if type_list_count:
        map_items.append((0x1001, type_list_count, type_list_start))
    map_items.extend([
        (0x2001, code_items_count, code_items_start),
        (0x2002, len(sorted_strings), str_data_start),
        (0x2000, class_count, class_data_start),
        (0x1000, 1, map_off),
    ])
    data_buf.extend(struct.pack('<I', len(map_items)))
    for mtype, mcnt, moff in map_items:
        data_buf.extend(struct.pack('<HHII', mtype, 0, mcnt, moff))

    # Assemble ID tables
    str_ids = b''.join(struct.pack('<I', off) for off in str_data_offs)
    type_ids = b''.join(struct.pack('<I', str_idx[t]) for t in sorted_types)
    proto_ids = b''.join(
        struct.pack('<III', str_idx[shorty], type_idx[ret_d], type_list_offs.get((ret_d, p_descs), 0))
        for ret_d, p_descs, shorty in sorted_protos
    )
    method_ids = b''.join(
        struct.pack('<HHI', type_idx[c_d], proto_idx[p_k], str_idx[m_n])
        for c_d, m_n, p_k in sorted_methods
    )

    def _pack_class_def(c_desc, acc, sup_desc, cd_off):
        return struct.pack(
            '<IIIIIIII',
            type_idx[c_desc], acc, type_idx[sup_desc], 0, 0xFFFFFFFF, 0, cd_off, 0,
        )

    emitted_classes = [android_pkg]
    class_defs = bytearray()
    act_super = 'Landroid/app/Activity;' if has_activity else 'Ljava/lang/Object;'
    act_acc = 0x0001 if has_activity else 0x0011
    class_defs.extend(_pack_class_def(cls_desc, act_acc, act_super, act_cd_off))
    if has_webview_client:
        emitted_classes.append(f'{pkg_slash.replace("/", ".")}.AxilWebViewClient')
        class_defs.extend(_pack_class_def(wvc_desc, 0x0001, 'Landroid/webkit/WebViewClient;', wvc_cd_off))
    if has_webchrome_client:
        emitted_classes.append(f'{pkg_slash.replace("/", ".")}.AxilWebChromeClient')
        class_defs.extend(_pack_class_def(wcc_desc, 0x0001, 'Landroid/webkit/WebChromeClient;', wcc_cd_off))

    body = str_ids + type_ids + proto_ids + method_ids + bytes(class_defs) + bytes(data_buf)
    file_size = HEADER_SIZE + len(body)
    hdr_tail = struct.pack(
        '<IIIIIIIIIIIIIIIIIIII',
        file_size, HEADER_SIZE, 0x12345678,
        0, 0, map_off,
        len(sorted_strings), str_ids_off,
        len(sorted_types), type_ids_off,
        len(sorted_protos), proto_ids_off,
        0, 0,
        len(sorted_methods), method_ids_off,
        class_count, class_defs_off,
        len(data_buf), data_off,
    )
    sha1 = hashlib.sha1(hdr_tail + body).digest()
    checksum = zlib.adler32(sha1 + hdr_tail + body) & 0xFFFFFFFF
    dex_bytes = b'dex\n035\x00' + struct.pack('<I', checksum) + sha1 + hdr_tail + body
    meta = {
        'target': 'android-dex',
        'class': android_pkg,
        'classes': emitted_classes,
        'lib_name': lib_name,
        'methods': [m[0] for m in native_methods],
        'has_activity': has_activity,
        'has_webview_client': has_webview_client,
        'has_webchrome_client': has_webchrome_client,
        'size': len(dex_bytes),
    }
    return dex_bytes, meta


def validate_dex(data):
    """Independently validates a Dalvik Executable (`classes.dex`, `dex\\n035\\0`)."""
    import zlib
    import hashlib
    if len(data) < 112 or data[:8] != b'dex\n035\x00':
        raise ValueError("Invalid DEX magic (expected dex\\n035\\0)")
    checksum = struct.unpack_from('<I', data, 8)[0]
    expected_ck = zlib.adler32(data[12:]) & 0xFFFFFFFF
    if checksum != expected_ck:
        raise ValueError(f"DEX Adler-32 checksum mismatch: got 0x{checksum:08x}, expected 0x{expected_ck:08x}")
    sig = data[12:32]
    expected_sig = hashlib.sha1(data[32:]).digest()
    if sig != expected_sig:
        raise ValueError("DEX SHA-1 signature mismatch")
    file_size, hdr_size, endian = struct.unpack_from('<III', data, 32)
    if file_size != len(data) or hdr_size != 0x70 or endian != 0x12345678:
        raise ValueError(f"Invalid DEX header fields: file_size={file_size}, hdr_size={hdr_size}, endian=0x{endian:x}")
    str_cnt, str_off, typ_cnt, typ_off, pro_cnt, pro_off = struct.unpack_from('<IIIIII', data, 56)
    met_cnt, met_off, cls_cnt, cls_off = struct.unpack_from('<IIII', data, 88)
    if cls_cnt < 1 or met_cnt < 1 or str_cnt < 1:
        raise ValueError("DEX missing required classes/methods/strings")

    # Decode strings and verify strict lexicographical sort order (required by ART dex2oat!)
    strings = []
    for i in range(str_cnt):
        s_off = struct.unpack_from('<I', data, str_off + i * 4)[0]
        p = s_off
        while data[p] & 0x80:
            p += 1
        p += 1
        end = data.index(b'\x00', p)
        strings.append(data[p:end].decode('utf-8'))
    if strings != sorted(strings, key=lambda s: s.encode('utf-8')):
        raise ValueError("DEX string_ids not sorted lexicographically")

    return {
        'format': 'Dalvik DEX (035)',
        'file_size': file_size,
        'strings': strings,
        'class_count': cls_cnt,
        'method_count': met_cnt,
    }
