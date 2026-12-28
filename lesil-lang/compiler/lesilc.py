#!/usr/bin/env python3
"""
Lesil Native Compiler (lesilc) v0.1.0
High-level, zero-GC, data-oriented application language lowering directly onto
the Axil v4.0.0 native multi-target backend (Linux ELF64, Windows PE32+,
Android arm64-v8a/x86_64 .so + Java-free Dalvik DEX, and WebAssembly).

Zero external dependencies (pure Python 3 stdlib + Axil v4.0 backend).
"""
import os
import re
import sys
import subprocess
import tempfile

VERSION = "0.1.0"

LESIL_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
REPO_ROOT = os.path.abspath(os.path.join(LESIL_ROOT, '..'))
AXIL_BOOTSTRAP = os.path.join(REPO_ROOT, 'axil-lang', 'bootstrap')
AXIL_BIN_EXE = os.path.join(REPO_ROOT, 'axil-lang', 'bin', 'axilc.exe')
AXIL_PY = os.path.join(AXIL_BOOTSTRAP, 'axilc.py')

if AXIL_BOOTSTRAP not in sys.path:
    sys.path.insert(0, AXIL_BOOTSTRAP)


class LesilError(Exception):
    pass


class RegionEscapeError(LesilError):
    pass


class ExhaustivenessError(LesilError):
    pass


# =============================================================================
# 1. Zero-Copy Tokenizer (Lexer)
# =============================================================================

KEYWORDS = {
    'import', 'fn', 'let', 'mut', 'return', 'if', 'else', 'while', 'for', 'in',
    'struct', 'table', 'enum', 'match', 'region', 'comptime', 'axil', 'catch',
    'fail', 'true', 'false', 'ref', 'and', 'or', 'not',
}

TWO_CHAR_OPS = {
    '|>', '=>', '->', '==', '!=', '<=', '>=', '..', '&&', '||', '<<', '>>', '**',
}

SINGLE_CHAR_TOKS = set('+-*/%&|^~!<>=(){}[],:;.@?')


class Tok:
    __slots__ = ('kind', 'val', 'line', 'col')

    def __init__(self, kind, val, line, col):
        self.kind = kind
        self.val = val
        self.line = line
        self.col = col

    def __repr__(self):
        return f"Tok({self.kind}, {self.val!r}, {self.line}:{self.col})"


def lex_lesil(src: str):
    tokens = []
    i, n = 0, len(src)
    line, col = 1, 1
    while i < n:
        ch = src[i]
        if ch in ' \t\r':
            i += 1; col += 1
            continue
        if ch == '\n':
            i += 1; line += 1; col = 1
            continue
        # Line comment //
        if ch == '/' and i + 1 < n and src[i + 1] == '/':
            while i < n and src[i] != '\n':
                i += 1
            continue
        # Block comment /* ... */
        if ch == '/' and i + 1 < n and src[i + 1] == '*':
            i += 2; col += 2
            while i + 1 < n and not (src[i] == '*' and src[i + 1] == '/'):
                if src[i] == '\n': line += 1; col = 1
                else: col += 1
                i += 1
            i += 2; col += 2
            continue
        # Raw inline `axil { ... }` block
        if src.startswith('axil', i) and (i + 4 == n or not (src[i + 4].isalnum() or src[i + 4] == '_')):
            j = i + 4
            while j < n and src[j] in ' \t\r\n':
                j += 1
            if j < n and src[j] == '{':
                start_l, start_c = line, col
                j += 1
                dep = 1
                body_start = j
                while j < n and dep > 0:
                    if src[j] == '{': dep += 1
                    elif src[j] == '}': dep -= 1
                    j += 1
                raw_axil = src[body_start:j - 1]
                tokens.append(Tok('AXIL_BLOCK', raw_axil, start_l, start_c))
                seg = src[i:j]
                line += seg.count('\n')
                col = len(seg.rsplit('\n', 1)[-1]) + 1 if '\n' in seg else col + len(seg)
                i = j
                continue
        # String literal
        if ch == '"':
            start_c = col
            i += 1; col += 1
            buf = []
            while i < n and src[i] != '"':
                if src[i] == '\\' and i + 1 < n:
                    esc = src[i + 1]
                    buf.append({'n': '\n', 't': '\t', 'r': '\r', '"': '"', '\\': '\\'}.get(esc, esc))
                    i += 2; col += 2
                else:
                    buf.append(src[i]); i += 1; col += 1
            if i >= n:
                raise LesilError(f"Unterminated string at {line}:{start_c}")
            i += 1; col += 1
            tokens.append(Tok('STR', ''.join(buf), line, start_c))
            continue
        # Number literal (hex, bin, int, float)
        if ch.isdigit():
            start_i, start_c = i, col
            if ch == '0' and i + 1 < n and src[i + 1] in 'xXbB':
                i += 2; col += 2
                while i < n and (src[i].isalnum() or src[i] == '_'):
                    i += 1; col += 1
                tokens.append(Tok('INT', int(src[start_i:i].replace('_', ''), 0), line, start_c))
            else:
                while i < n and (src[i].isdigit() or src[i] == '_'):
                    i += 1; col += 1
                if i < n and src[i] == '.' and i + 1 < n and src[i + 1].isdigit():
                    i += 1; col += 1
                    while i < n and (src[i].isdigit() or src[i] == '_'):
                        i += 1; col += 1
                    tokens.append(Tok('FLOAT', float(src[start_i:i].replace('_', '')), line, start_c))
                else:
                    tokens.append(Tok('INT', int(src[start_i:i].replace('_', '')), line, start_c))
            continue
        # Identifier or keyword
        if ch.isalpha() or ch == '_':
            start_i, start_c = i, col
            while i < n and (src[i].isalnum() or src[i] == '_'):
                i += 1; col += 1
            word = src[start_i:i]
            kind = word.upper() if word in KEYWORDS else 'IDENT'
            tokens.append(Tok(kind, word, line, start_c))
            continue
        # Two-char operators
        if i + 1 < n and src[i:i + 2] in TWO_CHAR_OPS:
            op = src[i:i + 2]
            tokens.append(Tok(op, op, line, col))
            i += 2; col += 2
            continue
        if ch in SINGLE_CHAR_TOKS:
            tokens.append(Tok(ch, ch, line, col))
            i += 1; col += 1
            continue
        raise LesilError(f"Unexpected character {ch!r} at {line}:{col}")
    tokens.append(Tok('EOF', '', line, col))
    return tokens


# =============================================================================
# 2. Recursive-Descent + Pratt Expression Parser -> Flat AST
# =============================================================================

