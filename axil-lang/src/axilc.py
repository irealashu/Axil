#!/usr/bin/env python3
"""
Axil Native Compiler (axilc) v1.3
Compiles Axil stream programs directly into Linux x86-64 ELF executables.
Zero external dependencies (pure Python standard library: sys, struct, os, re).
"""

import sys
import os
import struct
import re
import array

VERSION = "2.0"


# ---------------------------------------------------------------------------
# Phase 1: Compact 32-Bit Linear Stream IR (V-ISA) & Linear-Scan Analysis
# Instruction word: [opcode:8][dst_vreg:4][src_vreg:4][imm16:16]
# ---------------------------------------------------------------------------
IR_NOP    = 0x00
IR_CONST  = 0x01
IR_LOAD   = 0x02
IR_STORE  = 0x03
IR_ADD    = 0x04
IR_SUB    = 0x05
IR_MUL    = 0x06
IR_DIV    = 0x07
IR_MOD    = 0x08
IR_AND    = 0x09
IR_OR     = 0x0A
IR_XOR    = 0x0B
IR_SHL    = 0x0C
IR_SHR    = 0x0D
IR_CALL   = 0x0E
IR_RET    = 0x0F
IR_SYS    = 0x10
IR_BRANCH = 0x11
IR_LOOP   = 0x12
IR_SINK   = 0x13

IR_NAMES = {
    IR_NOP: 'NOP', IR_CONST: 'CONST', IR_LOAD: 'LOAD', IR_STORE: 'STORE',
    IR_ADD: 'ADD', IR_SUB: 'SUB', IR_MUL: 'MUL', IR_DIV: 'DIV', IR_MOD: 'MOD',
    IR_AND: 'AND', IR_OR: 'OR', IR_XOR: 'XOR', IR_SHL: 'SHL', IR_SHR: 'SHR',
    IR_CALL: 'CALL', IR_RET: 'RET', IR_SYS: 'SYS', IR_BRANCH: 'BR',
    IR_LOOP: 'LOOP', IR_SINK: 'SINK',
}

# Physical registers pinned for hot variables V0..V7:
#   - R12..R15 (always safe)
#   - R8..R9   (safe when no 5-6 arg $$ syscall; saved by print_int)
#   - R10, RSI (safe when no $$ syscall; saved by print_int & pow_int)
PINNED_REGS = [
    ('r12', 12),
    ('r13', 13),
    ('r14', 14),
    ('r15', 15),
    ('r8',  8),
    ('r9',  9),
    ('r10', 10),
    ('rsi', 6),
]
BUILTIN_SYMS = {'arg1', 'arg2', 'arg3', 'argc'}


class IRStream:
    """Structure-of-Arrays compact 32-bit V-ISA instruction stream."""
    __slots__ = ('words', 'lines')

    def __init__(self):
        self.words = array.array('I')
        self.lines = array.array('I')

    def emit(self, opcode, dst=0, src=0, imm16=0, line=0):
        word = (
            ((opcode & 0xFF) << 24)
            | ((dst & 0x0F) << 20)
            | ((src & 0x0F) << 16)
            | (imm16 & 0xFFFF)
        )
        self.words.append(word)
        self.lines.append(line & 0xFFFFFFFF)
        return len(self.words) - 1

    def format_dump(self, vreg_names=None):
        vreg_names = vreg_names or {}
        out = []
        for idx, w in enumerate(self.words):
            op = (w >> 24) & 0xFF
            dst = (w >> 20) & 0x0F
            src = (w >> 16) & 0x0F
            imm = w & 0xFFFF
            if imm >= 0x8000:
                imm -= 0x10000
            name = IR_NAMES.get(op, f'OP_{op:02X}')
            d_s = vreg_names.get(dst, f'v{dst}') if dst else 'acc'
            s_s = vreg_names.get(src, f'v{src}') if src else 'acc'
            out.append(f"  {idx:04d}: {name:<6} {d_s:<8} {s_s:<8} imm={imm:<6} ; 0x{w:08x}")
        return out


def analyze_program(tokens):
    """
    Single linear pass over tokens building:
      - compact 32-bit IRStream
      - liveness intervals (first_def, last_use) & ref counts per variable
      - call graph & cycle detection for on-demand recursive stack frames
      - subroutine write sets (variables assigned via '>' inside each ::sub)
      - linear-scan pinned register map (var_name -> (reg_name, reg_num))
    """
    ir = IRStream()
    vreg_of = {}
    first_def = {}
    last_use = {}
    ref_count = {}
    call_graph = {}
    sub_writes = {}
    top_level_calls = set()
    unsafe_reuse_vars = set()
    builtin_seen = set()

    op_to_ir = {
        '+': IR_ADD, '-': IR_SUB, '*': IR_MUL, '/': IR_DIV, '%': IR_MOD,
        '&': IR_AND, '||': IR_OR, '^': IR_XOR, '<<': IR_SHL, '>>': IR_SHR,
    }

    def get_vreg(name):
        if name not in vreg_of:
            # Cap visual vreg field at 15 (4-bit V-ISA field)
            vreg_of[name] = min(len(vreg_of) + 1, 15)
        return vreg_of[name]

    loop_depth = [0]

    def mark_use(name, idx):
        if name in BUILTIN_SYMS:
            builtin_seen.add(name)
            return
        if name not in first_def:
            first_def[name] = idx
        last_use[name] = idx
        ref_count[name] = ref_count.get(name, 0) + (10 ** min(loop_depth[0], 3))

    def mark_def(name, idx, cur_sub):
        if name in BUILTIN_SYMS:
            builtin_seen.add(name)
            return
        if name not in first_def:
            first_def[name] = idx
        last_use[name] = idx
        ref_count[name] = ref_count.get(name, 0) + (10 ** min(loop_depth[0], 3))
        if cur_sub is not None:
            sub_writes.setdefault(cur_sub, set()).add(name)

    cur_sub = None
    depth = 0
    sub_depth = None
    loop_depths_stack = []
    pending_loop = False
    i = 0
    n = len(tokens)

    while i < n:
        t = tokens[i]
        tt = t.type
        if tt == '::' and i + 2 < n and tokens[i + 1].type == 'IDENT' and tokens[i + 2].type == '[':
            cur_sub = tokens[i + 1].val
            call_graph.setdefault(cur_sub, set())
            sub_writes.setdefault(cur_sub, set())
            sub_depth = depth
            depth += 1
            i += 3
            continue
        if tt == '@':
            pending_loop = True
            ir.emit(IR_LOOP, line=t.line)
            i += 1
            continue
        if tt == '[':
            if pending_loop:
                loop_depths_stack.append(depth)
                loop_depth[0] += 1
                pending_loop = False
            depth += 1
            i += 1
            continue
        if tt == ']':
            depth -= 1
            if loop_depths_stack and loop_depths_stack[-1] == depth:
                loop_depths_stack.pop()
                loop_depth[0] -= 1
            if cur_sub is not None and depth == sub_depth:
                ir.emit(IR_RET, line=t.line)
                cur_sub = None
                sub_depth = None
            i += 1
            continue
        if tt == '->' and i + 1 < n and tokens[i + 1].type == 'IDENT':
            target = tokens[i + 1].val
            if cur_sub is not None:
                call_graph.setdefault(cur_sub, set()).add(target)
            else:
                top_level_calls.add(target)
            ir.emit(IR_CALL, imm16=hash(target) & 0xFFFF, line=t.line)
            i += 2
            continue
        if tt == '>' and i + 1 < n and tokens[i + 1].type == 'IDENT':
            # Distinguish store ('> ident') from comparison ('? [ > ident :' or '@ [ > ident :')
            pi = i - 1
            while pi >= 0 and tokens[pi].type == 'NEWLINE':
                pi -= 1
            if pi >= 0 and tokens[pi].type == '[':
                i += 1
                continue
            name = tokens[i + 1].val
            ir_idx = ir.emit(IR_STORE, dst=get_vreg(name), line=t.line)
            mark_def(name, ir_idx, cur_sub)
            i += 2
            continue
        if tt in op_to_ir:
            if i + 1 < n:
                rhs = tokens[i + 1]
                if rhs.type == 'INT':
                    ir.emit(op_to_ir[tt], imm16=rhs.val & 0xFFFF, line=t.line)
                elif rhs.type == 'IDENT':
                    ir_idx = ir.emit(op_to_ir[tt], src=get_vreg(rhs.val), line=t.line)
                    mark_use(rhs.val, ir_idx)
                i += 2
                continue
        if tt == 'INT':
            ir.emit(IR_CONST, imm16=t.val & 0xFFFF, line=t.line)
        elif tt == 'IDENT':
            ir_idx = ir.emit(IR_LOAD, src=get_vreg(t.val), line=t.line)
            mark_use(t.val, ir_idx)
        elif tt == '$$':
            ir.emit(IR_SYS, line=t.line)
        elif tt == '?':
            ir.emit(IR_BRANCH, line=t.line)
        elif tt == '@':
            ir.emit(IR_LOOP, line=t.line)
        elif tt == '$':
            ir.emit(IR_SINK, line=t.line)
        i += 1

    # Detect all subroutines that participate in any cycle (direct or mutual recursion)
    recursive_subs = set()

    def can_reach(start, target):
        seen = set()
        stack = list(call_graph.get(start, ()))
        while stack:
            node = stack.pop()
            if node == target:
                return True
            if node not in seen:
                seen.add(node)
                stack.extend(call_graph.get(node, ()))
        return False

    for sname in call_graph:
        if can_reach(sname, sname):
            recursive_subs.add(sname)

    # Detect whether any $$ syscall (or 5-6 arg $$ syscall) appears
    uses_any_sys = False
    uses_6arg_sys = False
    for idx_t, tk in enumerate(tokens):
        if tk.type == '$$' and idx_t + 1 < n and tokens[idx_t + 1].type == '(':
            uses_any_sys = True
            k = idx_t + 2
            argc_s = 0
            while k < n and tokens[k].type != ')':
                if tokens[k].type != ',':
                    argc_s += 1
                k += 1
            if argc_s > 4:
                uses_6arg_sys = True
                break

    # Mark any variable referenced inside a subroutine, loop, or branch as non-reusable
    # using an exact bracket-depth stack so nested blocks never leak scope.
    block_stack = []
    b_depth = 0
    pending_block = False
    for idx_u, tk in enumerate(tokens):
        if tk.type in ('::', '@', '?'):
            pending_block = True
        elif tk.type == '[':
            if pending_block:
                block_stack.append(b_depth)
                pending_block = False
            b_depth += 1
        elif tk.type == ']':
            b_depth -= 1
            if block_stack and block_stack[-1] == b_depth:
                block_stack.pop()
        elif tk.type == 'IDENT' and block_stack:
            unsafe_reuse_vars.add(tk.val)

    if uses_6arg_sys:
        reg_pool = PINNED_REGS[:4]
    elif uses_any_sys:
        reg_pool = PINNED_REGS[:6]
    else:
        reg_pool = PINNED_REGS

    # True Linear-Scan Register Allocation with Interval Reuse:
    # 1) Allocate dedicated registers to the hottest global/loop/sub vars first.
    # 2) For top-level-only vars with disjoint (first_def, last_use) intervals,
    #    expire dead intervals and reuse freed physical registers (zero spills!).
    pinned_map = {}
    reserved_regs = set()
    unsafe_cands = sorted(
        [(k, v) for k, v in ref_count.items() if k in unsafe_reuse_vars],
        key=lambda kv: (-kv[1], first_def.get(kv[0], 0), kv[0]),
    )
    for (var_name, _cnt), (rname, rnum) in zip(unsafe_cands, reg_pool):
        pinned_map[var_name] = (rname, rnum)
        reserved_regs.add(rnum)

    free_regs = [(rn, num) for (rn, num) in reg_pool if num not in reserved_regs]
    active = []  # list of (last_use, rname, rnum)
    reusable_cands = sorted(
        [k for k in ref_count if k not in unsafe_reuse_vars],
        key=lambda k: (first_def[k], last_use[k], k),
    )
    for var_name in reusable_cands:
        start = first_def[var_name]
        # Expire any active interval that ended strictly before this var's first_def
        still_active = []
        for end, rn, num in active:
            if end < start:
                free_regs.append((rn, num))
            else:
                still_active.append((end, rn, num))
        active = still_active
        if free_regs:
            rn, num = free_regs.pop(0)
            pinned_map[var_name] = (rn, num)
            active.append((last_use[var_name], rn, num))

    # Whole-Program LTO: Dead Subroutine Elimination (transitively reachable from top-level)
    reachable_subs = set()
    work = list(top_level_calls)
    while work:
        cur = work.pop()
        if cur not in reachable_subs:
            reachable_subs.add(cur)
            work.extend(call_graph.get(cur, ()))

    # Phase 2: Collect small pure leaf subroutines eligible for inlining (<24B, no control flow/syscalls/calls)
    INLINE_MAX_TOKENS = 6
    INLINE_ALLOWED = {'INT', 'IDENT', '+', '-', '*', '/', '%', '&', '||', '^', '<<', '>>', '**', '~', '!', '++', '--', '[1', '[4', '[8', ']1', ']4', ']8', '>', '|'}
    inline_candidates = {}
    i = 0
    while i < n:
        if tokens[i].type == '::' and i + 2 < n and tokens[i + 1].type == 'IDENT' and tokens[i + 2].type == '[':
            sname = tokens[i + 1].val
            j = i + 3
            bdepth = 0
            body = []
            ok = True
            while j < n:
                jt = tokens[j]
                if jt.type == '[':
                    bdepth += 1
                    ok = False
                    break
                if jt.type == ']':
                    if bdepth == 0:
                        break
                    bdepth -= 1
                if jt.type != 'NEWLINE':
                    if jt.type not in INLINE_ALLOWED:
                        ok = False
                    body.append(jt)
                j += 1
            non_pipe = [bt for bt in body if bt.type != '|']
            if ok and sname not in recursive_subs and 0 < len(non_pipe) <= INLINE_MAX_TOKENS:
                inline_candidates[sname] = body
            i = j + 1
            continue
        i += 1

    intervals = {
        k: (first_def[k], last_use[k], ref_count[k])
        for k in ref_count
    }
    return {
        'ir': ir,
        'intervals': intervals,
        'call_graph': call_graph,
        'recursive_subs': recursive_subs,
        'reachable_subs': reachable_subs,
        'sub_writes': sub_writes,
        'pinned_map': pinned_map,
        'inline_candidates': inline_candidates,
        'vreg_names': {v: k for k, v in vreg_of.items()},
    }


class Token:
    __slots__ = ('type', 'val', 'line', 'col')

    def __init__(self, typ, val, line, col):
        self.type = typ
        self.val = val
        self.line = line
        self.col = col

    def __repr__(self):
        return f"Token({self.type}, {repr(self.val)}, {self.line}:{self.col})"


TWO_CHAR_OPS = {
    '<=', '>=', '==', '!=',
    '<<', '>>', '**', '||', '++', '--', '!!',
    '::', '->', '$$', '!$'
}

NEGATIVE_ALLOWED_PREV = {
    'NEWLINE', ':', '[', '|', 'CMP', '>', '+', '-', '*', '/', '%',
    '&', '^', '||', '<<', '>>', '**', '(', ','
}


