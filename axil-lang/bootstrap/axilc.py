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

VERSION = "4.0.0"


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

# Physical registers pinned for hot variables V0..V10 (up to 11 pinned GPRs + RAX = 12 live vars!):
#   - R12..R15 (always safe)
#   - R8..R9   (safe when no 5-6 arg Linux $$ syscall; preserved by print_int & _win_syscall)
#   - R10, RSI (safe when no Linux $$ syscall; preserved by print_int & _win_syscall)
#   - RDI      (9th pinned GPR when no Linux $$ syscall & no mem writes)
#   - RCX, R11 (10th & 11th pinned GPRs when no div/mod/shift/mem-write/syscall)
PINNED_REGS = [
    ('r12', 12),
    ('r13', 13),
    ('r14', 14),
    ('r15', 15),
    ('r8',  8),
    ('r9',  9),
    ('r10', 10),
    ('rsi', 6),
    ('rdi', 7),
    ('rcx', 1),
    ('r11', 11),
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


def verify_ir(analysis):
    """
    Stage 1 IR Verification Pass: validates every 32-bit V-ISA word and
    liveness interval before machine-code generation.
    Raises ValueError on any structural/invariant violation.
    """
    ir = analysis['ir']
    vreg_names = analysis['vreg_names']
    intervals = analysis['intervals']
    errors = []
    if len(ir.words) != len(ir.lines):
        errors.append(f"IR word/line count mismatch: {len(ir.words)} words vs {len(ir.lines)} lines")
    valid_vregs = set(vreg_names.keys()) | {0}
    for idx, w in enumerate(ir.words):
        op = (w >> 24) & 0xFF
        dst = (w >> 20) & 0x0F
        src = (w >> 16) & 0x0F
        if op not in IR_NAMES:
            errors.append(f"IR[{idx}] (line {ir.lines[idx]}): invalid opcode 0x{op:02x}")
        if dst not in valid_vregs and dst != 15:
            errors.append(f"IR[{idx}] (line {ir.lines[idx]}): unmapped dst vreg v{dst}")
        if src not in valid_vregs and src != 15:
            errors.append(f"IR[{idx}] (line {ir.lines[idx]}): unmapped src vreg v{src}")
    for vname, (fdef, luse, refs) in intervals.items():
        if fdef > luse:
            errors.append(f"IR liveness invalid for '{vname}': first_def={fdef} > last_use={luse}")
        if refs <= 0:
            errors.append(f"IR liveness invalid for '{vname}': non-positive ref_count={refs}")
    if errors:
        raise ValueError("IR verification failed:\n  " + "\n  ".join(errors))
    return True


def analyze_program(tokens, win32_pe_hint=False):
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
            if pi >= 1 and tokens[pi].type == '[' and tokens[pi - 1].type in ('?', '@'):
                i += 1
                continue
            name = tokens[i + 1].val
            ir_idx = ir.emit(IR_STORE, dst=get_vreg(name), line=t.line)
            mark_def(name, ir_idx, cur_sub)
            i += 2
            continue
        if tt == 'STRING' and '{' in t.val:
            ir_idx = len(ir.words)
            for iv in re.findall(r'\{([A-Za-z_][A-Za-z0-9_]*)\}', t.val):
                mark_use(iv, ir_idx)
            i += 1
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

    # Detect whether any $$ syscall, memory write, or div/mod/shift appears
    uses_any_sys = False
    uses_6arg_sys = False
    uses_mem_write = False
    uses_rcx_r11 = False
    for idx_t, tk in enumerate(tokens):
        if win32_pe_hint and tk.type == 'STRING' and '{' in tk.val:
            uses_6arg_sys = True
        if tk.type in (']1', ']2', ']4', ']8', ']32'):
            uses_mem_write = True
        if tk.type in ('/', '%', '/+', '%+', '<<', '>>', '**'):
            uses_rcx_r11 = True
        if tk.type == '$$' and idx_t + 1 < n and tokens[idx_t + 1].type == '(':
            uses_any_sys = True
            k = idx_t + 2
            argc_s = 0
            while k < n and tokens[k].type != ')':
                if tokens[k].type == '&' and k + 1 < n and tokens[k + 1].type == 'IDENT':
                    top_level_calls.add(tokens[k + 1].val)
                    k += 2
                    argc_s += 1
                    continue
                if tokens[k].type != ',':
                    argc_s += 1
                k += 1
            if argc_s > 4:
                uses_6arg_sys = True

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
    elif uses_mem_write or uses_rcx_r11:
        reg_pool = PINNED_REGS[:8]
    else:
        reg_pool = PINNED_REGS  # All 11 GPRs including RDI, RCX, R11!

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

    # v4.0: XMM8-XMM15 Vector Register Spilling (1-cycle vmovq, zero L1 stack stalls!)
    # Variables that overflow the 11 GPRs get pinned to xmm8..xmm15 before touching [rbp - 8*N].
    XMM_SPILL_REGS = [(f'xmm{i}', i) for i in range(8, 16)]
    xmm_spill_map = {}
    has_float_ops = any(t.type in ('+f', '-f', '*f', '/f', '[32', ']32') for t in tokens)
    if not has_float_ops:
        overflow_cands = sorted(
            [(k, v) for k, v in ref_count.items() if k not in pinned_map],
            key=lambda kv: (-kv[1], first_def.get(kv[0], 0), kv[0]),
        )
        for (var_name, _cnt), (xname, xnum) in zip(overflow_cands, XMM_SPILL_REGS):
            xmm_spill_map[var_name] = (xname, xnum)

    # Whole-Program LTO: Dead Subroutine Elimination (transitively reachable from top-level)
    reachable_subs = set()
    work = list(top_level_calls)
    while work:
        cur = work.pop()
        if cur not in reachable_subs:
            reachable_subs.add(cur)
            work.extend(call_graph.get(cur, ()))

    # v4.0 Aggressive Cost-Based Inlining: up to 64 tokens for pure leaf subroutines
    INLINE_MAX_TOKENS = 64
    INLINE_ALLOWED = {'INT', 'IDENT', '+', '-', '*', '/', '%', '/+', '%+', '+f', '-f', '*f', '/f', '&', '||', '^', '<<', '>>', '**', '~', '!', '++', '--', '[1', '[2', '[4', '[8', ']1', ']2', ']4', ']8', '>', '|', '{', '}'}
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
    # Build Chaitin-style interference graph over live intervals
    interference = {v: set() for v in intervals}
    all_vars = list(intervals.keys())
    for ia in range(len(all_vars)):
        va = all_vars[ia]
        sa, ea, _ = intervals[va]
        for ib in range(ia + 1, len(all_vars)):
            vb = all_vars[ib]
            sb, eb, _ = intervals[vb]
            if not (ea < sb or eb < sa):
                interference[va].add(vb)
                interference[vb].add(va)

    return {
        'ir': ir,
        'intervals': intervals,
        'interference': interference,
        'spill_count': max(0, len(intervals) - len(pinned_map) - len(xmm_spill_map)),
        'call_graph': call_graph,
        'recursive_subs': recursive_subs,
        'reachable_subs': reachable_subs,
        'sub_writes': sub_writes,
        'pinned_map': pinned_map,
        'xmm_spill_map': xmm_spill_map,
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
    'NEWLINE', ':', '[', ']', '{', '}', '|', 'CMP', '>', '+', '-', '*', '/', '%',
    '/+', '%+', '+f', '-f', '*f', '/f', '&', '^', '||', '<<', '>>', '**', '(', ','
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
            if not os.path.exists(inc_path):
                stdlib_cand = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', m_imp.group(1)))
                if os.path.exists(stdlib_cand):
                    inc_path = stdlib_cand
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

    # 2. Extract and strip ::Name { field:off|type, ... } struct & tagged enum definitions
    TYPE_SIZES = {'i64': 8, 'u64': 8, 'f64': 8, 'ptr': 8, 'str': 8, 'i32': 4, 'u32': 4, 'f32': 4, 'i16': 2, 'u16': 2, 'i8': 1, 'u8': 1, 'bool': 1}
    structs = {}

    def _collect_struct(m):
        sname = m.group(1)
        body = m.group(2)
        fields = {}
        cur_off = 0
        enum_val = 0
        has_typed = False
        is_enum = False
        for pair in re.split(r'[,\n;]+', body):
            pair = pair.split('#', 1)[0].strip()
            if not pair:
                continue
            if '=' in pair and ':' not in pair:
                # Tagged enum variant with explicit discriminant: `OK = 0`
                is_enum = True
                ename, eval_s = pair.split('=', 1)
                ev = int(eval_s.strip(), 0)
                fields[ename.strip()] = ev
                enum_val = ev + 1
            elif ':' not in pair:
                # Tagged enum variant with auto-increment discriminant: `RED, GREEN, BLUE`
                is_enum = True
                fields[pair.strip()] = enum_val
                enum_val += 1
            else:
                fname, fspec = pair.split(':', 1)
                fname = fname.strip()
                fspec = fspec.strip()
                if fspec in TYPE_SIZES:
                    has_typed = True
                    sz = TYPE_SIZES[fspec]
                    cur_off = (cur_off + sz - 1) & ~(sz - 1)
                    fields[fname] = cur_off
                    cur_off += sz
                else:
                    fields[fname] = int(fspec, 0)
        if has_typed and not is_enum and 'size' not in fields:
            fields['size'] = (cur_off + 7) & ~7
        structs[sname] = fields
        return ''

    expanded = re.sub(r'::([A-Za-z_][A-Za-z0-9_]*)\s*\{([^}]*)\}', _collect_struct, expanded)

    # 2a. Monomorphize generic subroutines `::fn<T>(a, b) [ ... ]` and calls `-> fn<i64>(x, y)`
    generic_subs = {}  # name -> (tparam, params_str, body_str)

    def _extract_generics(text):
        out = []
        idx = 0
        n_txt = len(text)
        pat = re.compile(r'::([A-Za-z_][A-Za-z0-9_]*)<([A-Za-z_][A-Za-z0-9_]*)>\s*(\([^)]*\))?\s*\[')
        while idx < n_txt:
            m = pat.search(text, idx)
            if not m:
                out.append(text[idx:])
                break
            out.append(text[idx:m.start()])
            gname, tparam, pgroup = m.group(1), m.group(2), m.group(3) or ''
            j = m.end()
            dep = 1
            while j < n_txt and dep > 0:
                if text[j] == '[': dep += 1
                elif text[j] == ']': dep -= 1
                j += 1
            generic_subs[gname] = (tparam, pgroup, text[m.end():j - 1])
            idx = j
        return ''.join(out)

    expanded = _extract_generics(expanded)
    if generic_subs:
        instantiated = {}
        mono_defs = []

        def _mono_call(m):
            gname, targ, call_args = m.group(1), m.group(2), m.group(3) or ''
            if gname not in generic_subs:
                return m.group(0)
            spec_name = f"{gname}__{targ}"
            if spec_name not in instantiated:
                tparam, pgroup, gbody = generic_subs[gname]
                # Replace type param T with concrete type targ inside body
                spec_body = re.sub(rf'\b{re.escape(tparam)}\b', targ, gbody)
                instantiated[spec_name] = True
                mono_defs.append(f"::{spec_name}{pgroup} [{spec_body}]\n")
            return f"-> {spec_name}{call_args}"

        expanded = re.sub(
            r'->\s*([A-Za-z_][A-Za-z0-9_]*)<([A-Za-z_][A-Za-z0-9_]*)>(\([^)]*\))?',
            _mono_call,
            expanded,
        )
        if mono_defs:
            expanded = ''.join(mono_defs) + expanded

    # 2b. Desugar multi-argument subroutines `::fn(a[:type], b[:type]) [-> ret] [ ... ]` and calls `-> fn(x, y)`
    multi_arg_subs = {}

    def _collect_multi_sub(m):
        fn_name = m.group(1)
        raw_params = [p.strip() for p in m.group(2).split(',') if p.strip()]
        ret_type = (m.group(3) or 'i64').strip()
        params = []
        ptypes = []
        for rp in raw_params:
            if ':' in rp:
                pn, pt = rp.split(':', 1)
                params.append(pn.strip())
                ptypes.append(pt.strip())
            else:
                params.append(rp)
                ptypes.append('i64')
        multi_arg_subs[fn_name] = params
        decls = ' ; '.join(f'0 > {p}' for p in params)
        decl_line = f'{decls}\n' if decls else ''
        return (
            f'# @axil_params {fn_name}:{",".join(params)}\n'
            f'# @axil_sig {fn_name}:{",".join(ptypes)}->{ret_type}\n'
            f'{decl_line}::{fn_name} ['
        )

    expanded = re.sub(
        r'::([A-Za-z_][A-Za-z0-9_]*)\s*\(([^)]*)\)\s*(?:->\s*([A-Za-z0-9_]+)\s*)?\[',
        _collect_multi_sub,
        expanded,
    )

    if multi_arg_subs:
        def _split_call_args(s):
            args, cur, in_q, esc = [], [], False, False
            for ch in s:
                if esc:
                    cur.append(ch); esc = False
                elif ch == '\\' and in_q:
                    cur.append(ch); esc = True
                elif ch == '"':
                    cur.append(ch); in_q = not in_q
                elif ch == ',' and not in_q:
                    args.append(''.join(cur).strip()); cur = []
                else:
                    cur.append(ch)
            tail = ''.join(cur).strip()
            if tail:
                args.append(tail)
            return args

        def _expand_multi_call(m):
            fn_name = m.group(1)
            if fn_name not in multi_arg_subs:
                return m.group(0)
            params = multi_arg_subs[fn_name]
            args_raw = _split_call_args(m.group(2))
            if len(args_raw) != len(params):
                raise SyntaxError(f"Subroutine '::{fn_name}' expects {len(params)} arguments, got {len(args_raw)}")
            if not params:
                return f'-> {fn_name}'
            assigns = ' ; '.join(f'{arg} > {param}' for arg, param in zip(args_raw, params))
            return f'{assigns} ; -> {fn_name}'

        expanded = re.sub(
            r'->\s*([A-Za-z_][A-Za-z0-9_]*)\s*\(((?:"(?:\\.|[^"\\])*"|[^")])*)\)',
            _expand_multi_call,
            expanded,
        )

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


MAX_SOURCE_BYTES = 4 * 1024 * 1024  # 4 MB max source file size
MAX_TOKENS = 200_000                # max token buffer capacity
MAX_FIXUPS = 100_000                # max branch/call fixup table capacity


def lex(src):
    if len(src.encode('utf-8')) > MAX_SOURCE_BYTES:
        raise ValueError(f"Source size exceeds compiler limit ({MAX_SOURCE_BYTES} bytes)")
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
        if three in ('[16', '[32') and prev_type not in ('?', '@') and not is_sub_open and (i + 3 >= n or not src[i + 3].isdigit()):
            tokens.append(Token(three, three, line, col))
            i += 3
            col += 3
            continue
        if three in (']16', ']32') and (i + 3 >= n or not src[i + 3].isdigit()):
            tokens.append(Token(three, three, line, col))
            i += 3
            col += 3
            continue
        if three == '+vf':
            tokens.append(Token('+vf', '+vf', line, col))
            i += 3
            col += 3
            continue
        if two == '+v':
            tokens.append(Token('+v', '+v', line, col))
            i += 2
            col += 2
            continue

        # Memory read/write apertures: [1, [2, [4, [8, ]1, ]2, ]4, ]8
        if two in ('[1', '[2', '[4', '[8') and prev_type not in ('?', '@') and not is_sub_open and (i + 2 >= n or not src[i + 2].isdigit()):
            tokens.append(Token(two, two, line, col))
            i += 2
            col += 2
            continue
        if two in (']1', ']2', ']4', ']8') and (i + 2 >= n or not src[i + 2].isdigit()):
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

        if c in ('|', '>', '$', '?', '@', '[', ']', '{', '}', ':', '+', '-', '*', '/', '%', '&', '^', '~', '!', '(', ')', ','):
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

    def align_code(self, alignment=32):
        """Aligns next emitted instruction to `alignment`-byte boundary (for x86-64 LSD/uop-cache)."""
        rem = (self.code_offset + len(self.code)) % alignment
        if rem:
            pad = alignment - rem
            self.emit(b'\x90' * pad, f'align {alignment} ({pad}x nop)')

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


def check_safety(tokens, disallow_syscalls=False):
    """
    Compile-time static safety & type checker (--strict):
      - Catches static division/modulo by literal 0
      - Catches arithmetic/bitwise ops on STRING-typed variables
      - Catches use-before-init variables (outside forward ::sub bodies)
      - Warns on invariant loop conditions (potential infinite loop)
      - Rejects raw $$ syscalls when disallow_syscalls=True (--no-raw-syscall without --unsafe)
    Returns list of error strings (empty if clean).
    """
    errors = []
    if disallow_syscalls:
        for t in tokens:
            if t.type == '$$':
                errors.append(f"Static syscall policy error at line {t.line}:{t.col}: raw syscall '$$' disallowed under --no-raw-syscall (pass --unsafe to override)")
    defined = set(BUILTIN_SYMS)
    var_types = {k: 'INT' for k in BUILTIN_SYMS}
    closed_handles = set()
    freed_ptrs = set()
    shared_borrows = set()
    mut_borrows = set()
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
        # Static Borrow Checker: track shared (&var) and exclusive mutable (&!var) borrows
        if tt == '&' and i + 1 < n and tokens[i + 1].type == '!' and i + 2 < n and tokens[i + 2].type == 'IDENT':
            bvar = tokens[i + 2].val
            if bvar in mut_borrows or bvar in shared_borrows:
                errors.append(f"Static borrow error at line {t.line}:{t.col}: cannot take exclusive mutable borrow '&!{bvar}' while already borrowed")
            mut_borrows.add(bvar)
            i += 3
            continue
        if tt == '&' and i + 1 < n and tokens[i + 1].type == 'IDENT' and (i == 0 or tokens[i - 1].type in ('NEWLINE', '(', ',', '[')):
            bvar = tokens[i + 1].val
            if bvar in mut_borrows:
                errors.append(f"Static borrow error at line {t.line}:{t.col}: cannot take shared borrow '&{bvar}' while mutably borrowed")
            shared_borrows.add(bvar)
            i += 2
            continue
        if tt == '->' and i + 1 < n and tokens[i + 1].type == 'IDENT' and tokens[i + 1].val == 'heap_free':
            pi = i - 1
            while pi >= 0 and tokens[pi].type == '|':
                pi -= 1
            if pi >= 0 and tokens[pi].type == 'IDENT':
                fvar = tokens[pi].val
                if fvar in shared_borrows or fvar in mut_borrows:
                    errors.append(f"Static borrow error at line {t.line}:{t.col}: cannot free borrowed pointer '{fvar}'")
                if fvar in freed_ptrs:
                    errors.append(f"Static ownership error at line {t.line}:{t.col}: double-free of pointer '{fvar}'")
                freed_ptrs.add(fvar)
        if tt in (']1', ']2', ']4', ']8', ']32') and i + 1 < n:
            if tokens[i + 1].type == 'IDENT':
                pvar = tokens[i + 1].val
                if pvar in freed_ptrs:
                    errors.append(f"Static ownership error at line {t.line}:{t.col}: use-after-free write on pointer '{pvar}'")
                nonatomic_ptrs.add(pvar)
                if pvar in atomic_ptrs:
                    errors.append(f"Static concurrency error at line {t.line}:{t.col}: mixed non-atomic ({tt}) and atomic (+!) write on '{pvar}' (potential data race)")
            elif tokens[i + 1].type == 'INT':
                addr_v = tokens[i + 1].val
                if not (0x500000 <= addr_v < 0x700000):
                    errors.append(f"Static arena error at line {t.line}:{t.col}: literal write address 0x{addr_v:x} outside 2 MB .bss arena (0x500000..0x6FFFFF)")
        if tt in ('[1', '[2', '[4', '[8', '[32'):
            pi = i - 1
            while pi >= 0 and tokens[pi].type == '|':
                pi -= 1
            if pi >= 0 and tokens[pi].type == 'IDENT' and tokens[pi].val in freed_ptrs:
                errors.append(f"Static ownership error at line {t.line}:{t.col}: use-after-free read on pointer '{tokens[pi].val}'")
            if last_int_lit is not None and not (0x500000 <= last_int_lit < 0x700000):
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
                if vname in shared_borrows:
                    errors.append(f"Static borrow error at line {t.line}:{t.col}: cannot mutate '{vname}' while immutably borrowed")
                defined.add(vname)
                freed_ptrs.discard(vname)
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
    asm.emit(b'\x51\x41\x53\x57\x56\x41\x50\x41\x51', 'push rcx; push r11; push rdi; push rsi; push r8; push r9 ; preserve pinned regs')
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
    asm.emit(b'\x41\x59\x41\x58\x5e\x5f\x41\x5b\x59', 'pop r9; pop r8; pop rsi; pop rdi; pop r11; pop rcx ; restore pinned regs')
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
MEM_READ_OPS = {'[1', '[2', '[4', '[8', '[32'}
MEM_WRITE_OPS = {']1', ']2', ']4', ']8', ']32'}


def scope_subroutine_locals(tokens):
    """
    Per-subroutine local variable scoping:
    Variables first written (`> v`) inside `::sub [ ... ]` that are not shared globals
    are alpha-renamed to `__loc_<sub>__<v>` so subroutines never clobber each other's
    locals and the interference-graph register allocator can reuse physical GPRs cleanly.
    """
    RESERVED = {'arg1', 'arg2', 'arg3', 'argc'}
    n = len(tokens)
    # 1. Identify subroutine spans (start_idx, end_idx, sub_name)
    subs = []
    in_sub = [False] * n
    i = 0
    while i < n:
        if tokens[i].type == '::' and i + 2 < n and tokens[i + 1].type == 'IDENT' and tokens[i + 2].type == '[':
            sname = tokens[i + 1].val
            body_start = i + 3
            depth = 1
            j = body_start
            while j < n and depth > 0:
                if tokens[j].type == '[':
                    depth += 1
                elif tokens[j].type == ']':
                    depth -= 1
                j += 1
            body_end = j - 1
            subs.append((sname, body_start, body_end))
            for k in range(i, j):
                in_sub[k] = True
            i = j
            continue
        i += 1
    if not subs:
        return tokens
    sub_names_set = {s[0] for s in subs}

    # 2. Scan top-level globals (assigned or read at top level)
    top_assigned = set()
    top_read = set()
    i = 0
    while i < n:
        if in_sub[i]:
            i += 1
            continue
        t = tokens[i]
        if t.type == '>' and i + 1 < n and tokens[i + 1].type == 'IDENT':
            top_assigned.add(tokens[i + 1].val)
            i += 2
            continue
        if t.type == '->' and i + 1 < n and tokens[i + 1].type == 'IDENT':
            i += 2
            continue
        if t.type == '&' and i + 1 < n and tokens[i + 1].type == 'IDENT' and tokens[i + 1].val in sub_names_set:
            i += 2
            continue
        if t.type == 'IDENT':
            top_read.add(t.val)
        i += 1

    # 3. For each subroutine, find vars read-before-write (those are shared globals, not locals)
    global_shared = set(top_assigned) | set(top_read) | RESERVED
    sub_local_sets = []
    for sname, bstart, bend in subs:
        written = set()
        read_before_write = set()
        k = bstart
        while k < bend:
            t = tokens[k]
            if t.type == '>' and k + 1 < bend and tokens[k + 1].type == 'IDENT':
                written.add(tokens[k + 1].val)
                k += 2
                continue
            if t.type == '->' and k + 1 < bend and tokens[k + 1].type == 'IDENT':
                k += 2
                continue
            if t.type == '&' and k + 1 < bend and tokens[k + 1].type == 'IDENT' and tokens[k + 1].val in sub_names_set:
                k += 2
                continue
            if t.type == 'IDENT' and t.val not in written:
                read_before_write.add(t.val)
            k += 1
        global_shared |= read_before_write
        sub_local_sets.append((sname, bstart, bend, written))

    # 4. Alpha-rename strictly local variables inside each subroutine
    out = list(tokens)
    for sname, bstart, bend, written in sub_local_sets:
        locals_here = written - global_shared
        if not locals_here:
            continue
        k = bstart
        while k < bend:
            t = out[k]
            if t.type == '->' and k + 1 < bend and out[k + 1].type == 'IDENT':
                k += 2
                continue
            if t.type == '&' and k + 1 < bend and out[k + 1].type == 'IDENT' and out[k + 1].val in sub_names_set:
                k += 2
                continue
            if t.type == 'IDENT' and t.val in locals_here:
                out[k] = Token('IDENT', f'__loc_{sname}__{t.val}', t.line, t.col)
            k += 1
    return out


def fold_constant_tokens(tokens):
    """
    v4.0 Target-independent O(N) mid-end optimization pass:
      1. Compile-time stream evaluation (comptime) of `INT | op INT` chains (+,-,*,/,%,**,&,||,^,<<,>>)
      2. Algebraic identity elimination (`+ 0`, `- 0`, `* 1`, `^ 0`, `|| 0`, `<< 0`, `>> 0`)
      3. Constant Dead Branch Folding (`INT | ? [ cmp INT : T | F ]` -> emits only taken arm, 0 jumps)
      4. Single-Pass GVN / CSE (reuses cached pure `a | op b` expressions within a basic block)
    """
    FOLD_OPS = {'+', '-', '*', '/', '%', '**', '&', '||', '^', '<<', '>>'}
    ID_OPS = {('+', 0), ('-', 0), ('*', 1), ('/', 1), ('^', 0), ('||', 0), ('<<', 0), ('>>', 0)}
    CMP_EVAL = {
        '<': lambda a, b: a < b, '<=': lambda a, b: a <= b,
        '>': lambda a, b: a > b, '>=': lambda a, b: a >= b,
        '==': lambda a, b: a == b, '!=': lambda a, b: a != b,
    }
    MASK64 = 0xFFFFFFFFFFFFFFFF
    SIGN64 = 0x8000000000000000

    def _s64(x):
        x &= MASK64
        return x - (1 << 64) if (x & SIGN64) else x

    cur = list(tokens)
    changed = True
    while changed:
        changed = False
        out = []
        brace_stack = []
        i = 0
        n = len(cur)
        while i < n:
            tok = cur[i]
            in_branch = bool(brace_stack and brace_stack[-1] == '?')
            # 1. Constant Dead Branch Folding: `INT | ? [ cmp INT : T | F ]`
            if (
                not in_branch
                and i + 6 < n and tok.type == 'INT'
                and cur[i + 1].type == '|' and cur[i + 2].type == '?'
                and cur[i + 3].type == '[' and cur[i + 4].type in ('CMP', '>')
                and cur[i + 4].val in CMP_EVAL
                and cur[i + 5].type == 'INT' and cur[i + 6].type == ':'
                and (not out or out[-1].type in ('NEWLINE', '[', ':', '|'))
            ):
                # Scan matching `]` and top-level `|` split inside `? [ ... ]`
                dep, split_idx, end_idx = 0, -1, -1
                j = i + 7
                while j < n:
                    jt = cur[j].type
                    if jt in ('[', '{'):
                        dep += 1
                    elif jt in (']', '}'):
                        if dep == 0 and jt == ']':
                            end_idx = j
                            break
                        dep -= 1
                    elif jt == '|' and dep == 0 and split_idx == -1:
                        split_idx = j
                    j += 1
                if end_idx != -1 and split_idx != -1:
                    taken = CMP_EVAL[cur[i + 4].val](tok.val, cur[i + 5].val)
                    arm = cur[i + 7:split_idx] if taken else cur[split_idx + 1:end_idx]
                    # Strip optional outer `{ ... }` from folded arm
                    if len(arm) >= 2 and arm[0].type == '{' and arm[-1].type == '}':
                        arm = arm[1:-1]
                    # Only fold if arm starts with a stream head (INT/IDENT/STRING)
                    if arm and arm[0].type in ('INT', 'IDENT', 'STRING'):
                        out.extend(arm)
                        changed = True
                        i = end_idx + 1
                        continue
            # 2. Algebraic identity: `| op 0/1` (never eat branch separator `|` inside `? [ ... ]`)
            if (
                not in_branch
                and i + 2 < n and tok.type == '|' and cur[i + 1].type in FOLD_OPS
                and cur[i + 2].type == 'INT' and (cur[i + 1].type, cur[i + 2].val) in ID_OPS
            ):
                # Only fold if previous token is not a branch separator ':' or '['
                if out and out[-1].type not in (':', '[', '?', '@', 'NEWLINE'):
                    changed = True
                    i += 3
                    continue
            # 3. Compile-Time Stream Evaluation (comptime): `INT | op INT`
            if (
                not in_branch
                and i + 3 < n and tok.type == 'INT' and cur[i + 1].type == '|'
                and cur[i + 2].type in FOLD_OPS and cur[i + 3].type == 'INT'
                and (not out or out[-1].type in ('NEWLINE', '[', ':', '|'))
            ):
                a, op, b = tok.val, cur[i + 2].type, cur[i + 3].val
                res = None
                if op == '+': res = _s64(a + b)
                elif op == '-': res = _s64(a - b)
                elif op == '*': res = _s64(a * b)
                elif op == '/' and b != 0 and not (a == -(1 << 63) and b == -1):
                    res = _s64(int(a / b))
                elif op == '%' and b != 0 and not (a == -(1 << 63) and b == -1):
                    res = _s64(a - int(a / b) * b)
                elif op == '**' and 0 <= b <= 30 and abs(a) <= 1024:
                    res = _s64(pow(a, b))
                elif op == '&': res = _s64(a & b)
                elif op == '||': res = _s64(a | b)
                elif op == '^': res = _s64(a ^ b)
                elif op == '<<' and 0 <= b <= 63: res = _s64(a << b)
                elif op == '>>' and 0 <= b <= 63: res = _s64(_s64(a) >> b)
                if res is not None:
                    out.append(Token('INT', res, tok.line, tok.col))
                    changed = True
                    i += 4
                    continue
            if tok.type == '[':
                brace_stack.append('?' if (out and out[-1].type == '?') else '[')
            elif tok.type == '{':
                brace_stack.append('{')
            elif tok.type in (']', '}') and brace_stack:
                brace_stack.pop()
            out.append(tok)
            i += 1
        cur = out

    # 4. Single-Pass GVN / CSE over pure `IDENT | op INT/IDENT > dst` basic-block statements
    gvn_map = {}   # (lhs_name, op, rhs_key) -> cached_var
    gvn_deps = {}  # var_name -> set of keys depending on var_name
    gvn_out = []
    i = 0
    n = len(cur)
    while i < n:
        tok = cur[i]
        # Reset GVN on control-flow / call / memory-write boundaries
        if tok.type in ('?', '@', '::', '->', '$$', '[', ']', '{', '}', ']1', ']2', ']4', ']8', ']32'):
            gvn_map.clear()
            gvn_deps.clear()
            gvn_out.append(tok)
            i += 1
            continue
        # Match pure `IDENT | op (INT|IDENT) > dst (NEWLINE|EOF)`
        if (
            i + 5 < n and tok.type == 'IDENT' and cur[i + 1].type == '|'
            and cur[i + 2].type in ('+', '-', '*', '&', '||', '^', '<<', '>>')
            and cur[i + 3].type in ('INT', 'IDENT') and cur[i + 4].type == '>'
            and cur[i + 5].type == 'IDENT'
            and (i + 6 >= n or cur[i + 6].type == 'NEWLINE')
            and (not gvn_out or gvn_out[-1].type == 'NEWLINE')
        ):
            lhs = tok.val
            op = cur[i + 2].type
            rhs_t = cur[i + 3]
            rhs_k = ('I', rhs_t.val) if rhs_t.type == 'INT' else ('V', rhs_t.val)
            dst = cur[i + 5].val
            key = (lhs, op, rhs_k)
            if key in gvn_map and gvn_map[key] != dst:
                cached = gvn_map[key]
                # Replace `lhs | op rhs > dst` with `cached > dst` (eliminates ALU op!)
                gvn_out.append(Token('IDENT', cached, tok.line, tok.col))
                gvn_out.append(cur[i + 4])
                gvn_out.append(cur[i + 5])
                # Invalidate any GVN entries depending on overwritten dst
                for dep_k in list(gvn_deps.pop(dst, ())):
                    gvn_map.pop(dep_k, None)
                i += 6
                continue
            # Invalidate entries depending on overwritten dst
            for dep_k in list(gvn_deps.pop(dst, ())):
                gvn_map.pop(dep_k, None)
            if dst != lhs and (rhs_t.type != 'IDENT' or dst != rhs_t.val):
                gvn_map[key] = dst
                gvn_deps.setdefault(lhs, set()).add(key)
                if rhs_t.type == 'IDENT':
                    gvn_deps.setdefault(rhs_t.val, set()).add(key)
                gvn_deps.setdefault(dst, set()).add(key)
            gvn_out.extend(cur[i:i + 6])
            i += 6
            continue
        # Any other store `> var` invalidates cached entries depending on `var`
        if tok.type == '>' and i + 1 < n and cur[i + 1].type == 'IDENT':
            wvar = cur[i + 1].val
            for dep_k in list(gvn_deps.pop(wvar, ())):
                gvn_map.pop(dep_k, None)
        gvn_out.append(tok)
        i += 1
    return gvn_out


def compile_source(source_code, safe=False, win32_pe=False, opt_level=2, pgo_profile=None, win32_dll=False, android_x86_64_so=False, android_pkg=None, soname='libaxil.so'):
    if win32_dll:
        win32_pe = True
    is_shared_lib = win32_dll or android_x86_64_so
    dll_param_map = {}
    dll_sig_map = {}
    if is_shared_lib:
        for pm in re.finditer(r'#\s*@axil_params\s+([A-Za-z_][A-Za-z0-9_]*):([A-Za-z0-9_,]+)', source_code):
            dll_param_map[pm.group(1)] = [p for p in pm.group(2).split(',') if p]
        for sm in re.finditer(r'#\s*@axil_sig\s+([A-Za-z_][A-Za-z0-9_]*):([A-Za-z0-9_,]*)->([A-Za-z0-9_]+)', source_code):
            dll_sig_map[sm.group(1)] = ([p for p in sm.group(2).split(',') if p], sm.group(3))
    tokens = lex(source_code)
    if len(tokens) > MAX_TOKENS:
        raise ValueError(f"Token count ({len(tokens)}) exceeds compiler limit ({MAX_TOKENS})")
    tokens = scope_subroutine_locals(tokens)
    if opt_level >= 2:
        tokens = fold_constant_tokens(tokens)
    analysis = analyze_program(tokens, win32_pe_hint=win32_pe)
    verify_ir(analysis)
    pinned_map = analysis['pinned_map'] if opt_level > 0 else {}
    xmm_spill_map = analysis['xmm_spill_map'] if (opt_level > 0 and not is_shared_lib) else {}
    recursive_subs = analysis['recursive_subs']
    reachable_subs = analysis['reachable_subs']
    sub_writes = analysis['sub_writes']
    inline_candidates = analysis['inline_candidates'] if opt_level > 0 else {}
    opt_stats = {'cmov': 0, 'inverted_loops': 0, 'inlined': 0, 'tco': 0, 'dce_subs': 0, 'divmod_fused': 0, 'full_unroll': 0, 'unroll_4x': 0, 'rre': 0, 'xmm_spills': len(xmm_spill_map), 'safe_elided': 0}
    threaded_subs = set()
    pgo_profile = pgo_profile or {}
    inlining_depth = [0]
    # Peephole state for Div/Mod fusion, constant-trip unrolling, RRE & RBX magic hoisting
    cur_head_var = [None]       # IDENT currently in RAX (if unmodified)
    cur_head_const = [None]     # INT currently in RAX (if known constant)
    pending_div = [None]        # (src_var, const_d) if RAX = src_var / const_d
    divmod_cache = [None]       # (src_var, const_d, q_var)
    const_var_vals = {}         # var_name -> known constant INT (invalidated on mutation/branch)
    rbx_const_state = [None]    # Currently loaded imm64 in RBX within basic block
    pinned_rbx_loop = [None]    # Loop-invariant RBX constant hoisted outside current loop

    def reset_bb_state():
        cur_head_var[0] = None
        cur_head_const[0] = None
        pending_div[0] = None
        divmod_cache[0] = None
        rbx_const_state[0] = pinned_rbx_loop[0]
        const_var_vals.clear()

    code_offset = 0x1000 if win32_pe else 192
    asm = Assembler(base_vaddr=0x400000, code_offset=code_offset, win32_pe=win32_pe)
    rodata = bytearray()
    rodata_cache = {}

    def add_rodata_string(s_bytes):
        if s_bytes in rodata_cache:
            return rodata_cache[s_bytes]
        off = len(rodata)
        rodata.extend(struct.pack('<Q', len(s_bytes)))
        rodata.extend(s_bytes)
        rodata.append(0)  # NUL terminator for C-string syscall compatibility
        rodata_cache[s_bytes] = off
        return off

    symbols = {
        'arg1': (8, 'INT'),
        'arg2': (16, 'INT'),
        'arg3': (24, 'INT'),
        'argc': (32, 'INT'),
    }
    defined_subs = set()
    called_subs = []
    max_stack_slots = 4096
    label_id = [0]

    def gen_label(prefix='lbl'):
        label_id[0] += 1
        return f"{prefix}_{label_id[0]}"

    # Capture argc and argv[1..3] before modifying RSP (or emit DllMain/.so entry for shared libraries)
    if win32_dll:
        asm.label('_dll_main')
        asm.emit(b'\xb8\x01\x00\x00\x00\xc3', 'mov eax, 1; ret ; DllMain -> TRUE')
        asm.label('_dll_init')
    elif android_x86_64_so:
        asm.label('_so_init')
        asm.emit(b'\xc3', 'ret ; shared library init stub')
    elif win32_pe:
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
    stack_sub_patch_pos = len(asm.code) + 3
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

    _GPR_NAMES = ('rax', 'rcx', 'rdx', 'rbx', 'rsp', 'rbp', 'rsi', 'rdi', 'r8', 'r9', 'r10', 'r11', 'r12', 'r13', 'r14', 'r15')

    def emit_mov_from_pinned(dst_reg_name, rnum, comment=''):
        dst_codes = {'rax': 0, 'rcx': 1, 'rdx': 2, 'rbx': 3, 'rsi': 6, 'rdi': 7, 'r8': 8, 'r9': 9, 'r10': 10}
        dnum = dst_codes[dst_reg_name]
        if dnum == rnum:
            return
        rex = 0x48 | (4 if rnum >= 8 else 0) | (1 if dnum >= 8 else 0)
        asm.emit(bytes([rex, 0x89, 0xC0 | ((rnum & 7) << 3) | (dnum & 7)]), f"mov {dst_reg_name}, {_GPR_NAMES[rnum]} {comment}".rstrip())

    def emit_vmovq_to_xmm(xnum, grm=0, comment=''):
        # vmovq xmm(8..15), r64 (1-cycle register spill, zero L1 stack traffic!)
        r = xnum - 8
        asm.emit(bytes([0xC4, 0x61, 0xF9, 0x6E, 0xC0 | (r << 3) | (grm & 7)]), f"vmovq xmm{xnum}, {_GPR_NAMES[grm]} {comment}".rstrip())

    def emit_vmovq_from_xmm(grm, xnum, comment=''):
        # vmovq r64, xmm(8..15) (supports both rax..rdi and r8..r15)
        r = xnum - 8
        b1 = 0x41 if grm >= 8 else 0x61
        asm.emit(bytes([0xC4, b1, 0xF9, 0x7E, 0xC0 | (r << 3) | (grm & 7)]), f"vmovq {_GPR_NAMES[grm]}, xmm{xnum} {comment}".rstrip())

    def emit_save_var(name):
        if name in pinned_map:
            rname, rnum = pinned_map[name]
            if rnum >= 8:
                asm.emit(bytes([0x41, 0x50 + (rnum - 8)]), f"push {rname} ; save {name}")
            else:
                asm.emit(bytes([0x50 + rnum]), f"push {rname} ; save {name}")
        elif name in xmm_spill_map:
            xname, xnum = xmm_spill_map[name]
            asm.emit(b'\x48\x83\xec\x08', f"sub rsp, 8 ; save {xname} ({name})")
            emit_vmovq_from_xmm(0, xnum, f"; save {name}")
            asm.emit(b'\x48\x89\x04\x24', f"mov [rsp], rax ; save {name}")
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
        elif name in xmm_spill_map:
            xname, xnum = xmm_spill_map[name]
            asm.emit(b'\x48\x8b\x04\x24\x48\x83\xc4\x08', f"mov rax, [rsp]; add rsp, 8 ; restore {name}")
            emit_vmovq_to_xmm(xnum, 0, f"; restore {name}")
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
        elif id_tok.val in xmm_spill_map:
            emit_vmovq_to_xmm(xmm_spill_map[id_tok.val][1], 0, f"; > {id_tok.val}")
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
            elif t.val in xmm_spill_map:
                emit_vmovq_from_xmm(3, xmm_spill_map[t.val][1], f"; {t.val}")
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
            elif t.val in xmm_spill_map:
                emit_vmovq_from_xmm(3, xmm_spill_map[t.val][1], f"; {t.val}")
                asm.emit(b'\x48\x39\xd8', 'cmp rax, rbx')
            else:
                emit_rbp_mem(0x48, 0x3b, 0, stk_off, f"cmp rax, [rbp - {stk_off}] ; {t.val}")
        else:
            raise SyntaxError(f"Invalid comparison operand '{t.val}' at line {t.line}:{t.col}")

    def emit_load_head(t):
        nonlocal stream_type, last_string_literal
        pending_div[0] = None
        if t.type == 'INT':
            v = t.val
            if opt_level > 0 and cur_head_const[0] == v:
                # Constant Redundant Reload Elimination: RAX already holds v!
                opt_stats['rre'] += 1
            elif v == 0:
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
            if opt_level > 0 and cur_head_var[0] == t.val:
                # Redundant Reload Elimination: RAX already holds t.val!
                opt_stats['rre'] += 1
            elif t.val in pinned_map:
                emit_mov_from_pinned('rax', pinned_map[t.val][1], f"; {t.val}")
            elif t.val in xmm_spill_map:
                emit_vmovq_from_xmm(0, xmm_spill_map[t.val][1], f"; {t.val}")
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
            elif opt_level > 0 and op in ('%', '%+') and v > 0 and v <= 0x7FFFFFFF and divmod_cache[0] is not None and cur_head_var[0] == divmod_cache[0][0] and v == divmod_cache[0][1]:
                # Div/Mod Fusion: reuse cached quotient q_var -> rem = rax - q_var * v!
                q_var = divmod_cache[0][2]
                if q_var in pinned_map:
                    emit_mov_from_pinned('rdx', pinned_map[q_var][1], f'; fused divmod {q_var}')
                elif q_var in xmm_spill_map:
                    emit_vmovq_from_xmm(2, xmm_spill_map[q_var][1], f'; fused divmod {q_var}')
                else:
                    q_off, _ = symbols[q_var]
                    emit_rbp_mem(0x48, 0x8b, 2, q_off, f'mov rdx, [rbp - {q_off}] ; fused divmod {q_var}')
                asm.emit(b'\x48\x69\xd2' + struct.pack('<i', v), f'imul rdx, rdx, {v}')
                asm.emit(b'\x48\x29\xd0', 'sub rax, rdx ; fused remainder')
                opt_stats['divmod_fused'] += 1
            elif opt_level > 0 and op in ('/+', '%+') and v > 0 and _emit_const_udivmod_x64(asm, op, v, rbx_const_state):
                if op == '/+' and cur_head_var[0] is not None and v <= 0x7FFFFFFF:
                    pending_div[0] = (cur_head_var[0], v)
            elif opt_level > 0 and op in ('/', '%') and v > 0 and _emit_const_divmod_x64(asm, op, v, rbx_const_state):
                if op == '/' and cur_head_var[0] is not None and v <= 0x7FFFFFFF:
                    pending_div[0] = (cur_head_var[0], v)
            else:
                load_operand(val_tok)
                if op in ('/', '%', '/+', '%+'):
                    if safe:
                        if val_tok.type == 'INT' and val_tok.val != 0:
                            opt_stats['safe_elided'] += 1
                        else:
                            asm.emit(b'\x48\x85\xdb\x75\x02\x0f\x0b', 'test rbx, rbx; jnz +2; ud2 ; --safe div0')
                if op == '/':
                    asm.emit(b'\x48\x99\x48\xf7\xfb', 'cqo; idiv rbx')
                elif op == '%':
                    asm.emit(b'\x48\x99\x48\xf7\xfb\x48\x89\xd0', 'cqo; idiv rbx; mov rax, rdx ; remainder')
                elif op == '/+':
                    asm.emit(b'\x48\x31\xd2\x48\xf7\xf3', 'xor rdx, rdx; div rbx ; unsigned div')
                elif op == '%+':
                    asm.emit(b'\x48\x31\xd2\x48\xf7\xf3\x48\x89\xd0', 'xor rdx, rdx; div rbx; mov rax, rdx ; unsigned mod')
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
            elif val_tok.val in xmm_spill_map:
                emit_vmovq_from_xmm(3, xmm_spill_map[val_tok.val][1], f'; {val_tok.val}')
                if op == '+': asm.emit(b'\x48\x01\xd8', f'add rax, rbx ; {val_tok.val}')
                elif op == '-': asm.emit(b'\x48\x29\xd8', f'sub rax, rbx ; {val_tok.val}')
                elif op == '*': asm.emit(b'\x48\x0f\xaf\xc3', f'imul rax, rbx ; {val_tok.val}')
                elif op == '&': asm.emit(b'\x48\x21\xd8', f'and rax, rbx ; {val_tok.val}')
                elif op == '||': asm.emit(b'\x48\x09\xd8', f'or rax, rbx ; {val_tok.val}')
                elif op == '^': asm.emit(b'\x48\x31\xd8', f'xor rax, rbx ; {val_tok.val}')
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
            if op in ('/', '%', '/+', '%+'):
                if safe:
                    asm.emit(b'\x48\x85\xdb\x75\x02\x0f\x0b', 'test rbx, rbx; jnz +2; ud2 ; --safe div0')
            if op == '/':
                asm.emit(b'\x48\x99\x48\xf7\xfb', 'cqo; idiv rbx')
            elif op == '%':
                asm.emit(b'\x48\x99\x48\xf7\xfb\x48\x89\xd0', 'cqo; idiv rbx; mov rax, rdx ; remainder')
            elif op == '/+':
                asm.emit(b'\x48\x31\xd2\x48\xf7\xf3', 'xor rdx, rdx; div rbx ; unsigned div')
            elif op == '%+':
                asm.emit(b'\x48\x31\xd2\x48\xf7\xf3\x48\x89\xd0', 'xor rdx, rdx; div rbx; mov rax, rdx ; unsigned mod')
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

    def emit_exit_sink():
        asm.emit(b'\x48\x89\xc7', 'mov rdi, rax ; custom exit code')
        asm.emit(b'\xb8\x3c\x00\x00\x00', 'mov eax, 60 ; sys_exit')
        asm.syscall()
        reset_bb_state()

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
        reset_bb_state()

    def emit_load_qword_reg_disp(rname, rnum, disp=0):
        """Emits 1-instruction `mov rax, qword [rname + disp]` (handles r12 SIB & r13 disp8)."""
        r3 = rnum & 7
        rex = 0x48 | (1 if rnum >= 8 else 0)
        if disp == 0 and r3 != 5:
            if r3 == 4:
                asm.emit(bytes([rex, 0x8b, 0x04, 0x24]), f"mov rax, qword [{rname}]")
            else:
                asm.emit(bytes([rex, 0x8b, r3]), f"mov rax, qword [{rname}]")
        elif -128 <= disp <= 127:
            if r3 == 4:
                asm.emit(bytes([rex, 0x8b, 0x44, 0x24, disp & 0xFF]), f"mov rax, qword [{rname} + {disp}]")
            else:
                asm.emit(bytes([rex, 0x8b, 0x40 | r3, disp & 0xFF]), f"mov rax, qword [{rname} + {disp}]")
        else:
            if r3 == 4:
                asm.emit(bytes([rex, 0x8b, 0x84, 0x24]) + struct.pack('<i', disp), f"mov rax, qword [{rname} + {disp}]")
            else:
                asm.emit(bytes([rex, 0x8b, 0x80 | r3]) + struct.pack('<i', disp), f"mov rax, qword [{rname} + {disp}]")

    def emit_store_reg_qword_reg_disp(src_num, rname, rnum, disp=0):
        """Emits 1-instruction `mov qword [rname + disp], src_reg` (handles r12 SIB & r13 disp8)."""
        s3 = src_num & 7
        r3 = rnum & 7
        rex = 0x48 | (4 if src_num >= 8 else 0) | (1 if rnum >= 8 else 0)
        sname = _GPR_NAMES[src_num]
        if disp == 0 and r3 != 5:
            if r3 == 4:
                asm.emit(bytes([rex, 0x89, (s3 << 3) | 4, 0x24]), f"mov qword [{rname}], {sname}")
            else:
                asm.emit(bytes([rex, 0x89, (s3 << 3) | r3]), f"mov qword [{rname}], {sname}")
        elif -128 <= disp <= 127:
            if r3 == 4:
                asm.emit(bytes([rex, 0x89, 0x44 | (s3 << 3), 0x24, disp & 0xFF]), f"mov qword [{rname} + {disp}], {sname}")
            else:
                asm.emit(bytes([rex, 0x89, 0x40 | (s3 << 3) | r3, disp & 0xFF]), f"mov qword [{rname} + {disp}], {sname}")
        else:
            if r3 == 4:
                asm.emit(bytes([rex, 0x89, 0x84 | (s3 << 3), 0x24]) + struct.pack('<i', disp), f"mov qword [{rname} + {disp}], {sname}")
            else:
                asm.emit(bytes([rex, 0x89, 0x80 | (s3 << 3) | r3]) + struct.pack('<i', disp), f"mov qword [{rname} + {disp}], {sname}")

    def emit_store_qword_reg_disp(rname, rnum, disp=0):
        """Emits 1-instruction `mov qword [rname + disp], rax` (handles r12 SIB & r13 disp8)."""
        emit_store_reg_qword_reg_disp(0, rname, rnum, disp)

    def _even_udiv_magic(d_v):
        if not (3 <= d_v <= 0x7FFFFFFF):
            return None
        tz = (d_v & -d_v).bit_length() - 1
        if tz <= 0:
            return None
        odd = d_v >> tz
        s_sh = odd.bit_length() - 1
        m_pre = (1 << (64 + s_sh)) // odd + 1
        if m_pre < (1 << 64) and (m_pre * odd - (1 << (64 + s_sh))) * ((1 << (64 - tz)) - 1) < (1 << (64 + s_sh)):
            return (tz, s_sh, m_pre)
        return None

    def _match_carry_udivmod_core(core_toks, ptr_nm):
        """Matches `p [8 * M + carry > val  val /+ B > carry  val %+ B ]8 p` for SPCDD."""
        ct = [t for t in core_toks if t.type not in ('|', 'NEWLINE')]
        if len(ct) != 18:
            return None
        if not (
            ct[0].type == 'IDENT' and ct[0].val == ptr_nm
            and ct[1].type == '[8' and ct[2].type == '*'
            and ct[4].type == '+' and ct[5].type == 'IDENT' and ct[5].val in pinned_map
            and ct[6].type == '>' and ct[7].type == 'IDENT'
            and ct[8].type == 'IDENT' and ct[8].val == ct[7].val
            and ct[9].type == '/+' and ct[10].type == 'INT'
            and ct[11].type == '>' and ct[12].type == 'IDENT' and ct[12].val == ct[5].val
            and ct[13].type == 'IDENT' and ct[13].val == ct[7].val
            and ct[14].type == '%+' and ct[15].type == 'INT' and ct[15].val == ct[10].val
            and ct[16].type == ']8' and ct[17].type == 'IDENT' and ct[17].val == ptr_nm
        ):
            return None
        mult_tok = ct[3]
        carry_nm = ct[5].val
        val_nm = ct[7].val
        d_v = ct[10].val
        if len({ptr_nm, carry_nm, val_nm}) != 3:
            return None
        if mult_tok.type == 'INT':
            if not (1 <= mult_tok.val <= 0x7FFFFFFF):
                return None
        elif mult_tok.type == 'IDENT':
            if mult_tok.val not in pinned_map or mult_tok.val in (ptr_nm, carry_nm, val_nm):
                return None
        else:
            return None
        mg = _even_udiv_magic(d_v)
        if mg is None:
            return None
        return (mult_tok, carry_nm, val_nm, d_v, mg[0], mg[1], mg[2])

    def emit_load_mem_reg_disp(op, rname, rnum, disp=0):
        """Emits 1-instruction `[rname + disp]` load for [1, [2, [4, [8 (handles r12 SIB & r13 disp8)."""
        r3 = rnum & 7
        rex_b = 1 if rnum >= 8 else 0
        if disp == 0 and r3 != 5:
            modrm = bytes([0x04, 0x24]) if r3 == 4 else bytes([r3])
            disp_s = ''
        elif -128 <= disp <= 127:
            modrm = bytes([0x44, 0x24, disp & 0xFF]) if r3 == 4 else bytes([0x40 | r3, disp & 0xFF])
            disp_s = f' + {disp}' if disp >= 0 else f' - {-disp}'
        else:
            modrm = (bytes([0x84, 0x24]) if r3 == 4 else bytes([0x80 | r3])) + struct.pack('<i', disp)
            disp_s = f' + {disp}' if disp >= 0 else f' - {-disp}'
        if op == '[8':
            asm.emit(bytes([0x48 | rex_b, 0x8b]) + modrm, f"mov rax, qword [{rname}{disp_s}]")
        elif op == '[4':
            pfx = bytes([0x40 | rex_b]) if rex_b else b''
            asm.emit(pfx + b'\x8b' + modrm, f"mov eax, dword [{rname}{disp_s}]")
        elif op == '[2':
            pfx = bytes([0x40 | rex_b]) if rex_b else b''
            asm.emit(pfx + b'\x0f\xb7' + modrm, f"movzx eax, word [{rname}{disp_s}]")
        elif op == '[1':
            pfx = bytes([0x40 | rex_b]) if rex_b else b''
            asm.emit(pfx + b'\x0f\xb6' + modrm, f"movzx eax, byte [{rname}{disp_s}]")

    def emit_mem_read(op_tok):
        nonlocal stream_type, last_string_literal
        if safe:
            if cur_head_const[0] is not None and cur_head_const[0] >= 4096:
                opt_stats['safe_elided'] += 1
            else:
                asm.emit(b'\x48\x3d\x00\x10\x00\x00\x73\x02\x0f\x0b', 'cmp rax, 4096; jae +2; ud2 ; --safe null guard')
        op = op_tok.type
        if op == '[1':
            asm.emit(b'\x48\x0f\xb6\x00', 'movzx rax, byte [rax]')
        elif op == '[2':
            asm.emit(b'\x0f\xb7\x00', 'movzx eax, word [rax]')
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
        pending_div[0] = None

    def emit_mem_write(op_tok, addr_tok):
        op = op_tok.type
        # Fast direct [pinned_reg] memory store (eliminates `mov rdi, reg`!)
        if not safe and addr_tok.type == 'IDENT' and addr_tok.val in pinned_map and op in (']1', ']2', ']4', ']8'):
            rname, rnum = pinned_map[addr_tok.val]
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
            elif op == ']2':
                pfx = b'\x66' + (bytes([0x40 | rex_b]) if rex_b else b'')
                if r3 == 4:
                    asm.emit(pfx + b'\x89\x04\x24', f"mov word [{rname}], ax")
                elif r3 == 5:
                    asm.emit(pfx + b'\x89\x45\x00', f"mov word [{rname}], ax")
                else:
                    asm.emit(pfx + bytes([0x89, r3]), f"mov word [{rname}], ax")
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
            elif addr_tok.val in xmm_spill_map:
                emit_vmovq_from_xmm(7, xmm_spill_map[addr_tok.val][1], f"; {addr_tok.val}")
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
        elif op == ']2':
            asm.emit(b'\x66\x89\x07', 'mov word [rdi], ax')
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
            pending_div[0] = None
            opt_stats['inlined'] += 1
            stream_type = 'INT'
            last_string_literal = None
            return
        called_subs.append(name_tok)
        asm.call(f'sub_{name_tok.val}')
        reset_bb_state()
        stream_type = 'INT'
        last_string_literal = None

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
            elif tok.val in xmm_spill_map:
                emit_vmovq_from_xmm(0 if reg_name == 'rax' else 3, xmm_spill_map[tok.val][1], f"; {tok.val}")
            else:
                reg_bits = 0 if reg_name == 'rax' else 3
                emit_rbp_mem(0x48, 0x8b, reg_bits, stk_off, f"mov {reg_name}, [rbp - {stk_off}] ; {tok.val}")

    def emit_syscall_args(arg_tokens, sys_tok):
        nonlocal stream_type, last_string_literal
        n_args = len(arg_tokens)

        def _load_arg_into_rax(at, saved_vol_offsets=None):
            if at.type == 'INT':
                v = at.val
                if v == 0:
                    asm.emit(b'\x31\xc0', 'xor eax, eax')
                elif 0 < v <= 0xFFFFFFFF:
                    asm.emit(b'\xb8' + struct.pack('<I', v), f'mov eax, {v}')
                else:
                    asm.emit(b'\x48\xb8' + struct.pack('<q', v), f'mov rax, {v}')
            elif at.type == 'IDENT':
                stk_off, _ = lookup_symbol(at)
                if at.val in pinned_map:
                    rname, rnum = pinned_map[at.val]
                    if saved_vol_offsets and rnum in saved_vol_offsets:
                        off_b = saved_vol_offsets[rnum]
                        asm.emit(b'\x48\x8b\x43' + struct.pack('<b', off_b), f'mov rax, [rbx + {off_b}] ; saved {at.val}')
                    else:
                        emit_mov_from_pinned('rax', rnum, f'; {at.val}')
                elif at.val in xmm_spill_map:
                    emit_vmovq_from_xmm(0, xmm_spill_map[at.val][1], f'; {at.val}')
                else:
                    emit_rbp_mem(0x48, 0x8b, 0, stk_off, f'mov rax, [rbp - {stk_off}] ; {at.val}')
            elif at.type == 'STRING':
                off = add_rodata_string(at.val.encode('utf-8'))
                asm.lea_rip_rodata(off + 8, f"; cstr '{at.val[:20]}'")
            elif at.type == 'SUB_ADDR':
                threaded_subs.add(at.val)
                called_subs.append(Token('IDENT', at.val, at.line, at.col))
                asm.log(f'lea rax, [rip + thr_{at.val}]')
                asm.code.extend(b'\x48\x8d\x05')
                asm.fixups.append((len(asm.code), ('label', f'thr_{at.val}'), 4))
                asm.code.extend(b'\x00\x00\x00\x00')
            else:
                raise SyntaxError(f"Invalid syscall argument '{at.val}' at line {at.line}:{at.col}")

        # Intrinsic 303: Bulk memcpy `303 | $$ (dst, src, len)` -> `cld; rep movsb`
        if cur_head_const[0] == 303 and n_args == 3:
            asm.emit(b'\x57\x56\x51\x53\x48\x89\xe3', 'push rdi,rsi,rcx,rbx; mov rbx, rsp ; memcpy')
            sv = {1: 8, 6: 16, 7: 24}  # rcx=+8, rsi=+16, rdi=+24
            _load_arg_into_rax(arg_tokens[0], sv)
            asm.emit(b'\x48\x89\xc7', 'mov rdi, rax ; dst')
            _load_arg_into_rax(arg_tokens[1], sv)
            asm.emit(b'\x48\x89\xc6', 'mov rsi, rax ; src')
            _load_arg_into_rax(arg_tokens[2], sv)
            asm.emit(b'\x48\x89\xc1', 'mov rcx, rax ; len')
            asm.emit(b'\xfc\xf3\xa4', 'cld; rep movsb')
            asm.emit(b'\x5b\x59\x5e\x5f', 'pop rbx,rcx,rsi,rdi')
            reset_bb_state()
            stream_type = 'INT'
            last_string_literal = None
            return

        # Intrinsic 304: AVX2 UTF-16LE (32B) -> ASCII (16B) pack `304 | $$ (dst, src)` -> non-ASCII mask in RAX
        if cur_head_const[0] == 304 and n_args == 2:
            asm.emit(b'\x57\x56\x53\x48\x89\xe3', 'push rdi,rsi,rbx; mov rbx, rsp ; avx2 utf16->ascii')
            sv = {6: 8, 7: 16}  # rsi=+8, rdi=+16
            _load_arg_into_rax(arg_tokens[0], sv)
            asm.emit(b'\x48\x89\xc7', 'mov rdi, rax ; dst')
            _load_arg_into_rax(arg_tokens[1], sv)
            asm.emit(b'\x48\x89\xc6', 'mov rsi, rax ; src')
            asm.emit(b'\xc5\xfa\x6f\x06', 'vmovdqu xmm0, [rsi] ; u16[0..7]')
            asm.emit(b'\xc5\xfa\x6f\x4e\x10', 'vmovdqu xmm1, [rsi + 16] ; u16[8..15]')
            asm.emit(b'\xc5\xf9\x67\xd1', 'vpackuswb xmm2, xmm0, xmm1 ; 16x u16 -> 16x u8')
            asm.emit(b'\xc5\xfa\x7f\x17', 'vmovdqu [rdi], xmm2 ; store 16 ASCII bytes')
            asm.emit(b'\xc5\xf9\xd7\xc2', 'vpmovmskb eax, xmm2 ; mask of 0x80..0x7FFF')
            asm.emit(b'\xc5\xf9\xeb\xc1', 'vpor xmm0, xmm0, xmm1 ; OR high bits')
            asm.emit(b'\xc5\xf9\xd7\xd0', 'vpmovmskb edx, xmm0 ; high-byte sign bits')
            asm.emit(b'\x81\xe2\xaa\xaa\x00\x00', 'and edx, 0xAAAA ; mask of 0x8000..0xFFFF')
            asm.emit(b'\x09\xd0', 'or eax, edx ; 0 iff pure ASCII')
            asm.emit(b'\x5b\x5e\x5f', 'pop rbx,rsi,rdi')
            reset_bb_state()
            stream_type = 'INT'
            last_string_literal = None
            return

        # Direct SysV AMD64 C ABI / JNI vtable / dlopen-dlsym FFI thunk on Android x86_64 .so:
        #   `302 | $$ (fn_ptr, a1..a6)` -> rdi, rsi, rdx, rcx, r8, r9; call r10
        if android_x86_64_so and cur_head_const[0] == 302 and 1 <= n_args <= 7:
            c_args = arg_tokens[1:]
            n_c = len(c_args)
            asm.emit(b'\x57\x56\x52\x51\x41\x50\x41\x51\x41\x52\x41\x53\x53', 'push rdi,rsi,rdx,rcx,r8..r11,rbx ; SysV FFI')
            asm.emit(b'\x48\x89\xe3\x48\x83\xe4\xf0', 'mov rbx, rsp; and rsp, -16')
            sv = {11: 8, 10: 16, 9: 24, 8: 32, 1: 40, 2: 48, 6: 56, 7: 64}
            _load_arg_into_rax(arg_tokens[0], sv)
            asm.emit(b'\x49\x89\xc2', 'mov r10, rax ; fn_ptr')
            sysv_moves = [
                b'\x48\x89\xc7',  # rdi
                b'\x48\x89\xc6',  # rsi
                b'\x48\x89\xc2',  # rdx
                b'\x48\x89\xc1',  # rcx
                b'\x49\x89\xc0',  # r8
                b'\x49\x89\xc1',  # r9
            ]
            for k in range(n_c - 1, -1, -1):
                _load_arg_into_rax(c_args[k], sv)
                asm.emit(sysv_moves[k], f'mov sysv_arg{k}, rax')
            asm.emit(b'\x41\xff\xd2', 'call r10 ; direct SysV C ABI / JNI call')
            asm.emit(b'\x48\x89\xdc', 'mov rsp, rbx')
            asm.emit(b'\x5b\x41\x5b\x41\x5a\x41\x59\x41\x58\x59\x5a\x5e\x5f', 'pop rbx,r11..r8,rcx,rdx,rsi,rdi')
            reset_bb_state()
            stream_type = 'INT'
            last_string_literal = None
            return

        # Direct Win64 C ABI FFI thunk: `302 | $$ (fn_ptr, a1, ..., a11)` (up to 12 args, zero _win_syscall!)
        if win32_pe and cur_head_const[0] == 302 and 1 <= n_args <= 12:
            c_args = arg_tokens[1:]
            n_c = len(c_args)
            stack_arg_bytes = max(0, n_c - 4) * 8
            alloc_sz = 0x20 + ((stack_arg_bytes + 15) & ~15)
            # Save volatile regs that Axil pins (rcx, r8, r9, r10, r11) + rbx (holds pre-align rsp)
            asm.emit(b'\x51\x41\x50\x41\x51\x41\x52\x41\x53\x53', 'push rcx,r8,r9,r10,r11,rbx ; direct Win64 FFI')
            asm.emit(b'\x48\x89\xe3', 'mov rbx, rsp')
            asm.emit(b'\x48\x83\xe4\xf0', 'and rsp, -16')
            asm.emit(b'\x48\x83\xec' + struct.pack('<B', alloc_sz), f'sub rsp, 0x{alloc_sz:x}')
            sv = {11: 8, 10: 16, 9: 24, 8: 32, 1: 40}  # r11=+8, r10=+16, r9=+24, r8=+32, rcx=+40
            # Stack arguments a5..a11 -> [rsp + 0x20 + (k-4)*8]
            for k in range(4, n_c):
                _load_arg_into_rax(c_args[k], sv)
                off_s = 0x20 + (k - 4) * 8
                asm.emit(b'\x48\x89\x44\x24' + struct.pack('<B', off_s), f'mov [rsp + 0x{off_s:x}], rax ; arg{k+1}')
            # Load fn_ptr -> r10 (safe scratch; r10 was saved at [rbx + 16])
            _load_arg_into_rax(arg_tokens[0], sv)
            asm.emit(b'\x49\x89\xc2', 'mov r10, rax ; fn_ptr')
            # Load register arguments a1..a4 -> rcx, rdx, r8, r9
            if n_c >= 4:
                _load_arg_into_rax(c_args[3], sv)
                asm.emit(b'\x49\x89\xc1', 'mov r9, rax ; arg4')
            if n_c >= 3:
                _load_arg_into_rax(c_args[2], sv)
                asm.emit(b'\x49\x89\xc0', 'mov r8, rax ; arg3')
            if n_c >= 2:
                _load_arg_into_rax(c_args[1], sv)
                asm.emit(b'\x48\x89\xc2', 'mov rdx, rax ; arg2')
            if n_c >= 1:
                _load_arg_into_rax(c_args[0], sv)
                asm.emit(b'\x48\x89\xc1', 'mov rcx, rax ; arg1')
            asm.emit(b'\x41\xff\xd2', 'call r10 ; direct Win64 C ABI call')
            asm.emit(b'\x48\x89\xdc', 'mov rsp, rbx')
            asm.emit(b'\x5b\x41\x5b\x41\x5a\x41\x59\x41\x58\x59', 'pop rbx,r11,r10,r9,r8,rcx')
            reset_bb_state()
            stream_type = 'INT'
            last_string_literal = None
            return

        if n_args > 6:
            raise SyntaxError(f"Syscall $$ accepts at most 6 arguments (or up to 12 for Win64 FFI 302) at line {sys_tok.line}:{sys_tok.col}")
        reg_specs = [
            ('rdi', b'\x48\x31\xff', b'\x48\xbf', b'\x48\x8b\xbd'),
            ('rsi', b'\x48\x31\xf6', b'\x48\xbe', b'\x48\x8b\xb5'),
            ('rdx', b'\x48\x31\xd2', b'\x48\xba', b'\x48\x8b\x95'),
            ('r10', b'\x4d\x31\xd2', b'\x49\xba', b'\x4c\x8b\x95'),
            ('r8',  b'\x4d\x31\xc0', b'\x49\xb8', b'\x4c\x8b\x85'),
            ('r9',  b'\x4d\x31\xc9', b'\x49\xb9', b'\x4c\x8b\x8d'),
        ]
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
                    elif at.val in xmm_spill_map:
                        _sc_reg = {'rdi': 7, 'rsi': 6, 'rdx': 2, 'r10': 10, 'r8': 8, 'r9': 9}[reg_name]
                        emit_vmovq_from_xmm(_sc_reg, xmm_spill_map[at.val][1], f"; {at.val}")
                    else:
                        asm.emit(mem_op + struct.pack('<i', -stk_off), f"mov {reg_name}, [rbp - {stk_off}] ; {at.val}")
                elif at.type == 'STRING':
                    off = add_rodata_string(at.val.encode('utf-8'))
                    asm.lea_rip_rodata_reg(reg_name, off + 8, f"; cstr '{at.val[:20]}'")
                elif at.type == 'SUB_ADDR':
                    threaded_subs.add(at.val)
                    called_subs.append(Token('IDENT', at.val, at.line, at.col))
                    lea_op = {'rdi': b'\x48\x8d\x3d', 'rsi': b'\x48\x8d\x35', 'rdx': b'\x48\x8d\x15', 'r10': b'\x4c\x8d\x15', 'r8': b'\x4c\x8d\x05', 'r9': b'\x4c\x8d\x0d'}[reg_name]
                    asm.log(f"lea {reg_name}, [rip + thr_{at.val}]")
                    asm.code.extend(lea_op)
                    asm.fixups.append((len(asm.code), ('label', f'thr_{at.val}'), 4))
                    asm.code.extend(b'\x00\x00\x00\x00')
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
            if peek().type == '&' and peek(1) and peek(1).type == 'IDENT':
                amp = consume('&')
                nm = consume('IDENT')
                arg_tokens.append(Token('SUB_ADDR', nm.val, amp.line, amp.col))
                continue
            arg_tokens.append(consume())
        consume(')')
        emit_syscall_args(arg_tokens, sys_tok)

    def emit_write_rodata(s_text):
        if not s_text:
            return
        off = add_rodata_string(s_text.encode('utf-8'))
        asm.emit(b'\x57\x56', 'push rdi; push rsi ; preserve pinned rdi & rsi')
        asm.lea_rip_rodata(off, f"; '{s_text.replace(chr(10), '\\\\n')[:20]}'")
        asm.emit(b'\x48\x8b\x10', 'mov rdx, [rax] ; len')
        asm.emit(b'\x48\x8d\x70\x08', 'lea rsi, [rax + 8] ; buf')
        asm.emit(b'\x48\xc7\xc7\x01\x00\x00\x00', 'mov rdi, 1 ; stdout')
        asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; sys_write')
        asm.syscall()
        asm.emit(b'\x5e\x5f', 'pop rsi; pop rdi ; restore pinned rdi & rsi')

    def emit_sink(sink_tok):
        nonlocal needs_print_int, needs_print_int_raw
        if stream_type == 'INT':
            asm.call('print_int')
            needs_print_int = True
        elif stream_type == 'STRING':
            # Compile-time string interpolation when placeholders like {var} exist
            if last_string_literal and re.search(r'\{[a-zA-Z_][a-zA-Z0-9_]*\}', last_string_literal):
                asm.emit(b'\x50\x57\x56', 'push rax; push rdi; push rsi ; preserve string ptr, rdi & rsi')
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
                        elif var_name in xmm_spill_map:
                            emit_vmovq_from_xmm(0, xmm_spill_map[var_name][1], f"; interp {var_name}")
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
                asm.emit(b'\x5e\x5f\x58', 'pop rsi; pop rdi; pop rax ; restore rsi, rdi & string ptr')
            else:
                asm.emit(b'\x50\x57\x56', 'push rax; push rdi; push rsi ; preserve string ptr, rdi & rsi')
                asm.emit(b'\x48\x8b\x10', 'mov rdx, [rax] ; len')
                asm.emit(b'\x48\x8d\x70\x08', 'lea rsi, [rax + 8] ; buf')
                asm.emit(b'\x48\xc7\xc7\x01\x00\x00\x00', 'mov rdi, 1 ; stdout')
                asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; sys_write')
                asm.syscall()
                asm.emit(b'\x5e\x5f\x58', 'pop rsi; pop rdi; pop rax ; restore rsi, rdi & string ptr')
        else:
            raise TypeError(f"Cannot route unknown stream type to $ sink at line {sink_tok.line}:{sink_tok.col}")

    def emit_inline_sequence(seq_tokens, ptr_disp=None, sroa_gpr=None):
        nonlocal stream_type, last_string_literal
        # Strip '|' only at depth 0 so nested `? [ cmp v : a | b ]` preserves its arm separator!
        filtered_seq = []
        f_depth = 0
        for ft in seq_tokens:
            if ft.type == '[':
                f_depth += 1
                filtered_seq.append(ft)
            elif ft.type == ']':
                f_depth -= 1
                filtered_seq.append(ft)
            elif ft.type in ('|', '{', '}') and f_depth == 0:
                continue
            else:
                filtered_seq.append(ft)
        seq_tokens = filtered_seq
        idx = 0
        n_seq = len(seq_tokens)
        while idx < n_seq:
            tok = seq_tokens[idx]
            if tok.type in ('INT', 'STRING', 'IDENT'):
                # Pure 0-cycle GPR-SROA 3-address LEA fusion for `p [8 * (2|3|5|9)`
                if (
                    not safe and sroa_gpr is not None
                    and tok.type == 'IDENT' and tok.val == sroa_gpr[0]
                    and idx + 3 < n_seq and seq_tokens[idx + 1].type == '[8'
                    and seq_tokens[idx + 2].type == '*'
                    and seq_tokens[idx + 3].type == 'INT' and seq_tokens[idx + 3].val in (2, 3, 5, 9)
                ):
                    lookup_symbol(tok)
                    grnum = sroa_gpr[1]
                    mv = seq_tokens[idx + 3].val
                    sc = {2: 0, 3: 1, 5: 2, 9: 3}[mv]
                    g3 = grnum & 7
                    rex = 0x4B if grnum >= 8 else 0x48
                    sib = (sc << 6) | (g3 << 3) | g3
                    if g3 == 5:
                        asm.emit(bytes([rex, 0x8D, 0x44, sib, 0x00]), f"lea rax, [{_GPR_NAMES[grnum]} + {_GPR_NAMES[grnum]}*{1<<sc}] ; SROA 3-addr *{mv}")
                    else:
                        asm.emit(bytes([rex, 0x8D, 0x04, sib]), f"lea rax, [{_GPR_NAMES[grnum]} + {_GPR_NAMES[grnum]}*{1<<sc}] ; SROA 3-addr *{mv}")
                    stream_type = 'INT'
                    last_string_literal = None
                    cur_head_var[0] = None
                    cur_head_const[0] = None
                    pending_div[0] = None
                    idx += 4
                    continue
                # Pure 0-cycle GPR-SROA register load for `p [8` (0 memory traffic, 0 XMM penalty!)
                if (
                    not safe and sroa_gpr is not None
                    and tok.type == 'IDENT' and tok.val == sroa_gpr[0]
                    and idx + 1 < n_seq and seq_tokens[idx + 1].type == '[8'
                ):
                    lookup_symbol(tok)
                    grnum = sroa_gpr[1]
                    grex = 0x4C if grnum >= 8 else 0x48
                    asm.emit(bytes([grex, 0x89, 0xC0 | ((grnum & 7) << 3)]), f"mov rax, {_GPR_NAMES[grnum]} ; GPR-SROA load")
                    stream_type = 'INT'
                    last_string_literal = None
                    cur_head_var[0] = None
                    cur_head_const[0] = None
                    pending_div[0] = None
                    idx += 2
                    continue
                # Folded 1-instruction `[r_pinned + disp]` load for `base + disp [1/[2/[4/[8`!
                if (
                    not safe and opt_level > 0
                    and tok.type == 'IDENT' and tok.val in pinned_map
                    and idx + 3 < n_seq
                    and seq_tokens[idx + 1].type in ('+', '-')
                    and seq_tokens[idx + 2].type == 'INT'
                    and seq_tokens[idx + 3].type in ('[1', '[2', '[4', '[8')
                ):
                    disp_v = seq_tokens[idx + 2].val if seq_tokens[idx + 1].type == '+' else -seq_tokens[idx + 2].val
                    if -0x7FFFFFFF <= disp_v <= 0x7FFFFFFF:
                        lookup_symbol(tok)
                        rname, rnum = pinned_map[tok.val]
                        base_d = ptr_disp[1] if (ptr_disp is not None and tok.val == ptr_disp[0]) else 0
                        emit_load_mem_reg_disp(seq_tokens[idx + 3].type, rname, rnum, base_d + disp_v)
                        stream_type = 'INT'
                        last_string_literal = None
                        cur_head_var[0] = None
                        cur_head_const[0] = None
                        pending_div[0] = None
                        opt_stats['base_disp'] = opt_stats.get('base_disp', 0) + 1
                        idx += 4
                        continue
                # Direct 1-instruction `[r_pinned + disp]` load for `p [1/[2/[4/[8`!
                if (
                    not safe
                    and tok.type == 'IDENT' and tok.val in pinned_map
                    and idx + 1 < n_seq and seq_tokens[idx + 1].type in ('[1', '[2', '[4', '[8')
                ):
                    lookup_symbol(tok)
                    rname, rnum = pinned_map[tok.val]
                    disp = ptr_disp[1] if (ptr_disp is not None and tok.val == ptr_disp[0]) else 0
                    emit_load_mem_reg_disp(seq_tokens[idx + 1].type, rname, rnum, disp)
                    stream_type = 'INT'
                    last_string_literal = None
                    cur_head_var[0] = None
                    cur_head_const[0] = None
                    pending_div[0] = None
                    idx += 2
                    continue
                # In-place 1-instruction `add/sub/inc/dec r_pinned, imm8` when pattern is:
                #   IDENT(v) ('+'|'-') INT(imm8) > IDENT(v)  followed by dead-RAX token (IDENT/INT/STRING)
                if (
                    tok.type == 'IDENT' and tok.val in pinned_map
                    and idx + 4 < n_seq
                    and seq_tokens[idx + 1].type in ('+', '-')
                    and seq_tokens[idx + 2].type == 'INT' and -128 <= seq_tokens[idx + 2].val <= 127
                    and seq_tokens[idx + 3].type == '>'
                    and seq_tokens[idx + 4].type == 'IDENT' and seq_tokens[idx + 4].val == tok.val
                    and idx + 5 < n_seq and seq_tokens[idx + 5].type in ('IDENT', 'INT', 'STRING')
                ):
                    lookup_symbol(tok)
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
                    pending_div[0] = None
                    idx += 5
                    continue
                emit_load_head(tok)
                idx += 1
            elif tok.type in BINARY_OPS:
                if idx + 1 >= n_seq:
                    raise SyntaxError(f"Missing operand after '{tok.val}' at line {tok.line}:{tok.col}")
                # Super-fused unsigned even-divisor `/+ d > q_var  src_var %+ d`:
                # Eliminates `mov rax, rdx` AND `mov rdx, r_q` (saves 2 movs + 2 cycles per limb!)
                if (
                    tok.type == '/+' and idx + 6 < n_seq
                    and seq_tokens[idx + 1].type == 'INT' and 3 <= seq_tokens[idx + 1].val <= 0x7FFFFFFF
                    and seq_tokens[idx + 2].type == '>' and seq_tokens[idx + 3].type == 'IDENT'
                    and seq_tokens[idx + 4].type == 'IDENT' and cur_head_var[0] == seq_tokens[idx + 4].val
                    and seq_tokens[idx + 4].val in pinned_map
                    and seq_tokens[idx + 3].val != seq_tokens[idx + 4].val
                    and seq_tokens[idx + 5].type == '%+'
                    and seq_tokens[idx + 6].type == 'INT' and seq_tokens[idx + 6].val == seq_tokens[idx + 1].val
                ):
                    d_v = seq_tokens[idx + 1].val
                    tz = (d_v & -d_v).bit_length() - 1
                    if tz > 0:
                        odd = d_v >> tz
                        s_sh = odd.bit_length() - 1
                        m_pre = (1 << (64 + s_sh)) // odd + 1
                        if m_pre < (1 << 64) and (m_pre * odd - (1 << (64 + s_sh))) * ((1 << (64 - tz)) - 1) < (1 << (64 + s_sh)):
                            q_name = seq_tokens[idx + 3].val
                            src_name = seq_tokens[idx + 4].val
                            q_stk, _ = ensure_symbol(q_name, 'INT')
                            symbols[q_name] = (q_stk, 'INT')
                            if rbx_const_state[0] != ('up', m_pre):
                                asm.emit(b'\x48\xbb' + struct.pack('<Q', m_pre), f'mov rbx, 0x{m_pre:x} ; umagic(/+{d_v})')
                                rbx_const_state[0] = ('up', m_pre)
                            asm.emit(bytes([0x48, 0xc1, 0xe8, tz]), f'shr rax, {tz}')
                            asm.emit(b'\x48\xf7\xe3', 'mul rbx ; super-fused udivmod')
                            if s_sh > 0:
                                asm.emit(bytes([0x48, 0xc1, 0xea, s_sh]), f'shr rdx, {s_sh}')
                            if q_name in pinned_map:
                                qrname, qrnum = pinned_map[q_name]
                                qrex = 0x49 if qrnum >= 8 else 0x48
                                asm.emit(bytes([qrex, 0x89, 0xD0 | (qrnum & 7)]), f'mov {qrname}, rdx ; > {q_name}')
                            else:
                                emit_rbp_mem(0x48, 0x89, 2, q_stk, f'mov [rbp - {q_stk}], rdx ; > {q_name}')
                            emit_mov_from_pinned('rax', pinned_map[src_name][1], f'; {src_name}')
                            asm.emit(b'\x48\x69\xd2' + struct.pack('<i', d_v), f'imul rdx, rdx, {d_v}')
                            asm.emit(b'\x48\x29\xd0', 'sub rax, rdx ; super-fused remainder')
                            stream_type = 'INT'
                            last_string_literal = None
                            cur_head_var[0] = None
                            cur_head_const[0] = None
                            pending_div[0] = None
                            divmod_cache[0] = None
                            const_var_vals.pop(q_name, None)
                            opt_stats['divmod_fused'] += 1
                            idx += 7
                            continue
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
                if (
                    not safe and tok.type == ']8'
                    and sroa_gpr is not None
                    and seq_tokens[idx + 1].type == 'IDENT' and seq_tokens[idx + 1].val == sroa_gpr[0]
                ):
                    grnum = sroa_gpr[1]
                    grex = 0x49 if grnum >= 8 else 0x48
                    asm.emit(bytes([grex, 0x89, 0xC0 | (grnum & 7)]), f"mov gpr{grnum}, rax ; GPR-SROA store")
                    idx += 2
                    continue
                if (
                    not safe and tok.type == ']8'
                    and ptr_disp is not None
                    and seq_tokens[idx + 1].type == 'IDENT' and seq_tokens[idx + 1].val == ptr_disp[0]
                ):
                    rname, rnum = pinned_map[ptr_disp[0]]
                    emit_store_qword_reg_disp(rname, rnum, ptr_disp[1])
                    idx += 2
                    continue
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
                    if seq_tokens[idx].type == ',':
                        idx += 1
                        continue
                    if seq_tokens[idx].type == '&' and idx + 1 < n_seq and seq_tokens[idx + 1].type == 'IDENT':
                        amp = seq_tokens[idx]
                        nm = seq_tokens[idx + 1]
                        arg_tokens.append(Token('SUB_ADDR', nm.val, amp.line, amp.col))
                        idx += 2
                        continue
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
            elif tok.type == '?':
                # Nested conditional `? [ cmp val : true_arm | false_arm ]` inside inline sequence
                if idx + 1 >= n_seq or seq_tokens[idx + 1].type != '[':
                    raise SyntaxError(f"Expected '[' after '?' at line {tok.line}:{tok.col}")
                idx += 2
                while idx < n_seq and seq_tokens[idx].type == 'NEWLINE':
                    idx += 1
                if idx + 2 >= n_seq:
                    raise SyntaxError(f"Truncated nested '?' branch at line {tok.line}:{tok.col}")
                ncmp = seq_tokens[idx]
                nval = seq_tokens[idx + 1]
                idx += 2
                if idx >= n_seq or seq_tokens[idx].type != ':':
                    raise SyntaxError(f"Expected ':' in nested '?' at line {tok.line}:{tok.col}")
                idx += 1
                nbody = []
                ndepth = 0
                while idx < n_seq:
                    nt = seq_tokens[idx]
                    idx += 1
                    if nt.type == '[':
                        ndepth += 1
                        nbody.append(nt)
                    elif nt.type == ']':
                        if ndepth == 0:
                            break
                        ndepth -= 1
                        nbody.append(nt)
                    else:
                        nbody.append(nt)
                ntrue, nfalse = split_branch_arms(nbody)
                if not ntrue or not nfalse:
                    raise SyntaxError(f"Nested '?' requires both true and false arms at line {tok.line}:{tok.col}")
                emit_cmp_rax(nval)
                cond_map = {
                    '<': (0x8C, 'jl'), '<=': (0x8E, 'jle'), '>': (0x8F, 'jg'),
                    '>=': (0x8D, 'jge'), '==': (0x84, 'je'), '!=': (0x85, 'jne'),
                }
                if ncmp.val not in cond_map:
                    raise SyntaxError(f"Unsupported nested comparison '{ncmp.val}' at line {ncmp.line}")
                c_opc, c_mnem = cond_map[ncmp.val]
                lbl_nt = gen_label('nbr_true')
                lbl_ne = gen_label('nbr_end')
                asm.j_cond(c_opc, lbl_nt, c_mnem)
                reset_bb_state()
                emit_inline_sequence(nfalse)
                asm.jmp(lbl_ne)
                asm.label(lbl_nt)
                reset_bb_state()
                emit_inline_sequence(ntrue)
                asm.label(lbl_ne)
                reset_bb_state()
            else:
                raise SyntaxError(f"Unexpected token {tok.type} ({tok.val!r}) in branch action at line {tok.line}:{tok.col}")

    def split_branch_arms(body_tokens):
        depth = 0
        pipe_positions = []
        for idx, tok in enumerate(body_tokens):
            if tok.type in ('[', '{'):
                depth += 1
            elif tok.type in (']', '}'):
                depth -= 1
            elif tok.type == '|' and depth == 0:
                pipe_positions.append(idx)

        if not pipe_positions:
            return body_tokens, []

        split_idx = None
        for p in pipe_positions:
            if p + 1 < len(body_tokens) and body_tokens[p + 1].type in ('INT', 'STRING', 'IDENT', '->', '{'):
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

            if opt_level > 0 and cmp_tok.val in cmov_opcodes and _is_pure_val(true_tokens) and _is_pure_val(false_tokens):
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
            inv_cond = {'<': '>=', '<=': '>', '>': '<=', '>=': '<', '==': '!=', '!=': '=='}
            if cmp_tok.val not in cond_opcodes:
                raise SyntaxError(f"Unsupported comparison operator '{cmp_tok.val}' at line {cmp_tok.line}")

            # PGO & static cold-branch layout: place hot true_tokens as fall-through when
            # false_tokens is a cold error/exit path or PGO profile indicates true_bias > 0.5
            false_is_cold = any(ft.type in ('!$', '!!') for ft in false_tokens)
            pgo_hot_true = (pgo_profile.get(str(cmp_tok.line), 0.0) > 0.5)
            if opt_level > 0 and (false_is_cold or pgo_hot_true):
                lbl_false = gen_label('branch_cold_false')
                opc, mnem = cond_opcodes[inv_cond[cmp_tok.val]]
                asm.j_cond(opc, lbl_false, mnem + ' ; PGO/cold-false layout')
                saved_type = stream_type
                reset_bb_state()
                emit_inline_sequence(true_tokens)
                true_type = stream_type
                asm.jmp(lbl_end)
                asm.label(lbl_false)
                reset_bb_state()
                stream_type = saved_type
                emit_inline_sequence(false_tokens)
                false_type = stream_type
                asm.label(lbl_end)
                reset_bb_state()
                stream_type = true_type or false_type
                last_string_literal = None
                opt_stats['pgo_layout'] = opt_stats.get('pgo_layout', 0) + 1
                return

            opc, mnem = cond_opcodes[cmp_tok.val]
            asm.j_cond(opc, lbl_true, mnem)

            saved_type = stream_type
            reset_bb_state()
            emit_inline_sequence(false_tokens)
            false_type = stream_type
            asm.jmp(lbl_end)

            asm.label(lbl_true)
            reset_bb_state()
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
            reset_bb_state()
            stream_type = saved_type
            emit_inline_sequence(arm_tokens)
            result_type = stream_type
            asm.jmp(lbl_end)
            asm.label(lbl_next)
            reset_bb_state()

        if default_arm is not None:
            reset_bb_state()
            stream_type = saved_type
            emit_inline_sequence(default_arm)
            result_type = stream_type

        asm.label(lbl_end)
        reset_bb_state()
        stream_type = result_type
        last_string_literal = None

    def compile_block_body(allow_tco=False, stop_pos=None):
        nonlocal stream_type, last_string_literal
        tail_jmp = False
        while peek() and peek().type != ']' and (stop_pos is None or pos < stop_pos):
            bt = peek()
            if bt.type in ('|', 'NEWLINE', '{', '}'):
                consume()
                continue
            if bt.type in ('IDENT', 'INT', 'STRING'):
                # Fast 1-uop `xor r_dst32, r_dst32` for `0 > var` when RAX is dead after store
                if bt.type == 'INT' and bt.val == 0 and peek(1) and peek(1).type == '>' and peek(2) and peek(2).type == 'IDENT':
                    dst_name = peek(2).val
                    if dst_name in pinned_map:
                        la = 3
                        while peek(la) and peek(la).type == 'NEWLINE':
                            la += 1
                        nxt_t = peek(la)
                        if nxt_t and (nxt_t.type in ('INT', 'STRING') or (nxt_t.type == 'IDENT' and nxt_t.val != dst_name)):
                            consume()  # 0
                            consume('>')
                            id_t = consume('IDENT')
                            d_stk, _ = ensure_symbol(id_t.val, 'INT')
                            symbols[id_t.val] = (d_stk, 'INT')
                            drname, drnum = pinned_map[id_t.val]
                            if drnum >= 8:
                                ext = drnum - 8
                                asm.emit(bytes([0x45, 0x31, 0xC0 | (ext << 3) | ext]), f'xor {drname}d, {drname}d ; 1-uop > {id_t.val}')
                            else:
                                asm.emit(bytes([0x31, 0xC0 | (drnum << 3) | drnum]), f'xor e{drname}, e{drname} ; 1-uop > {id_t.val}')
                            if divmod_cache[0] is not None and id_t.val in (divmod_cache[0][0], divmod_cache[0][2]):
                                divmod_cache[0] = None
                            const_var_vals[id_t.val] = 0
                            cur_head_var[0] = None
                            cur_head_const[0] = None
                            pending_div[0] = None
                            stream_type = 'INT'
                            last_string_literal = None
                            continue
                # Fast 1-uop `mov r_dst, r_src` for `a > b` when both pinned and RAX is dead after store
                if bt.type == 'IDENT' and bt.val in pinned_map and peek(1) and peek(1).type == '>' and peek(2) and peek(2).type == 'IDENT':
                    dst_name = peek(2).val
                    if dst_name in pinned_map:
                        la = 3
                        while peek(la) and peek(la).type == 'NEWLINE':
                            la += 1
                        nxt_t = peek(la)
                        if nxt_t and (nxt_t.type in ('INT', 'STRING') or (nxt_t.type == 'IDENT' and nxt_t.val not in (bt.val, dst_name))):
                            src_t = consume('IDENT')
                            consume('>')
                            dst_t = consume('IDENT')
                            _, sym_t = lookup_symbol(src_t)
                            d_stk, _ = ensure_symbol(dst_t.val, sym_t)
                            symbols[dst_t.val] = (d_stk, sym_t)
                            srname, srnum = pinned_map[src_t.val]
                            drname, drnum = pinned_map[dst_t.val]
                            if srnum != drnum:
                                mrex = 0x48 | (4 if srnum >= 8 else 0) | (1 if drnum >= 8 else 0)
                                asm.emit(bytes([mrex, 0x89, 0xC0 | ((srnum & 7) << 3) | (drnum & 7)]), f'mov {drname}, {srname} ; 1-uop {src_t.val} > {dst_t.val}')
                            if divmod_cache[0] is not None and dst_t.val in (divmod_cache[0][0], divmod_cache[0][2]):
                                divmod_cache[0] = None
                            const_var_vals.pop(dst_t.val, None)
                            cur_head_var[0] = None
                            cur_head_const[0] = None
                            pending_div[0] = None
                            stream_type = sym_t
                            last_string_literal = None
                            continue
                # Direct 1-instruction `mov rax, qword [r_pinned]` for `p [8` / `p | [8` inside blocks
                if not safe and bt.type == 'IDENT' and bt.val in pinned_map:
                    la1 = peek(1)
                    la2 = peek(2)
                    if la1 and la1.type == '[8':
                        id_t = consume()
                        consume('[8')
                        lookup_symbol(id_t)
                        rname, rnum = pinned_map[id_t.val]
                        emit_load_qword_reg_disp(rname, rnum, 0)
                        stream_type = 'INT'
                        last_string_literal = None
                        cur_head_var[0] = None
                        cur_head_const[0] = None
                        pending_div[0] = None
                        continue
                    elif la1 and la1.type == '|' and la2 and la2.type == '[8':
                        id_t = consume()
                        consume('|')
                        consume('[8')
                        lookup_symbol(id_t)
                        rname, rnum = pinned_map[id_t.val]
                        emit_load_qword_reg_disp(rname, rnum, 0)
                        stream_type = 'INT'
                        last_string_literal = None
                        cur_head_var[0] = None
                        cur_head_const[0] = None
                        pending_div[0] = None
                        continue
                # General 2-Address In-Place Pinned-Register ALU Peephole:
                #   `v [|] op1 rhs1 [[|] op2 rhs2 ...] > v` followed by dead-RAX token (or stop_pos)
                # Eliminates `mov rax, r_v` and `mov r_v, rax` completely (2x fewer uops on irregular code!)
                if opt_level > 0 and bt.type == 'IDENT' and bt.val in pinned_map and bt.val in symbols:
                    v_nm = bt.val
                    la = 1
                    alu_steps = []
                    ip_ok = True
                    while True:
                        if peek(la) and peek(la).type == '|':
                            la += 1
                        op_p = peek(la)
                        rhs_p = peek(la + 1)
                        if (
                            op_p and op_p.type in ('+', '-', '^', '||', '&')
                            and rhs_p and (
                                (rhs_p.type == 'IDENT' and rhs_p.val in pinned_map and rhs_p.val in symbols and rhs_p.val != v_nm)
                                or (rhs_p.type == 'INT' and -0x80000000 <= rhs_p.val <= 0x7FFFFFFF)
                            )
                        ):
                            alu_steps.append((op_p.type, rhs_p))
                            la += 2
                        else:
                            break
                    if (
                        alu_steps
                        and peek(la) and peek(la).type == '>'
                        and peek(la + 1) and peek(la + 1).type == 'IDENT' and peek(la + 1).val == v_nm
                    ):
                        nxt_la = la + 2
                        while peek(nxt_la) and peek(nxt_la).type == 'NEWLINE':
                            nxt_la += 1
                        nxt_tk = peek(nxt_la)
                        at_stop = (stop_pos is not None and (pos + nxt_la) >= stop_pos)
                        if at_stop or (nxt_tk and nxt_tk.type in ('IDENT', 'INT', 'STRING')):
                            dst_rname, dst_rnum = pinned_map[v_nm]
                            d3 = dst_rnum & 7
                            reg_alu_opc = {'+': 0x01, '-': 0x29, '^': 0x31, '||': 0x09, '&': 0x21}
                            imm_alu_ext = {'+': 0, '-': 5, '^': 6, '||': 1, '&': 4}
                            for a_op, a_rhs in alu_steps:
                                if a_rhs.type == 'IDENT':
                                    srname, srnum = pinned_map[a_rhs.val]
                                    rex_a = 0x48 | (4 if srnum >= 8 else 0) | (1 if dst_rnum >= 8 else 0)
                                    asm.emit(bytes([rex_a, reg_alu_opc[a_op], 0xC0 | ((srnum & 7) << 3) | d3]), f'{a_op} {dst_rname}, {srname} ; in-place')
                                else:
                                    iv = a_rhs.val
                                    rex_a = 0x49 if dst_rnum >= 8 else 0x48
                                    ext = imm_alu_ext[a_op]
                                    if -128 <= iv <= 127:
                                        asm.emit(bytes([rex_a, 0x83, 0xC0 | (ext << 3) | d3]) + struct.pack('<b', iv), f'{a_op} {dst_rname}, {iv} ; in-place')
                                    else:
                                        asm.emit(bytes([rex_a, 0x81, 0xC0 | (ext << 3) | d3]) + struct.pack('<i', iv), f'{a_op} {dst_rname}, {iv} ; in-place')
                            for _ in range(la + 2):
                                consume()
                            if divmod_cache[0] is not None and v_nm in (divmod_cache[0][0], divmod_cache[0][2]):
                                divmod_cache[0] = None
                            const_var_vals.pop(v_nm, None)
                            cur_head_var[0] = None
                            cur_head_const[0] = None
                            pending_div[0] = None
                            stream_type = 'INT'
                            last_string_literal = None
                            opt_stats['inplace_alu'] = opt_stats.get('inplace_alu', 0) + len(alu_steps)
                            continue
                # Folded 1-instruction `[r_pinned + disp]` load in block body: `base | + disp | [1/[2/[4/[8`
                if (
                    not safe and opt_level > 0
                    and bt.type == 'IDENT' and bt.val in pinned_map
                ):
                    la_d = 1
                    while peek(la_d) and peek(la_d).type == '|':
                        la_d += 1
                    if peek(la_d) and peek(la_d).type in ('+', '-'):
                        sign_t = peek(la_d).type
                        la_d += 1
                        if peek(la_d) and peek(la_d).type == 'INT':
                            disp_v = peek(la_d).val if sign_t == '+' else -peek(la_d).val
                            la_d += 1
                            while peek(la_d) and peek(la_d).type == '|':
                                la_d += 1
                            if peek(la_d) and peek(la_d).type in ('[1', '[2', '[4', '[8') and -0x7FFFFFFF <= disp_v <= 0x7FFFFFFF:
                                mem_op = peek(la_d).type
                                lookup_symbol(bt)
                                rname, rnum = pinned_map[bt.val]
                                emit_load_mem_reg_disp(mem_op, rname, rnum, disp_v)
                                for _ in range(la_d + 1):
                                    consume()
                                stream_type = 'INT'
                                last_string_literal = None
                                cur_head_var[0] = None
                                cur_head_const[0] = None
                                pending_div[0] = None
                                opt_stats['base_disp'] = opt_stats.get('base_disp', 0) + 1
                                continue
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
        if not is_shared_lib and opt_level > 0 and name_tok.val not in reachable_subs:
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
        did_tco = compile_block_body(allow_tco=(opt_level > 0 and not is_recursive))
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
        if opt_level > 0 and cmp_tok.val == '>' and cmp_val_tok.type == 'INT' and cmp_val_tok.val == 0:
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

                def _split_stride(ibody):
                    if (
                        not safe and len(ibody) >= 6
                        and ibody[-5].type == 'IDENT' and ibody[-4].type == '+'
                        and ibody[-3].type == 'INT' and 0 < ibody[-3].val <= 1024
                        and ibody[-2].type == '>' and ibody[-1].type == 'IDENT'
                        and ibody[-1].val == ibody[-5].val
                        and ibody[-5].val in pinned_map and ibody[-5].val in symbols
                        and ibody[-5].val != k_tok.val
                    ):
                        pn = ibody[-5].val
                        st_v = ibody[-3].val
                        core = ibody[:-5]
                        for cj, ctk in enumerate(core):
                            if ctk.type == 'IDENT' and ctk.val == pn:
                                is_load8 = (
                                    cj + 1 < len(core) and core[cj + 1].type == '[8'
                                    and (cj == 0 or core[cj - 1].type not in (BINARY_OPS | MEM_WRITE_OPS | {'>', '->'}))
                                )
                                is_store8 = (cj > 0 and core[cj - 1].type == ']8')
                                if not (is_load8 or is_store8):
                                    return None
                        return core, pn, st_v
                    return None

                def _emit_add_pinned_imm(vname, delta):
                    prname, prnum = pinned_map[vname]
                    prex = 0x49 if prnum >= 8 else 0x48
                    pr3 = prnum & 7
                    if -128 <= delta <= 127:
                        asm.emit(bytes([prex, 0x83, 0xC0 | pr3]) + struct.pack('<b', delta), f'add {prname}, {delta} ; stride advance')
                    else:
                        asm.emit(bytes([prex, 0x81, 0xC0 | pr3]) + struct.pack('<i', delta), f'add {prname}, {delta} ; stride advance')

                stride_info = _split_stride(inner_body)

                # Full unroll for small constant trip count (e.g. 9 > k; k | @ [ > 0 : ... ])
                if not k_reads_inner and trip_k is not None and 1 <= trip_k <= 16 and cur_head_var[0] == k_tok.val:
                    rbx_const_state[0] = pinned_rbx_loop[0]
                    cur_head_var[0] = None
                    cur_head_const[0] = None
                    if stride_info is not None:
                        core_b, p_nm, st_b = stride_info
                        for u_i in range(trip_k):
                            divmod_cache[0] = None
                            pending_div[0] = None
                            emit_inline_sequence(core_b, ptr_disp=(p_nm, u_i * st_b))
                        _emit_add_pinned_imm(p_nm, trip_k * st_b)
                    else:
                        emit_inline_sequence(inner_body * trip_k)
                    asm.emit(b'\x31\xc0', 'xor eax, eax ; unrolled trip done')
                    store_symbol(k_tok, 'INT')
                    reset_bb_state()
                    opt_stats['full_unroll'] += 1
                    while pos < pos_end:
                        consume()
                    return
                # 8x-unrolled 256-bit AVX2 Auto-Vectorization (32 x i64/f64 = 256 B/iter across ymm0..ymm7!)
                # Matches: `p [8 (+|^||||&|+f) acc > acc  p + 8 > p  k - 1 > k` on native Win64 hardware
                if (
                    win32_pe and not safe and stride_info is not None
                    and not k_reads_inner and k_tok.val in pinned_map and cur_head_var[0] == k_tok.val
                    and stride_info[2] == 8 and len(stride_info[0]) == 6
                    and stride_info[0][0].type == 'IDENT' and stride_info[0][0].val == stride_info[1]
                    and stride_info[0][1].type == '[8'
                    and stride_info[0][2].type in ('+', '^', '||', '&', '+f')
                    and stride_info[0][3].type == 'IDENT' and stride_info[0][3].val in pinned_map
                    and stride_info[0][4].type == '>' and stride_info[0][5].type == 'IDENT'
                    and stride_info[0][5].val == stride_info[0][3].val
                    and stride_info[0][3].val not in (stride_info[1], k_tok.val)
                ):
                    p_nm = stride_info[1]
                    acc_nm = stride_info[0][3].val
                    vop = stride_info[0][2].type
                    vopc = {'+': 0xD4, '^': 0xEF, '||': 0xEB, '&': 0xDB, '+f': 0x58}[vop]  # vpaddq/vpxor/vpor/vpand/vaddpd
                    prname, prnum = pinned_map[p_nm]
                    arname, arnum = pinned_map[acc_nm]
                    krname, krnum = pinned_map[k_tok.val]
                    krex = 0x49 if krnum >= 8 else 0x48
                    k3 = krnum & 7
                    lbl_v32_top = gen_label('avx32_top')
                    lbl_v32_tail = gen_label('avx32_tail')
                    lbl_v32_tcond = gen_label('avx32_tcond')
                    reset_bb_state()
                    asm.emit(b'\x48\x83\xf8\x20', 'cmp rax, 32')
                    asm.j_cond(0x8C, lbl_v32_tcond, 'jl')
                    emit_mov_from_pinned('rcx', prnum, f'; {p_nm}')
                    # Initialize ymm0..ymm7 (all-ones for '&', zero for '+', '^', '||', '+f')
                    for r_y in range(8):
                        vv = ((~r_y) & 0xF) << 3
                        if vop == '&':
                            # vpcmpeqd ymm_i, ymm_i, ymm_i -> all 1s
                            asm.emit(bytes([0xC5, 0x80 | vv | 0x05, 0x76, 0xC0 | (r_y << 3) | r_y]), f'vpcmpeqd ymm{r_y}, ymm{r_y}, ymm{r_y}')
                        else:
                            asm.emit(bytes([0xC5, 0x80 | vv | 0x05, 0xEF, 0xC0 | (r_y << 3) | r_y]), f'vpxor ymm{r_y}, ymm{r_y}, ymm{r_y}')
                    # Pre-subtract 32 from k so inner loop uses macro-fused `sub r_k, 32; jge`!
                    asm.emit(bytes([krex, 0x83, 0xE8 | k3, 32]), f'sub {krname}, 32 ; pre-bias')
                    while ((asm.code_offset + len(asm.code)) & 15) != 0:
                        asm.emit(b'\x90', 'nop ; align16')
                    asm.label(lbl_v32_top)
                    # 8 x 32B = 256 bytes (4 full cache lines!) per iteration
                    for r_y in range(8):
                        vv = ((~r_y) & 0xF) << 3
                        disp_y = r_y * 32
                        if disp_y == 0:
                            asm.emit(bytes([0xC5, 0x80 | vv | 0x05, vopc, (r_y << 3) | 1]), f'v{vop}q ymm{r_y}, [rcx]')
                        elif disp_y <= 127:
                            asm.emit(bytes([0xC5, 0x80 | vv | 0x05, vopc, 0x40 | (r_y << 3) | 1, disp_y]), f'v{vop}q ymm{r_y}, [rcx + {disp_y}]')
                        else:
                            asm.emit(bytes([0xC5, 0x80 | vv | 0x05, vopc, 0x80 | (r_y << 3) | 1]) + struct.pack('<i', disp_y), f'v{vop}q ymm{r_y}, [rcx + {disp_y}]')
                    asm.emit(b'\x0f\x18\x89\x00\x01\x00\x00', 'prefetcht0 [rcx + 256] ; v4.0 hardware prefetch')
                    asm.emit(b'\x48\x81\xc1\x00\x01\x00\x00', 'add rcx, 256')
                    asm.emit(bytes([krex, 0x83, 0xE8 | k3, 32]), f'sub {krname}, 32 ; macro-fused')
                    asm.j_cond(0x8D, lbl_v32_top, 'jge')
                    asm.emit(bytes([krex, 0x83, 0xC0 | k3, 32]), f'add {krname}, 32 ; restore remainder')
                    # Tree horizontal reduction: ymm0..ymm7 -> rax
                    asm.emit(bytes([0xC5, 0xFD, vopc, 0xC4]), 'vfold ymm0, ymm4')
                    asm.emit(bytes([0xC5, 0xF5, vopc, 0xCD]), 'vfold ymm1, ymm5')
                    asm.emit(bytes([0xC5, 0xED, vopc, 0xD6]), 'vfold ymm2, ymm6')
                    asm.emit(bytes([0xC5, 0xE5, vopc, 0xDF]), 'vfold ymm3, ymm7')
                    asm.emit(bytes([0xC5, 0xFD, vopc, 0xC1]), 'vfold ymm0, ymm1')
                    asm.emit(bytes([0xC5, 0xED, vopc, 0xD3]), 'vfold ymm2, ymm3')
                    asm.emit(bytes([0xC5, 0xFD, vopc, 0xC2]), 'vfold ymm0, ymm2')
                    asm.emit(b'\xc4\xe3\x7d\x39\xc1\x01', 'vextracti128 xmm1, ymm0, 1')
                    asm.emit(bytes([0xC5, 0xF9, vopc, 0xC1]), 'vfold xmm0, xmm1')
                    asm.emit(b'\xc5\xf9\x70\xc8\xee', 'vpshufd xmm1, xmm0, 0xEE')
                    asm.emit(bytes([0xC5, 0xF9, vopc, 0xC1]), 'vfold xmm0, xmm1')
                    asm.emit(b'\xc4\xe1\xf9\x7e\xc0', 'vmovq rax, xmm0')
                    asm.emit(b'\xc5\xf8\x77', 'vzeroupper')
                    # Fold rax into pinned acc_nm and write rcx back to p_nm
                    if vop == '+f':
                        emit_mov_from_pinned('rbx', arnum, f'; {acc_nm}')
                        asm.emit(b'\x66\x48\x0f\x6e\xc0\x66\x48\x0f\x6e\xcb\xf2\x0f\x58\xc1\x66\x48\x0f\x7e\xc0', 'addsd xmm0, xmm1')
                        arex_m = 0x49 if arnum >= 8 else 0x48
                        asm.emit(bytes([arex_m, 0x89, 0xC0 | (arnum & 7)]), f'mov {arname}, rax')
                    else:
                        arex = 0x49 if arnum >= 8 else 0x48
                        a3 = arnum & 7
                        fold_op = {'+': 0x01, '^': 0x31, '||': 0x09, '&': 0x21}[vop]
                        asm.emit(bytes([arex, fold_op, 0xC0 | a3]), f'{vop} {arname}, rax')
                    prex = 0x49 if prnum >= 8 else 0x48
                    asm.emit(bytes([prex, 0x89, 0xC8 | (prnum & 7)]), f'mov {prname}, rcx')
                    emit_mov_from_pinned('rax', krnum, f'; {k_tok.val}')
                    asm.jmp(lbl_v32_tcond)
                    asm.label(lbl_v32_tail)
                    reset_bb_state()
                    emit_inline_sequence(body_raw)
                    asm.label(lbl_v32_tcond)
                    reset_bb_state()
                    asm.emit(b'\x48\x85\xc0', 'test rax, rax')
                    asm.j_cond(0x8F, lbl_v32_tail, 'jg')
                    reset_bb_state()
                    opt_stats['avx2_vec'] = opt_stats.get('avx2_vec', 0) + 1
                    while pos < pos_end:
                        consume()
                    return

                # 4x countdown loop unrolling for larger flat loops (e.g. 286-limb 1000! inner loop)
                if len(body_raw) <= 32:
                    can_fold_k4 = (not k_reads_inner and k_tok.val in pinned_map and cur_head_var[0] == k_tok.val)
                    reset_bb_state()
                    lbl_u4_top = gen_label('u4_top')
                    lbl_u4_tail = gen_label('u4_tail')
                    lbl_u4_tcond = gen_label('u4_tcond')
                    asm.emit(b'\x48\x83\xf8\x04', 'cmp rax, 4')
                    asm.j_cond(0x8C, lbl_u4_tcond, 'jl')
                    while ((asm.code_offset + len(asm.code)) & 15) != 0:
                        asm.emit(b'\x90', 'nop ; align16')
                    asm.label(lbl_u4_top)
                    reset_bb_state()
                    if can_fold_k4 and stride_info is not None:
                        core_b, p_nm, st_b = stride_info
                        spcdd_m = None if safe else _match_carry_udivmod_core(core_b, p_nm)
                        if spcdd_m is not None:
                            mult_t, c_nm, v_nm, d_v, tz_s, ssh_s, mpre_s = spcdd_m
                            v_live_after = any(tokens[ti].type == 'IDENT' and tokens[ti].val == v_nm for ti in range(pos_end, len(tokens)))
                            if v_live_after:
                                spcdd_m = None
                        if spcdd_m is not None:
                            mult_t, c_nm, v_nm, d_v, tz_s, ssh_s, mpre_s = spcdd_m
                            ensure_symbol(v_nm, 'INT')
                            crname, crnum = pinned_map[c_nm]
                            prname, prnum = pinned_map[p_nm]
                            krname, krnum = pinned_map[k_tok.val]
                            crex = 0x49 if crnum >= 8 else 0x48
                            # Pre-loop guard: carry < d_v (0 cost inside loop; 100% exact fallback to u4_tail)
                            if rbx_const_state[0] != ('up', mpre_s):
                                asm.emit(b'\x48\xbb' + struct.pack('<Q', mpre_s), f'mov rbx, 0x{mpre_s:x} ; SPCDD umagic')
                                rbx_const_state[0] = ('up', mpre_s)
                            # Re-check carry < d_v at loop entry? Wait: we are ALREADY inside lbl_u4_top!
                            # Guard at top of u4_top: cmp r_carry, d_v; jae lbl_bail_0
                            lbl_bails = [gen_label(f'spcdd_bail_{ui}') for ui in range(4)]
                            asm.emit(bytes([crex, 0x81, 0xF8 | (crnum & 7)]) + struct.pack('<i', d_v), f'cmp {crname}, {d_v} ; SPCDD entry guard')
                            asm.j_cond(0x83, lbl_bails[0], 'jae')
                            arex = 0x4C if crnum >= 8 else 0x48
                            mcrex = 0x49 if crnum >= 8 else 0x48
                            for u_i in range(4):
                                disp_u = u_i * st_b
                                emit_load_qword_reg_disp(prname, prnum, disp_u)
                                if mult_t.type == 'IDENT':
                                    mrname, mrnum = pinned_map[mult_t.val]
                                    mrex = 0x49 if mrnum >= 8 else 0x48
                                    asm.emit(bytes([mrex, 0x0F, 0xAF, 0xC0 | (mrnum & 7)]), f'imul rax, {mrname}')
                                else:
                                    emit_binary_op(Token('*', '*', 0, 0), mult_t)
                                asm.emit(b'\x48\x89\xc1', 'mov rcx, rax ; a_u')
                                asm.emit(bytes([0x48, 0xc1, 0xe8, tz_s]), f'shr rax, {tz_s}')
                                asm.emit(b'\x48\xf7\xe3', 'mul rbx ; SPCDD parallel udiv')
                                if ssh_s > 0:
                                    asm.emit(bytes([0x48, 0xc1, 0xea, ssh_s]), f'shr rdx, {ssh_s}')
                                asm.emit(b'\x48\x81\xfa' + struct.pack('<i', d_v - 1), f'cmp rdx, {d_v - 1}')
                                asm.j_cond(0x83, lbl_bails[u_i], 'jae')
                                asm.emit(b'\x4c\x69\xda' + struct.pack('<i', d_v), f'imul r11, rdx, {d_v}')
                                asm.emit(b'\x4c\x29\xd9', 'sub rcx, r11 ; r_u')
                                asm.emit(b'\x48\x8d\x81' + struct.pack('<i', -d_v), f'lea rax, [rcx - {d_v}]')
                                asm.emit(bytes([arex, 0x01, 0xC1 | ((crnum & 7) << 3)]), f'add rcx, {crname} ; s_u')
                                asm.emit(bytes([arex, 0x01, 0xC0 | ((crnum & 7) << 3)]), f'add rax, {crname} ; T + carry (CF)')
                                asm.emit(b'\x48\x83\xd2\x00', 'adc rdx, 0 ; 2-cyc carry')
                                asm.emit(b'\x48\x0f\x42\xc8', 'cmovc rcx, rax ; rem_u')
                                asm.emit(bytes([mcrex, 0x89, 0xD0 | (crnum & 7)]), f'mov {crname}, rdx')
                                emit_store_reg_qword_reg_disp(1, prname, prnum, disp_u)
                            _emit_add_pinned_imm(p_nm, 4 * st_b)
                            krex = 0x49 if krnum >= 8 else 0x48
                            asm.emit(bytes([krex, 0x83, 0xE8 | (krnum & 7), 4]), f'sub {krname}, 4 ; folded k-=4')
                            emit_mov_from_pinned('rax', krnum, f'; {k_tok.val}')
                            asm.emit(b'\x48\x83\xf8\x04', 'cmp rax, 4')
                            asm.j_cond(0x8D, lbl_u4_top, 'jge')
                            asm.jmp(lbl_u4_tcond)
                            for u_i in range(4):
                                asm.label(lbl_bails[u_i])
                                if u_i > 0:
                                    _emit_add_pinned_imm(p_nm, u_i * st_b)
                                    asm.emit(bytes([krex, 0x83, 0xE8 | (krnum & 7), u_i]), f'sub {krname}, {u_i} ; bailout')
                                emit_mov_from_pinned('rax', krnum, f'; {k_tok.val}')
                                asm.jmp(lbl_u4_tail)
                            opt_stats['divmod_fused'] += 4
                            opt_stats['spcdd'] = opt_stats.get('spcdd', 0) + 1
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
                        for u_i in range(4):
                            divmod_cache[0] = None
                            pending_div[0] = None
                            emit_inline_sequence(core_b, ptr_disp=(p_nm, u_i * st_b))
                        _emit_add_pinned_imm(p_nm, 4 * st_b)
                        krname, krnum = pinned_map[k_tok.val]
                        krex = 0x49 if krnum >= 8 else 0x48
                        asm.emit(bytes([krex, 0x83, 0xE8 | (krnum & 7), 4]), f'sub {krname}, 4 ; folded k-=4')
                        emit_mov_from_pinned('rax', krnum, f'; {k_tok.val}')
                    elif can_fold_k4:
                        emit_inline_sequence(inner_body * 4)
                        krname, krnum = pinned_map[k_tok.val]
                        krex = 0x49 if krnum >= 8 else 0x48
                        asm.emit(bytes([krex, 0x83, 0xE8 | (krnum & 7), 4]), f'sub {krname}, 4 ; folded k-=4')
                        emit_mov_from_pinned('rax', krnum, f'; {k_tok.val}')
                    else:
                        emit_inline_sequence(body_raw * 4)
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

                # 4x count-up loop unrolling for register-pinned loops (`i | @ [ < N : ... | i | + 1 > i ]`)
                if (cmp_op == '<' and rhs_tok.type == 'INT' and rhs_tok.val >= 4
                        and rhs_tok.val <= 0x7FFFFFFB
                        and not any(t.type in ('@', '?', '->', '::', '$$', '$', '!$', '!!') for t in body_raw)
                        and len(body_raw) <= 128 and prev_expr_ident is not None
                        and prev_expr_ident in pinned_map):
                    k_name = prev_expr_ident
                    # Trim trailing NEWLINEs from body_raw to match trailing `k | + 1 > k`
                    b_trim = list(body_raw)
                    while b_trim and b_trim[-1].type == 'NEWLINE':
                        b_trim.pop()
                    inner_up = None
                    if (len(b_trim) >= 6 and b_trim[-6].type == 'IDENT' and b_trim[-6].val == k_name
                            and b_trim[-5].type == '|' and b_trim[-4].type == '+'
                            and b_trim[-3].type == 'INT' and b_trim[-3].val == 1
                            and b_trim[-2].type == '>' and b_trim[-1].type == 'IDENT'
                            and b_trim[-1].val == k_name):
                        inner_up = b_trim[:-6]
                        if inner_up and inner_up[-1].type != 'NEWLINE':
                            inner_up = inner_up + [Token('NEWLINE', '\n', 0, 0)]
                    if inner_up and not any(t.type == 'IDENT' and t.val == k_name for t in inner_up):
                        limit_n = rhs_tok.val
                        krname, krnum = pinned_map[k_name]
                        krex = 0x49 if krnum >= 8 else 0x48
                        lbl_cu_top = gen_label('u4up_top')
                        lbl_cu_tail = gen_label('u4up_tail')
                        lbl_cu_tcond = gen_label('u4up_tcond')
                        # Guard: if k >= N - 3 jump to tail check
                        asm.emit(bytes([krex, 0x81, 0xF8 | (krnum & 7)]) + struct.pack('<i', limit_n - 3),
                                 f'cmp {krname}, {limit_n - 3}')
                        asm.j_cond(0x8D, lbl_cu_tcond, 'jge')
                        asm.align(32)
                        asm.label(lbl_cu_top)
                        reset_bb_state()
                        emit_inline_sequence(inner_up * 4)
                        asm.emit(bytes([krex, 0x83, 0xC0 | (krnum & 7), 4]), f'add {krname}, 4 ; unroll4x')
                        asm.emit(bytes([krex, 0x81, 0xF8 | (krnum & 7)]) + struct.pack('<i', limit_n - 3),
                                 f'cmp {krname}, {limit_n - 3}')
                        asm.j_cond(0x8C, lbl_cu_top, 'jl')
                        asm.jmp(lbl_cu_tcond)
                        asm.label(lbl_cu_tail)
                        reset_bb_state()
                        emit_inline_sequence(inner_up)
                        asm.emit(bytes([krex, 0xFF, 0xC0 | (krnum & 7)]), f'inc {krname}')
                        asm.label(lbl_cu_tcond)
                        reset_bb_state()
                        asm.emit(bytes([krex, 0x81, 0xF8 | (krnum & 7)]) + struct.pack('<i', limit_n),
                                 f'cmp {krname}, {limit_n}')
                        asm.j_cond(0x8C, lbl_cu_tail, 'jl')
                        emit_mov_from_pinned('rax', krnum, f'; {k_name}')
                        reset_bb_state()
                        opt_stats['unroll_4x'] += 1
                        while pos < pos_end:
                            consume()
                        return

        # Outer-Loop LICM for RBX magic constant + Macro-Fused `dec r_v; jg` Countdown Footer!
        # Scan matching ']' of this loop to check RBX invariance and trailing `v - 1 > v`.
        scan_l = pos
        ldep = 0
        rbx_clobbered = False
        umagic_divs = set()
        depth0_nonws = []  # list of (token_index, Token) at depth 0
        while scan_l < len(tokens):
            lt = tokens[scan_l]
            if lt.type == '[':
                ldep += 1
            elif lt.type == ']':
                if ldep == 0:
                    break
                ldep -= 1
            else:
                if ldep == 0 and lt.type not in ('|', 'NEWLINE'):
                    depth0_nonws.append((scan_l, lt))
                if lt.type in ('?', '->', '::', '**', '+f', '-f', '*f', '/f', '+!', '/', '%'):
                    rbx_clobbered = True
                elif lt.type == 'INT' and not (-0x7FFFFFFF <= lt.val <= 0x7FFFFFFF):
                    rbx_clobbered = True
                elif lt.type in ('<<', '>>') and scan_l + 1 < len(tokens):
                    nxt_s = tokens[scan_l + 1]
                    if nxt_s.type != 'INT' or not (0 <= nxt_s.val <= 63):
                        rbx_clobbered = True
                elif lt.type in ('/+', '%+'):
                    if scan_l + 1 < len(tokens) and tokens[scan_l + 1].type == 'INT':
                        umagic_divs.add(tokens[scan_l + 1].val)
                    else:
                        rbx_clobbered = True
            scan_l += 1

        saved_pinned_rbx = pinned_rbx_loop[0]
        hoisted_m_pre = None
        if opt_level > 0 and not rbx_clobbered and len(umagic_divs) == 1 and pinned_rbx_loop[0] is None:
            d_only = next(iter(umagic_divs))
            if 3 <= d_only <= 0x7FFFFFFF:
                tz_o = (d_only & -d_only).bit_length() - 1
                if tz_o > 0:
                    odd_o = d_only >> tz_o
                    s_o = odd_o.bit_length() - 1
                    mp_o = (1 << (64 + s_o)) // odd_o + 1
                    if mp_o < (1 << 64) and (mp_o * odd_o - (1 << (64 + s_o))) * ((1 << (64 - tz_o)) - 1) < (1 << (64 + s_o)):
                        hoisted_m_pre = mp_o

        # Macro-fused outer countdown loop: `v | @ [ > 0 : ... | v | - 1 > v ]`
        if (
            opt_level > 0
            and cmp_tok.val == '>' and cmp_val_tok.type == 'INT' and cmp_val_tok.val == 0
            and cur_head_var[0] is not None and cur_head_var[0] in pinned_map and cur_head_var[0] in symbols
            and scan_l < len(tokens) and tokens[scan_l].type == ']'
            and len(depth0_nonws) >= 5
            and depth0_nonws[-5][1].type == 'IDENT' and depth0_nonws[-5][1].val == cur_head_var[0]
            and depth0_nonws[-4][1].type == '-'
            and depth0_nonws[-3][1].type == 'INT' and depth0_nonws[-3][1].val == 1
            and depth0_nonws[-2][1].type == '>'
            and depth0_nonws[-1][1].type == 'IDENT' and depth0_nonws[-1][1].val == cur_head_var[0]
            and depth0_nonws[-5][0] > pos
            and tokens[depth0_nonws[-5][0] - 1].type in ('|', 'NEWLINE', ':', ']')
        ):
            lv_name = cur_head_var[0]
            lrname, lrnum = pinned_map[lv_name]
            lr3 = lrnum & 7
            tail_start_idx = depth0_nonws[-5][0]
            close_idx = scan_l
            lbl_mc_body = gen_label('loop_mc_body')
            lbl_mc_exit = gen_label('loop_mc_exit')

            # Check for Loop-Level Array-to-Register Promotion (XMM-SROA):
            # Pattern inside outer loop (before trailing `lv - 1 > lv`):
            #   [optional `INT > init_var`]  `base_var > p_var`  `INT(K) > k_var`  `k_var @ [ > 0 : <stride_8_body> | k_var - 1 > k_var ]`
            # Promotes `[r_base + 0 .. 8*(K-1)]` into `xmm2 .. xmm(1+K)` across ALL outer iterations (0 L1D loads/stores)!
            outer_prefix = [tk for idx_o, tk in depth0_nonws[:-5]]
            # Also collect the full flat token slice from `pos` to `tail_start_idx` (excluding '|' and 'NEWLINE')
            raw_slice = [tokens[si] for si in range(pos, tail_start_idx) if tokens[si].type not in ('|', 'NEWLINE')]
            sroa_plan = None
            if not safe:
                # Match optional leading `INT(c0) '>' IDENT(c_var)`
                off_s = 0
                init_assign = None
                if (
                    len(raw_slice) >= 12
                    and raw_slice[0].type == 'INT' and raw_slice[1].type == '>' and raw_slice[2].type == 'IDENT'
                ):
                    init_assign = (raw_slice[0], raw_slice[2])
                    off_s = 3
                if (
                    len(raw_slice) >= off_s + 13
                    and raw_slice[off_s].type == 'IDENT' and raw_slice[off_s + 1].type == '>' and raw_slice[off_s + 2].type == 'IDENT'
                    and raw_slice[off_s + 3].type == 'INT' and 1 <= raw_slice[off_s + 3].val <= 9
                    and raw_slice[off_s + 4].type == '>' and raw_slice[off_s + 5].type == 'IDENT'
                    and raw_slice[off_s + 6].type == 'IDENT' and raw_slice[off_s + 6].val == raw_slice[off_s + 5].val
                    and raw_slice[off_s + 7].type == '@' and raw_slice[off_s + 8].type == '['
                    and raw_slice[off_s + 9].type == '>' and raw_slice[off_s + 10].type == 'INT' and raw_slice[off_s + 10].val == 0
                    and raw_slice[off_s + 11].type == ':' and raw_slice[-1].type == ']'
                ):
                    base_nm = raw_slice[off_s].val
                    ptr_nm = raw_slice[off_s + 2].val
                    k_trip = raw_slice[off_s + 3].val
                    k_nm = raw_slice[off_s + 5].val
                    in_sl = raw_slice[off_s + 12:-1]
                    in_ok = all(st.type not in ('[', ']', '?', '@', '::', '->', '$$', '$', '!$', '!!') for st in in_sl)
                    if (
                        in_ok and len(in_sl) >= 11
                        and base_nm in pinned_map and base_nm in symbols
                        and ptr_nm in pinned_map
                        and len({lv_name, base_nm, ptr_nm, k_nm}) == 4
                        and (init_assign is None or init_assign[1].val not in (lv_name, base_nm, ptr_nm, k_nm))
                        and in_sl[-5].type == 'IDENT' and in_sl[-5].val == k_nm
                        and in_sl[-4].type == '-' and in_sl[-3].type == 'INT' and in_sl[-3].val == 1
                        and in_sl[-2].type == '>' and in_sl[-1].type == 'IDENT' and in_sl[-1].val == k_nm
                    ):
                        ib2 = in_sl[:-5]
                        if (
                            not any(tk.type == 'IDENT' and tk.val in (k_nm, base_nm, lv_name) for tk in ib2)
                            and ib2[-5].type == 'IDENT' and ib2[-5].val == ptr_nm
                            and ib2[-4].type == '+' and ib2[-3].type == 'INT' and ib2[-3].val == 8
                            and ib2[-2].type == '>' and ib2[-1].type == 'IDENT' and ib2[-1].val == ptr_nm
                        ):
                            core_sroa = ib2[:-5]
                            p_ok = True
                            used_gprs = {0, 2, 3, 4, lrnum}  # rax, rdx, rbx, rsp, outer counter
                            if init_assign is not None:
                                iv_nm = init_assign[1].val
                                if iv_nm in pinned_map:
                                    used_gprs.add(pinned_map[iv_nm][1])
                                else:
                                    used_gprs.add(5)  # rbp needed for stack access
                            for cj, ctk in enumerate(core_sroa):
                                if ctk.type == 'IDENT':
                                    if ctk.val == ptr_nm:
                                        is_l8 = (
                                            cj + 1 < len(core_sroa) and core_sroa[cj + 1].type == '[8'
                                            and (cj == 0 or core_sroa[cj - 1].type not in (BINARY_OPS | MEM_WRITE_OPS | {'>', '->'}))
                                        )
                                        is_s8 = (cj > 0 and core_sroa[cj - 1].type == ']8')
                                        if not (is_l8 or is_s8):
                                            p_ok = False
                                            break
                                    elif ctk.val in pinned_map:
                                        used_gprs.add(pinned_map[ctk.val][1])
                                    else:
                                        used_gprs.add(5)  # rbp needed for stack access
                                elif ctk.type in ('/', '%'):
                                    used_gprs.update({1, 11})  # signed magic div uses rcx & r11
                                elif ctk.type in ('<<', '>>') and cj + 1 < len(core_sroa) and core_sroa[cj + 1].type != 'INT':
                                    used_gprs.add(1)  # variable shift uses cl
                                elif ctk.type in MEM_READ_OPS or ctk.type in MEM_WRITE_OPS:
                                    if ctk.type == '[8' and cj > 0 and core_sroa[cj - 1].type == 'IDENT' and core_sroa[cj - 1].val == ptr_nm:
                                        continue
                                    if ctk.type == ']8' and cj + 1 < len(core_sroa) and core_sroa[cj + 1].type == 'IDENT' and core_sroa[cj + 1].val == ptr_nm:
                                        continue
                                    p_ok = False
                                    break
                            # Candidate borrowable integer GPRs (excluding rbp=5 unless needed, put rbp last)
                            cand_gprs = [g for g in (1, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15, 5) if g not in used_gprs]
                            if p_ok and len(cand_gprs) >= k_trip:
                                sroa_plan = (init_assign, base_nm, ptr_nm, k_trip, k_nm, core_sroa, cand_gprs[:k_trip])

            t_rex = 0x4D if lrnum >= 8 else 0x48
            asm.emit(bytes([t_rex, 0x85, 0xC0 | (lr3 << 3) | lr3]), f'test {lrname}, {lrname}')
            asm.j_cond(0x8E, lbl_mc_exit, 'jle')
            if hoisted_m_pre is not None:
                asm.emit(b'\x48\xbb' + struct.pack('<Q', hoisted_m_pre), f'mov rbx, 0x{hoisted_m_pre:x} ; LICM hoisted umagic')
                pinned_rbx_loop[0] = ('up', hoisted_m_pre)

            if sroa_plan is not None:
                init_asg, base_nm, ptr_nm, k_trip, k_nm, core_sroa, limb_gprs = sroa_plan
                ensure_symbol(ptr_nm, 'INT')
                ensure_symbol(k_nm, 'INT')
                if init_asg is not None:
                    ensure_symbol(init_asg[1].val, 'INT')
                brname, brnum = pinned_map[base_nm]
                # 1. Copy base_addr into rdx BEFORE saving/overwriting borrowed GPRs
                emit_mov_from_pinned('rdx', brnum, f'; SROA base {base_nm}')
                # 2. Save all borrowed GPRs onto stack
                for g in limb_gprs:
                    if g >= 8:
                        asm.emit(bytes([0x41, 0x50 + (g - 8)]), f'push {_GPR_NAMES[g]} ; SROA save')
                    else:
                        asm.emit(bytes([0x50 + g]), f'push {_GPR_NAMES[g]} ; SROA save')
                # 3. Preload limbs[0..k_trip-1] from [rdx + 8*u] directly into limb_gprs[u]!
                for u_i, g in enumerate(limb_gprs):
                    grex = 0x4C if g >= 8 else 0x48
                    disp_u = u_i * 8
                    if disp_u == 0:
                        asm.emit(bytes([grex, 0x8B, ((g & 7) << 3) | 2]), f'mov {_GPR_NAMES[g]}, [rdx]')
                    else:
                        asm.emit(bytes([grex, 0x8B, 0x40 | ((g & 7) << 3) | 2, disp_u]), f'mov {_GPR_NAMES[g]}, [rdx + {disp_u}]')
                # 4. Run 100% register-resident outer loop (ZERO memory loads/stores!)
                spcdd_sroa = _match_carry_udivmod_core(core_sroa, ptr_nm)
                if spcdd_sroa is not None:
                    mult_t, c_nm, v_nm, d_v, tz_s, ssh_s, mpre_s = spcdd_sroa
                    v_live_after = any(tokens[ti].type == 'IDENT' and tokens[ti].val == v_nm for ti in range(close_idx + 1, len(tokens)))
                    if (
                        v_live_after
                        or mult_t.type != 'INT' or not (1 <= mult_t.val <= d_v - 1)
                        or init_asg is None or init_asg[1].val != c_nm
                        or not (0 <= init_asg[0].val < d_v)
                    ):
                        spcdd_sroa = None

                if spcdd_sroa is not None:
                    mult_t, c_nm, v_nm, d_v, tz_s, ssh_s, mpre_s = spcdd_sroa
                    ensure_symbol(v_nm, 'INT')
                    crname, crnum = pinned_map[c_nm]
                    c_init_v = init_asg[0].val
                    mv = mult_t.val
                    if pinned_rbx_loop[0] != ('up', mpre_s):
                        asm.emit(b'\x48\xbb' + struct.pack('<Q', mpre_s), f'mov rbx, 0x{mpre_s:x} ; SROA umagic')

                    def _emit_mul_gpr_const(g, m_val):
                        g3 = g & 7
                        if m_val == 1:
                            return
                        if m_val in (2, 3, 5, 9):
                            sc = {2: 0, 3: 1, 5: 2, 9: 3}[m_val]
                            lrex = 0x4F if g >= 8 else 0x48
                            sib = (sc << 6) | (g3 << 3) | g3
                            if g3 == 5:
                                asm.emit(bytes([lrex, 0x8D, 0x44 | (g3 << 3), sib, 0x00]), f'lea {_GPR_NAMES[g]}, [{_GPR_NAMES[g]} + {_GPR_NAMES[g]}*{1<<sc}]')
                            else:
                                asm.emit(bytes([lrex, 0x8D, 0x04 | (g3 << 3), sib]), f'lea {_GPR_NAMES[g]}, [{_GPR_NAMES[g]} + {_GPR_NAMES[g]}*{1<<sc}]')
                        elif m_val in (4, 8, 16, 32, 64):
                            sh = {4: 2, 8: 3, 16: 4, 32: 5, 64: 6}[m_val]
                            srex = 0x49 if g >= 8 else 0x48
                            asm.emit(bytes([srex, 0xC1, 0xE0 | g3, sh]), f'shl {_GPR_NAMES[g]}, {sh}')
                        else:
                            irex = 0x4D if g >= 8 else 0x48
                            asm.emit(bytes([irex, 0x69, 0xC0 | (g3 << 3) | g3]) + struct.pack('<i', m_val), f'imul {_GPR_NAMES[g]}, {_GPR_NAMES[g]}, {m_val}')

                    def _emit_limb_pass(m_val, init_c):
                        if init_c != 0:
                            asm.emit(b'\xba' + struct.pack('<I', init_c), f'mov edx, {init_c}')
                        for u_i, g in enumerate(limb_gprs):
                            g3 = g & 7
                            _emit_mul_gpr_const(g, m_val)
                            if not (u_i == 0 and init_c == 0):
                                asm.emit(bytes([0x49 if g >= 8 else 0x48, 0x01, 0xD0 | g3]), f'add {_GPR_NAMES[g]}, rdx')
                            asm.emit(bytes([0x4C if g >= 8 else 0x48, 0x89, 0xC0 | (g3 << 3)]), f'mov rax, {_GPR_NAMES[g]}')
                            asm.emit(bytes([0x48, 0xC1, 0xE8, tz_s]), f'shr rax, {tz_s}')
                            asm.emit(b'\x48\xF7\xE3', 'mul rbx ; SROA-carry')
                            if ssh_s > 0:
                                asm.emit(bytes([0x48, 0xC1, 0xEA, ssh_s]), f'shr rdx, {ssh_s}')
                            asm.emit(b'\x48\x69\xC2' + struct.pack('<i', d_v), f'imul rax, rdx, {d_v}')
                            asm.emit(bytes([0x49 if g >= 8 else 0x48, 0x29, 0xC0 | g3]), f'sub {_GPR_NAMES[g]}, rax')

                    # Outer-Loop Radix-Power Batching:
                    # Fuse `r` outer scaling iterations of `* M (mod B^K)` into `* (M^r) (mod B^K)`
                    # whenever M^r <= 2^31-1 and B * M^r < 2^63 (100% mathematically exact!).
                    batch_r = 1
                    batch_m = mv
                    if c_init_v == 0 and mv >= 2:
                        while batch_r < 127:
                            nxt_m = batch_m * mv
                            if nxt_m <= 0x7FFFFFFF and d_v * nxt_m < (1 << 63):
                                batch_r += 1
                                batch_m = nxt_m
                            else:
                                break

                    d_rex = 0x49 if lrnum >= 8 else 0x48
                    mcrex_c = 0x49 if crnum >= 8 else 0x48
                    carry_live_after = any(tokens[ti].type == 'IDENT' and tokens[ti].val == c_nm for ti in range(close_idx + 1, len(tokens)))

                    if batch_r >= 2:
                        lbl_batch = gen_label('sroa_batch')
                        lbl_tail_chk = gen_label('sroa_tchk')
                        lbl_sroa_done = gen_label('sroa_done')
                        # Guard: all preloaded limbs < d_v (once before outer loop)
                        for g in limb_gprs:
                            crex_g = 0x49 if g >= 8 else 0x48
                            asm.emit(bytes([crex_g, 0x81, 0xF8 | (g & 7)]) + struct.pack('<i', d_v), f'cmp {_GPR_NAMES[g]}, {d_v}')
                            asm.j_cond(0x83, lbl_tail_chk, 'jae')
                        # If carry is live after loop, stop batching at e > batch_r so 1x tail computes exact final carry
                        asm.emit(bytes([d_rex, 0x83, 0xF8 | lr3, batch_r]), f'cmp {lrname}, {batch_r}')
                        asm.j_cond(0x8E if carry_live_after else 0x8C, lbl_tail_chk, 'jle' if carry_live_after else 'jl')
                        while ((asm.code_offset + len(asm.code)) & 15) != 0:
                            asm.emit(b'\x90', 'nop ; align16')
                        asm.label(lbl_batch)
                        reset_bb_state()
                        _emit_limb_pass(batch_m, 0)
                        asm.emit(bytes([d_rex, 0x83, 0xE8 | lr3, batch_r]), f'sub {lrname}, {batch_r} ; radix-power batch')
                        asm.emit(bytes([d_rex, 0x83, 0xF8 | lr3, batch_r]), f'cmp {lrname}, {batch_r}')
                        asm.j_cond(0x8F if carry_live_after else 0x8D, lbl_batch, 'jg' if carry_live_after else 'jge')
                        asm.label(lbl_tail_chk)
                        asm.emit(bytes([0x4D if lrnum >= 8 else 0x48, 0x85, 0xC0 | (lr3 << 3) | lr3]), f'test {lrname}, {lrname}')
                        asm.j_cond(0x8E, lbl_sroa_done, 'jle')
                        while ((asm.code_offset + len(asm.code)) & 15) != 0:
                            asm.emit(b'\x90', 'nop ; align16')
                        asm.label(lbl_mc_body)
                        reset_bb_state()
                        _emit_limb_pass(mv, c_init_v)
                        asm.emit(bytes([d_rex, 0xFF, 0xC8 | lr3]), f'dec {lrname} ; 1x tail')
                        asm.j_cond(0x8F, lbl_mc_body, 'jg')
                        asm.label(lbl_sroa_done)
                        asm.emit(bytes([mcrex_c, 0x89, 0xD0 | (crnum & 7)]), f'mov {crname}, rdx ; final {c_nm}')
                        opt_stats['radix_batch'] = opt_stats.get('radix_batch', 0) + 1
                    else:
                        while ((asm.code_offset + len(asm.code)) & 15) != 0:
                            asm.emit(b'\x90', 'nop ; align16')
                        asm.label(lbl_mc_body)
                        reset_bb_state()
                        _emit_limb_pass(mv, c_init_v)
                        asm.emit(bytes([d_rex, 0xFF, 0xC8 | lr3]), f'dec {lrname} ; macro-fused countdown')
                        asm.j_cond(0x8F, lbl_mc_body, 'jg')
                        asm.emit(bytes([mcrex_c, 0x89, 0xD0 | (crnum & 7)]), f'mov {crname}, rdx ; final {c_nm}')
                    opt_stats['divmod_fused'] += k_trip
                    while pos <= close_idx:
                        consume()
                else:
                    asm.label(lbl_mc_body)
                    reset_bb_state()
                    if init_asg is not None:
                        c_tok, cv_tok = init_asg
                        if c_tok.val == 0 and cv_tok.val in pinned_map:
                            crname, crnum = pinned_map[cv_tok.val]
                            if crnum >= 8:
                                cext = crnum - 8
                                asm.emit(bytes([0x45, 0x31, 0xC0 | (cext << 3) | cext]), f'xor {crname}d, {crname}d ; SROA init {cv_tok.val}')
                            else:
                                asm.emit(bytes([0x31, 0xC0 | (crnum << 3) | crnum]), f'xor e{crname}, e{crname} ; SROA init {cv_tok.val}')
                        else:
                            emit_load_head(c_tok)
                            store_symbol(cv_tok, 'INT')
                    for u_i, g in enumerate(limb_gprs):
                        divmod_cache[0] = None
                        pending_div[0] = None
                        cur_head_var[0] = None
                        cur_head_const[0] = None
                        emit_inline_sequence(core_sroa, sroa_gpr=(ptr_nm, g))
                    while pos <= close_idx:
                        consume()
                    d_rex = 0x49 if lrnum >= 8 else 0x48
                    asm.emit(bytes([d_rex, 0xFF, 0xC8 | lr3]), f'dec {lrname} ; macro-fused countdown')
                    asm.j_cond(0x8F, lbl_mc_body, 'jg')
                # 5. Reload base_addr into rdx (from brnum, or from stack if brnum was borrowed!)
                if brnum in limb_gprs:
                    b_idx = limb_gprs.index(brnum)
                    stk_disp = 8 * (len(limb_gprs) - 1 - b_idx)
                    asm.emit(bytes([0x48, 0x8B, 0x54, 0x24, stk_disp]), f'mov rdx, [rsp + {stk_disp}] ; saved {base_nm}')
                else:
                    emit_mov_from_pinned('rdx', brnum, f'; {base_nm}')
                # 6. Write back all limb_gprs[u] to [rdx + 8*u] ONCE!
                for u_i, g in enumerate(limb_gprs):
                    grex = 0x4C if g >= 8 else 0x48
                    disp_u = u_i * 8
                    if disp_u == 0:
                        asm.emit(bytes([grex, 0x89, ((g & 7) << 3) | 2]), f'mov [rdx], {_GPR_NAMES[g]}')
                    else:
                        asm.emit(bytes([grex, 0x89, 0x40 | ((g & 7) << 3) | 2, disp_u]), f'mov [rdx + {disp_u}], {_GPR_NAMES[g]}')
                # 7. Restore all borrowed GPRs in reverse order
                for g in reversed(limb_gprs):
                    if g >= 8:
                        asm.emit(bytes([0x41, 0x58 + (g - 8)]), f'pop {_GPR_NAMES[g]} ; SROA restore')
                    else:
                        asm.emit(bytes([0x58 + g]), f'pop {_GPR_NAMES[g]} ; SROA restore')
                # 8. Restore exact post-loop ptr_nm = base_nm + 8*k_trip and k_nm = 0
                prname, prnum = pinned_map[ptr_nm]
                mrex = 0x48 | (4 if brnum >= 8 else 0) | (1 if prnum >= 8 else 0)
                if brnum != prnum:
                    asm.emit(bytes([mrex, 0x89, 0xC0 | ((brnum & 7) << 3) | (prnum & 7)]), f'mov {prname}, {brname}')
                prex = 0x49 if prnum >= 8 else 0x48
                asm.emit(bytes([prex, 0x83, 0xC0 | (prnum & 7), k_trip * 8]), f'add {prname}, {k_trip * 8}')
                asm.emit(b'\x31\xc0', 'xor eax, eax')
                store_symbol(Token('IDENT', k_nm, cmp_tok.line, cmp_tok.col), 'INT')
                asm.label(lbl_mc_exit)
                pinned_rbx_loop[0] = saved_pinned_rbx
                reset_bb_state()
                emit_mov_from_pinned('rax', lrnum, f'; {lv_name}')
                cur_head_var[0] = lv_name
                stream_type = 'INT'
                opt_stats['sroa_gpr'] = opt_stats.get('sroa_gpr', 0) + 1
                opt_stats['full_unroll'] += 1
                return

            while ((asm.code_offset + len(asm.code)) & 15) != 0:
                asm.emit(b'\x90', 'nop ; align16')
            asm.label(lbl_mc_body)
            reset_bb_state()
            compile_block_body(stop_pos=tail_start_idx)
            while pos <= close_idx:
                consume()
            d_rex = 0x49 if lrnum >= 8 else 0x48
            asm.emit(bytes([d_rex, 0xFF, 0xC8 | lr3]), f'dec {lrname} ; macro-fused countdown')
            asm.j_cond(0x8F, lbl_mc_body, 'jg')
            asm.label(lbl_mc_exit)
            pinned_rbx_loop[0] = saved_pinned_rbx
            reset_bb_state()
            emit_mov_from_pinned('rax', lrnum, f'; {lv_name}')
            cur_head_var[0] = lv_name
            stream_type = 'INT'
            opt_stats['inverted_loops'] += 1
            return

        if hoisted_m_pre is not None:
            asm.emit(b'\x48\xbb' + struct.pack('<Q', hoisted_m_pre), f'mov rbx, 0x{hoisted_m_pre:x} ; LICM hoisted umagic')
            pinned_rbx_loop[0] = ('up', hoisted_m_pre)

        reset_bb_state()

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
        pinned_rbx_loop[0] = saved_pinned_rbx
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
            # Folded 1-instruction `[r_pinned + disp]` load at top-level: `base | + disp | [1/[2/[4/[8`
            folded_top = False
            if not safe and opt_level > 0 and t.type == 'IDENT' and t.val in pinned_map:
                la_d = 1
                while peek(la_d) and peek(la_d).type == '|':
                    la_d += 1
                if peek(la_d) and peek(la_d).type in ('+', '-'):
                    sign_t = peek(la_d).type
                    la_d += 1
                    if peek(la_d) and peek(la_d).type == 'INT':
                        disp_v = peek(la_d).val if sign_t == '+' else -peek(la_d).val
                        la_d += 1
                        while peek(la_d) and peek(la_d).type == '|':
                            la_d += 1
                        if peek(la_d) and peek(la_d).type in ('[1', '[2', '[4', '[8') and -0x7FFFFFFF <= disp_v <= 0x7FFFFFFF:
                            mem_op = peek(la_d).type
                            lookup_symbol(t)
                            rname, rnum = pinned_map[t.val]
                            emit_load_mem_reg_disp(mem_op, rname, rnum, disp_v)
                            for _ in range(la_d + 1):
                                consume()
                            stream_type = 'INT'
                            last_string_literal = None
                            cur_head_var[0] = None
                            cur_head_const[0] = None
                            pending_div[0] = None
                            opt_stats['base_disp'] = opt_stats.get('base_disp', 0) + 1
                            folded_top = True
            if not folded_top:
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

    # Emit Win64/POSIX thread-safe trampolines for any `&sub` passed to sys_clone (56)
    for tsub in sorted(threaded_subs):
        asm.label(f'thr_{tsub}')
        asm.emit(b'\x53\x55\x56\x57\x41\x54\x41\x55\x41\x56\x41\x57', 'push callee-saved regs')
        asm.emit(b'\x48\x89\xe5\x48\x81\xec\x00\x04\x00\x00', 'mov rbp, rsp; sub rsp, 1024 ; private thread stack')
        asm.emit(b'\x48\x89\xc8', 'mov rax, rcx ; Win64 lpParam -> Axil ACC')
        asm.call(f'sub_{tsub}')
        asm.emit(b'\x48\x89\xec', 'mov rsp, rbp')
        asm.emit(b'\x41\x5f\x41\x5e\x41\x5d\x41\x5c\x5f\x5e\x5d\x5b', 'pop callee-saved regs')
        asm.emit(b'\x31\xc0\xc3', 'xor eax, eax; ret ; thread exit 0')

    # Patch dynamic stack frame size (supports >128 variables + 64B scratch for DLL/.so arg binding)
    frame_size = max(1024, ((len(symbols) * 8 + 64 + 63) // 64) * 64)
    struct.pack_into('<I', asm.code, stack_sub_patch_pos, frame_size)

    if android_x86_64_so:
        from targets import build_android_elf64_so, jni_mangle_name
        export_label_names = {}
        for sname in sorted(defined_subs):
            elbl = f'so_exp_{sname}'
            export_label_names[sname] = elbl
            asm.label(elbl)
            # Save SysV AMD64 callee-saved GPRs (6 pushes = 48B; + 8B retaddr = 56B)
            asm.emit(b'\x53\x55\x41\x54\x41\x55\x41\x56\x41\x57', 'push rbx,rbp,r12..r15')
            asm.emit(b'\x48\x89\xe5', 'mov rbp, rsp')
            asm.emit(b'\x48\x81\xec' + struct.pack('<I', frame_size), f'sub rsp, {frame_size}')
            params = dll_param_map.get(sname)
            ptypes_sig = dll_sig_map.get(sname, ([], 'i64'))[0]
            if params:
                # Save SysV integer args rdi, rsi, rdx, rcx, r8, r9 to [rsp..rsp+40]
                asm.emit(b'\x48\x89\x3c\x24', 'mov [rsp], rdi')
                asm.emit(b'\x48\x89\x74\x24\x08', 'mov [rsp+8], rsi')
                asm.emit(b'\x48\x89\x54\x24\x10', 'mov [rsp+16], rdx')
                asm.emit(b'\x48\x89\x4c\x24\x18', 'mov [rsp+24], rcx')
                asm.emit(b'\x4c\x89\x44\x24\x20', 'mov [rsp+32], r8')
                asm.emit(b'\x4c\x89\x4c\x24\x28', 'mov [rsp+40], r9')
                int_i = 0
                fp_i = 0
                for pidx, pname in enumerate(params):
                    ptype = ptypes_sig[pidx] if pidx < len(ptypes_sig) else 'i64'
                    if ptype == 'f64' and fp_i < 8:
                        # movq rax, xmm<fp_i> (66 48 0F 7E C0 | (fp_i << 3))
                        asm.emit(bytes([0x66, 0x48, 0x0F, 0x7E, 0xC0 | (fp_i << 3)]), f'movq rax, xmm{fp_i} ; f64 param {pname}')
                        fp_i += 1
                    elif int_i < 6:
                        asm.emit(b'\x48\x8b\x44\x24' + struct.pack('<B', int_i * 8), f'mov rax, [rsp+{int_i*8}] ; sysv_arg{int_i}')
                        int_i += 1
                    else:
                        c_off = 0x38 + (int_i - 6) * 8
                        asm.emit(b'\x48\x8b\x45' + struct.pack('<B', c_off), f'mov rax, [rbp+0x{c_off:x}] ; sysv_arg{int_i}')
                        int_i += 1
                    if pname in pinned_map:
                        rname, rnum = pinned_map[pname]
                        rex = 0x49 if rnum >= 8 else 0x48
                        asm.emit(bytes([rex, 0x89, 0xC0 | (rnum & 7)]), f'mov {rname}, rax ; param {pname}')
                    elif pname in symbols:
                        stk_off = symbols[pname][0]
                        emit_rbp_mem(0x48, 0x89, 0, stk_off, f'mov [rbp - {stk_off}], rax ; param {pname}')
                asm.emit(b'\x48\x8b\x04\x24', 'mov rax, [rsp] ; arg0 -> ACC')
            else:
                asm.emit(b'\x48\x89\xf8', 'mov rax, rdi ; arg0 -> ACC')
            asm.call(f'sub_{sname}')
            if dll_sig_map.get(sname, ([], 'i64'))[1] == 'f64':
                asm.emit(b'\x66\x48\x0f\x6e\xc0', 'movq xmm0, rax ; SysV f64 return')
            asm.emit(b'\x48\x89\xec', 'mov rsp, rbp')
            asm.emit(b'\x41\x5f\x41\x5e\x41\x5d\x41\x5c\x5d\x5b\xc3', 'pop callee-saved; ret')

            if android_pkg:
                jni_name = jni_mangle_name(android_pkg, sname)
                jlbl = f'jni_exp_{sname}'
                export_label_names[jni_name] = jlbl
                asm.label(jlbl)
                # Raw JNI passthrough when first param is `env` (passes JNIEnv*, jclass/jobject, args... intact!)
                if params and params[0] == 'env':
                    asm.jmp(elbl)
                else:
                    # JNI SysV AMD64 trampoline: skip rdi (JNIEnv*) & rsi (jclass/jobject)
                    # Shift rdx,rcx,r8,r9 -> rdi,rsi,rdx,rcx and load stack args [rsp+8]->r8, [rsp+16]->r9
                    asm.emit(b'\x48\x89\xd7', 'mov rdi, rdx ; jni arg0')
                    asm.emit(b'\x48\x89\xce', 'mov rsi, rcx ; jni arg1')
                    asm.emit(b'\x4c\x89\xc2', 'mov rdx, r8  ; jni arg2')
                    asm.emit(b'\x4c\x89\xc9', 'mov rcx, r9  ; jni arg3')
                    if params and len(params) >= 5:
                        asm.emit(b'\x4c\x8b\x44\x24\x08', 'mov r8, [rsp+8]  ; jni arg4')
                    if params and len(params) >= 6:
                        asm.emit(b'\x4c\x8b\x4c\x24\x10', 'mov r9, [rsp+16] ; jni arg5')
                    asm.jmp(elbl)

        code_bytes = asm.resolve(code_offset + len(asm.code))
        exports_map = {ename: asm.labels[elbl] for ename, elbl in export_label_names.items()}
        so_bytes, text_off = build_android_elf64_so(code_bytes, bytes(rodata), exports_map, arch='x86_64', soname=soname)
        meta = {
            'target': 'android-x86_64-so',
            'abi': 'x86_64',
            'exports': sorted(exports_map.keys()),
            'text_off': text_off,
            'code_bytes': code_bytes,
            'rodata': rodata,
            'asm_log': asm.asm_log,
            'symbols': symbols,
            'analysis': analysis,
            'opt_stats': opt_stats,
        }
        return so_bytes, meta

    if win32_dll:
        from targets import emit_win32_runtime_helpers, get_win32_shim_iat_rvas, build_win32_pe_dll
        # Emit Win64 C ABI export wrappers for every defined subroutine
        export_label_names = {}
        for sname in sorted(defined_subs):
            elbl = f'dll_exp_{sname}'
            export_label_names[sname] = elbl
            asm.label(elbl)
            # Save all Win64 callee-saved GPRs (8 pushes = 64B; + 8B retaddr = 72B)
            asm.emit(b'\x53\x55\x56\x57\x41\x54\x41\x55\x41\x56\x41\x57', 'push rbx,rbp,rsi,rdi,r12..r15')
            asm.emit(b'\x48\x89\xe5', 'mov rbp, rsp')
            asm.emit(b'\x48\x81\xec' + struct.pack('<I', frame_size), f'sub rsp, {frame_size}')
            # Bind Win64 C ABI arguments (rcx, rdx, r8, r9, [rbp+0x68], ...) to Axil params
            params = dll_param_map.get(sname)
            ptypes_sig = dll_sig_map.get(sname, ([], 'i64'))[0]
            if params:
                asm.emit(b'\x48\x89\x0c\x24', 'mov [rsp], rcx')
                asm.emit(b'\x48\x89\x54\x24\x08', 'mov [rsp+8], rdx')
                asm.emit(b'\x4c\x89\x44\x24\x10', 'mov [rsp+16], r8')
                asm.emit(b'\x4c\x89\x4c\x24\x18', 'mov [rsp+24], r9')
                for pidx, pname in enumerate(params):
                    ptype = ptypes_sig[pidx] if pidx < len(ptypes_sig) else 'i64'
                    if ptype == 'f64' and pidx < 4:
                        # Win64 ABI passes f64 arg k (0..3) in xmm<k>
                        asm.emit(bytes([0x66, 0x48, 0x0F, 0x7E, 0xC0 | (pidx << 3)]), f'movq rax, xmm{pidx} ; win64 f64 {pname}')
                    elif pidx < 4:
                        asm.emit(b'\x48\x8b\x44\x24' + struct.pack('<B', pidx * 8), f'mov rax, [rsp+{pidx*8}] ; c_arg{pidx}')
                    else:
                        c_off = 0x68 + (pidx - 4) * 8
                        asm.emit(b'\x48\x8b\x45' + struct.pack('<B', c_off), f'mov rax, [rbp+0x{c_off:x}] ; c_arg{pidx}')
                    if pname in pinned_map:
                        rname, rnum = pinned_map[pname]
                        rex = 0x49 if rnum >= 8 else 0x48
                        asm.emit(bytes([rex, 0x89, 0xC0 | (rnum & 7)]), f'mov {rname}, rax ; param {pname}')
                    elif pname in symbols:
                        stk_off = symbols[pname][0]
                        emit_rbp_mem(0x48, 0x89, 0, stk_off, f'mov [rbp - {stk_off}], rax ; param {pname}')
                asm.emit(b'\x48\x8b\x04\x24', 'mov rax, [rsp] ; arg0 -> ACC')
            else:
                asm.emit(b'\x48\x89\xc8', 'mov rax, rcx ; arg0 -> ACC')
            asm.call(f'sub_{sname}')
            if dll_sig_map.get(sname, ([], 'i64'))[1] == 'f64':
                asm.emit(b'\x66\x48\x0f\x6e\xc0', 'movq xmm0, rax ; SysV f64 return')
            asm.emit(b'\x48\x89\xec', 'mov rsp, rbp')
            asm.emit(b'\x41\x5f\x41\x5e\x41\x5d\x41\x5c\x5f\x5e\x5d\x5b\xc3', 'pop callee-saved; ret')

        emit_win32_runtime_helpers(asm, get_win32_shim_iat_rvas(), base_vaddr=0x400000)
        code_bytes = asm.resolve(code_offset + len(asm.code))
        exports_map = {sname: code_offset + asm.labels[elbl] for sname, elbl in export_label_names.items()}
        binary_bytes = build_win32_pe_dll(code_bytes, bytes(rodata), exports_map)
        meta = {
            'target': 'windows-x86_64-dll',
            'exports': sorted(exports_map.keys()),
            'code_bytes': code_bytes,
            'rodata': rodata,
            'asm_log': asm.asm_log,
            'entry_vaddr': 0x10000000 + code_offset,
            'symbols': symbols,
            'analysis': analysis,
            'opt_stats': opt_stats,
        }
        return binary_bytes, meta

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

    if len(asm.fixups) > MAX_FIXUPS:
        raise ValueError(f"Fixup table ({len(asm.fixups)}) exceeds compiler limit ({MAX_FIXUPS})")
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
        2,   # 2 W^X PT_LOAD segments: R-X (.text+.rodata) + RW- (.bss arena)
        0,
        0,
        0
    )

    # PT_LOAD[0]: R-X (PF_R | PF_X = 5) — executable code + read-only data (NO write!)
    phdr_text = struct.pack(
        '<IIQQQQQQ',
        1,
        5,
        0,
        base_vaddr,
        base_vaddr,
        total_file_size,
        total_file_size,
        0x1000
    )

    # PT_LOAD[1]: RW- (PF_R | PF_W = 6) — 2 MB zero-initialized .bss data arena (NO execute!)
    phdr_bss = struct.pack(
        '<IIQQQQQQ',
        1,
        6,
        0,
        0x500000,
        0x500000,
        0,
        0x200000,
        0x1000
    )
    phdr = phdr_text + phdr_bss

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
        print("  --target <t>     Target: linux-x86_64, windows-x86_64-native, windows-x86_64-dll, windows-x86_64, android-arm64-so, android-x86_64-so, android-arm64, android-dex, wasm32")
        print("  -O0, -O2         Optimization level (-O0: unoptimized baseline, -O2: full optimizations, default)")
        print("  --pgo-gen        Emit PGO branch profile metadata for profile-guided layout")
        print("  --pgo-use <file> Load JSON PGO branch weights for hot/cold code layout")
        print("  --debug          Emit companion <output>.axildbg.json source-line & symbol debug map")
        print("  --verify-ir      Run IR verifier and print verification status")
        print("  --safe           Inject compile-time hardware traps (div-by-zero, low-addr guard)")
        print("  --strict         Run static safety & type checker (div0, type mismatch, use-before-init, infinite loop)")
        print("  --unsafe         Explicitly permit unrestricted low-level memory & raw $$ syscall operations")
        print("  --no-raw-syscall Reject raw $$ kernel syscalls under --strict unless --unsafe is specified")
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
    android_pkg = None
    soname = None
    pgo_use_path = None
    opt_level = 2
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
        elif arg in ('-O0', '-O1', '-O2', '-O3'):
            opt_level = int(arg[2:])
            i += 1
        elif arg == '--target':
            if i + 1 >= len(args):
                sys.stderr.write("Error: --target requires a target name\n")
                sys.exit(1)
            target = args[i + 1]
            i += 2
        elif arg == '--android-pkg':
            if i + 1 >= len(args):
                sys.stderr.write("Error: --android-pkg requires a Java/Kotlin class path (e.g. com.example.app.AxilNative)\n")
                sys.exit(1)
            android_pkg = args[i + 1]
            i += 2
        elif arg == '--soname':
            if i + 1 >= len(args):
                sys.stderr.write("Error: --soname requires a library name (e.g. libaxil.so)\n")
                sys.exit(1)
            soname = args[i + 1]
            i += 2
        elif arg == '--pgo-use':
            if i + 1 >= len(args):
                sys.stderr.write("Error: --pgo-use requires a profile JSON path\n")
                sys.exit(1)
            pgo_use_path = args[i + 1]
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
        strict_errs = check_safety(
            lex(src),
            disallow_syscalls=('--no-raw-syscall' in flags and '--unsafe' not in flags),
        )
        if strict_errs:
            for e in strict_errs:
                sys.stderr.write(f"{e}\n")
            sys.exit(1)

    try:
        pgo_prof = None
        if pgo_use_path:
            import json
            with open(pgo_use_path, 'r', encoding='utf-8') as pf:
                pgo_prof = json.load(pf)

        if target == 'linux-x86_64':
            binary_bytes, meta = compile_source(src, safe=('--safe' in flags), opt_level=opt_level, pgo_profile=pgo_prof)
        elif target == 'windows-x86_64-native':
            binary_bytes, meta = compile_source(src, safe=('--safe' in flags), win32_pe=True, opt_level=opt_level, pgo_profile=pgo_prof)
        elif target == 'windows-x86_64-dll':
            binary_bytes, meta = compile_source(src, safe=('--safe' in flags), win32_dll=True, opt_level=opt_level)
        elif target == 'android-x86_64-so':
            lib_soname = soname or os.path.basename(output_file)
            binary_bytes, meta = compile_source(
                src, safe=('--safe' in flags), android_x86_64_so=True,
                android_pkg=android_pkg, soname=lib_soname, opt_level=opt_level
            )
        elif target in ('android-arm64-so', 'android-arm64'):
            from targets import compile_android_arm64
            pmap = {}
            smap = {}
            for pm in re.finditer(r'#\s*@axil_params\s+([A-Za-z_][A-Za-z0-9_]*):([A-Za-z0-9_,]+)', src):
                pmap[pm.group(1)] = [p for p in pm.group(2).split(',') if p]
            for sm in re.finditer(r'#\s*@axil_sig\s+([A-Za-z_][A-Za-z0-9_]*):([A-Za-z0-9_,]*)->([A-Za-z0-9_]+)', src):
                smap[sm.group(1)] = ([p for p in sm.group(2).split(',') if p], sm.group(3))
            arm_tokens = scope_subroutine_locals(lex(src))
            if opt_level >= 2:
                arm_tokens = fold_constant_tokens(arm_tokens)
            lib_soname = soname or os.path.basename(output_file)
            binary_bytes, meta = compile_android_arm64(
                arm_tokens, param_map=pmap, sig_map=smap, android_pkg=android_pkg,
                soname=lib_soname, is_pie_exe=(target == 'android-arm64')
            )
        elif target == 'android-dex':
            from targets import compile_android_dex
            lib_name = (soname or 'axil_engine').removeprefix('lib').removesuffix('.so')
            binary_bytes, meta = compile_android_dex(
                src, android_pkg=android_pkg or 'com.axil.app.AxilNative', lib_name=lib_name
            )
        elif target == 'wasm32':
            from targets import compile_wasm32
            binary_bytes, meta = compile_wasm32(lex(src))
        elif target == 'windows-x86_64':
            from targets import compile_windows_pe32plus
            binary_bytes, meta = compile_windows_pe32plus(lex(src))
        else:
            sys.stderr.write(f"Error: unknown target '{target}'\n")
            sys.exit(1)

        if 'analysis' in meta and '--dump-ir' in flags:
            an = meta['analysis']
            print("--- 32-Bit Linear Stream IR (V-ISA) ---")
            for line in an['ir'].format_dump(an['vreg_names']):
                print(line)
            print("--- Pinned Register Map (8 GPRs) ---")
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
        if '--debug' in flags:
            import json
            dbg_path = output_file + '.axildbg.json'
            dbg_data = {
                'version': VERSION,
                'source': os.path.abspath(input_file),
                'target': target,
                'entry_vaddr': meta.get('entry_vaddr', 0),
                'symbols': {k: {'stack_offset': v[0], 'type': v[1]} for k, v in (meta.get('symbols') or {}).items()},
                'asm_lines': [{'offset': off, 'asm': line} for off, line in (meta.get('asm_log') or [])],
            }
            with open(dbg_path, 'w', encoding='utf-8') as df:
                json.dump(dbg_data, df, indent=2)
        print(f"Successfully compiled {input_file} -> {output_file} ({len(binary_bytes)} bytes)")
    except Exception as e:
        sys.stderr.write(f"Compilation error: {e}\n")
        sys.exit(1)


if __name__ == '__main__':
    main()