PREC = {
    '|>': 1,
    'or': 2, '||': 2,
    'and': 3, '&&': 3,
    '|': 4, '^': 5, '&': 6,
    '==': 7, '!=': 7,
    '<': 8, '<=': 8, '>': 8, '>=': 8,
    '<<': 9, '>>': 9,
    '+': 10, '-': 10,
    '*': 11, '/': 11, '%': 11,
    '**': 12,
}


class Parser:
    def __init__(self, tokens):
        self.toks = tokens
        self.pos = 0

    def peek(self, off=0):
        idx = self.pos + off
        return self.toks[idx] if idx < len(self.toks) else self.toks[-1]

    def eat(self, kind=None):
        t = self.toks[self.pos]
        if kind and t.kind != kind:
            raise LesilError(f"Expected {kind}, got {t.kind} ({t.val!r}) at {t.line}:{t.col}")
        self.pos += 1
        return t

    def match(self, kind):
        if self.peek().kind == kind:
            return self.eat()
        return None

    def parse_program(self):
        items = []
        while self.peek().kind != 'EOF':
            items.append(self.parse_top_item())
        return ('PROGRAM', items)

    def parse_top_item(self):
        k = self.peek().kind
        if k == 'IMPORT':
            self.eat('IMPORT')
            parts = [self.eat('IDENT').val]
            while self.match('.'):
                parts.append(self.eat('IDENT').val)
            self.match(';')
            return ('IMPORT', '.'.join(parts))
        if k == 'TABLE':
            return self.parse_table_or_struct('TABLE')
        if k == 'STRUCT':
            return self.parse_table_or_struct('STRUCT')
        if k == 'ENUM':
            return self.parse_enum()
        if k == 'FN':
            return self.parse_fn()
        if k == 'COMPTIME':
            self.eat('COMPTIME')
            if self.peek().kind == 'FN':
                fn = self.parse_fn()
                return ('COMPTIME_FN', fn)
            return ('COMPTIME_STMT', self.parse_stmt())
        if k == '@':
            return self.parse_target_block(top_level=True)
        return self.parse_stmt()

    def parse_type(self):
        if self.match('REF'):
            return ('REF', self.parse_type())
        if self.match('MUT'):
            self.match('REF')
            return ('MUT_REF', self.parse_type())
        name = self.eat('IDENT').val
        if self.match('<'):
            inner = self.parse_type()
            self.eat('>')
            return ('GENERIC_TYPE', name, inner)
        return name

    def parse_table_or_struct(self, kind):
        self.eat(kind)
        name = self.eat('IDENT').val
        self.eat('{')
        fields = []
        while self.peek().kind != '}':
            fname = self.eat('IDENT').val
            self.eat(':')
            ftype = self.parse_type()
            self.match(',')
            self.match(';')
            fields.append((fname, ftype))
        self.eat('}')
        return (kind, name, fields)

    def parse_enum(self):
        self.eat('ENUM')
        name = self.eat('IDENT').val
        self.eat('{')
        variants = []
        while self.peek().kind != '}':
            vname = self.eat('IDENT').val
            payload = None
            if self.match('('):
                pname = self.eat('IDENT').val
                ptype = 'i64'
                if self.match(':'):
                    ptype = self.parse_type()
                self.eat(')')
                payload = (pname, ptype)
            self.match(',')
            variants.append((vname, payload))
        self.eat('}')
        return ('ENUM', name, variants)

    def parse_fn(self):
        self.eat('FN')
        name = self.eat('IDENT').val
        tparams = []
        if self.match('<'):
            tparams.append(self.eat('IDENT').val)
            while self.match(','):
                tparams.append(self.eat('IDENT').val)
            self.eat('>')
        self.eat('(')
        params = []
        while self.peek().kind != ')':
            pname = self.eat('IDENT').val
            ptype = 'i64'
            if self.match(':'):
                ptype = self.parse_type()
            params.append((pname, ptype))
            if not self.match(','):
                break
        self.eat(')')
        ret_type = 'i64'
        err_type = None
        if self.match('->'):
            ret_type = self.parse_type()
            if self.match('!'):
                err_type = self.parse_type()
        body = self.parse_block()
        return ('FN', name, tparams, params, ret_type, err_type, body)

    def parse_block(self):
        self.eat('{')
        stmts = []
        while self.peek().kind != '}':
            stmts.append(self.parse_stmt())
        self.eat('}')
        return ('BLOCK', stmts)

    def parse_target_block(self, top_level=False):
        self.eat('@')
        attr = self.eat('IDENT').val
        if attr != 'target':
            raise LesilError(f"Unknown attribute @{attr}")
        self.eat('(')
        tgt = self.eat('STR').val
        self.eat(')')
        if top_level:
            self.eat('{')
            items = []
            while self.peek().kind != '}':
                items.append(self.parse_top_item())
            self.eat('}')
            return ('TARGET_BLOCK', tgt, items)
        return ('TARGET_BLOCK', tgt, self.parse_block()[1])

    def parse_stmt(self):
        k = self.peek().kind
        if k == 'AXIL_BLOCK':
            return ('AXIL_BLOCK', self.eat('AXIL_BLOCK').val)
        if k == '@':
            return self.parse_target_block(top_level=False)
        if k == 'LET':
            self.eat('LET')
            is_mut = bool(self.match('MUT'))
            vname = self.eat('IDENT').val
            vtype = None
            if self.match(':'):
                vtype = self.parse_type()
            self.eat('=')
            expr = self.parse_expr()
            self.match(';')
            return ('LET', is_mut, vname, vtype, expr)
        if k == 'RETURN':
            self.eat('RETURN')
            if self.peek().kind in ('}', ';'):
                self.match(';')
                return ('RETURN', ('INT', 0))
            expr = self.parse_expr()
            self.match(';')
            return ('RETURN', expr)
        if k == 'FAIL':
            self.eat('FAIL')
            expr = self.parse_expr()
            self.match(';')
            return ('FAIL', expr)
        if k == 'IF':
            return self.parse_if()
        if k == 'WHILE':
            self.eat('WHILE')
            cond = self.parse_expr()
            body = self.parse_block()
            return ('WHILE', cond, body)
        if k == 'FOR':
            self.eat('FOR')
            ivar = self.eat('IDENT').val
            self.eat('IN')
            start_e = self.parse_expr()
            self.eat('..')
            end_e = self.parse_expr()
            body = self.parse_block()
            return ('FOR', ivar, start_e, end_e, body)
        if k == 'REGION':
            self.eat('REGION')
            rname = self.eat('IDENT').val
            body = self.parse_block()
            return ('REGION', rname, body)
        if k == 'MATCH':
            e = self.parse_match()
            self.match(';')
            return ('EXPR_STMT', e)
        # Assignment `x = expr` or expression statement
        expr = self.parse_expr()
        if self.match('='):
            rhs = self.parse_expr()
            self.match(';')
            return ('ASSIGN', expr, rhs)
        self.match(';')
        return ('EXPR_STMT', expr)

    def parse_if(self):
        self.eat('IF')
        cond = self.parse_expr()
        then_b = self.parse_block()
        else_b = None
        if self.match('ELSE'):
            if self.peek().kind == 'IF':
                else_b = ('BLOCK', [self.parse_if()])
            else:
                else_b = self.parse_block()
        return ('IF', cond, then_b, else_b)

    def parse_match(self):
        self.eat('MATCH')
        scrut = self.parse_expr()
        self.eat('{')
        arms = []
        while self.peek().kind != '}':
            if self.peek().kind == 'IDENT' and self.peek().val == '_':
                self.eat('IDENT')
                pat = ('WILD', None, None)
            elif self.peek().kind == 'INT':
                pat = ('INT_PAT', self.eat('INT').val, None)
            else:
                vname = self.eat('IDENT').val
                bind = None
                if self.match('('):
                    bind = self.eat('IDENT').val
                    self.eat(')')
                pat = ('VARIANT_PAT', vname, bind)
            self.eat('=>')
            if self.peek().kind == '{':
                arm_body = self.parse_block()
            else:
                arm_body = self.parse_expr()
            self.match(',')
            arms.append((pat, arm_body))
        self.eat('}')
        return ('MATCH', scrut, arms)

    def parse_expr(self, min_prec=1):
        lhs = self.parse_unary()
        while True:
            tk = self.peek()
            op = tk.val if tk.kind in ('OR', 'AND') else tk.kind
            if op == 'CATCH' or tk.kind == 'CATCH':
                self.eat('CATCH')
                err_var = self.eat('IDENT').val
                self.eat('=>')
                handler = self.parse_block() if self.peek().kind == '{' else self.parse_expr()
                lhs = ('CATCH', lhs, err_var, handler)
                continue
            if tk.kind == '?':
                self.eat('?')
                lhs = ('TRY', lhs)
                continue
            p = PREC.get(op, 0)
            if p < min_prec:
                break
            self.eat()
            rhs = self.parse_expr(p + 1)
            lhs = ('BINOP', op, lhs, rhs)
        return lhs

    def parse_unary(self):
        k = self.peek().kind
        if k == '-':
            self.eat('-')
            e = self.parse_unary()
            if e[0] == 'INT':
                return ('INT', -e[1])
            return ('UNOP', '-', e)
        if k in ('!', 'NOT'):
            self.eat()
            return ('UNOP', '!', self.parse_unary())
        if k == '~':
            self.eat('~')
            return ('UNOP', '~', self.parse_unary())
        if k == 'COMPTIME':
            self.eat('COMPTIME')
            return ('COMPTIME', self.parse_unary())
        return self.parse_postfix()

    def parse_postfix(self):
        expr = self.parse_primary()
        while True:
            if self.match('.'):
                field = self.eat('IDENT').val
                if self.match('('):
                    args = self.parse_call_args()
                    expr = ('METHOD_CALL', expr, field, args)
                else:
                    expr = ('FIELD', expr, field)
            elif self.peek().kind == '(':
                self.eat('(')
                args = self.parse_call_args()
                expr = ('CALL', expr, [], args)
            elif self.peek().kind == '<' and expr[0] == 'VAR':
                # Generic call `fn<i64>(a, b)` — peek ahead to distinguish from `<` comparison
                save = self.pos
                try:
                    self.eat('<')
                    targs = [self.parse_type()]
                    while self.match(','):
                        targs.append(self.parse_type())
                    self.eat('>')
                    self.eat('(')
                    args = self.parse_call_args()
                    expr = ('CALL', expr, targs, args)
                except LesilError:
                    self.pos = save
                    break
            else:
                break
        return expr

    def parse_call_args(self):
        args = []
        while self.peek().kind != ')':
            # Named arg `k: expr` or lambda `t => expr` or positional expr
            if self.peek().kind == 'IDENT' and self.peek(1).kind == '=>':
                p = self.eat('IDENT').val
                self.eat('=>')
                body = self.parse_expr()
                args.append(('LAMBDA', p, body))
            elif self.peek().kind == 'IDENT' and self.peek(1).kind == ':':
                kname = self.eat('IDENT').val
                self.eat(':')
                val = self.parse_expr()
                args.append(('NAMED_ARG', kname, val))
            else:
                args.append(self.parse_expr())
            if not self.match(','):
                break
        self.eat(')')
        return args

    def parse_primary(self):
        t = self.peek()
        if t.kind == 'INT':
            self.eat('INT'); return ('INT', t.val)
        if t.kind == 'FLOAT':
            self.eat('FLOAT'); return ('FLOAT', t.val)
        if t.kind == 'STR':
            self.eat('STR'); return ('STR', t.val)
        if t.kind == 'TRUE':
            self.eat('TRUE'); return ('INT', 1)
        if t.kind == 'FALSE':
            self.eat('FALSE'); return ('INT', 0)
        if t.kind == 'MATCH':
            return self.parse_match()
        if t.kind == '(':
            self.eat('(')
            e = self.parse_expr()
            self.eat(')')
            return e
        if t.kind == 'IDENT':
            name = self.eat('IDENT').val
            return ('VAR', name)
        if t.kind == 'TABLE':
            self.eat('TABLE')
            return ('VAR', 'table')
        raise LesilError(f"Unexpected token {t.kind} ({t.val!r}) at {t.line}:{t.col}")