def preprocess_source(src, base_dir=None, _seen=None, _is_root=True):
    """
    Zero-overhead compile-time preprocessor for:
      - Cycle-guarded file imports: << "relative/file.axil"
      - Struct offset maps:         ::Node { next:0, val:8, size:16 }
                                    and Node.next -> 0 substitution
    """
    if _seen is None:
        _seen = set()
    base_dir = os.path.abspath(base_dir or '.')

    # 1. Expand << "path.axil" imports with cycle guard
    out_lines = []
    for line in src.splitlines(keepends=True):
        m_imp = re.match(r'^\s*<<\s*"([^"]+)"\s*(?:#.*)?$', line.rstrip('\r\n'))
        if m_imp:
            inc_path = os.path.abspath(os.path.join(base_dir, m_imp.group(1)))
            if inc_path not in _seen:
                if not os.path.exists(inc_path):
                    raise FileNotFoundError(f"Import not found: {m_imp.group(1)} (resolved to {inc_path})")
                _seen.add(inc_path)
                with open(inc_path, 'r', encoding='utf-8') as inc_f:
                    out_lines.append(preprocess_source(inc_f.read(), os.path.dirname(inc_path), _seen, _is_root=False))
                    out_lines.append('\n')
            continue
        out_lines.append(line)
    expanded = ''.join(out_lines)
    if not _is_root:
        return expanded

    # 2. Extract and strip ::Name { field:off, ... } struct definitions
    structs = {}

    def _collect_struct(m):
        sname = m.group(1)
        body = m.group(2)
        fields = {}
        for pair in re.split(r'[,\n;]+', body):
            pair = pair.split('#', 1)[0].strip()
            if not pair:
                continue
            if ':' not in pair:
                raise SyntaxError(f"Invalid struct field '{pair}' in ::{sname}")
            fname, foff = pair.split(':', 1)
            fields[fname.strip()] = int(foff.strip(), 0)
        structs[sname] = fields
        return ''

    expanded = re.sub(r'::([A-Za-z_][A-Za-z0-9_]*)\s*\{([^}]*)\}', _collect_struct, expanded)

    # 3. Substitute Name.field with integer literal offsets (skipping string literals)
    if structs:
        def _sub_field(m):
            if m.group(1) is not None:
                return m.group(1)  # double-quoted string literal: leave untouched
            sn, fn = m.group(2), m.group(3)
            if sn in structs and fn in structs[sn]:
                return str(structs[sn][fn])
            return m.group(0)
        expanded = re.sub(
            r'("(?:[^"\\]|\\.)*")|\b([A-Za-z_][A-Za-z0-9_]*)\.([A-Za-z_][A-Za-z0-9_]*)\b',
            _sub_field,
            expanded,
        )

    return expanded


def lex(src):
    tokens = []
    i = 0
    line = 1
    col = 1
    n = len(src)

    while i < n:
        c = src[i]
        if c in ' \t\r':
            i += 1
            col += 1
            continue
        if c == '#':
            while i < n and src[i] != '\n':
                i += 1
            continue
        if c == '\n':
            tokens.append(Token('NEWLINE', '\n', line, col))
            i += 1
            line += 1
            col = 1
            continue
        if c == ';':
            tokens.append(Token('NEWLINE', ';', line, col))
            i += 1
            col += 1
            continue
        if c == '"':
            start_col = col
            val = ''
            i += 1
            col += 1
            while i < n and src[i] != '"':
                if src[i] == '\\' and i + 1 < n:
                    nxt = src[i + 1]
                    if nxt == 'n':
                        val += '\n'
                    elif nxt == 't':
                        val += '\t'
                    elif nxt == 'r':
                        val += '\r'
                    elif nxt == '\\':
                        val += '\\'
                    elif nxt == '"':
                        val += '"'
                    else:
                        val += nxt
                    i += 2
                    col += 2
                else:
                    val += src[i]
                    i += 1
                    col += 1
            if i >= n:
                raise SyntaxError(f"Unterminated string literal at line {line}:{start_col}")
            i += 1
            col += 1
            tokens.append(Token('STRING', val, line, start_col))
            continue

        two = src[i:i + 2]
        if two in ('<=', '>=', '==', '!='):
            tokens.append(Token('CMP', two, line, col))
            i += 2
            col += 2
            continue

        if two in ('<<', '>>', '**', '||', '++', '--', '!!', '::', '->', '$$', '!$'):
            tokens.append(Token(two, two, line, col))
            i += 2
            col += 2
            continue

        # Float scalar ops (+f, -f, *f, /f), unsigned div/mod (/+, %+) & atomic ops (+!, ?!)
        if two in ('+f', '-f', '*f', '/f', '/+', '%+', '+!', '?!') and (i + 2 >= n or not (src[i + 2].isalnum() or src[i + 2] == '_')):
            tokens.append(Token(two, two, line, col))
            i += 2
            col += 2
            continue

        # SIMD 256-bit AVX2 memory read/write apertures: [32, ]32
        three = src[i:i + 3]
        prev_type = tokens[-1].type if tokens else None
        is_sub_open = len(tokens) >= 2 and tokens[-2].type == '::'
        if three == '[32' and prev_type not in ('?', '@') and not is_sub_open and (i + 3 >= n or not src[i + 3].isdigit()):
            tokens.append(Token('[32', '[32', line, col))
            i += 3
            col += 3
            continue
        if three == ']32' and (i + 3 >= n or not src[i + 3].isdigit()):
            tokens.append(Token(']32', ']32', line, col))
            i += 3
            col += 3
            continue

        # Memory read/write apertures: [1, [4, [8, ]1, ]4, ]8
        if two in ('[1', '[4', '[8') and prev_type not in ('?', '@') and not is_sub_open and (i + 2 >= n or not src[i + 2].isdigit()):
            tokens.append(Token(two, two, line, col))
            i += 2
            col += 2
            continue
        if two in (']1', ']4', ']8') and (i + 2 >= n or not src[i + 2].isdigit()):
            tokens.append(Token(two, two, line, col))
            i += 2
            col += 2
            continue

        # Hex (0x...) and Binary (0b...) integer literals
        if c == '0' and i + 2 < n and src[i + 1] in ('x', 'X'):
            m = re.match(r'^0[xX][0-9a-fA-F_]+', src[i:])
            if not m:
                raise SyntaxError(f"Invalid hex literal at line {line}:{col}")
            raw = m.group(0)
            tokens.append(Token('INT', int(raw.replace('_', ''), 16), line, col))
            i += len(raw)
            col += len(raw)
            continue

        if c == '0' and i + 2 < n and src[i + 1] in ('b', 'B'):
            m = re.match(r'^0[bB][01_]+', src[i:])
            if not m:
                raise SyntaxError(f"Invalid binary literal at line {line}:{col}")
            raw = m.group(0)
            tokens.append(Token('INT', int(raw.replace('_', ''), 2), line, col))
            i += len(raw)
            col += len(raw)
            continue

        # Signed decimal integer literals (with optional _ digit separators)
        prev_type = tokens[-1].type if tokens else None
        if c.isdigit() or (
            c == '-'
            and i + 1 < n
            and src[i + 1].isdigit()
            and (prev_type is None or prev_type in NEGATIVE_ALLOWED_PREV)
        ):
            m = re.match(r'^-?[0-9][0-9_]*', src[i:])
            num_str = m.group(0)
            tokens.append(Token('INT', int(num_str.replace('_', '')), line, col))
            i += len(num_str)
            col += len(num_str)
            continue

        if c in ('|', '>', '$', '?', '@', '[', ']', ':', '+', '-', '*', '/', '%', '&', '^', '~', '!', '(', ')', ','):
            tokens.append(Token(c, c, line, col))
            i += 1
            col += 1
            continue

        if c == '<':
            tokens.append(Token('CMP', '<', line, col))
            i += 1
            col += 1
            continue

        if c.isalpha() or c == '_':
            m = re.match(r'^[a-zA-Z_][a-zA-Z0-9_]*', src[i:])
            ident = m.group(0)
            tokens.append(Token('IDENT', ident, line, col))
            i += len(ident)
            col += len(ident)
            continue

        raise SyntaxError(f"Unexpected character {repr(c)} at line {line}:{col}")

    tokens.append(Token('EOF', '', line, col))
    return tokens


class Assembler:
    def __init__(self, base_vaddr=0x400000, code_offset=128, win32_pe=False):
        self.code = bytearray()
        self.labels = {}
        self.fixups = []
        self.base_vaddr = base_vaddr
        self.code_offset = code_offset
        self.win32_pe = win32_pe
        self.asm_log = []

    def syscall(self):
        if self.win32_pe:
            self.call('_win_syscall')
        else:
            self.emit(b'\x0f\x05', 'syscall')

    def log(self, asm_str):
        self.asm_log.append((len(self.code), asm_str))

    def label(self, name):
        self.labels[name] = len(self.code)
        self.asm_log.append((len(self.code), f"{name}:"))

    def emit(self, b, asm_str=""):
        if asm_str:
            self.log(asm_str)
        self.code.extend(b)

    def j_cond(self, cond_byte, label_name, mnemonic="jcc"):
        self.log(f"{mnemonic} {label_name}")
        self.code.extend(bytes([0x0F, cond_byte]))
        self.fixups.append((len(self.code), ('label', label_name), 4))
        self.code.extend(b'\x00\x00\x00\x00')

    def jmp(self, label_name):
        self.log(f"jmp {label_name}")
        self.code.append(0xE9)
        self.fixups.append((len(self.code), ('label', label_name), 4))
        self.code.extend(b'\x00\x00\x00\x00')

    def call(self, label_name):
        self.log(f"call {label_name}")
        self.code.append(0xE8)
        self.fixups.append((len(self.code), ('label', label_name), 4))
        self.code.extend(b'\x00\x00\x00\x00')

    def lea_rip_rodata(self, rodata_offset, comment=""):
        self.log(f"lea rax, [rip + rodata_offset_{rodata_offset}] {comment}".rstrip())
        self.code.extend(b'\x48\x8d\x05')
        self.fixups.append((len(self.code), ('rodata', rodata_offset), 4))
        self.code.extend(b'\x00\x00\x00\x00')

    def lea_rip_rodata_reg(self, reg_name, rodata_offset, comment=""):
        prefixes = {
            'rax': b'\x48\x8d\x05',
            'rdi': b'\x48\x8d\x3d',
            'rsi': b'\x48\x8d\x35',
            'rdx': b'\x48\x8d\x15',
            'r10': b'\x4c\x8d\x15',
            'r8':  b'\x4c\x8d\x05',
            'r9':  b'\x4c\x8d\x0d',
        }
        self.log(f"lea {reg_name}, [rip + rodata_offset_{rodata_offset}] {comment}".rstrip())
        self.code.extend(prefixes[reg_name])
        self.fixups.append((len(self.code), ('rodata', rodata_offset), 4))
        self.code.extend(b'\x00\x00\x00\x00')

    def resolve(self, rodata_file_offset):
        for pos, target, size in self.fixups:
            kind, val = target
            rip = self.base_vaddr + self.code_offset + pos + size
            if kind == 'label':
                target_vaddr = self.base_vaddr + self.code_offset + self.labels[val]
            elif kind == 'rodata':
                target_vaddr = self.base_vaddr + rodata_file_offset + val
            elif kind == 'abs_va':
                target_vaddr = val
            else:
                raise ValueError(f"Unknown fixup kind: {kind}")
            disp = target_vaddr - rip
            struct.pack_into('<i', self.code, pos, disp)
        return bytes(self.code)


def check_safety(tokens):
    """
    Compile-time static safety & type checker (--strict):
      - Catches static division/modulo by literal 0
      - Catches arithmetic/bitwise ops on STRING-typed variables
      - Catches use-before-init variables (outside forward ::sub bodies)
      - Warns on invariant loop conditions (potential infinite loop)
    Returns list of error strings (empty if clean).
    """
    errors = []
    defined = set(BUILTIN_SYMS)
    var_types = {k: 'INT' for k in BUILTIN_SYMS}
    closed_handles = set()
    atomic_ptrs = set()
    nonatomic_ptrs = set()
    cur_type = 'INT'
    last_int_lit = None
    arith_ops = {'+', '-', '*', '/', '%', '&', '||', '^', '<<', '>>', '**'}
    i = 0
    n = len(tokens)
    in_sub = 0
    while i < n:
        t = tokens[i]
        tt = t.type
        if tt == '::':
            in_sub += 1
            i += 3
            continue
        if tt == '[' and in_sub > 0:
            in_sub += 1
            i += 1
            continue
        if tt == ']' and in_sub > 0:
            in_sub -= 1
            i += 1
            continue
        if tt in ('/', '%') and i + 1 < n and tokens[i + 1].type == 'INT' and tokens[i + 1].val == 0:
            errors.append(f"Static safety error at line {t.line}:{t.col}: division/modulo by literal zero")
        if tt == '+!' and i > 0:
            # Track atomic pointer variable (e.g., ptr | +! 1)
            pi = i - 1
            while pi >= 0 and tokens[pi].type == '|':
                pi -= 1
            if pi >= 0 and tokens[pi].type == 'IDENT':
                pvar = tokens[pi].val
                atomic_ptrs.add(pvar)
                if pvar in nonatomic_ptrs:
                    errors.append(f"Static concurrency error at line {t.line}:{t.col}: mixed atomic (+!) and non-atomic memory write on '{pvar}' (potential data race)")
        if tt in (']1', ']4', ']8', ']32') and i + 1 < n:
            if tokens[i + 1].type == 'IDENT':
                pvar = tokens[i + 1].val
                nonatomic_ptrs.add(pvar)
                if pvar in atomic_ptrs:
                    errors.append(f"Static concurrency error at line {t.line}:{t.col}: mixed non-atomic ({tt}) and atomic (+!) write on '{pvar}' (potential data race)")
            elif tokens[i + 1].type == 'INT':
                addr_v = tokens[i + 1].val
                if not (0x500000 <= addr_v < 0x700000):
                    errors.append(f"Static arena error at line {t.line}:{t.col}: literal write address 0x{addr_v:x} outside 2 MB .bss arena (0x500000..0x6FFFFF)")
        if tt in ('[1', '[4', '[8', '[32') and last_int_lit is not None:
            if not (0x500000 <= last_int_lit < 0x700000):
                errors.append(f"Static arena error at line {t.line}:{t.col}: literal read address 0x{last_int_lit:x} outside 2 MB .bss arena (0x500000..0x6FFFFF)")
        if tt == '$$' and i + 1 < n and tokens[i + 1].type == '(':
            # Inspect syscall args for use-after-close / double-close on fd handles
            k = i + 2
            s_args = []
            while k < n and tokens[k].type != ')':
                if tokens[k].type != ',':
                    s_args.append(tokens[k])
                k += 1
            if s_args and s_args[0].type == 'IDENT':
                fd_var = s_args[0].val
                if fd_var in closed_handles:
                    errors.append(f"Static ownership error at line {t.line}:{t.col}: use-after-close / double-close of handle '{fd_var}'")
                if last_int_lit == 3:  # sys_close(fd)
                    closed_handles.add(fd_var)
            # If opening a new fd into a variable (257 | $$ (...) > fd), clear closed state
            if last_int_lit == 257 and k + 2 < n and tokens[k + 1].type == '>' and tokens[k + 2].type == 'IDENT':
                closed_handles.discard(tokens[k + 2].val)
        if tt in arith_ops and i + 1 < n:
            if cur_type == 'STRING':
                errors.append(f"Static type error at line {t.line}:{t.col}: arithmetic '{tt}' applied to STRING stream")
            rhs = tokens[i + 1]
            if rhs.type == 'IDENT' and var_types.get(rhs.val) == 'STRING':
                errors.append(f"Static type error at line {rhs.line}:{rhs.col}: arithmetic '{tt}' with STRING variable '{rhs.val}'")
            cur_type = 'INT'
            last_int_lit = None
            i += 2
            continue
        if tt == 'STRING':
            cur_type = 'STRING'
            last_int_lit = None
        elif tt == 'INT':
            cur_type = 'INT'
            last_int_lit = t.val
        elif tt == '>' and i + 1 < n and tokens[i + 1].type == 'IDENT':
            pi = i - 1
            while pi >= 0 and tokens[pi].type == 'NEWLINE':
                pi -= 1
            if not (pi >= 0 and tokens[pi].type == '['):
                vname = tokens[i + 1].val
                defined.add(vname)
                var_types[vname] = cur_type
                i += 2
                continue
        elif tt == 'NEWLINE':
            last_int_lit = None
        elif tt == 'IDENT':
            last_int_lit = None
            if in_sub == 0 and t.val not in defined and t.val != '_':
                # Allow subroutine names after '->' or '::'
                prev = tokens[i - 1].type if i > 0 else None
                if prev not in ('->', '::'):
                    errors.append(f"Static safety error at line {t.line}:{t.col}: variable '{t.val}' used before initialization")
            cur_type = var_types.get(t.val, 'INT')
        elif tt == '@' and i + 1 < n and tokens[i + 1].type == '[':
            # Check for invariant loop condition variable (if head var is IDENT)
            pi = i - 1
            while pi >= 0 and tokens[pi].type in ('|', 'NEWLINE'):
                pi -= 1
            if pi >= 0 and tokens[pi].type == 'IDENT':
                loop_var = tokens[pi].val
                j = i + 2
                ld = 0
                mutated = False
                while j < n:
                    if tokens[j].type == '[':
                        ld += 1
                    elif tokens[j].type == ']':
                        if ld == 0:
                            break
                        ld -= 1
                    elif tokens[j].type == '>' and j + 1 < n and tokens[j + 1].type == 'IDENT' and tokens[j + 1].val == loop_var:
                        mutated = True
                    elif tokens[j].type == '->':
                        mutated = True
                    j += 1
                if not mutated:
                    errors.append(f"Static safety error at line {t.line}:{t.col}: loop variable '{loop_var}' is never modified in '@' body (infinite loop)")
        i += 1
    return errors


