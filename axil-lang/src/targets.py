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


def compile_darwin_macho64(tokens, arch='arm64'):
    """
    Emits a page-aligned 64-bit Mach-O executable for macOS (arm64 or x86_64)
    with __PAGEZERO, __TEXT (__text), __LINKEDIT, LC_MAIN, LC_LOAD_DYLIB
    (/usr/lib/libSystem.B.dylib), and an embedded SHA-256 ad-hoc LC_CODE_SIGNATURE.
    """
    if arch not in ('arm64', 'x86_64'):
        raise ValueError(f"Unsupported Darwin arch: {arch}")

    PAGE = 0x1000
    is_arm = (arch == 'arm64')
    cpu_type = 0x0100000C if is_arm else 0x01000007
    cpu_subtype = 0 if is_arm else 3

    code = bytearray()
    rodata = bytearray()
    for t in tokens:
        if t.type == 'STRING':
            rodata.extend(t.val.encode('utf-8'))

    code_offset = 0x400
    rodata_offset = 0x500

    if is_arm:
        # AArch64 direct Darwin syscall: write(1, msg, len) + exit(0)
        # Uses PC-relative ADR for ASLR/PIE safety + X0..X2, X16, svc #0x80
        code.extend(_a64_movz(0, 1))
        if rodata:
            rel = rodata_offset - (code_offset + len(code))
            immlo = rel & 0x3
            immhi = (rel >> 2) & 0x7FFFF
            code.extend(struct.pack('<I', 0x10000001 | (immlo << 29) | (immhi << 5)))  # adr x1, #rel
            code.extend(_a64_movz(2, len(rodata)))
            code.extend(_a64_movz(16, 4))  # SYS_write
            code.extend(_a64_svc(0x80))
        code.extend(_a64_movz(0, 0))
        code.extend(_a64_movz(16, 1))  # SYS_exit
        code.extend(_a64_svc(0x80))
        code.extend(_a64_ret())
    else:
        # x86-64 direct Darwin syscall (0x2000000 | nr) with RIP-relative lea rsi
        code.extend(b'\xbf\x01\x00\x00\x00')  # mov edi, 1
        if rodata:
            rip_after_lea = code_offset + len(code) + 7
            code.extend(b'\x48\x8d\x35' + struct.pack('<i', rodata_offset - rip_after_lea))  # lea rsi, [rip + rel32]
            code.extend(b'\x48\xc7\xc0\x04\x00\x00\x02')  # mov rax, 0x2000004 (write)
            code.extend(b'\xba' + struct.pack('<I', len(rodata)))
            code.extend(b'\x0f\x05')
        code.extend(b'\x31\xff')  # xor edi, edi
        code.extend(b'\xb8\x01\x00\x00\x02')  # mov eax, 0x2000001 (exit)
        code.extend(b'\x0f\x05')
    text_seg_size = PAGE
    linkedit_offset = PAGE

    # Build load commands
    # 1. LC_SEGMENT_64 __PAGEZERO (72B)
    lc_pagezero = struct.pack('<II16sQQQQIIII',
        0x19, 72, b'__PAGEZERO', 0, 0x100000000, 0, 0, 0, 0, 0, 0)

    # 2. LC_SEGMENT_64 __TEXT (72B) + section_64 __text (80B) = 152B
    lc_text_hdr = struct.pack('<II16sQQQQIIII',
        0x19, 152, b'__TEXT', 0x100000000, text_seg_size, 0, text_seg_size, 7, 5, 1, 0)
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
        prefix = (prefix + bytes(code)).ljust(0x500, b'\x00')
        prefix = (prefix + bytes(rodata)).ljust(PAGE, b'\x00')
        return prefix, prefix + sig_bytes

    # Two-pass: compute real SHA-256 signature over the exact page-aligned prefix
    dummy_prefix, _ = _assemble(b'')
    real_sig = _build_macho_adhoc_signature(dummy_prefix, 'axil.out')
    final_prefix, macho_bytes = _assemble(real_sig)
    # Re-sign final bytes in case linkedit_size changed any header byte
    real_sig = _build_macho_adhoc_signature(final_prefix, 'axil.out')
    _, macho_bytes = _assemble(real_sig)

    meta = {
        'target': f'darwin-{arch}',
        'code_size': len(code),
        'sig_size': len(real_sig),
        'size': len(macho_bytes),
    }
    return macho_bytes, meta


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
    'GetCommandLineA',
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
    #   Parses GetCommandLineA() into scratch 0x69F000, splits argv[0..3]
    #   handling double-quoted paths, returns:
    #     r12 = argc, r13 = argv[1], r14 = argv[2], r15 = argv[3]
    # ------------------------------------------------------------------
    asm.label('_win_init_args')
    asm.emit(b'\x55\x48\x89\xE5\x48\x83\xE4\xF0\x48\x83\xEC\x20', 'push rbp; mov rbp, rsp; and rsp, -16; sub rsp, 32')
    call_iat('GetCommandLineA')
    # rsi = src (GetCommandLineA result), rdi = dst (0x69F000), rbx = argv_slots (0x69FE00)
    asm.emit(b'\x48\x89\xC6', 'mov rsi, rax')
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
    asm.emit(b'\x48\x89\xE5\x48\x83\xE4\xF0\x48\x83\xEC\x50', 'mov rbp, rsp; and rsp, -16; sub rsp, 0x50')
    # Save original Linux args into [rsp+0x38..0x48]
    # [rsp+0x38] = rdi (a1), [rsp+0x40] = rsi (a2), [rsp+0x48] = rdx (a3), [rsp+0x30] = bytes_io
    asm.emit(b'\x48\x89\x7C\x24\x38', 'mov [rsp+0x38], rdi')
    asm.emit(b'\x48\x89\x74\x24\x40', 'mov [rsp+0x40], rsi')
    asm.emit(b'\x48\x89\x54\x24\x48', 'mov [rsp+0x48], rdx')

    asm.emit(b'\x48\x83\xF8\x00', 'cmp rax, 0 ; sys_read')
    asm.j_cond(0x84, '_ws_read', 'je')
    asm.emit(b'\x48\x83\xF8\x01', 'cmp rax, 1 ; sys_write')
    asm.j_cond(0x84, '_ws_write', 'je')
    asm.emit(b'\x48\x83\xF8\x03', 'cmp rax, 3 ; sys_close')
    asm.j_cond(0x84, '_ws_close', 'je')
    asm.emit(b'\x48\x83\xF8\x3C', 'cmp rax, 60 ; sys_exit')
    asm.j_cond(0x84, '_ws_exit', 'je')
    asm.emit(b'\x48\x3D\x01\x01\x00\x00', 'cmp rax, 257 ; sys_openat')
    asm.j_cond(0x84, '_ws_openat', 'je')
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