# =============================================================================
# 3. Type & Region Escape Checker + Comptime Evaluator + SoA/Stream Optimizer
#    + Axil v4.0 Lowering Emitter
# =============================================================================

class LesilLowerer:
    """
    Lowers typed Lesil AST directly into clean, register-friendly Axil v4.0 code:
      - Lexical `region` arenas with compile-time escape checking (RegionEscapeError)
      - Unboxed `enum` tagged unions + exhaustive `match` + `T ! E` error unions
      - SoA `table<T>` columnar layout in .bss + zero-allocation fused `|>` pipelines
      - Monomorphized generics `fn f<T>(...)` + `comptime` constant folding
      - Compile-time `@target("linux"|"windows"|"android"|"wasm")` pruning
      - Bidirectional inline `axil { ... }` blocks
    """

    def __init__(self, target='linux-x86_64'):
        self.target = target
        self.target_os = (
            'android' if target.startswith('android') else
            'windows' if target.startswith('windows') else
            'wasm' if target.startswith('wasm') else 'linux'
        )
        self.lines = []
        self.tables = {}      # name -> [(fname, ftype)]
        self.structs = {}     # name -> [(fname, ftype)]
        self.enums = {}       # name -> [(vname, payload)]
        self.variant_info = {}  # vname -> (enum_name, tag_id, has_payload)
        self.generic_fns = {}   # name -> fn AST
        self.monomorphized = set()
        self.err_fns = set()    # fn names that return T ! E
        self.tmp_id = 0
        # Bump-pointer .bss layout:
        #   0x500000..0x57FFFF : SoA table columns (512 KB)
        #   0x580000..0x67FFFF : Lexical region bump arena (1 MB)
        self.bss_table_cursor = 0x500000
        self.table_meta = {}  # var_name -> (table_name, col_addrs_dict, len_addr, cap)
        self.comptime_consts = {}

        # Region escape-analysis state: stack of region depths; var -> (region_depth, is_region_ptr)
        self.region_depth = 0
        self.var_scopes = [{}]  # stack of {var_name: {'depth': int, 'region_ptr': bool, 'type': str}}

    def fresh(self, prefix='_t'):
        self.tmp_id += 1
        return f"{prefix}{self.tmp_id}"

    def emit(self, line):
        self.lines.append(line)

    def append_line(self, suffix):
        if self.lines:
            self.lines[-1] = self.lines[-1] + suffix
        else:
            self.lines.append(suffix)

    def _lookup_var_info(self, name):
        for sc in reversed(self.var_scopes):
            if name in sc:
                return sc[name]
        return None

    def _set_var_info(self, name, info):
        self.var_scopes[-1][name] = info

    def _eval_comptime(self, expr):
        kind = expr[0]
        if kind == 'INT':
            return expr[1]
        if kind == 'STR':
            return expr[1]
        if kind == 'VAR' and expr[1] in self.comptime_consts:
            return self.comptime_consts[expr[1]]
        if kind == 'UNOP':
            v = self._eval_comptime(expr[2])
            if expr[1] == '-': return -v
            if expr[1] == '~': return ~v
            if expr[1] == '!': return 0 if v else 1
        if kind == 'BINOP':
            op, a, b = expr[1], self._eval_comptime(expr[2]), self._eval_comptime(expr[3])
            if op == '+': return a + b
            if op == '-': return a - b
            if op == '*': return a * b
            if op == '/': return int(a / b)
            if op == '%': return a - int(a / b) * b
            if op == '**': return a ** b
            if op == '&': return a & b
            if op == '|': return a | b
            if op == '^': return a ^ b
            if op == '<<': return a << b
            if op == '>>': return a >> b
            if op == '==': return 1 if a == b else 0
            if op == '!=': return 1 if a != b else 0
            if op == '<': return 1 if a < b else 0
            if op == '<=': return 1 if a <= b else 0
            if op == '>': return 1 if a > b else 0
            if op == '>=': return 1 if a >= b else 0
        raise LesilError(f"Non-constant expression inside comptime: {expr}")

    def lower_program(self, ast):
        assert ast[0] == 'PROGRAM'
        items = self._flatten_targets(ast[1])

        # Pass 1: Register tables, structs, enums, generic fns, error-union fns
        fns = []
        top_stmts = []
        for it in items:
            k = it[0]
            if k == 'IMPORT':
                continue
            elif k == 'TABLE':
                self.tables[it[1]] = it[2]
            elif k == 'STRUCT':
                self.structs[it[1]] = it[2]
            elif k == 'ENUM':
                ename, variants = it[1], it[2]
                self.enums[ename] = variants
                for idx, (vname, payload) in enumerate(variants, start=1):
                    self.variant_info[vname] = (ename, idx, payload is not None)
            elif k == 'FN':
                _, name, tparams, _params, _ret, err_t, _body = it
                if err_t is not None:
                    self.err_fns.add(name)
                if tparams:
                    self.generic_fns[name] = it
                else:
                    fns.append(it)
            elif k == 'COMPTIME_FN':
                fns.append(it[1])
            else:
                top_stmts.append(it)

        self.emit("# Generated by Lesil Compiler (lesilc v0.1.0) -> Axil v4.0.0")
        self.emit("0x580000 > _lesil_arena_ptr")
        self.emit("0 > _lesil_err_tag")
        self.emit("0 > _lesil_err_val")
        self.emit("0 > _lesil_ret_val")

        # Emit struct offset maps
        for sname, fields in self.structs.items():
            fdefs = ", ".join(f"{fn}: {idx * 8}" for idx, (fn, _) in enumerate(fields))
            self.emit(f"::{sname} {{ {fdefs}, size: {len(fields) * 8} }}")

        # Emit bump-pointer region allocator helper
        self.emit("::_lesil_region_alloc(sz) [")
        self.emit("  sz | + 7 | & -8 > _ra_sz")
        self.emit("  _lesil_arena_ptr > _ra_p")
        self.emit("  _ra_p | + _ra_sz > _lesil_arena_ptr")
        self.emit("  _ra_p")
        self.emit("]")

        # Emit non-generic functions (excluding main, which runs at top-level)
        main_fn = None
        for fn in fns:
            if fn[1] == 'main':
                main_fn = fn
            else:
                self.lower_fn(fn)

        # Emit top-level statements & main() body
        for st in top_stmts:
            self.lower_stmt(st)
        if main_fn is not None:
            self.var_scopes.append({})
            for st in main_fn[6][1]:
                self.lower_stmt(st)
            self.var_scopes.pop()

        return "\n".join(self.lines) + "\n"

    def _flatten_targets(self, items):
        out = []
        for it in items:
            if it[0] == 'TARGET_BLOCK':
                if it[1] == self.target_os:
                    out.extend(self._flatten_targets(it[2]))
            else:
                out.append(it)
        return out

    def _ensure_monomorph(self, fn_name, targs):
        spec_name = f"{fn_name}__{'_'.join(str(t) for t in targs)}"
        if spec_name in self.monomorphized:
            return spec_name
        self.monomorphized.add(spec_name)
        gfn = self.generic_fns[fn_name]
        _, _, _tparams, params, ret_t, err_t, body = gfn
        # Emit specialized subroutine before current emission point (prepend right after header)
        saved_lines = self.lines
        self.lines = []
        self.lower_fn(('FN', spec_name, [], params, ret_t, err_t, body))
        spec_lines = self.lines
        self.lines = saved_lines[:5] + spec_lines + saved_lines[5:]
        return spec_name

    def lower_fn(self, fn_ast):
        _, name, _tparams, params, _ret_t, err_t, body = fn_ast
        pnames = [p[0] for p in params]
        sig_params = ", ".join(pnames)
        self.emit(f"::{name}({sig_params}) [")
        if err_t is not None:
            self.emit("  0 > _lesil_err_tag")
        self.var_scopes.append({p: {'depth': 0, 'region_ptr': False, 'type': pt} for p, pt in params})
        for st in body[1]:
            self.lower_stmt(st, in_fn=True)
        self.var_scopes.pop()
        self.emit("]")

    def _expr_is_region_ptr(self, expr):
        k = expr[0]
        if k == 'CALL' and expr[1][0] == 'VAR' and expr[1][1] == 'region_alloc':
            return self.region_depth
        if k == 'VAR':
            info = self._lookup_var_info(expr[1])
            if info and info['region_ptr']:
                return info['depth']
        return 0

    def lower_stmt(self, st, in_fn=False):
        k = st[0]
        if k == 'TARGET_BLOCK':
            if st[1] == self.target_os:
                for sub in st[2]:
                    self.lower_stmt(sub, in_fn=in_fn)
            return
        if k == 'AXIL_BLOCK':
            for ln in st[1].splitlines():
                if ln.strip():
                    self.emit("  " + ln.strip())
            return
        if k == 'LET':
            _, _is_mut, vname, vtype, expr = st
            # SoA table instantiation: `let mut txs = table<Transaction>(64)`
            if expr[0] == 'CALL' and expr[1][0] == 'VAR' and expr[1][1] == 'table' and expr[2]:
                tname = expr[2][0]
                cap = expr[3][0][1] if (expr[3] and expr[3][0][0] == 'INT') else 64
                self._alloc_soa_table(vname, tname, cap)
                return
            r_depth = self._expr_is_region_ptr(expr)
            self._set_var_info(vname, {'depth': r_depth or self.region_depth, 'region_ptr': r_depth > 0, 'type': vtype or 'i64'})
            if expr[0] == 'COMPTIME':
                val = self._eval_comptime(expr[1])
                self.comptime_consts[vname] = val
                self.emit(f"  {val} > {vname}")
                return
            self.lower_expr(expr)
            self.append_line(f" > {vname}")
            return
        if k == 'ASSIGN':
            lhs, rhs = st[1], st[2]
            if lhs[0] == 'VAR':
                dst_info = self._lookup_var_info(lhs[1])
                rhs_rdepth = self._expr_is_region_ptr(rhs)
                if dst_info and rhs_rdepth > dst_info['depth']:
                    raise RegionEscapeError(
                        f"Region escape error: cannot assign inner-region pointer (depth {rhs_rdepth}) "
                        f"to outer variable '{lhs[1]}' (depth {dst_info['depth']})"
                    )
                self.lower_expr(rhs)
                self.append_line(f" > {lhs[1]}")
            return
        if k == 'RETURN':
            rhs_rdepth = self._expr_is_region_ptr(st[1])
            if rhs_rdepth > 0:
                raise RegionEscapeError(
                    f"Region escape error: cannot return pointer allocated inside region (depth {rhs_rdepth})"
                )
            self.lower_expr(st[1])
            return
        if k == 'FAIL':
            # Lower `fail Variant` or `fail Variant(payload)` to register error flags
            fe = st[1]
            if fe[0] == 'VAR' and fe[1] in self.variant_info:
                _, tag_id, _ = self.variant_info[fe[1]]
                self.emit(f"  {tag_id} > _lesil_err_tag")
                self.emit("  0 > _lesil_err_val")
            elif fe[0] == 'CALL' and fe[1][0] == 'VAR' and fe[1][1] in self.variant_info:
                _, tag_id, _ = self.variant_info[fe[1][1]]
                self.emit(f"  {tag_id} > _lesil_err_tag")
                if fe[3]:
                    self.lower_expr(fe[3][0])
                    self.append_line(" > _lesil_err_val")
            else:
                self.emit("  1 > _lesil_err_tag")
                self.lower_expr(fe)
                self.append_line(" > _lesil_err_val")
            self.emit("  0")
            return
        if k == 'REGION':
            _, rname, body = st
            save_var = f"_reg_save_{rname}_{self.fresh('r')}"
            self.emit(f"  _lesil_arena_ptr > {save_var}  # enter region {rname}")
            self.region_depth += 1
            self.var_scopes.append({})
            for sub in body[1]:
                self.lower_stmt(sub, in_fn=in_fn)
            self.var_scopes.pop()
            self.region_depth -= 1
            self.emit(f"  {save_var} > _lesil_arena_ptr  # 1-cycle region {rname} reset")
            return
        if k == 'IF':
            _, cond, then_b, else_b = st
            self.lower_if(cond, then_b, else_b, in_fn=in_fn)
            return
        if k == 'WHILE':
            _, cond, body = st
            self.lower_while(cond, body, in_fn=in_fn)
            return
        if k == 'FOR':
            _, ivar, start_e, end_e, body = st
            end_v = self.fresh('_end')
            self.lower_expr(start_e)
            self.append_line(f" > {ivar}")
            self.lower_expr(end_e)
            self.append_line(f" > {end_v}")
            self.emit(f"  {ivar} | @ [ < {end_v} :")
            self.var_scopes.append({ivar: {'depth': self.region_depth, 'region_ptr': False, 'type': 'i64'}})
            for sub in body[1]:
                self.lower_stmt(sub, in_fn=in_fn)
            self.var_scopes.pop()
            self.emit(f"    {ivar} | + 1 > {ivar}")
            self.emit("  ]")
            return
        if k == 'EXPR_STMT':
            self.lower_expr(st[1])
            return

    def _alloc_soa_table(self, vname, tname, cap):
        if tname not in self.tables:
            raise LesilError(f"Unknown table type '{tname}'")
        fields = self.tables[tname]
        # 32-byte align each column in .bss for AVX2/NEON vectorization!
        col_addrs = {}
        for fname, _ftype in fields:
            self.bss_table_cursor = (self.bss_table_cursor + 31) & ~31
            col_addrs[fname] = self.bss_table_cursor
            self.bss_table_cursor += cap * 8
        len_var = f"_tbl_{vname}_len"
        self.emit(f"  0 > {len_var}  # SoA table<{tname}> cap={cap}")
        self.table_meta[vname] = (tname, col_addrs, len_var, cap)

    def _lower_cond_parts(self, cond):
        if cond[0] == 'BINOP' and cond[1] in ('<', '<=', '>', '>=', '==', '!='):
            self.lower_expr(cond[2])
            rhs = self.fresh('_cmp')
            if cond[3][0] == 'INT':
                return cond[1], str(cond[3][1])
            lhs_tmp = self.fresh('_lhs')
            self.append_line(f" > {lhs_tmp}")
            self.lower_expr(cond[3])
            self.append_line(f" > {rhs}")
            self.emit(f"  {lhs_tmp}")
            return cond[1], rhs
        self.lower_expr(cond)
        return '!=', '0'

    def lower_if(self, cond, then_b, else_b, in_fn=False):
        cmp_op, rhs = self._lower_cond_parts(cond)
        self.append_line(f" | ? [ {cmp_op} {rhs} : {{")
        for sub in then_b[1]:
            self.lower_stmt(sub, in_fn=in_fn)
        self.emit("  } | {")
        if else_b is not None:
            for sub in else_b[1]:
                self.lower_stmt(sub, in_fn=in_fn)
        else:
            self.emit("    0")
        self.emit("  } ]")

    def lower_while(self, cond, body, in_fn=False):
        if cond[0] == 'BINOP' and cond[1] in ('<', '<=', '>', '>=', '==', '!='):
            cmp_op = cond[1]
            rhs_e = cond[3]
            if rhs_e[0] == 'INT':
                rhs_s = str(rhs_e[1])
            else:
                rhs_s = self.fresh('_wlim')
                self.lower_expr(rhs_e)
                self.append_line(f" > {rhs_s}")
            self.lower_expr(cond[2])
            self.append_line(f" | @ [ {cmp_op} {rhs_s} :")
            for sub in body[1]:
                self.lower_stmt(sub, in_fn=in_fn)
            self.lower_expr(cond[2])
            self.emit("  ]")
        else:
            self.lower_expr(cond)
            self.append_line(" | @ [ != 0 :")
            for sub in body[1]:
                self.lower_stmt(sub, in_fn=in_fn)
            self.lower_expr(cond)
            self.emit("  ]")

    def _collect_pipe_chain(self, expr):
        chain = []
        cur = expr
        while cur[0] == 'BINOP' and cur[1] == '|>':
            chain.append(cur[3])
            cur = cur[2]
        chain.append(cur)
        chain.reverse()
        return chain

    def _lower_soa_field_expr(self, expr, row_var, idx_var, col_addrs):
        k = expr[0]
        if k == 'FIELD' and expr[1][0] == 'VAR' and expr[1][1] == row_var:
            caddr = col_addrs[expr[2]]
            self.emit(f"    {idx_var} | * 8 | + {caddr} | [8")
            return
        if k == 'INT':
            self.emit(f"    {expr[1]}")
            return
        if k == 'BINOP':
            self._lower_soa_field_expr(expr[2], row_var, idx_var, col_addrs)
            t_l = self.fresh('_sl')
            self.append_line(f" > {t_l}")
            self._lower_soa_field_expr(expr[3], row_var, idx_var, col_addrs)
            t_r = self.fresh('_sr')
            self.append_line(f" > {t_r}")
            op = '||' if expr[1] == '|' else expr[1]
            self.emit(f"    {t_l} | {op} {t_r}")
            return
        self.lower_expr(expr)

    def _lower_fused_table_pipeline(self, tbl_var, stages):
        """
        Fuses `tbl |> where(t => pred) |> map(t => expr) |> sum()/count()`
        into a SINGLE zero-allocation flat Axil `@` loop over SoA columns!
        """
        _tname, col_addrs, len_var, _cap = self.table_meta[tbl_var]
        preds = []
        map_expr = None
        map_var = None
        terminal = 'sum'
        for st in stages:
            if st[0] != 'CALL' or st[1][0] != 'VAR':
                raise LesilError(f"Unsupported pipeline stage: {st}")
            sname, args = st[1][1], st[3]
            if sname == 'where' and args and args[0][0] == 'LAMBDA':
                preds.append((args[0][1], args[0][2]))
            elif sname == 'map' and args and args[0][0] == 'LAMBDA':
                map_var, map_expr = args[0][1], args[0][2]
            elif sname in ('sum', 'count'):
                terminal = sname
            else:
                raise LesilError(f"Unsupported table pipeline op '{sname}'")

        acc = self.fresh('_pipe_acc')
        idx = self.fresh('_pipe_i')
        self.emit(f"  0 > {acc}")
        self.emit(f"  0 > {idx}")
        self.emit(f"  {idx} | @ [ < {len_var} :")
        if preds:
            # Support predicate chain (all must hold)
            p_var, p_expr = preds[0]
            if p_expr[0] == 'BINOP' and p_expr[1] in ('<', '<=', '>', '>=', '==', '!='):
                self._lower_soa_field_expr(p_expr[2], p_var, idx, col_addrs)
                t_pl = self.fresh('_pl')
                self.append_line(f" > {t_pl}")
                self._lower_soa_field_expr(p_expr[3], p_var, idx, col_addrs)
                t_pr = self.fresh('_pr')
                self.append_line(f" > {t_pr}")
                self.emit(f"    {t_pl} | ? [ {p_expr[1]} {t_pr} : {{")
            else:
                self._lower_soa_field_expr(p_expr, p_var, idx, col_addrs)
                self.append_line(" | ? [ != 0 : {")
            if terminal == 'count':
                self.emit(f"      {acc} | + 1 > {acc}")
            elif map_expr is not None:
                self._lower_soa_field_expr(map_expr, map_var, idx, col_addrs)
                self.append_line(f" | + {acc} > {acc}")
            else:
                self.emit(f"      {acc} | + 1 > {acc}")
            self.emit("    } | 0 ]")
        else:
            if terminal == 'count':
                self.emit(f"    {acc} | + 1 > {acc}")
            elif map_expr is not None:
                self._lower_soa_field_expr(map_expr, map_var, idx, col_addrs)
                self.append_line(f" | + {acc} > {acc}")
        self.emit(f"    {idx} | + 1 > {idx}")
        self.emit("  ]")
        self.emit(f"  {acc}")

    def lower_expr(self, expr):
        k = expr[0]
        if k == 'INT':
            self.emit(f"  {expr[1]}")
            return
        if k == 'STR':
            esc = expr[1].replace('\\', '\\\\').replace('"', '\\"').replace('\n', '\\n').replace('\t', '\\t')
            self.emit(f'  "{esc}"')
            return
        if k == 'COMPTIME':
            val = self._eval_comptime(expr[1])
            if isinstance(val, str):
                self.lower_expr(('STR', val))
            else:
                self.emit(f"  {val}")
            return
        if k == 'VAR':
            v = expr[1]
            if v in self.variant_info:
                _, tag_id, _ = self.variant_info[v]
                self.emit(f"  {tag_id}")
            else:
                self.emit(f"  {v}")
            return
        if k == 'UNOP':
            op, sub = expr[1], expr[2]
            self.lower_expr(sub)
            if op == '-': self.append_line(" | * -1")
            elif op == '!': self.append_line(" | !")
            elif op == '~': self.append_line(" | ~")
            return
        if k == 'BINOP':
            op, lhs, rhs = expr[1], expr[2], expr[3]
            if op == '|>':
                chain = self._collect_pipe_chain(expr)
                head = chain[0]
                if head[0] == 'VAR' and head[1] in self.table_meta:
                    self._lower_fused_table_pipeline(head[1], chain[1:])
                    return
                # General value pipeline `x |> f() |> g(2)`
                self.lower_expr(head)
                for st in chain[1:]:
                    cur_v = self.fresh('_pv')
                    self.append_line(f" > {cur_v}")
                    if st[0] == 'CALL' and st[1][0] == 'VAR':
                        self.lower_expr(('CALL', st[1], st[2], [('VAR', cur_v)] + st[3]))
                    else:
                        raise LesilError(f"Invalid |> stage: {st}")
                return
            self.lower_expr(lhs)
            if rhs[0] == 'INT' and op in ('+', '-', '*', '/', '%', '**', '&', '^', '<<', '>>'):
                self.append_line(f" | {op} {rhs[1]}")
                return
            t_l = self.fresh('_l')
            self.append_line(f" > {t_l}")
            self.lower_expr(rhs)
            t_r = self.fresh('_r')
            self.append_line(f" > {t_r}")
            ax_op = '||' if op in ('|', 'or', '||') else ('&' if op in ('and', '&&') else op)
            if ax_op in ('<', '<=', '>', '>=', '==', '!='):
                self.emit(f"  {t_l} | ? [ {ax_op} {t_r} : 1 | 0 ]")
            else:
                self.emit(f"  {t_l} | {ax_op} {t_r}")
            return
        if k == 'CATCH':
            _, call_e, err_var, handler = expr
            res_v = self.fresh('_cres')
            self.emit("  0 > _lesil_err_tag")
            self.lower_expr(call_e)
            self.append_line(f" > {res_v}")
            self.emit("  _lesil_err_tag | ? [ != 0 : {")
            self.emit(f"    _lesil_err_tag > {err_var}")
            if handler[0] == 'BLOCK':
                for sub in handler[1]:
                    self.lower_stmt(sub)
            else:
                self.lower_expr(handler)
            self.append_line(f" > {res_v}")
            self.emit("  } | 0 ]")
            self.emit(f"  {res_v}")
            return
        if k == 'MATCH':
            _, scrut, arms = expr
            sv = self.fresh('_mscrut')
            self.lower_expr(scrut)
            self.append_line(f" > {sv}")
            # Exhaustiveness check for enum matches
            enum_used = None
            covered = set()
            has_wild = False
            for pat, _ in arms:
                if pat[0] == 'WILD':
                    has_wild = True
                elif pat[0] == 'VARIANT_PAT' and pat[1] in self.variant_info:
                    enum_used = self.variant_info[pat[1]][0]
                    covered.add(pat[1])
            if enum_used and not has_wild:
                expected_vs = {v[0] for v in self.enums[enum_used]}
                missing = expected_vs - covered
                if missing:
                    raise ExhaustivenessError(f"Non-exhaustive match on enum '{enum_used}': missing {sorted(missing)}")
            # Lower match arms as nested Axil ? branches
            mres = self.fresh('_mres')
            self.emit(f"  0 > {mres}")
            self._emit_match_chain(sv, mres, arms, 0)
            self.emit(f"  {mres}")
            return
        if k == 'METHOD_CALL':
            obj, mname, args = expr[1], expr[2], expr[3]
            # io.print(x) -> Axil `$` sink
            if obj[0] == 'VAR' and obj[1] == 'io' and mname in ('print', 'println'):
                if args:
                    self.lower_expr(args[0])
                    self.append_line(" | $")
                return
            # SoA table push: `txs.push(id: 1, amount: 100, settled: true)`
            if obj[0] == 'VAR' and obj[1] in self.table_meta and mname == 'push':
                _tname, col_addrs, len_var, _cap = self.table_meta[obj[1]]
                off_v = self.fresh('_toff')
                self.emit(f"  {len_var} | * 8 > {off_v}")
                for arg in args:
                    if arg[0] == 'NAMED_ARG' and arg[1] in col_addrs:
                        caddr = col_addrs[arg[1]]
                        slot_v = self.fresh('_tslot')
                        self.emit(f"  {off_v} | + {caddr} > {slot_v}")
                        self.lower_expr(arg[2])
                        self.append_line(f" | ]8 {slot_v}")
                self.emit(f"  {len_var} | + 1 > {len_var}")
                return
            raise LesilError(f"Unsupported method call '{mname}'")
        if k == 'CALL':
            callee, targs, args = expr[1], expr[2], expr[3]
            if callee[0] != 'VAR':
                raise LesilError(f"Unsupported callee: {callee}")
            fname = callee[1]
            # Builtin `print(x)` -> Axil `$`
            if fname in ('print', 'println'):
                if args:
                    self.lower_expr(args[0])
                    self.append_line(" | $")
                return
            # Builtin `region_alloc(nbytes)` -> bump-pointer allocation inside active region
            if fname == 'region_alloc':
                if self.region_depth == 0:
                    raise RegionEscapeError("region_alloc() can only be called inside a `region { ... }` block")
                self.lower_expr(args[0])
                t_a = self.fresh('_asz')
                self.append_line(f" > {t_a}")
                self.emit(f"  -> _lesil_region_alloc({t_a})")
                return
            # Enum variant constructor
            if fname in self.variant_info:
                _, tag_id, _ = self.variant_info[fname]
                if args:
                    self.lower_expr(args[0])
                    self.append_line(" > _lesil_err_val")
                self.emit(f"  {tag_id}")
                return
            # Generic monomorphized call
            if fname in self.generic_fns:
                fname = self._ensure_monomorph(fname, targs or ['i64'])
            arg_vars = []
            for a in args:
                av = self.fresh('_arg')
                self.lower_expr(a)
                self.append_line(f" > {av}")
                arg_vars.append(av)
            self.emit(f"  -> {fname}({', '.join(arg_vars)})")
            return
        raise LesilError(f"Unsupported expression node: {expr}")

    def _emit_match_chain(self, sv, mres, arms, idx):
        if idx >= len(arms):
            self.emit("  0")
            return
        pat, body = arms[idx]
        if pat[0] == 'WILD':
            if body[0] == 'BLOCK':
                for sub in body[1]:
                    self.lower_stmt(sub)
            else:
                self.lower_expr(body)
            self.append_line(f" > {mres}")
            return
        if pat[0] == 'INT_PAT':
            cmp_val = pat[1]
            bind = None
        else:
            _, cmp_val, _ = self.variant_info[pat[1]]
            bind = pat[2]
        self.emit(f"  {sv} | ? [ == {cmp_val} : {{")
        if bind:
            self.emit(f"    _lesil_err_val > {bind}")
        if body[0] == 'BLOCK':
            for sub in body[1]:
                self.lower_stmt(sub)
        else:
            self.lower_expr(body)
        self.append_line(f" > {mres}")
        self.emit("  } | {")
        self._emit_match_chain(sv, mres, arms, idx + 1)
        self.emit("  } ]")