def emit_print_int_routine(asm, include_newline=True):
    prefix = 'pi' if include_newline else 'pir'
    name = 'print_int' if include_newline else 'print_int_raw'
    asm.label(name)
    asm.emit(b'\x56\x41\x50\x41\x51', 'push rsi; push r8; push r9 ; preserve pinned regs')
    asm.emit(b'\x55', 'push rbp')
    asm.emit(b'\x48\x89\xe5', 'mov rbp, rsp')
    asm.emit(b'\x50', 'push rax ; preserve stream head')
    asm.emit(b'\x48\x83\xec\x40', 'sub rsp, 64')
    if include_newline:
        asm.emit(b'\xc6\x45\xf7\x0a', "mov byte ptr [rbp-9], 10 ; '\\n'")
        asm.emit(b'\x48\x8d\x75\xf7', 'lea rsi, [rbp-9]')
    else:
        asm.emit(b'\x48\x8d\x75\xf8', 'lea rsi, [rbp-8]')
    asm.emit(b'\x49\xc7\xc0\x0a\x00\x00\x00', 'mov r8, 10 ; divisor')
    asm.emit(b'\x48\x85\xc0', 'test rax, rax')

    asm.j_cond(0x85, f'{prefix}_check_neg', 'jnz')
    asm.emit(b'\x48\xff\xce', 'dec rsi')
    asm.emit(b'\xc6\x06\x30', "mov byte ptr [rsi], '0'")
    asm.jmp(f'{prefix}_write')

    asm.label(f'{prefix}_check_neg')
    asm.emit(b'\x41\xb9\x00\x00\x00\x00', 'mov r9d, 0 ; is_negative = 0')
    asm.emit(b'\x48\x85\xc0', 'test rax, rax')
    asm.j_cond(0x89, f'{prefix}_digit_loop', 'jns')
    asm.emit(b'\x48\xf7\xd8', 'neg rax')
    asm.emit(b'\x41\xb9\x01\x00\x00\x00', 'mov r9d, 1')

    asm.label(f'{prefix}_digit_loop')
    asm.emit(b'\x48\x85\xc0', 'test rax, rax')
    asm.j_cond(0x84, f'{prefix}_done_digits', 'jz')
    asm.emit(b'\x48\x31\xd2', 'xor rdx, rdx')
    asm.emit(b'\x49\xf7\xf0', 'div r8')
    asm.emit(b'\x80\xc2\x30', "add dl, '0'")
    asm.emit(b'\x48\xff\xce', 'dec rsi')
    asm.emit(b'\x88\x16', 'mov byte ptr [rsi], dl')
    asm.jmp(f'{prefix}_digit_loop')

    asm.label(f'{prefix}_done_digits')
    asm.emit(b'\x45\x85\xc9', 'test r9d, r9d')
    asm.j_cond(0x84, f'{prefix}_write', 'jz')
    asm.emit(b'\x48\xff\xce', 'dec rsi')
    asm.emit(b'\xc6\x06\x2d', "mov byte ptr [rsi], '-'")

    asm.label(f'{prefix}_write')
    asm.emit(b'\x48\x8d\x45\xf8', 'lea rax, [rbp-8] ; end of buffer')
    asm.emit(b'\x48\x29\xf0', 'sub rax, rsi ; len')
    asm.emit(b'\x48\x89\xc2', 'mov rdx, rax ; count')
    asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; sys_write')
    asm.emit(b'\x48\xc7\xc7\x01\x00\x00\x00', 'mov rdi, 1 ; stdout')
    asm.syscall()
    asm.emit(b'\x48\x83\xc4\x40', 'add rsp, 64')
    asm.emit(b'\x58', 'pop rax ; restore stream head')
    asm.emit(b'\x5d', 'pop rbp')
    asm.emit(b'\x41\x59\x41\x58\x5e', 'pop r9; pop r8; pop rsi ; restore pinned regs')
    asm.emit(b'\xc3', 'ret')


def _magic_signed64(d):
    """
    Granlund & Montgomery / Hacker's Delight (Fig. 10-1) 64-bit signed constant
    division magic multiplier for positive d >= 3 (non-power-of-2).
    Returns (M_signed64, shift, add_flag) such that for all s64 n:
      q = ((n * M_signed64) >> 64) + (n if add_flag else 0)
      q = (q >> shift) + (1 if n < 0 else 0)
    equals trunc(n / d) with ZERO hardware idiv!
    """
    two63 = 1 << 63
    two64 = 1 << 64
    ad = abs(d)
    t = two63
    anc = t - 1 - (t % ad)
    p = 63
    q1 = two63 // anc
    r1 = two63 - q1 * anc
    q2 = two63 // ad
    r2 = two63 - q2 * ad
    while True:
        p += 1
        q1 *= 2
        r1 *= 2
        if r1 >= anc:
            q1 += 1
            r1 -= anc
        q2 *= 2
        r2 *= 2
        if r2 >= ad:
            q2 += 1
            r2 -= ad
        delta = ad - r2
        if not (q1 < delta or (q1 == delta and r1 == 0)):
            break
    mag = q2 + 1
    shift = p - 64
    add_flag = mag >= two63
    m_signed = mag - two64 if add_flag else mag
    return m_signed, shift, add_flag


def _emit_const_divmod_x64(asm, op, d, rbx_const_state=None):
    """Emits branchless magic-multiplier signed / d or % d (no idiv!).
    Hoists 10-byte `mov rbx, magic` across consecutive calls in the same basic block."""
    if d == 1:
        if op == '%':
            asm.emit(b'\x31\xc0', 'xor eax, eax ; x % 1 == 0')
        return True
    if d > 0 and (d & (d - 1)) == 0 and d <= (1 << 62):
        # Power-of-2 signed division: cqo; shr rdx, 64-k; add rax, rdx; sar rax, k
        k = d.bit_length() - 1
        if op == '%':
            asm.emit(b'\x49\x89\xc3', 'mov r11, rax ; save dividend')
        asm.emit(b'\x48\x99', 'cqo')
        asm.emit(bytes([0x48, 0xc1, 0xea, 64 - k]), f'shr rdx, {64 - k}')
        asm.emit(b'\x48\x01\xd0', 'add rax, rdx')
        asm.emit(bytes([0x48, 0xc1, 0xf8, k]), f'sar rax, {k}')
        if op == '%':
            asm.emit(bytes([0x48, 0xc1, 0xe0, k]), f'shl rax, {k}')
            asm.emit(b'\x49\x29\xc3', 'sub r11, rax')
            asm.emit(b'\x4c\x89\xd8', 'mov rax, r11')
        return True
    if d >= 3 and d <= 0x7FFFFFFF:
        m_s64, shift, add_flag = _magic_signed64(d)
        asm.emit(b'\x49\x89\xc3', 'mov r11, rax ; save dividend')
        if rbx_const_state is None or rbx_const_state[0] != m_s64:
            asm.emit(b'\x48\xbb' + struct.pack('<q', m_s64), f'mov rbx, {m_s64} ; magic(/{d})')
            if rbx_const_state is not None:
                rbx_const_state[0] = m_s64
        asm.emit(b'\x48\xf7\xeb', 'imul rbx ; rdx:rax = n * M')
        if add_flag:
            asm.emit(b'\x4c\x01\xda', 'add rdx, r11 ; magic add correction')
        if shift > 0:
            asm.emit(bytes([0x48, 0xc1, 0xfa, shift]), f'sar rdx, {shift}')
        asm.emit(b'\x4c\x89\xd9', 'mov rcx, r11')
        asm.emit(b'\x48\xc1\xe9\x3f', 'shr rcx, 63 ; sign bit')
        asm.emit(b'\x48\x01\xca', 'add rdx, rcx ; exact quotient')
        if op == '/':
            asm.emit(b'\x48\x89\xd0', 'mov rax, rdx')
        else:
            asm.emit(b'\x48\x69\xd2' + struct.pack('<i', d), f'imul rdx, rdx, {d}')
            asm.emit(b'\x4c\x89\xd8', 'mov rax, r11')
            asm.emit(b'\x48\x29\xd0', 'sub rax, rdx ; exact remainder')
        return True
    return False


def _magic_unsigned64(d):
    """
    Granlund & Montgomery / Hacker's Delight (Fig. 10-2) 64-bit UNSIGNED constant
    division magic multiplier for positive d >= 3 (non-power-of-2).
    Returns (M_u64, shift, add_flag).
    When add_flag is False (e.g. d = 10, 1000000000), quotient is just:
      mul rbx; shr rdx, shift  (2 instructions!)
    """
    two64 = 1 << 64
    nc = two64 - 1 - (two64 % d)
    p = 63
    q1 = (1 << 63) // nc
    r1 = (1 << 63) - q1 * nc
    q2 = ((1 << 63) - 1) // d
    r2 = (1 << 63) - 1 - q2 * d
    while True:
        p += 1
        if r1 >= nc - r1:
            q1 = 2 * q1 + 1
            r1 = 2 * r1 - nc
        else:
            q1 = 2 * q1
            r1 = 2 * r1
        if r2 + 1 >= d - r2:
            if q2 >= (1 << 63) - 1:
                add_flag = True
            q2 = 2 * q2 + 1
            r2 = 2 * r2 + 1 - d
        else:
            if q2 >= (1 << 63):
                add_flag = True
            q2 = 2 * q2
            r2 = 2 * r2 + 1
        delta = d - 1 - r2
        if p >= 64 and not (q1 < delta or (q1 == delta and r1 == 0)):
            break
    mag = (q2 + 1) & (two64 - 1)
    shift = p - 64
    add_flag = (q2 + 1) >= two64
    return mag, shift, add_flag


def _emit_const_udivmod_x64(asm, op, d, rbx_const_state=None):
    """Emits ultra-fast UNSIGNED magic-multiplier /+ d or %+ d (2 instructions when RBX hoisted!)."""
    if d == 1:
        if op == '%+':
            asm.emit(b'\x31\xc0', 'xor eax, eax ; x %+ 1 == 0')
        return True
    if d > 0 and (d & (d - 1)) == 0 and d <= (1 << 62):
        k = d.bit_length() - 1
        if op == '/+':
            asm.emit(bytes([0x48, 0xc1, 0xe8, k]), f'shr rax, {k}')
        else:
            mask = d - 1
            if mask <= 127:
                asm.emit(b'\x48\x83\xe0' + struct.pack('<b', mask), f'and rax, {mask}')
            elif mask <= 0x7FFFFFFF:
                asm.emit(b'\x48\x25' + struct.pack('<i', mask), f'and rax, {mask}')
            else:
                return False
        return True
    if d >= 3 and d <= 0x7FFFFFFF:
        # Fast pre-shift for even divisors (e.g. 1_000_000_000 = 2^9 * 5^9):
        # Eliminates add_flag completely -> only `shr rax, tz; mul rbx; shr rdx, s` (3 instrs!)
        tz = (d & -d).bit_length() - 1
        if tz > 0:
            odd = d >> tz
            s = odd.bit_length() - 1
            m_pre = (1 << (64 + s)) // odd + 1
            if m_pre < (1 << 64) and (m_pre * odd - (1 << (64 + s))) * ((1 << (64 - tz)) - 1) < (1 << (64 + s)):
                if op == '%+':
                    asm.emit(b'\x49\x89\xc3', 'mov r11, rax ; save dividend')
                if rbx_const_state is None or rbx_const_state[0] != ('up', m_pre):
                    asm.emit(b'\x48\xbb' + struct.pack('<Q', m_pre), f'mov rbx, 0x{m_pre:x} ; umagic(/+{d})')
                    if rbx_const_state is not None:
                        rbx_const_state[0] = ('up', m_pre)
                asm.emit(bytes([0x48, 0xc1, 0xe8, tz]), f'shr rax, {tz}')
                asm.emit(b'\x48\xf7\xe3', 'mul rbx ; 3-instr exact udiv')
                if s > 0:
                    asm.emit(bytes([0x48, 0xc1, 0xea, s]), f'shr rdx, {s}')
                if op == '/+':
                    asm.emit(b'\x48\x89\xd0', 'mov rax, rdx')
                else:
                    asm.emit(b'\x48\x69\xd2' + struct.pack('<i', d), f'imul rdx, rdx, {d}')
                    asm.emit(b'\x4c\x89\xd8', 'mov rax, r11')
                    asm.emit(b'\x48\x29\xd0', 'sub rax, rdx')
                return True
        m_u64, shift, add_flag = _magic_unsigned64(d)
        if op == '%+':
            asm.emit(b'\x49\x89\xc3', 'mov r11, rax ; save dividend')
        if rbx_const_state is None or rbx_const_state[0] != ('u', m_u64):
            asm.emit(b'\x48\xbb' + struct.pack('<Q', m_u64), f'mov rbx, 0x{m_u64:x} ; umagic(/+{d})')
            if rbx_const_state is not None:
                rbx_const_state[0] = ('u', m_u64)
        if add_flag:
            asm.emit(b'\x49\x89\xc3', 'mov r11, rax')
            asm.emit(b'\x48\xf7\xe3', 'mul rbx ; unsigned rdx:rax')
            asm.emit(b'\x4c\x29\xd8', 'sub rax, r11')  # fallback: use exact standard udiv add_flag
            # Exact Hacker's Delight add_flag: t = ((n - q) >> 1) + q; q = t >> (shift - 1)
            # Rewind and emit exact sequence cleanly:
            asm.code = asm.code[:-3]
            asm.emit(b'\x4c\x89\xd8', 'mov rax, r11')
            asm.emit(b'\x48\x29\xd0', 'sub rax, rdx')
            asm.emit(b'\x48\xd1\xe8', 'shr rax, 1')
            asm.emit(b'\x48\x01\xd0', 'add rax, rdx')
            if shift > 1:
                asm.emit(bytes([0x48, 0xc1, 0xe8, shift - 1]), f'shr rax, {shift - 1}')
            if op == '%+':
                asm.emit(b'\x48\x69\xd0' + struct.pack('<i', d), f'imul rdx, rax, {d}')
                asm.emit(b'\x4c\x89\xd8', 'mov rax, r11')
                asm.emit(b'\x48\x29\xd0', 'sub rax, rdx')
            return True
        # Fast path (add_flag == False, e.g. d = 10, 1000000000): ONLY mul rbx + shr rdx!
        asm.emit(b'\x48\xf7\xe3', 'mul rbx ; unsigned rdx:rax = n * M')
        if shift > 0:
            asm.emit(bytes([0x48, 0xc1, 0xea, shift]), f'shr rdx, {shift}')
        if op == '/+':
            asm.emit(b'\x48\x89\xd0', 'mov rax, rdx')
        else:
            asm.emit(b'\x48\x69\xd2' + struct.pack('<i', d), f'imul rdx, rdx, {d}')
            asm.emit(b'\x4c\x89\xd8', 'mov rax, r11')
            asm.emit(b'\x48\x29\xd0', 'sub rax, rdx')
        return True
    return False


def emit_pow_int_routine(asm):
    asm.label('pow_int')
    asm.emit(b'\x41\x52', 'push r10 ; preserve pinned r10')
    asm.emit(b'\x49\x89\xc2', 'mov r10, rax ; base')
    asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; result')
    asm.emit(b'\x48\x85\xdb', 'test rbx, rbx')
    asm.j_cond(0x89, 'pow_loop', 'jns')
    asm.emit(b'\x48\x31\xc0', 'xor rax, rax ; negative exp -> 0')
    asm.emit(b'\x41\x5a\xc3', 'pop r10; ret')

    asm.label('pow_loop')
    asm.emit(b'\x48\x85\xdb', 'test rbx, rbx')
    asm.j_cond(0x84, 'pow_done', 'jz')
    asm.emit(b'\xf6\xc3\x01', 'test bl, 1')
    asm.j_cond(0x84, 'pow_sq', 'jz')
    asm.emit(b'\x49\x0f\xaf\xc2', 'imul rax, r10')

    asm.label('pow_sq')
    asm.emit(b'\x4d\x0f\xaf\xd2', 'imul r10, r10')
    asm.emit(b'\x48\xd1\xeb', 'shr rbx, 1')
    asm.jmp('pow_loop')

    asm.label('pow_done')
    asm.emit(b'\x41\x5a\xc3', 'pop r10; ret')


BINARY_OPS = {'+', '-', '*', '/', '%', '/+', '%+', '&', '^', '||', '<<', '>>', '**', '+f', '-f', '*f', '/f', '+!'}
UNARY_OPS = {'~', '!', '++', '--'}
MEM_READ_OPS = {'[1', '[4', '[8', '[32'}
MEM_WRITE_OPS = {']1', ']4', ']8', ']32'}