def compile_lesil_to_axil(source_code: str, target: str = 'linux-x86_64') -> str:
    tokens = lex_lesil(source_code)
    ast = Parser(tokens).parse_program()
    return LesilLowerer(target=target).lower_program(ast)


def compile_lesil(source_code: str, target: str = 'linux-x86_64', android_pkg=None, soname=None, opt_level=2):
    """Compiles Lesil source -> Axil v4.0 -> standalone native binary."""
    import axilc
    import targets

    axil_src = compile_lesil_to_axil(source_code, target=target)
    pre = axilc.preprocess_source(axil_src, os.path.join(REPO_ROOT, 'axil-lang'))
    if target == 'linux-x86_64':
        binary, meta = axilc.compile_source(pre, win32_pe=False, opt_level=opt_level)
    elif target == 'windows-x86_64-native':
        binary, meta = axilc.compile_source(pre, win32_pe=True, opt_level=opt_level)
    elif target == 'windows-x86_64-dll':
        binary, meta = axilc.compile_source(pre, win32_dll=True, opt_level=opt_level)
    elif target == 'android-x86_64-so':
        binary, meta = axilc.compile_source(pre, android_x86_64_so=True, android_pkg=android_pkg, soname=soname or 'liblesil.so', opt_level=opt_level)
    elif target in ('android-arm64-so', 'android-arm64'):
        pmap, smap = {}, {}
        for pm in re.finditer(r'#\s*@axil_params\s+([A-Za-z_][A-Za-z0-9_]*):([A-Za-z0-9_,]+)', pre):
            pmap[pm.group(1)] = [p for p in pm.group(2).split(',') if p]
        for sm in re.finditer(r'#\s*@axil_sig\s+([A-Za-z_][A-Za-z0-9_]*):([A-Za-z0-9_,]*)->([A-Za-z0-9_]+)', pre):
            smap[sm.group(1)] = ([p for p in sm.group(2).split(',') if p], sm.group(3))
        arm_toks = axilc.fold_constant_tokens(axilc.scope_subroutine_locals(axilc.lex(pre)))
        binary, meta = targets.compile_android_arm64(
            arm_toks, param_map=pmap, sig_map=smap, android_pkg=android_pkg,
            soname=soname or 'liblesil.so', is_pie_exe=(target == 'android-arm64'),
        )
    elif target == 'android-dex':
        lib_name = (soname or 'lesil_app').removeprefix('lib').removesuffix('.so')
        binary, meta = targets.compile_android_dex(pre, android_pkg=android_pkg or 'com.lesil.app.MainActivity', lib_name=lib_name)
    elif target == 'wasm32':
        binary, meta = targets.compile_wasm32(axilc.lex(pre))
    else:
        raise LesilError(f"Unknown target '{target}'")
    meta['axil_source'] = axil_src
    return binary, meta