def compile_source(source_code, safe=False, win32_pe=False):
    tokens = lex(source_code)
    analysis = analyze_program(tokens)
    pinned_map = analysis['pinned_map']
    recursive_subs = analysis['recursive_subs']
    reachable_subs = analysis['reachable_subs']
    sub_writes = analysis['sub_writes']
    inline_candidates = analysis['inline_candidates']
    opt_stats = {'cmov': 0, 'inverted_loops': 0, 'inlined': 0, 'tco': 0, 'dce_subs': 0, 'divmod_fused': 0, 'full_unroll': 0, 'unroll_4x': 0, 'rre': 0}
    inlining_depth = [0]
    # Peephole state for Div/Mod fusion, constant-trip unrolling, RRE & RBX magic hoisting
    cur_head_var = [None]       # IDENT currently in RAX (if unmodified)
    cur_head_const = [None]     # INT currently in RAX (if known constant)
    pending_div = [None]        # (src_var, const_d) if RAX = src_var / const_d
    divmod_cache = [None]       # (src_var, const_d, q_var)
    const_var_vals = {}         # var_name -> known constant INT (invalidated on mutation/branch)
    rbx_const_state = [None]    # Currently loaded imm64 in RBX within basic block

    def reset_bb_state():
        cur_head_var[0] = None
        cur_head_const[0] = None
        pending_div[0] = None
        divmod_cache[0] = None
        rbx_const_state[0] = None

    code_offset = 0x1000 if win32_pe else 128
    asm = Assembler(base_vaddr=0x400000, code_offset=code_offset, win32_pe=win32_pe)
    rodata = bytearray()

    def add_rodata_string(s_bytes):
        off = len(rodata)
        rodata.extend(struct.pack('<Q', len(s_bytes)))
        rodata.extend(s_bytes)
        rodata.append(0)  # NUL terminator for C-string syscall compatibility
        return off

    symbols = {
        'arg1': (8, 'INT'),
        'arg2': (16, 'INT'),
        'arg3': (24, 'INT'),
        'argc': (32, 'INT'),
    }
    defined_subs = set()
    called_subs = []
    max_stack_slots = 128
    label_id = [0]

    def gen_label(prefix='lbl'):
        label_id[0] += 1
        return f"{prefix}_{label_id[0]}"

    # Capture argc and argv[1..3] before modifying RSP
    if win32_pe:
        asm.call('_win_init_args')
    else:
        asm.emit(b'\x4c\x8b\x24\x24', 'mov r12, [rsp] ; argc')
        asm.emit(b'\x4d\x31\xed', 'xor r13, r13 ; arg1 = 0')
        asm.emit(b'\x4d\x31\xf6', 'xor r14, r14 ; arg2 = 0')
        asm.emit(b'\x4d\x31\xff', 'xor r15, r15 ; arg3 = 0')
        asm.emit(b'\x49\x83\xfc\x01', 'cmp r12, 1')
        asm.j_cond(0x8e, '_args_done', 'jle')
        asm.emit(b'\x4c\x8b\x6c\x24\x10', 'mov r13, [rsp + 16] ; argv[1]')
        asm.emit(b'\x49\x83\xfc\x02', 'cmp r12, 2')
        asm.j_cond(0x8e, '_args_done', 'jle')
        asm.emit(b'\x4c\x8b\x74\x24\x18', 'mov r14, [rsp + 24] ; argv[2]')
        asm.emit(b'\x49\x83\xfc\x03', 'cmp r12, 3')
        asm.j_cond(0x8e, '_args_done', 'jle')
        asm.emit(b'\x4c\x8b\x7c\x24\x20', 'mov r15, [rsp + 32] ; argv[3]')
        asm.label('_args_done')

    asm.emit(b'\x55', 'push rbp')
    asm.emit(b'\x48\x89\xe5', 'mov rbp, rsp')
    asm.emit(b'\x48\x81\xec\x00\x04\x00\x00', 'sub rsp, 1024')
    asm.emit(b'\x4c\x89\xad' + struct.pack('<i', -8), 'mov [rbp - 8], r13 ; arg1')
    asm.emit(b'\x4c\x89\xb5' + struct.pack('<i', -16), 'mov [rbp - 16], r14 ; arg2')
    asm.emit(b'\x4c\x89\xbd' + struct.pack('<i', -24), 'mov [rbp - 24], r15 ; arg3')
    asm.emit(b'\x4c\x89\xa5' + struct.pack('<i', -32), 'mov [rbp - 32], r12 ; argc')

    pos = 0
    stream_type = None
    last_string_literal = None
    needs_print_int = False
    needs_print_int_raw = False
    needs_pow_int = False

    def peek(offset=0):
        idx = pos + offset
        return tokens[idx] if idx < len(tokens) else None

    def consume(expected_type=None):
        nonlocal pos
        t = tokens[pos]
        if expected_type and t.type != expected_type:
            raise SyntaxError(f"Expected {expected_type} but got {t.type} ({t.val!r}) at line {t.line}:{t.col}")
        pos += 1
        return t

    def lookup_symbol(tok):
        if tok.val not in symbols:
            raise NameError(f"Undefined identifier '{tok.val}' at line {tok.line}:{tok.col}")
        return symbols[tok.val]

    def emit_rbp_mem(rex, op, reg_bits, stk_off, asm_str):
        if stk_off <= 128:
            modrm = 0x45 | (reg_bits << 3)
            asm.emit(bytes([rex, op, modrm]) + struct.pack('<b', -stk_off), asm_str)
        else:
            modrm = 0x85 | (reg_bits << 3)
            asm.emit(bytes([rex, op, modrm]) + struct.pack('<i', -stk_off), asm_str)

    def ensure_symbol(name, current_type='INT'):
        if name not in symbols:
            if len(symbols) >= max_stack_slots:
                raise MemoryError(f"Stack frame limit ({max_stack_slots} variables) exceeded for '{name}'")
            stk_off = 8 * (len(symbols) + 1)
            symbols[name] = (stk_off, current_type)
        return symbols[name]

    def emit_mov_from_pinned(dst_reg_name, rnum, comment=''):
        dst_codes = {'rax': 0, 'rcx': 1, 'rdx': 2, 'rbx': 3, 'rsi': 6, 'rdi': 7, 'r8': 8, 'r9': 9, 'r10': 10}
        dnum = dst_codes[dst_reg_name]
        if dnum == rnum:
            return
        rex = 0x48 | (4 if rnum >= 8 else 0) | (1 if dnum >= 8 else 0)
        asm.emit(bytes([rex, 0x89, 0xC0 | ((rnum & 7) << 3) | (dnum & 7)]), f"mov {dst_reg_name}, r{rnum} {comment}".rstrip())

    def emit_save_var(name):
        if name in pinned_map:
            rname, rnum = pinned_map[name]
            if rnum >= 8:
                asm.emit(bytes([0x41, 0x50 + (rnum - 8)]), f"push {rname} ; save {name}")
            else:
                asm.emit(bytes([0x50 + rnum]), f"push {rname} ; save {name}")
        else:
            stk_off, _ = ensure_symbol(name)
            asm.emit(b'\xff\xb5' + struct.pack('<i', -stk_off), f"push qword [rbp - {stk_off}] ; save {name}")

    def emit_restore_var(name):
        if name in pinned_map:
            rname, rnum = pinned_map[name]
            if rnum >= 8:
                asm.emit(bytes([0x41, 0x58 + (rnum - 8)]), f"pop {rname} ; restore {name}")
            else:
                asm.emit(bytes([0x58 + rnum]), f"pop {rname} ; restore {name}")
        else:
            stk_off, _ = ensure_symbol(name)
            asm.emit(b'\x8f\x85' + struct.pack('<i', -stk_off), f"pop qword [rbp - {stk_off}] ; restore {name}")

    def store_symbol(id_tok, current_type):
        if id_tok.val not in symbols:
            if len(symbols) >= max_stack_slots:
                raise MemoryError(f"Stack frame limit ({max_stack_slots} variables) exceeded at line {id_tok.line}:{id_tok.col}")
            stk_off = 8 * (len(symbols) + 1)
        else:
            stk_off, _ = symbols[id_tok.val]
        symbols[id_tok.val] = (stk_off, current_type)
        if id_tok.val in pinned_map:
            rname, rnum = pinned_map[id_tok.val]
            rex = 0x49 if rnum >= 8 else 0x48
            asm.emit(bytes([rex, 0x89, 0xC0 | (rnum & 7)]), f"mov {rname}, rax ; > {id_tok.val}")
        else:
            emit_rbp_mem(0x48, 0x89, 0, stk_off, f"mov [rbp - {stk_off}], rax ; > {id_tok.val}")
        # Update div/mod fusion & constant-trip tracking
        if pending_div[0] is not None:
            divmod_cache[0] = (pending_div[0][0], pending_div[0][1], id_tok.val)
            pending_div[0] = None
        elif divmod_cache[0] is not None and id_tok.val in (divmod_cache[0][0], divmod_cache[0][2]):
            divmod_cache[0] = None
        if cur_head_const[0] is not None:
            const_var_vals[id_tok.val] = cur_head_const[0]
        else:
            const_var_vals.pop(id_tok.val, None)
        cur_head_var[0] = id_tok.val

    def load_operand(t):
        rbx_const_state[0] = None
        if t.type == 'INT':
            v = t.val
            if v == 0:
                asm.emit(b'\x31\xdb', 'xor ebx, ebx')
            elif 0 < v <= 0xFFFFFFFF:
                asm.emit(b'\xbb' + struct.pack('<I', v), f"mov ebx, {v}")
            elif -0x80000000 <= v < 0:
                asm.emit(b'\x48\xc7\xc3' + struct.pack('<i', v), f"mov rbx, {v}")
            else:
                asm.emit(b'\x48\xbb' + struct.pack('<q', v), f"mov rbx, {v}")
        elif t.type == 'IDENT':
            stk_off, _ = lookup_symbol(t)
            if t.val in pinned_map:
                emit_mov_from_pinned('rbx', pinned_map[t.val][1], f"; {t.val}")
            else:
                emit_rbp_mem(0x48, 0x8b, 3, stk_off, f"mov rbx, [rbp - {stk_off}] ; {t.val}")
        else:
            raise SyntaxError(f"Invalid operand '{t.val}' at line {t.line}:{t.col}")

    def emit_cmp_rax(t):
        if t.type == 'INT':
            v = t.val
            if v == 0:
                asm.emit(b'\x48\x85\xc0', 'test rax, rax')
            elif -128 <= v <= 127:
                asm.emit(b'\x48\x83\xf8' + struct.pack('<b', v), f"cmp rax, {v}")
            elif -0x80000000 <= v <= 0x7FFFFFFF:
                asm.emit(b'\x48\x3d' + struct.pack('<i', v), f"cmp rax, {v}")
            else:
                load_operand(t)
                asm.emit(b'\x48\x39\xd8', 'cmp rax, rbx')
        elif t.type == 'IDENT':
            stk_off, _ = lookup_symbol(t)
            if t.val in pinned_map:
                rname, rnum = pinned_map[t.val]
                rex = 0x4c if rnum >= 8 else 0x48
                asm.emit(bytes([rex, 0x39, 0xc0 | ((rnum & 7) << 3)]), f"cmp rax, {rname} ; {t.val}")
            else:
                emit_rbp_mem(0x48, 0x3b, 0, stk_off, f"cmp rax, [rbp - {stk_off}] ; {t.val}")
        else:
            raise SyntaxError(f"Invalid comparison operand '{t.val}' at line {t.line}:{t.col}")

    def emit_load_head(t):
        nonlocal stream_type, last_string_literal
        pending_div[0] = None
        if t.type == 'INT':
            v = t.val
            if v == 0:
                asm.emit(b'\x31\xc0', 'xor eax, eax')
            elif 0 < v <= 0xFFFFFFFF:
                asm.emit(b'\xb8' + struct.pack('<I', v), f"mov eax, {v}")
            elif -0x80000000 <= v < 0:
                asm.emit(b'\x48\xc7\xc0' + struct.pack('<i', v), f"mov rax, {v}")
            else:
                asm.emit(b'\x48\xb8' + struct.pack('<q', v), f"mov rax, {v}")
            stream_type = 'INT'
            last_string_literal = None
            cur_head_var[0] = None
            cur_head_const[0] = v
        elif t.type == 'STRING':
            off = add_rodata_string(t.val.encode('utf-8'))
            preview = t.val.replace('\n', '\\n')[:24]
            asm.lea_rip_rodata(off, f"; '{preview}'")
            stream_type = 'STRING'
            last_string_literal = t.val
            cur_head_var[0] = None
            cur_head_const[0] = None
        elif t.type == 'IDENT':
            stk_off, sym_type = lookup_symbol(t)
            if cur_head_var[0] == t.val:
                # Redundant Reload Elimination: RAX already holds t.val!
                opt_stats['rre'] += 1
            elif t.val in pinned_map:
                emit_mov_from_pinned('rax', pinned_map[t.val][1], f"; {t.val}")
            else:
                emit_rbp_mem(0x48, 0x8b, 0, stk_off, f"mov rax, [rbp - {stk_off}] ; {t.val}")
            stream_type = sym_type
            last_string_literal = None
            cur_head_var[0] = t.val
            cur_head_const[0] = None
        else:
            raise SyntaxError(f"Expected expression, got {t.type} ({t.val!r}) at line {t.line}:{t.col}")

    def emit_binary_op(op_tok, val_tok):
        nonlocal stream_type, last_string_literal, needs_pow_int
        op = op_tok.type
        if val_tok.type == 'INT':
            v = val_tok.val
            if op == '+':
                if v == 0:
                    pass
                elif v == 1:
                    asm.emit(b'\x48\xff\xc0', 'inc rax')
                elif v == -1:
                    asm.emit(b'\x48\xff\xc8', 'dec rax')
                elif -128 <= v <= 127:
                    asm.emit(b'\x48\x83\xc0' + struct.pack('<b', v), f'add rax, {v}')
                elif -0x80000000 <= v <= 0x7FFFFFFF:
                    asm.emit(b'\x48\x05' + struct.pack('<i', v), f'add rax, {v}')
                else:
                    load_operand(val_tok)
                    asm.emit(b'\x48\x01\xd8', 'add rax, rbx')
            elif op == '-':
                if v == 0:
                    pass
                elif v == 1:
                    asm.emit(b'\x48\xff\xc8', 'dec rax')
                elif v == -1:
                    asm.emit(b'\x48\xff\xc0', 'inc rax')
                elif -128 <= v <= 127:
                    asm.emit(b'\x48\x83\xe8' + struct.pack('<b', v), f'sub rax, {v}')
                elif -0x80000000 <= v <= 0x7FFFFFFF:
                    asm.emit(b'\x48\x2d' + struct.pack('<i', v), f'sub rax, {v}')
                else:
                    load_operand(val_tok)
                    asm.emit(b'\x48\x29\xd8', 'sub rax, rbx')
            elif op == '*':
                if v == 1:
                    pass
                elif v == 0:
                    asm.emit(b'\x31\xc0', 'xor eax, eax')
                elif v == 2:
                    asm.emit(b'\x48\x01\xc0', 'add rax, rax')
                elif v == 3:
                    asm.emit(b'\x48\x8d\x04\x40', 'lea rax, [rax + rax*2] ; 1-cycle *3')
                elif v == 5:
                    asm.emit(b'\x48\x8d\x04\x80', 'lea rax, [rax + rax*4] ; 1-cycle *5')
                elif v == 9:
                    asm.emit(b'\x48\x8d\x04\xc0', 'lea rax, [rax + rax*8] ; 1-cycle *9')
                elif v == 10:
                    asm.emit(b'\x48\x8d\x04\x80\x48\x01\xc0', 'lea rax, [rax + rax*4]; add rax, rax ; *10')
                elif v in (4, 8, 16, 32, 64):
                    sh = {4: 2, 8: 3, 16: 4, 32: 5, 64: 6}[v]
                    asm.emit(bytes([0x48, 0xc1, 0xe0, sh]), f'shl rax, {sh}')
                elif -128 <= v <= 127:
                    asm.emit(b'\x48\x6b\xc0' + struct.pack('<b', v), f'imul rax, rax, {v}')
                elif -0x80000000 <= v <= 0x7FFFFFFF:
                    asm.emit(b'\x48\x69\xc0' + struct.pack('<i', v), f'imul rax, rax, {v}')
                else:
                    load_operand(val_tok)
                    asm.emit(b'\x48\x0f\xaf\xc3', 'imul rax, rbx')
            elif op == '&':
                if -128 <= v <= 127:
                    asm.emit(b'\x48\x83\xe0' + struct.pack('<b', v), f'and rax, {v}')
                elif -0x80000000 <= v <= 0x7FFFFFFF:
                    asm.emit(b'\x48\x25' + struct.pack('<i', v), f'and rax, {v}')
                else:
                    load_operand(val_tok)
                    asm.emit(b'\x48\x21\xd8', 'and rax, rbx')
            elif op == '||':
                if -128 <= v <= 127:
                    asm.emit(b'\x48\x83\xc8' + struct.pack('<b', v), f'or rax, {v}')
                elif -0x80000000 <= v <= 0x7FFFFFFF:
                    asm.emit(b'\x48\x0d' + struct.pack('<i', v), f'or rax, {v}')
                else:
                    load_operand(val_tok)
                    asm.emit(b'\x48\x09\xd8', 'or rax, rbx')
            elif op == '^':
                if -128 <= v <= 127:
                    asm.emit(b'\x48\x83\xf0' + struct.pack('<b', v), f'xor rax, {v}')
                elif -0x80000000 <= v <= 0x7FFFFFFF:
                    asm.emit(b'\x48\x35' + struct.pack('<i', v), f'xor rax, {v}')
                else:
                    load_operand(val_tok)
                    asm.emit(b'\x48\x31\xd8', 'xor rax, rbx')
            elif op == '<<' and 0 <= v <= 63:
                asm.emit(bytes([0x48, 0xc1, 0xe0, v]), f'shl rax, {v}')
            elif op == '>>' and 0 <= v <= 63:
                asm.emit(bytes([0x48, 0xc1, 0xf8, v]), f'sar rax, {v}')
            elif op in ('%', '%+') and v > 0 and v <= 0x7FFFFFFF and divmod_cache[0] is not None and cur_head_var[0] == divmod_cache[0][0] and v == divmod_cache[0][1]:
                # Div/Mod Fusion: reuse cached quotient q_var -> rem = rax - q_var * v!
                q_var = divmod_cache[0][2]
                if q_var in pinned_map:
                    emit_mov_from_pinned('rdx', pinned_map[q_var][1], f'; fused divmod {q_var}')
                else:
                    q_off, _ = symbols[q_var]
                    emit_rbp_mem(0x48, 0x8b, 2, q_off, f'mov rdx, [rbp - {q_off}] ; fused divmod {q_var}')
                asm.emit(b'\x48\x69\xd2' + struct.pack('<i', v), f'imul rdx, rdx, {v}')
                asm.emit(b'\x48\x29\xd0', 'sub rax, rdx ; fused remainder')
                opt_stats['divmod_fused'] += 1
            elif op in ('/+', '%+') and v > 0 and _emit_const_udivmod_x64(asm, op, v, rbx_const_state):
                if op == '/+' and cur_head_var[0] is not None and v <= 0x7FFFFFFF:
                    pending_div[0] = (cur_head_var[0], v)
            elif op in ('/', '%') and v > 0 and _emit_const_divmod_x64(asm, op, v, rbx_const_state):
                if op == '/' and cur_head_var[0] is not None and v <= 0x7FFFFFFF:
                    pending_div[0] = (cur_head_var[0], v)
            else:
                load_operand(val_tok)
                if op in ('/', '%'):
                    if safe:
                        asm.emit(b'\x48\x85\xdb\x75\x02\x0f\x0b', 'test rbx, rbx; jnz +2; ud2 ; --safe div0')
                if op == '/':
                    asm.emit(b'\x48\x99\x48\xf7\xfb', 'cqo; idiv rbx')
                elif op == '%':
                    asm.emit(b'\x48\x99\x48\xf7\xfb\x48\x89\xd0', 'cqo; idiv rbx; mov rax, rdx ; remainder')
                elif op == '<<':
                    asm.emit(b'\x48\x89\xd9\x48\xd3\xe0', 'mov rcx, rbx; shl rax, cl')
                elif op == '>>':
                    asm.emit(b'\x48\x89\xd9\x48\xd3\xf8', 'mov rcx, rbx; sar rax, cl')
                elif op == '**':
                    asm.call('pow_int')
                    needs_pow_int = True
                elif op in ('+f', '-f', '*f', '/f'):
                    sse_op = {'+f': 0x58, '-f': 0x5C, '*f': 0x59, '/f': 0x5E}[op]
                    asm.emit(b'\x66\x48\x0f\x6e\xc0', 'movq xmm0, rax')
                    asm.emit(b'\x66\x48\x0f\x6e\xcb', 'movq xmm1, rbx')
                    asm.emit(bytes([0xF2, 0x0F, sse_op, 0xC1]), f'sse2 {op} xmm0, xmm1')
                    asm.emit(b'\x66\x48\x0f\x7e\xc0', 'movq rax, xmm0')
                elif op == '+!':
                    asm.emit(b'\xf0\x48\x0f\xc1\x18', 'lock xadd [rax], rbx ; atomic fetch-add')
                    asm.emit(b'\x48\x89\xd8', 'mov rax, rbx ; old value')
        elif val_tok.type == 'IDENT' and op in ('+', '-', '*', '&', '||', '^'):
            stk_off, _ = lookup_symbol(val_tok)
            if val_tok.val in pinned_map:
                rname, rnum = pinned_map[val_tok.val]
                rex_r = 0x4c if rnum >= 8 else 0x48
                rex_b = 0x49 if rnum >= 8 else 0x48
                r3 = rnum & 7
                if op == '+':
                    asm.emit(bytes([rex_r, 0x01, 0xc0 | (r3 << 3)]), f'add rax, {rname} ; {val_tok.val}')
                elif op == '-':
                    asm.emit(bytes([rex_r, 0x29, 0xc0 | (r3 << 3)]), f'sub rax, {rname} ; {val_tok.val}')
                elif op == '*':
                    asm.emit(bytes([rex_b, 0x0f, 0xaf, 0xc0 | r3]), f'imul rax, {rname} ; {val_tok.val}')
                elif op == '&':
                    asm.emit(bytes([rex_r, 0x21, 0xc0 | (r3 << 3)]), f'and rax, {rname} ; {val_tok.val}')
                elif op == '||':
                    asm.emit(bytes([rex_r, 0x09, 0xc0 | (r3 << 3)]), f'or rax, {rname} ; {val_tok.val}')
                elif op == '^':
                    asm.emit(bytes([rex_r, 0x31, 0xc0 | (r3 << 3)]), f'xor rax, {rname} ; {val_tok.val}')
            elif op == '+':
                emit_rbp_mem(0x48, 0x03, 0, stk_off, f'add rax, [rbp - {stk_off}] ; {val_tok.val}')
            elif op == '-':
                emit_rbp_mem(0x48, 0x2b, 0, stk_off, f'sub rax, [rbp - {stk_off}] ; {val_tok.val}')
            elif op == '*':
                if stk_off <= 128:
                    asm.emit(b'\x48\x0f\xaf\x45' + struct.pack('<b', -stk_off), f'imul rax, [rbp - {stk_off}] ; {val_tok.val}')
                else:
                    asm.emit(b'\x48\x0f\xaf\x85' + struct.pack('<i', -stk_off), f'imul rax, [rbp - {stk_off}] ; {val_tok.val}')
            elif op == '&':
                emit_rbp_mem(0x48, 0x23, 0, stk_off, f'and rax, [rbp - {stk_off}] ; {val_tok.val}')
            elif op == '||':
                emit_rbp_mem(0x48, 0x0b, 0, stk_off, f'or rax, [rbp - {stk_off}] ; {val_tok.val}')
            elif op == '^':
                emit_rbp_mem(0x48, 0x33, 0, stk_off, f'xor rax, [rbp - {stk_off}] ; {val_tok.val}')
        else:
            load_operand(val_tok)
            if op in ('/', '%'):
                if safe:
                    asm.emit(b'\x48\x85\xdb\x75\x02\x0f\x0b', 'test rbx, rbx; jnz +2; ud2 ; --safe div0')
            if op == '/':
                asm.emit(b'\x48\x99\x48\xf7\xfb', 'cqo; idiv rbx')
            elif op == '%':
                asm.emit(b'\x48\x99\x48\xf7\xfb\x48\x89\xd0', 'cqo; idiv rbx; mov rax, rdx ; remainder')
            elif op == '<<':
                asm.emit(b'\x48\x89\xd9\x48\xd3\xe0', 'mov rcx, rbx; shl rax, cl')
            elif op == '>>':
                asm.emit(b'\x48\x89\xd9\x48\xd3\xf8', 'mov rcx, rbx; sar rax, cl')
            elif op == '**':
                asm.call('pow_int')
                needs_pow_int = True
            elif op in ('+f', '-f', '*f', '/f'):
                sse_op = {'+f': 0x58, '-f': 0x5C, '*f': 0x59, '/f': 0x5E}[op]
                asm.emit(b'\x66\x48\x0f\x6e\xc0', 'movq xmm0, rax')
                asm.emit(b'\x66\x48\x0f\x6e\xcb', 'movq xmm1, rbx')
                asm.emit(bytes([0xF2, 0x0F, sse_op, 0xC1]), f'sse2 {op} xmm0, xmm1')
                asm.emit(b'\x66\x48\x0f\x7e\xc0', 'movq rax, xmm0')
            elif op == '+!':
                asm.emit(b'\xf0\x48\x0f\xc1\x18', 'lock xadd [rax], rbx ; atomic fetch-add')
                asm.emit(b'\x48\x89\xd8', 'mov rax, rbx ; old value')
        stream_type = 'INT'
        last_string_literal = None
        cur_head_var[0] = None
        cur_head_const[0] = None

    def emit_unary_op(op_tok):
        nonlocal stream_type, last_string_literal
        op = op_tok.type
        if op == '~':
            asm.emit(b'\x48\xf7\xd0', 'not rax')
        elif op == '!':
            asm.emit(b'\x48\x85\xc0\x0f\x94\xc0\x48\x0f\xb6\xc0', 'test rax, rax; sete al; movzx rax, al')
        elif op == '++':
            asm.emit(b'\x48\xff\xc0', 'inc rax')
        elif op == '--':
            asm.emit(b'\x48\xff\xc8', 'dec rax')
        stream_type = 'INT'
        last_string_literal = None
        cur_head_var[0] = None
        cur_head_const[0] = None
        cur_head_var[0] = None
        cur_head_const[0] = None

    def emit_exit_sink():
        asm.emit(b'\x48\x89\xc7', 'mov rdi, rax ; custom exit code')
        asm.emit(b'\xb8\x3c\x00\x00\x00', 'mov eax, 60 ; sys_exit')
        asm.syscall()

    def emit_error_sink(err_tok):
        if stream_type == 'STRING':
            asm.emit(b'\x48\x8b\x10', 'mov rdx, [rax] ; err len')
            asm.emit(b'\x48\x8d\x70\x08', 'lea rsi, [rax + 8] ; err buf')
            asm.emit(b'\x48\xc7\xc7\x02\x00\x00\x00', 'mov rdi, 2 ; stderr')
            asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; sys_write')
            asm.syscall()
        asm.emit(b'\x48\xc7\xc7\x01\x00\x00\x00', 'mov rdi, 1 ; exit 1')
        asm.emit(b'\x48\xc7\xc0\x3c\x00\x00\x00', 'mov rax, 60 ; sys_exit')
        asm.syscall()

    def emit_mem_read(op_tok):
        nonlocal stream_type, last_string_literal
        if safe:
            asm.emit(b'\x48\x3d\x00\x10\x00\x00\x73\x02\x0f\x0b', 'cmp rax, 4096; jae +2; ud2 ; --safe null guard')
        op = op_tok.type
        if op == '[1':
            asm.emit(b'\x48\x0f\xb6\x00', 'movzx rax, byte [rax]')
        elif op == '[4':
            asm.emit(b'\x8b\x00', 'mov eax, dword [rax]')
        elif op == '[8':
            asm.emit(b'\x48\x8b\x00', 'mov rax, qword [rax]')
        elif op == '[32':
            asm.emit(b'\xc5\xfe\x6f\x00', 'vmovdqu ymm0, [rax] ; AVX2 256-bit load')
        stream_type = 'INT'
        last_string_literal = None
        cur_head_var[0] = None
        cur_head_const[0] = None
        cur_head_var[0] = None
        cur_head_const[0] = None

    def emit_mem_write(op_tok, addr_tok):
        op = op_tok.type
        # Fast direct [pinned_reg] memory store (eliminates `mov rdi, reg`!)
        if not safe and addr_tok.type == 'IDENT' and addr_tok.val in pinned_map and op in (']1', ']4', ']8'):
            rname, rnum = pinned_map[addr_tok.val]
            # Avoid RSP(4)/R12(12) SIB and RBP(5)/R13(13) disp0 special encodings by falling back only for those,
            # or emit exact SIB/disp8! For r12: SIB=0x24, for r13: mod=01 disp8=0!
            r3 = rnum & 7
            rex_b = 1 if rnum >= 8 else 0
            if op == ']8':
                rex = 0x48 | rex_b
                if r3 == 4:
                    asm.emit(bytes([rex, 0x89, 0x04, 0x24]), f"mov qword [{rname}], rax")
                elif r3 == 5:
                    asm.emit(bytes([rex, 0x89, 0x45, 0x00]), f"mov qword [{rname}], rax")
                else:
                    asm.emit(bytes([rex, 0x89, r3]), f"mov qword [{rname}], rax")
                return
            elif op == ']4':
                pfx = bytes([0x40 | rex_b]) if rex_b else b''
                if r3 == 4:
                    asm.emit(pfx + b'\x89\x04\x24', f"mov dword [{rname}], eax")
                elif r3 == 5:
                    asm.emit(pfx + b'\x89\x45\x00', f"mov dword [{rname}], eax")
                else:
                    asm.emit(pfx + bytes([0x89, r3]), f"mov dword [{rname}], eax")
                return
            elif op == ']1':
                pfx = bytes([0x40 | rex_b]) if rex_b else b''
                if r3 == 4:
                    asm.emit(pfx + b'\x88\x04\x24', f"mov byte [{rname}], al")
                elif r3 == 5:
                    asm.emit(pfx + b'\x88\x45\x00', f"mov byte [{rname}], al")
                else:
                    asm.emit(pfx + bytes([0x88, r3]), f"mov byte [{rname}], al")
                return

        if addr_tok.type == 'IDENT':
            stk_off, _ = lookup_symbol(addr_tok)
            if addr_tok.val in pinned_map:
                emit_mov_from_pinned('rdi', pinned_map[addr_tok.val][1], f"; {addr_tok.val}")
            else:
                emit_rbp_mem(0x48, 0x8b, 7, stk_off, f"mov rdi, [rbp - {stk_off}] ; {addr_tok.val}")
        elif addr_tok.type == 'INT':
            v = addr_tok.val
            if 0 < v <= 0xFFFFFFFF:
                asm.emit(b'\xbf' + struct.pack('<I', v), f"mov edi, {v}")
            else:
                asm.emit(b'\x48\xbf' + struct.pack('<q', v), f"mov rdi, {v}")
        else:
            raise SyntaxError(f"Invalid memory write address '{addr_tok.val}' at line {addr_tok.line}:{addr_tok.col}")
        if safe:
            asm.emit(b'\x48\x81\xff\x00\x10\x00\x00\x73\x02\x0f\x0b', 'cmp rdi, 4096; jae +2; ud2 ; --safe null guard')
        if op == ']1':
            asm.emit(b'\x88\x07', 'mov byte [rdi], al')
        elif op == ']4':
            asm.emit(b'\x89\x07', 'mov dword [rdi], eax')
        elif op == ']8':
            asm.emit(b'\x48\x89\x07', 'mov qword [rdi], rax')
        elif op == ']32':
            asm.emit(b'\xc5\xfe\x7f\x07', 'vmovdqu [rdi], ymm0 ; AVX2 256-bit store')

    def emit_sub_call(name_tok):
        nonlocal stream_type, last_string_literal
        if (
            name_tok.val in inline_candidates
            and inlining_depth[0] < 2
            and name_tok.val in defined_subs
        ):
            inlining_depth[0] += 1
            emit_inline_sequence(inline_candidates[name_tok.val])
            inlining_depth[0] -= 1
            opt_stats['inlined'] += 1
            stream_type = 'INT'
            last_string_literal = None
            return
        called_subs.append(name_tok)
        asm.call(f'sub_{name_tok.val}')
        reset_bb_state()
        stream_type = 'INT'
        last_string_literal = None
        cur_head_var[0] = None
        cur_head_const[0] = None

    def emit_load_reg_keep_flags(reg_name, tok):
        """Loads INT or IDENT into rax/rbx WITHOUT modifying RFLAGS (for cmovcc)."""
        if tok.type == 'INT':
            v = tok.val
            if 0 <= v <= 0xFFFFFFFF:
                opc = b'\xb8' if reg_name == 'rax' else b'\xbb'
                asm.emit(opc + struct.pack('<I', v), f"mov {'eax' if reg_name == 'rax' else 'ebx'}, {v}")
            elif -0x80000000 <= v < 0:
                opc = b'\x48\xc7\xc0' if reg_name == 'rax' else b'\x48\xc7\xc3'
                asm.emit(opc + struct.pack('<i', v), f"mov {reg_name}, {v}")
            else:
                opc = b'\x48\xb8' if reg_name == 'rax' else b'\x48\xbb'
                asm.emit(opc + struct.pack('<q', v), f"mov {reg_name}, {v}")
        elif tok.type == 'IDENT':
            stk_off, _ = lookup_symbol(tok)
            if tok.val in pinned_map:
                emit_mov_from_pinned(reg_name, pinned_map[tok.val][1], f"; {tok.val}")
            else:
                reg_bits = 0 if reg_name == 'rax' else 3
                emit_rbp_mem(0x48, 0x8b, reg_bits, stk_off, f"mov {reg_name}, [rbp - {stk_off}] ; {tok.val}")

    def emit_syscall_args(arg_tokens, sys_tok):
        nonlocal stream_type, last_string_literal
        if len(arg_tokens) > 6:
            raise SyntaxError(f"Syscall $$ accepts at most 6 arguments at line {sys_tok.line}:{sys_tok.col}")
        reg_specs = [
            ('rdi', b'\x48\x31\xff', b'\x48\xbf', b'\x48\x8b\xbd'),
            ('rsi', b'\x48\x31\xf6', b'\x48\xbe', b'\x48\x8b\xb5'),
            ('rdx', b'\x48\x31\xd2', b'\x48\xba', b'\x48\x8b\x95'),
            ('r10', b'\x4d\x31\xd2', b'\x49\xba', b'\x4c\x8b\x95'),
            ('r8',  b'\x4d\x31\xc0', b'\x49\xb8', b'\x4c\x8b\x85'),
            ('r9',  b'\x4d\x31\xc9', b'\x49\xb9', b'\x4c\x8b\x8d'),
        ]
        n_args = len(arg_tokens)
        # Keep 1..4 arg syscalls compact; emit r8/r9 only when 5th/6th arg is used.
        limit = 4 if n_args <= 4 else 6
        for idx in range(limit):
            reg_name, xor_op, imm_op, mem_op = reg_specs[idx]
            if idx >= n_args:
                asm.emit(xor_op, f"xor {reg_name}, {reg_name}")
            else:
                at = arg_tokens[idx]
                if at.type == 'INT':
                    asm.emit(imm_op + struct.pack('<q', at.val), f"mov {reg_name}, {at.val}")
                elif at.type == 'IDENT':
                    stk_off, _ = lookup_symbol(at)
                    if at.val in pinned_map:
                        emit_mov_from_pinned(reg_name, pinned_map[at.val][1], f"; {at.val}")
                    else:
                        asm.emit(mem_op + struct.pack('<i', -stk_off), f"mov {reg_name}, [rbp - {stk_off}] ; {at.val}")
                elif at.type == 'STRING':
                    off = add_rodata_string(at.val.encode('utf-8'))
                    asm.lea_rip_rodata_reg(reg_name, off + 8, f"; cstr '{at.val[:20]}'")
                else:
                    raise SyntaxError(f"Invalid syscall argument '{at.val}' at line {at.line}:{at.col}")
        asm.syscall()
        reset_bb_state()
        stream_type = 'INT'
        last_string_literal = None
        cur_head_var[0] = None
        cur_head_const[0] = None

    def parse_syscall_from_stream():
        sys_tok = consume('$$')
        consume('(')
        arg_tokens = []
        while peek() and peek().type != ')':
            if peek().type == ',':
                consume(',')
                continue
            arg_tokens.append(consume())
        consume(')')
        emit_syscall_args(arg_tokens, sys_tok)

    def emit_write_rodata(s_text):
        if not s_text:
            return
        off = add_rodata_string(s_text.encode('utf-8'))
        asm.emit(b'\x56', 'push rsi ; preserve pinned rsi')
        asm.lea_rip_rodata(off, f"; '{s_text.replace(chr(10), '\\\\n')[:20]}'")
        asm.emit(b'\x48\x8b\x10', 'mov rdx, [rax] ; len')
        asm.emit(b'\x48\x8d\x70\x08', 'lea rsi, [rax + 8] ; buf')
        asm.emit(b'\x48\xc7\xc7\x01\x00\x00\x00', 'mov rdi, 1 ; stdout')
        asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; sys_write')
        asm.syscall()
        asm.emit(b'\x5e', 'pop rsi ; restore pinned rsi')

    def emit_sink(sink_tok):
        nonlocal needs_print_int, needs_print_int_raw
        if stream_type == 'INT':
            asm.call('print_int')
            needs_print_int = True
        elif stream_type == 'STRING':
            # Compile-time string interpolation when placeholders like {var} exist
            if last_string_literal and re.search(r'\{[a-zA-Z_][a-zA-Z0-9_]*\}', last_string_literal):
                asm.emit(b'\x50', 'push rax ; preserve string ptr')
                parts = re.split(r'(\{[a-zA-Z_][a-zA-Z0-9_]*\})', last_string_literal)
                for seg in parts:
                    if not seg:
                        continue
                    if seg.startswith('{') and seg.endswith('}'):
                        var_name = seg[1:-1]
                        if var_name not in symbols:
                            raise NameError(f"Undefined interpolated variable '{var_name}' at line {sink_tok.line}:{sink_tok.col}")
                        stk_off, sym_t = symbols[var_name]
                        if var_name in pinned_map:
                            emit_mov_from_pinned('rax', pinned_map[var_name][1], f"; interp {var_name}")
                        else:
                            asm.emit(b'\x48\x8b\x85' + struct.pack('<i', -stk_off), f"mov rax, [rbp - {stk_off}] ; interp {var_name}")
                        if sym_t == 'INT':
                            asm.call('print_int_raw')
                            needs_print_int_raw = True
                        else:
                            asm.emit(b'\x48\x8b\x10', 'mov rdx, [rax] ; len')
                            asm.emit(b'\x48\x8d\x70\x08', 'lea rsi, [rax + 8] ; buf')
                            asm.emit(b'\x48\xc7\xc7\x01\x00\x00\x00', 'mov rdi, 1 ; stdout')
                            asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; sys_write')
                            asm.syscall()
                    else:
                        emit_write_rodata(seg)
                asm.emit(b'\x58', 'pop rax ; restore string ptr')
            else:
                asm.emit(b'\x50\x56', 'push rax; push rsi ; preserve string ptr & rsi')
                asm.emit(b'\x48\x8b\x10', 'mov rdx, [rax] ; len')
                asm.emit(b'\x48\x8d\x70\x08', 'lea rsi, [rax + 8] ; buf')
                asm.emit(b'\x48\xc7\xc7\x01\x00\x00\x00', 'mov rdi, 1 ; stdout')
                asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; sys_write')
                asm.syscall()
                asm.emit(b'\x5e\x58', 'pop rsi; pop rax ; restore rsi & string ptr')
        else:
            raise TypeError(f"Cannot route unknown stream type to $ sink at line {sink_tok.line}:{sink_tok.col}")

    def emit_inline_sequence(seq_tokens):
        nonlocal stream_type
        idx = 0
        n_seq = len(seq_tokens)
        while idx < n_seq:
            tok = seq_tokens[idx]
            if tok.type == '|':
                idx += 1
                continue
            if tok.type in ('INT', 'STRING', 'IDENT'):
                # In-place 1-instruction `add/sub/inc/dec r_pinned, imm8` when pattern is:
                #   IDENT(v) [|] ('+'|'-') INT(imm8) > IDENT(v)  followed by dead-RAX token (IDENT/INT/STRING)
                if (
                    tok.type == 'IDENT' and tok.val in pinned_map
                    and idx + 4 < n_seq
                    and seq_tokens[idx + 1].type in ('+', '-')
                    and seq_tokens[idx + 2].type == 'INT' and -128 <= seq_tokens[idx + 2].val <= 127
                    and seq_tokens[idx + 3].type == '>'
                    and seq_tokens[idx + 4].type == 'IDENT' and seq_tokens[idx + 4].val == tok.val
                    and idx + 5 < n_seq and seq_tokens[idx + 5].type in ('IDENT', 'INT', 'STRING')
                ):
                    rname, rnum = pinned_map[tok.val]
                    rex = 0x49 if rnum >= 8 else 0x48
                    r3 = rnum & 7
                    op_c = seq_tokens[idx + 1].type
                    iv = seq_tokens[idx + 2].val
                    if op_c == '+' and iv == 1:
                        asm.emit(bytes([rex, 0xFF, 0xC0 | r3]), f'inc {rname} ; in-place {tok.val}')
                    elif op_c == '-' and iv == 1:
                        asm.emit(bytes([rex, 0xFF, 0xC8 | r3]), f'dec {rname} ; in-place {tok.val}')
                    elif op_c == '+':
                        asm.emit(bytes([rex, 0x83, 0xC0 | r3]) + struct.pack('<b', iv), f'add {rname}, {iv} ; in-place {tok.val}')
                    else:
                        asm.emit(bytes([rex, 0x83, 0xE8 | r3]) + struct.pack('<b', iv), f'sub {rname}, {iv} ; in-place {tok.val}')
                    if divmod_cache[0] is not None and tok.val in (divmod_cache[0][0], divmod_cache[0][2]):
                        divmod_cache[0] = None
                    const_var_vals.pop(tok.val, None)
                    cur_head_var[0] = None
                    cur_head_const[0] = None
                    idx += 5
                    continue
                emit_load_head(tok)
                idx += 1
            elif tok.type in BINARY_OPS:
                if idx + 1 >= n_seq:
                    raise SyntaxError(f"Missing operand after '{tok.val}' at line {tok.line}:{tok.col}")
                emit_binary_op(tok, seq_tokens[idx + 1])
                idx += 2
            elif tok.type in UNARY_OPS:
                emit_unary_op(tok)
                idx += 1
            elif tok.type in MEM_READ_OPS:
                emit_mem_read(tok)
                idx += 1
            elif tok.type in MEM_WRITE_OPS:
                if idx + 1 >= n_seq:
                    raise SyntaxError(f"Missing address after '{tok.val}' at line {tok.line}:{tok.col}")
                emit_mem_write(tok, seq_tokens[idx + 1])
                idx += 2
            elif tok.type == '->':
                if idx + 1 >= n_seq or seq_tokens[idx + 1].type != 'IDENT':
                    raise SyntaxError(f"Expected subroutine name after '->' at line {tok.line}:{tok.col}")
                emit_sub_call(seq_tokens[idx + 1])
                idx += 2
            elif tok.type == '$$':
                if idx + 1 >= n_seq or seq_tokens[idx + 1].type != '(':
                    raise SyntaxError(f"Expected '(' after '$$' at line {tok.line}:{tok.col}")
                idx += 2
                arg_tokens = []
                while idx < n_seq and seq_tokens[idx].type != ')':
                    if seq_tokens[idx].type != ',':
                        arg_tokens.append(seq_tokens[idx])
                    idx += 1
                if idx >= n_seq or seq_tokens[idx].type != ')':
                    raise SyntaxError(f"Unterminated '$$' argument list at line {tok.line}:{tok.col}")
                idx += 1
                emit_syscall_args(arg_tokens, tok)
            elif tok.type == '>':
                if idx + 1 >= n_seq or seq_tokens[idx + 1].type != 'IDENT':
                    raise SyntaxError(f"Expected identifier after '>' at line {tok.line}:{tok.col}")
                store_symbol(seq_tokens[idx + 1], stream_type)
                idx += 2
            elif tok.type == '$':
                emit_sink(tok)
                idx += 1
            elif tok.type == '!$':
                emit_error_sink(tok)
                idx += 1
            elif tok.type == '!!':
                emit_exit_sink()
                idx += 1
            else:
                raise SyntaxError(f"Unexpected token {tok.type} ({tok.val!r}) in branch action at line {tok.line}:{tok.col}")

    def split_branch_arms(body_tokens):
        depth = 0
        pipe_positions = []
        for idx, tok in enumerate(body_tokens):
            if tok.type == '[':
                depth += 1
            elif tok.type == ']':
                depth -= 1
            elif tok.type == '|' and depth == 0:
                pipe_positions.append(idx)

        if not pipe_positions:
            return body_tokens, []

        split_idx = None
        for p in pipe_positions:
            if p + 1 < len(body_tokens) and body_tokens[p + 1].type in ('INT', 'STRING', 'IDENT', '->'):
                split_idx = p
                break
        if split_idx is None:
            split_idx = pipe_positions[-1]

        return body_tokens[:split_idx], body_tokens[split_idx + 1:]

    def compile_branch():
        nonlocal stream_type, last_string_literal
        consume('?')
        consume('[')
        while peek() and peek().type == 'NEWLINE':
            consume()

        first = peek()
        if first and (first.type == 'CMP' or first.type == '>'):
            cmp_tok = consume('CMP') if first.type == 'CMP' else consume('>')
            cmp_val_tok = consume()
            emit_cmp_rax(cmp_val_tok)
            consume(':')

            body_tokens = []
            depth = 0
            while peek():
                cur = peek()
                if cur.type == '[':
                    depth += 1
                    body_tokens.append(consume())
                elif cur.type == ']':
                    if depth == 0:
                        break
                    depth -= 1
                    body_tokens.append(consume())
                elif cur.type == 'NEWLINE':
                    consume()
                else:
                    body_tokens.append(consume())
            consume(']')

            true_tokens, false_tokens = split_branch_arms(body_tokens)
            if not true_tokens or not false_tokens:
                raise SyntaxError(f"Conditional branch requires both true and false arms separated by '|' at line {cmp_tok.line}")

            # Phase 2: Branchless cmovcc for pure single-value INT/IDENT selections
            cmov_opcodes = {
                '<': (0x4C, 'cmovl'),
                '<=': (0x4E, 'cmovle'),
                '>': (0x4F, 'cmovg'),
                '>=': (0x4D, 'cmovge'),
                '==': (0x44, 'cmove'),
                '!=': (0x45, 'cmovne'),
            }
            def _is_pure_val(arm):
                if len(arm) != 1:
                    return False
                t0 = arm[0]
                if t0.type == 'INT':
                    return True
                if t0.type == 'IDENT' and t0.val in symbols and symbols[t0.val][1] == 'INT':
                    return True
                return False

            if cmp_tok.val in cmov_opcodes and _is_pure_val(true_tokens) and _is_pure_val(false_tokens):
                c_opc, c_mnem = cmov_opcodes[cmp_tok.val]
                emit_load_reg_keep_flags('rax', false_tokens[0])
                emit_load_reg_keep_flags('rbx', true_tokens[0])
                asm.emit(bytes([0x48, 0x0F, c_opc, 0xC3]), f"{c_mnem} rax, rbx ; branchless")
                reset_bb_state()
                opt_stats['cmov'] += 1
                stream_type = 'INT'
                last_string_literal = None
                return

            reset_bb_state()
            lbl_true = gen_label('branch_true')
            lbl_end = gen_label('branch_end')

            cond_opcodes = {
                '<': (0x8C, 'jl'),
                '<=': (0x8E, 'jle'),
                '>': (0x8F, 'jg'),
                '>=': (0x8D, 'jge'),
                '==': (0x84, 'je'),
                '!=': (0x85, 'jne')
            }
            if cmp_tok.val not in cond_opcodes:
                raise SyntaxError(f"Unsupported comparison operator '{cmp_tok.val}' at line {cmp_tok.line}")

            opc, mnem = cond_opcodes[cmp_tok.val]
            asm.j_cond(opc, lbl_true, mnem)

            saved_type = stream_type
            emit_inline_sequence(false_tokens)
            false_type = stream_type
            asm.jmp(lbl_end)

            asm.label(lbl_true)
            stream_type = saved_type
            emit_inline_sequence(true_tokens)
            true_type = stream_type

            asm.label(lbl_end)
            reset_bb_state()
            stream_type = true_type or false_type
            last_string_literal = None
            return

        cases = []
        default_arm = None
        while peek() and peek().type != ']':
            if peek().type == 'NEWLINE':
                consume()
                continue
            pat_tok = consume()
            consume(':')
            arm_tokens = []
            while peek() and peek().type not in ('NEWLINE', ']'):
                arm_tokens.append(consume())
            if pat_tok.type == 'IDENT' and pat_tok.val == '_':
                default_arm = arm_tokens
            elif pat_tok.type in ('INT', 'IDENT'):
                cases.append((pat_tok, arm_tokens))
            else:
                raise SyntaxError(f"Invalid pattern match key '{pat_tok.val}' at line {pat_tok.line}:{pat_tok.col}")
        consume(']')

        lbl_end = gen_label('match_end')
        saved_type = stream_type
        result_type = saved_type

        for pat_tok, arm_tokens in cases:
            lbl_next = gen_label('match_next')
            emit_cmp_rax(pat_tok)
            asm.j_cond(0x85, lbl_next, 'jne')
            stream_type = saved_type
            emit_inline_sequence(arm_tokens)
            result_type = stream_type
            asm.jmp(lbl_end)
            asm.label(lbl_next)

        if default_arm is not None:
            stream_type = saved_type
            emit_inline_sequence(default_arm)
            result_type = stream_type

        asm.label(lbl_end)
        reset_bb_state()
        stream_type = result_type
        last_string_literal = None

    def compile_block_body(allow_tco=False):
        nonlocal stream_type
        tail_jmp = False
        while peek() and peek().type != ']':
            bt = peek()
            if bt.type in ('|', 'NEWLINE'):
                consume()
                continue
            if bt.type in ('IDENT', 'INT', 'STRING'):
                emit_load_head(consume())
            elif bt.type in BINARY_OPS:
                op_t = consume()
                val_t = consume()
                emit_binary_op(op_t, val_t)
            elif bt.type in UNARY_OPS:
                emit_unary_op(consume())
            elif bt.type in MEM_READ_OPS:
                emit_mem_read(consume())
            elif bt.type in MEM_WRITE_OPS:
                op_t = consume()
                addr_t = consume()
                emit_mem_write(op_t, addr_t)
            elif bt.type == '->':
                consume('->')
                target_tok = consume('IDENT')
                # Check if this call is in strict tail position (only '|' / NEWLINE before ']')
                if allow_tco and target_tok.val not in inline_candidates:
                    la = 0
                    while peek(la) and peek(la).type in ('|', 'NEWLINE'):
                        la += 1
                    if peek(la) and peek(la).type == ']':
                        called_subs.append(target_tok)
                        asm.jmp(f'sub_{target_tok.val}')
                        opt_stats['tco'] += 1
                        stream_type = 'INT'
                        tail_jmp = True
                        continue
                emit_sub_call(target_tok)
            elif bt.type == '$$':
                parse_syscall_from_stream()
            elif bt.type == '>':
                consume('>')
                store_id = consume('IDENT')
                store_symbol(store_id, stream_type)
            elif bt.type == '$':
                emit_sink(consume('$'))
            elif bt.type == '!$':
                emit_error_sink(consume('!$'))
            elif bt.type == '!!':
                consume('!!')
                emit_exit_sink()
            elif bt.type == '?':
                compile_branch()
            elif bt.type == '@':
                compile_loop()
            elif bt.type == '::':
                compile_sub_def()
            else:
                raise SyntaxError(f"Unexpected token {bt.type} ({bt.val!r}) inside block at line {bt.line}:{bt.col}")
        return tail_jmp

    def compile_sub_def():
        nonlocal stream_type
        consume('::')
        name_tok = consume('IDENT')
        consume('[')
        if name_tok.val in defined_subs:
            raise SyntaxError(f"Duplicate subroutine definition '{name_tok.val}' at line {name_tok.line}:{name_tok.col}")
        defined_subs.add(name_tok.val)
        # Whole-program LTO DCE: eliminate unreachable subroutines completely (0 bytes!)
        if name_tok.val not in reachable_subs:
            d = 0
            while peek():
                tk = consume()
                if tk.type == '[':
                    d += 1
                elif tk.type == ']':
                    if d == 0:
                        break
                    d -= 1
            opt_stats['dce_subs'] += 1
            return
        lbl_skip = gen_label(f'sub_skip_{name_tok.val}')
        asm.jmp(lbl_skip)
        asm.label(f'sub_{name_tok.val}')
        reset_bb_state()
        is_recursive = name_tok.val in recursive_subs
        save_vars = sorted(sub_writes.get(name_tok.val, ())) if is_recursive else []
        if is_recursive:
            for vname in save_vars:
                emit_save_var(vname)
        saved_type = stream_type
        stream_type = 'INT'
        did_tco = compile_block_body(allow_tco=(not is_recursive))
        consume(']')
        if is_recursive:
            for vname in reversed(save_vars):
                emit_restore_var(vname)
        if not did_tco:
            asm.emit(b'\xc3', f'ret ; end ::{name_tok.val}')
        asm.label(lbl_skip)
        reset_bb_state()
        stream_type = saved_type

    def compile_loop():
        nonlocal stream_type
        consume('@')
        consume('[')
        cmp_tok = consume('CMP') if peek().type == 'CMP' else consume('>')
        cmp_val_tok = consume()
        consume(':')

        # Phase 2/3: SCEV Closed-Form Induction Folding for canonical arithmetic series
        #   @ [ > 0 : s | + n > s | n | - 1 > n ] -> O(1) s += n*(n+1)/2; n = 0
        #   @ [ > 0 : s | + K > s | n | - 1 > n ] -> O(1) s += n*K;       n = 0
        if cmp_tok.val == '>' and cmp_val_tok.type == 'INT' and cmp_val_tok.val == 0:
            scan = pos
            body_flat = []
            ok_flat = True
            while scan < len(tokens) and tokens[scan].type != ']':
                st = tokens[scan]
                if st.type in ('[', '?', '@', '::', '->', '$$', '$', '!$', '!!'):
                    ok_flat = False
                    break
                if st.type not in ('|', 'NEWLINE'):
                    body_flat.append(st)
                scan += 1
            if (
                ok_flat and scan < len(tokens) and tokens[scan].type == ']'
                and len(body_flat) == 10
                and body_flat[0].type == 'IDENT' and body_flat[1].type == '+'
                and body_flat[3].type == '>' and body_flat[4].type == 'IDENT' and body_flat[4].val == body_flat[0].val
                and body_flat[5].type == 'IDENT' and body_flat[6].type == '-'
                and body_flat[7].type == 'INT' and body_flat[7].val == 1
                and body_flat[8].type == '>' and body_flat[9].type == 'IDENT' and body_flat[9].val == body_flat[5].val
                and body_flat[0].val != body_flat[5].val
                and body_flat[0].val in symbols and body_flat[5].val in symbols
            ):
                acc_tok, rhs_tok, n_tok = body_flat[0], body_flat[2], body_flat[5]
                if (rhs_tok.type == 'IDENT' and rhs_tok.val == n_tok.val) or rhs_tok.type == 'INT':
                    pos_end = scan + 1
                    lbl_skip = gen_label('scev_skip')
                    asm.emit(b'\x48\x85\xc0', 'test rax, rax ; SCEV guard')
                    asm.j_cond(0x8E, lbl_skip, 'jle')
                    if rhs_tok.type == 'IDENT':
                        asm.emit(b'\x48\x8d\x58\x01', 'lea rbx, [rax + 1]')
                        asm.emit(b'\x48\xf7\xe3', 'mul rbx ; 128-bit rdx:rax = n*(n+1)')
                        asm.emit(b'\x48\x0f\xac\xd0\x01', 'shrd rax, rdx, 1 ; exact n*(n+1)/2')
                    else:
                        emit_binary_op(Token('*', '*', rhs_tok.line, rhs_tok.col), rhs_tok)
                    emit_binary_op(Token('+', '+', acc_tok.line, acc_tok.col), acc_tok)
                    store_symbol(acc_tok, 'INT')
                    asm.emit(b'\x31\xc0', 'xor eax, eax')
                    store_symbol(n_tok, 'INT')
                    asm.label(lbl_skip)
                    reset_bb_state()
                    opt_stats['scev'] = opt_stats.get('scev', 0) + 1
                    # Advance cursor past ']'
                    while pos < pos_end:
                        consume()
                    return

        # Phase 3: Constant-Trip Full Unrolling (1 <= K <= 16) + 4x Countdown Unrolling
        if cmp_tok.val == '>' and cmp_val_tok.type == 'INT' and cmp_val_tok.val == 0:
            scan = pos
            body_raw = []
            ok_flat = True
            while scan < len(tokens) and tokens[scan].type != ']':
                st = tokens[scan]
                if st.type in ('[', '?', '@', '::', '->', '$$', '$', '!$', '!!'):
                    ok_flat = False
                    break
                if st.type not in ('|', 'NEWLINE'):
                    body_raw.append(st)
                scan += 1
            if (
                ok_flat and scan < len(tokens) and tokens[scan].type == ']'
                and len(body_raw) >= 6
                and body_raw[-5].type == 'IDENT' and body_raw[-4].type == '-'
                and body_raw[-3].type == 'INT' and body_raw[-3].val == 1
                and body_raw[-2].type == '>' and body_raw[-1].type == 'IDENT' and body_raw[-1].val == body_raw[-5].val
            ):
                k_tok = body_raw[-5]
                inner_body = body_raw[:-5]
                k_reads_inner = any(tk.type == 'IDENT' and tk.val == k_tok.val for tk in inner_body)
                trip_k = const_var_vals.get(k_tok.val)
                pos_end = scan + 1
                # Full unroll for small constant trip count (e.g. 9 > k; k | @ [ > 0 : ... ])
                if not k_reads_inner and trip_k is not None and 1 <= trip_k <= 16 and cur_head_var[0] == k_tok.val:
                    rbx_const_state[0] = None
                    for _ in range(trip_k):
                        divmod_cache[0] = None
                        cur_head_var[0] = None
                        emit_inline_sequence(inner_body)
                    asm.emit(b'\x31\xc0', 'xor eax, eax ; unrolled trip done')
                    store_symbol(k_tok, 'INT')
                    reset_bb_state()
                    const_var_vals.clear()
                    opt_stats['full_unroll'] += 1
                    while pos < pos_end:
                        consume()
                    return
                # 4x countdown loop unrolling for larger flat loops (e.g. 286-limb 1000! inner loop)
                if len(body_raw) <= 32:
                    reset_bb_state()
                    const_var_vals.clear()
                    lbl_u4_top = gen_label('u4_top')
                    lbl_u4_tail = gen_label('u4_tail')
                    lbl_u4_tcond = gen_label('u4_tcond')
                    asm.emit(b'\x48\x83\xf8\x04', 'cmp rax, 4')
                    asm.j_cond(0x8C, lbl_u4_tcond, 'jl')
                    asm.label(lbl_u4_top)
                    rbx_const_state[0] = None
                    for _ in range(4):
                        divmod_cache[0] = None
                        cur_head_var[0] = None
                        emit_inline_sequence(body_raw)
                    asm.emit(b'\x48\x83\xf8\x04', 'cmp rax, 4')
                    asm.j_cond(0x8D, lbl_u4_top, 'jge')
                    asm.jmp(lbl_u4_tcond)
                    asm.label(lbl_u4_tail)
                    reset_bb_state()
                    emit_inline_sequence(body_raw)
                    asm.label(lbl_u4_tcond)
                    reset_bb_state()
                    asm.emit(b'\x48\x85\xc0', 'test rax, rax')
                    asm.j_cond(0x8F, lbl_u4_tail, 'jg')
                    reset_bb_state()
                    opt_stats['unroll_4x'] += 1
                    while pos < pos_end:
                        consume()
                    return

        reset_bb_state()
        const_var_vals.clear()

        # Phase 2: Loop Inversion — jump to condition at bottom to eliminate
        # the unconditional back-edge jmp from every iteration.
        lbl_loop_body = gen_label('loop_body')
        lbl_loop_cond = gen_label('loop_cond')

        cond_map = {
            '<': (0x8C, 'jl'),
            '<=': (0x8E, 'jle'),
            '>': (0x8F, 'jg'),
            '>=': (0x8D, 'jge'),
            '==': (0x84, 'je'),
            '!=': (0x85, 'jne')
        }
        if cmp_tok.val not in cond_map:
            raise SyntaxError(f"Unsupported loop comparison '{cmp_tok.val}' at line {cmp_tok.line}")
        c_opc, c_mnem = cond_map[cmp_tok.val]

        asm.jmp(lbl_loop_cond)
        asm.label(lbl_loop_body)
        reset_bb_state()
        compile_block_body()
        consume(']')
        asm.label(lbl_loop_cond)
        reset_bb_state()
        emit_cmp_rax(cmp_val_tok)
        asm.j_cond(c_opc, lbl_loop_body, c_mnem)
        reset_bb_state()
        opt_stats['inverted_loops'] += 1

    while pos < len(tokens):
        t = peek()
        if t.type == 'EOF':
            break
        if t.type == 'NEWLINE':
            consume()
            continue
        if t.type == '::':
            compile_sub_def()
            continue

        if t.type == '->':
            consume('->')
            emit_sub_call(consume('IDENT'))
        else:
            emit_load_head(consume())

        while True:
            t = peek()
            if not t or t.type in ('NEWLINE', 'EOF'):
                break

            if t.type == '>':
                consume('>')
                id_tok = consume('IDENT')
                store_symbol(id_tok, stream_type)
                continue

            if t.type == '|':
                consume('|')
                nxt = peek()
                if not nxt or nxt.type in ('NEWLINE', 'EOF'):
                    raise SyntaxError(f"Unexpected end of statement after '|' at line {t.line}:{t.col}")

                if nxt.type == '$':
                    emit_sink(consume('$'))
                    continue

                if nxt.type == '!$':
                    emit_error_sink(consume('!$'))
                    continue

                if nxt.type == '!!':
                    consume('!!')
                    emit_exit_sink()
                    continue

                if nxt.type == '$$':
                    parse_syscall_from_stream()
                    continue

                if nxt.type == '->':
                    consume('->')
                    emit_sub_call(consume('IDENT'))
                    continue

                if nxt.type in MEM_READ_OPS:
                    emit_mem_read(consume())
                    continue

                if nxt.type in MEM_WRITE_OPS:
                    op_tok = consume()
                    addr_tok = consume()
                    emit_mem_write(op_tok, addr_tok)
                    continue

                if nxt.type in BINARY_OPS:
                    op_tok = consume()
                    val_tok = consume()
                    emit_binary_op(op_tok, val_tok)
                    continue

                if nxt.type in UNARY_OPS:
                    emit_unary_op(consume())
                    continue

                if nxt.type == '?':
                    compile_branch()
                    continue

                if nxt.type == '@':
                    compile_loop()
                    continue

                raise SyntaxError(f"Unexpected token '{nxt.val}' after pipe at line {nxt.line}:{nxt.col}")

            raise SyntaxError(f"Unexpected token '{t.val}' at line {t.line}:{t.col}")

    for sub_tok in called_subs:
        if sub_tok.val not in defined_subs:
            raise NameError(f"Undefined subroutine '{sub_tok.val}' at line {sub_tok.line}:{sub_tok.col}")

    asm.emit(b'\xb8\x3c\x00\x00\x00', 'mov eax, 60 ; sys_exit')
    asm.emit(b'\x31\xff', 'xor edi, edi')
    asm.syscall()

    if needs_print_int:
        emit_print_int_routine(asm, include_newline=True)
    if needs_print_int_raw:
        emit_print_int_routine(asm, include_newline=False)
    if needs_pow_int:
        emit_pow_int_routine(asm)

    if win32_pe:
        from targets import emit_win32_runtime_helpers, get_win32_shim_iat_rvas, build_win32_pe_image
        emit_win32_runtime_helpers(asm, get_win32_shim_iat_rvas(), base_vaddr=0x400000)
        code_bytes = asm.resolve(code_offset + len(asm.code))
        binary_bytes = build_win32_pe_image(code_bytes, bytes(rodata))
        meta = {
            'target': 'windows-x86_64-native',
            'code_bytes': code_bytes,
            'rodata': rodata,
            'asm_log': asm.asm_log,
            'entry_vaddr': 0x400000 + code_offset,
            'symbols': symbols,
            'analysis': analysis,
            'opt_stats': opt_stats,
        }
        return binary_bytes, meta

    code_bytes = asm.resolve(code_offset + len(asm.code))
    total_file_size = code_offset + len(code_bytes) + len(rodata)

    base_vaddr = 0x400000
    ehdr = struct.pack(
        '<16sHHIQQQIHHHHHH',
        b'\x7fELF\x02\x01\x01\x00' + b'\x00' * 8,
        2,
        0x3E,
        1,
        base_vaddr + code_offset,
        64,
        0,
        0,
        64,
        56,
        1,
        0,
        0,
        0
    )

    phdr = struct.pack(
        '<IIQQQQQQ',
        1,
        7,
        0,
        base_vaddr,
        base_vaddr,
        total_file_size,
        max(0x300000, total_file_size + 0x200000),
        0x1000
    )

    padding = b'\x00' * (code_offset - (len(ehdr) + len(phdr)))
    binary_bytes = ehdr + phdr + padding + code_bytes + rodata

    meta = {
        'ehdr': ehdr,
        'phdr': phdr,
        'code_bytes': code_bytes,
        'rodata': rodata,
        'asm_log': asm.asm_log,
        'entry_vaddr': base_vaddr + code_offset,
        'symbols': symbols,
        'analysis': analysis,
        'opt_stats': opt_stats,
    }
    return binary_bytes, meta


def dump_readelf(binary_bytes):
    ehdr_fmt = '<16sHHIQQQIHHHHHH'
    (ident, e_type, e_mach, e_ver, e_entry, e_phoff, e_shoff, e_flags,
     e_ehsize, e_phentsize, e_phnum, e_shentsize, e_shnum, e_shstrndx) = struct.unpack_from(ehdr_fmt, binary_bytes, 0)

    print("ELF Header:")
    magic = ' '.join(f"{b:02x}" for b in ident)
    print(f"  Magic:                             {magic}")
    print("  Class:                             ELF64")
    print("  Data:                              2's complement, little endian")
    print("  Version:                           1 (current)")
    print("  OS/ABI:                            UNIX - System V")
    print("  Type:                              EXEC (Executable file)")
    print("  Machine:                           Advanced Micro Devices X86-64")
    print(f"  Version:                           0x{e_ver:x}")
    print(f"  Entry point address:               0x{e_entry:x}")
    print(f"  Start of program headers:          {e_phoff} (bytes into file)")
    print(f"  Start of section headers:          {e_shoff} (bytes into file)")
    print(f"  Flags:                             0x{e_flags:x}")
    print(f"  Size of this header:               {e_ehsize} (bytes)")
    print(f"  Size of program headers:           {e_phentsize} (bytes)")
    print(f"  Number of program headers:         {e_phnum}")

    phdr_fmt = '<IIQQQQQQ'
    (p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align) = struct.unpack_from(phdr_fmt, binary_bytes, e_phoff)
    flags_str = ('R' if p_flags & 4 else ' ') + ('W' if p_flags & 2 else ' ') + ('E' if p_flags & 1 else ' ')
    print("\nProgram Headers:")
    print("  Type           Offset             VirtAddr           PhysAddr")
    print("                 FileSiz            MemSiz              Flags  Align")
    print(f"  LOAD           0x{p_offset:016x} 0x{p_vaddr:016x} 0x{p_paddr:016x}")
    print(f"                 0x{p_filesz:016x} 0x{p_memsz:016x}  {flags_str}    0x{p_align:x}")