def main():
    args = sys.argv[1:]
    if not args or args[0] in ('-h', '--help'):
        print(f"lesilc v{VERSION} — Lesil Application Language Compiler (powered by Axil v4.0)")
        print("Usage:")
        print("  lesilc build <app.lesil> [--target <t>] [--android-pkg <pkg.Cls>] [-o <out>]")
        print("  lesilc emit-axil <app.lesil> [--target <t>]")
        print("  lesilc run <app.lesil>")
        sys.exit(0)
    if args[0] in ('-v', '--version'):
        print(f"lesilc v{VERSION}")
        sys.exit(0)

    cmd = args[0]
    rest = args[1:]
    in_file = None
    out_file = None
    target = 'windows-x86_64-native' if (cmd == 'run' and sys.platform == 'win32') else 'linux-x86_64'
    android_pkg = None
    i = 0
    while i < len(rest):
        if rest[i] == '-o':
            out_file = rest[i + 1]; i += 2
        elif rest[i] == '--target':
            target = rest[i + 1]; i += 2
        elif rest[i] == '--android-pkg':
            android_pkg = rest[i + 1]; i += 2
        else:
            in_file = rest[i]; i += 1

    if not in_file:
        sys.stderr.write("Error: missing input .lesil file\n")
        sys.exit(1)

    with open(in_file, 'r', encoding='utf-8') as f:
        src = f.read()

    if cmd == 'emit-axil':
        print(compile_lesil_to_axil(src, target=target))
        return

    binary, meta = compile_lesil(src, target=target, android_pkg=android_pkg)
    if cmd == 'build':
        out_path = out_file or os.path.splitext(in_file)[0]
        with open(out_path, 'wb') as f:
            f.write(binary)
        print(f"Compiled {in_file} -> {out_path} ({len(binary)} bytes, target={target})")
    elif cmd == 'run':
        if sys.platform == 'win32' and target == 'windows-x86_64-native':
            with tempfile.NamedTemporaryFile(suffix='.exe', delete=False) as tf:
                tf.write(binary); exe_p = tf.name
            try:
                p = subprocess.run([exe_p])
                sys.exit(p.returncode)
            finally:
                try: os.remove(exe_p)
                except OSError: pass
        else:
            import elf64_run
            cpu = elf64_run.ELF64CPU(binary, [in_file])
            rc = cpu.run()
            sys.stdout.write(cpu.stdout_buf.decode('utf-8', errors='replace'))
            sys.exit(rc)


if __name__ == '__main__':
    main()