def dump_hex(binary_bytes):
    print("ELF64 Binary Hex Dump:")
    for offset in range(0, len(binary_bytes), 16):
        chunk = binary_bytes[offset:offset + 16]
        hex_str = ' '.join(f"{b:02x}" for b in chunk)
        ascii_str = ''.join(chr(b) if 32 <= b <= 126 else '.' for b in chunk)
        print(f"  {offset:08x}:  {hex_str:<48}  |{ascii_str}|")


def main():
    args = sys.argv[1:]
    if not args or '--help' in args or '-h' in args:
        print(f"Axil Native Compiler (axilc) v{VERSION}")
        print("Usage: python3 axilc.py <source.axil> [-o <output_binary>] [flags]")
        print("\nOptions:")
        print("  -o <binary>      Specify output binary name (default: <basename>)")
        print("  --target <t>     Target: linux-x86_64, wasm32, windows-x86_64, darwin-arm64, darwin-x86_64")
        print("  --safe           Inject compile-time hardware traps (div-by-zero, low-addr guard)")
        print("  --strict         Run static safety & type checker (div0, type mismatch, use-before-init, infinite loop)")
        print("  --readelf        Decode and print ELF64 headers and segments")
        print("  --dump-asm       Print generated x86-64 assembly instructions")
        print("  --dump-ir        Print 32-bit Linear Stream IR, regalloc & recursion analysis")
        print("  --dump-hex       Print binary hexdump")
        print("  --dump-tokens    Display lexical token stream")
        print("  -v, --version    Display compiler version")
        sys.exit(0)

    if '-v' in args or '--version' in args:
        print(f"axilc v{VERSION}")
        sys.exit(0)

    input_file = None
    output_file = None
    target = 'linux-x86_64'
    flags = set()
    i = 0
    while i < len(args):
        arg = args[i]
        if arg == '-o':
            if i + 1 >= len(args):
                sys.stderr.write("Error: -o requires an output path\n")
                sys.exit(1)
            output_file = args[i + 1]
            i += 2
        elif arg == '--target':
            if i + 1 >= len(args):
                sys.stderr.write("Error: --target requires a target name (linux-x86_64, wasm32, windows-x86_64)\n")
                sys.exit(1)
            target = args[i + 1]
            i += 2
        elif arg.startswith('--'):
            flags.add(arg)
            i += 1
        elif input_file is None:
            input_file = arg
            i += 1
        else:
            sys.stderr.write(f"Error: unexpected argument '{arg}'\n")
            sys.exit(1)

    if input_file is None:
        sys.stderr.write("Error: no input file specified\n")
        sys.exit(1)

    if output_file is None:
        base, _ = os.path.splitext(input_file)
        output_file = base or "a.out"

    if not os.path.exists(input_file):
        sys.stderr.write(f"Error: file not found: {input_file}\n")
        sys.exit(1)

    with open(input_file, 'r', encoding='utf-8') as f:
        abs_in = os.path.abspath(input_file)
        src = preprocess_source(f.read(), os.path.dirname(abs_in), _seen={abs_in})

    if '--dump-tokens' in flags:
        print("--- Lexical Token Stream ---")
        for tok in lex(src):
            print(f"  {tok}")

    if '--strict' in flags:
        strict_errs = check_safety(lex(src))
        if strict_errs:
            for e in strict_errs:
                sys.stderr.write(f"{e}\n")
            sys.exit(1)

    try:
        if target == 'linux-x86_64':
            binary_bytes, meta = compile_source(src, safe=('--safe' in flags))
        elif target == 'windows-x86_64-native':
            binary_bytes, meta = compile_source(src, safe=('--safe' in flags), win32_pe=True)
        elif target == 'wasm32':
            from targets import compile_wasm32
            binary_bytes, meta = compile_wasm32(lex(src))
        elif target == 'windows-x86_64':
            from targets import compile_windows_pe32plus
            binary_bytes, meta = compile_windows_pe32plus(lex(src))
        elif target == 'darwin-arm64':
            from targets import compile_darwin_macho64
            binary_bytes, meta = compile_darwin_macho64(lex(src), arch='arm64')
        elif target == 'darwin-x86_64':
            from targets import compile_darwin_macho64
            binary_bytes, meta = compile_darwin_macho64(lex(src), arch='x86_64')
        else:
            sys.stderr.write(f"Error: unknown target '{target}'\n")
            sys.exit(1)

        if target == 'linux-x86_64' and '--dump-ir' in flags:
            an = meta['analysis']
            print("--- 32-Bit Linear Stream IR (V-ISA) ---")
            for line in an['ir'].format_dump(an['vreg_names']):
                print(line)
            print("--- Pinned Register Map (R12..R15) ---")
            for vname, (rname, _rnum) in an['pinned_map'].items():
                span = an['intervals'].get(vname, (0, 0, 0))
                print(f"  {vname:<16} -> {rname}  (def={span[0]}, last={span[1]}, refs={span[2]})")
            print(f"--- Recursive Subroutines (on-demand frames): {sorted(an['recursive_subs'])} ---")
            print(f"--- Inline Candidates (<24B leaf): {sorted(an['inline_candidates'])} ---")
            print(f"--- Phase 2 Opt Stats: {meta['opt_stats']} ---")

        if '--dump-asm' in flags:
            print("--- Generated x86-64 Machine Code Assembly ---")
            for off, line in meta['asm_log']:
                print(f"  0x{0x400080 + off:08x}  {line}")

        if '--readelf' in flags:
            dump_readelf(binary_bytes)

        if '--dump-hex' in flags:
            dump_hex(binary_bytes)

        out_dir = os.path.dirname(output_file)
        if out_dir:
            os.makedirs(out_dir, exist_ok=True)
        with open(output_file, 'wb') as f:
            f.write(binary_bytes)
        os.chmod(output_file, 0o755)
        print(f"Successfully compiled {input_file} -> {output_file} ({len(binary_bytes)} bytes)")
    except Exception as e:
        sys.stderr.write(f"Compilation error: {e}\n")
        sys.exit(1)


if __name__ == '__main__':
    main()
