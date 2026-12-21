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

VERSION = "1.3"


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

        # Memory read/write apertures: [1, [4, [8, ]1, ]4, ]8
        prev_type = tokens[-1].type if tokens else None
        is_sub_open = len(tokens) >= 2 and tokens[-2].type == '::'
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
    def __init__(self, base_vaddr=0x400000, code_offset=128):
        self.code = bytearray()
        self.labels = {}
        self.fixups = []
        self.base_vaddr = base_vaddr
        self.code_offset = code_offset
        self.asm_log = []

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
            else:
                raise ValueError(f"Unknown fixup kind: {kind}")
            disp = target_vaddr - rip
            struct.pack_into('<i', self.code, pos, disp)
        return bytes(self.code)


def emit_print_int_routine(asm, include_newline=True):
    prefix = 'pi' if include_newline else 'pir'
    name = 'print_int' if include_newline else 'print_int_raw'
    asm.label(name)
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
    asm.emit(b'\x0f\x05', 'syscall')
    asm.emit(b'\x48\x83\xc4\x40', 'add rsp, 64')
    asm.emit(b'\x58', 'pop rax ; restore stream head')
    asm.emit(b'\x5d', 'pop rbp')
    asm.emit(b'\xc3', 'ret')


def emit_pow_int_routine(asm):
    asm.label('pow_int')
    asm.emit(b'\x49\x89\xc2', 'mov r10, rax ; base')
    asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; result')
    asm.emit(b'\x48\x85\xdb', 'test rbx, rbx')
    asm.j_cond(0x89, 'pow_loop', 'jns')
    asm.emit(b'\x48\x31\xc0', 'xor rax, rax ; negative exp -> 0')
    asm.emit(b'\xc3', 'ret')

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
    asm.emit(b'\xc3', 'ret')


BINARY_OPS = {'+', '-', '*', '/', '%', '&', '^', '||', '<<', '>>', '**'}
UNARY_OPS = {'~', '!', '++', '--'}
MEM_READ_OPS = {'[1', '[4', '[8'}
MEM_WRITE_OPS = {']1', ']4', ']8'}


def compile_source(source_code):
    tokens = lex(source_code)
    asm = Assembler()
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

    def store_symbol(id_tok, current_type):
        if id_tok.val not in symbols:
            if len(symbols) >= max_stack_slots:
                raise MemoryError(f"Stack frame limit ({max_stack_slots} variables) exceeded at line {id_tok.line}:{id_tok.col}")
            stk_off = 8 * (len(symbols) + 1)
        else:
            stk_off, _ = symbols[id_tok.val]
        symbols[id_tok.val] = (stk_off, current_type)
        emit_rbp_mem(0x48, 0x89, 0, stk_off, f"mov [rbp - {stk_off}], rax ; > {id_tok.val}")

    def load_operand(t):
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
            emit_rbp_mem(0x48, 0x3b, 0, stk_off, f"cmp rax, [rbp - {stk_off}] ; {t.val}")
        else:
            raise SyntaxError(f"Invalid comparison operand '{t.val}' at line {t.line}:{t.col}")

    def emit_load_head(t):
        nonlocal stream_type, last_string_literal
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
        elif t.type == 'STRING':
            off = add_rodata_string(t.val.encode('utf-8'))
            preview = t.val.replace('\n', '\\n')[:24]
            asm.lea_rip_rodata(off, f"; '{preview}'")
            stream_type = 'STRING'
            last_string_literal = t.val
        elif t.type == 'IDENT':
            stk_off, sym_type = lookup_symbol(t)
            emit_rbp_mem(0x48, 0x8b, 0, stk_off, f"mov rax, [rbp - {stk_off}] ; {t.val}")
            stream_type = sym_type
            last_string_literal = None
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
            else:
                load_operand(val_tok)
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
        elif val_tok.type == 'IDENT' and op in ('+', '-', '*', '&', '||', '^'):
            stk_off, _ = lookup_symbol(val_tok)
            if op == '+':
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
        stream_type = 'INT'
        last_string_literal = None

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

    def emit_exit_sink():
        asm.emit(b'\x48\x89\xc7', 'mov rdi, rax ; custom exit code')
        asm.emit(b'\xb8\x3c\x00\x00\x00', 'mov eax, 60 ; sys_exit')
        asm.emit(b'\x0f\x05', 'syscall')

    def emit_error_sink(err_tok):
        if stream_type == 'STRING':
            asm.emit(b'\x48\x8b\x10', 'mov rdx, [rax] ; err len')
            asm.emit(b'\x48\x8d\x70\x08', 'lea rsi, [rax + 8] ; err buf')
            asm.emit(b'\x48\xc7\xc7\x02\x00\x00\x00', 'mov rdi, 2 ; stderr')
            asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; sys_write')
            asm.emit(b'\x0f\x05', 'syscall')
        asm.emit(b'\x48\xc7\xc7\x01\x00\x00\x00', 'mov rdi, 1 ; exit 1')
        asm.emit(b'\x48\xc7\xc0\x3c\x00\x00\x00', 'mov rax, 60 ; sys_exit')
        asm.emit(b'\x0f\x05', 'syscall')

    def emit_mem_read(op_tok):
        nonlocal stream_type, last_string_literal
        op = op_tok.type
        if op == '[1':
            asm.emit(b'\x48\x0f\xb6\x00', 'movzx rax, byte [rax]')
        elif op == '[4':
            asm.emit(b'\x8b\x00', 'mov eax, dword [rax]')
        elif op == '[8':
            asm.emit(b'\x48\x8b\x00', 'mov rax, qword [rax]')
        stream_type = 'INT'
        last_string_literal = None

    def emit_mem_write(op_tok, addr_tok):
        if addr_tok.type == 'IDENT':
            stk_off, _ = lookup_symbol(addr_tok)
            emit_rbp_mem(0x48, 0x8b, 7, stk_off, f"mov rdi, [rbp - {stk_off}] ; {addr_tok.val}")
        elif addr_tok.type == 'INT':
            v = addr_tok.val
            if 0 < v <= 0xFFFFFFFF:
                asm.emit(b'\xbf' + struct.pack('<I', v), f"mov edi, {v}")
            else:
                asm.emit(b'\x48\xbf' + struct.pack('<q', v), f"mov rdi, {v}")
        else:
            raise SyntaxError(f"Invalid memory write address '{addr_tok.val}' at line {addr_tok.line}:{addr_tok.col}")
        op = op_tok.type
        if op == ']1':
            asm.emit(b'\x88\x07', 'mov byte [rdi], al')
        elif op == ']4':
            asm.emit(b'\x89\x07', 'mov dword [rdi], eax')
        elif op == ']8':
            asm.emit(b'\x48\x89\x07', 'mov qword [rdi], rax')

    def emit_sub_call(name_tok):
        nonlocal stream_type, last_string_literal
        called_subs.append(name_tok)
        asm.call(f'sub_{name_tok.val}')
        stream_type = 'INT'
        last_string_literal = None

    def emit_syscall_args(arg_tokens, sys_tok):
        nonlocal stream_type, last_string_literal
        if len(arg_tokens) > 4:
            raise SyntaxError(f"Syscall $$ accepts at most 4 arguments at line {sys_tok.line}:{sys_tok.col}")
        reg_specs = [
            ('rdi', b'\x48\x31\xff', b'\x48\xbf', b'\x48\x8b\xbd'),
            ('rsi', b'\x48\x31\xf6', b'\x48\xbe', b'\x48\x8b\xb5'),
            ('rdx', b'\x48\x31\xd2', b'\x48\xba', b'\x48\x8b\x95'),
            ('r10', b'\x4d\x31\xd2', b'\x49\xba', b'\x4c\x8b\x95'),
        ]
        for idx, (reg_name, xor_op, imm_op, mem_op) in enumerate(reg_specs):
            if idx >= len(arg_tokens):
                asm.emit(xor_op, f"xor {reg_name}, {reg_name}")
            else:
                at = arg_tokens[idx]
                if at.type == 'INT':
                    asm.emit(imm_op + struct.pack('<q', at.val), f"mov {reg_name}, {at.val}")
                elif at.type == 'IDENT':
                    stk_off, _ = lookup_symbol(at)
                    asm.emit(mem_op + struct.pack('<i', -stk_off), f"mov {reg_name}, [rbp - {stk_off}] ; {at.val}")
                elif at.type == 'STRING':
                    off = add_rodata_string(at.val.encode('utf-8'))
                    asm.lea_rip_rodata_reg(reg_name, off + 8, f"; cstr '{at.val[:20]}'")
                else:
                    raise SyntaxError(f"Invalid syscall argument '{at.val}' at line {at.line}:{at.col}")
        asm.emit(b'\x0f\x05', 'syscall')
        stream_type = 'INT'
        last_string_literal = None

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
        asm.lea_rip_rodata(off, f"; '{s_text.replace(chr(10), '\\\\n')[:20]}'")
        asm.emit(b'\x48\x8b\x10', 'mov rdx, [rax] ; len')
        asm.emit(b'\x48\x8d\x70\x08', 'lea rsi, [rax + 8] ; buf')
        asm.emit(b'\x48\xc7\xc7\x01\x00\x00\x00', 'mov rdi, 1 ; stdout')
        asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; sys_write')
        asm.emit(b'\x0f\x05', 'syscall')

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
                        asm.emit(b'\x48\x8b\x85' + struct.pack('<i', -stk_off), f"mov rax, [rbp - {stk_off}] ; interp {var_name}")
                        if sym_t == 'INT':
                            asm.call('print_int_raw')
                            needs_print_int_raw = True
                        else:
                            asm.emit(b'\x48\x8b\x10', 'mov rdx, [rax] ; len')
                            asm.emit(b'\x48\x8d\x70\x08', 'lea rsi, [rax + 8] ; buf')
                            asm.emit(b'\x48\xc7\xc7\x01\x00\x00\x00', 'mov rdi, 1 ; stdout')
                            asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; sys_write')
                            asm.emit(b'\x0f\x05', 'syscall')
                    else:
                        emit_write_rodata(seg)
                asm.emit(b'\x58', 'pop rax ; restore string ptr')
            else:
                asm.emit(b'\x50', 'push rax ; preserve string ptr')
                asm.emit(b'\x48\x8b\x10', 'mov rdx, [rax] ; len')
                asm.emit(b'\x48\x8d\x70\x08', 'lea rsi, [rax + 8] ; buf')
                asm.emit(b'\x48\xc7\xc7\x01\x00\x00\x00', 'mov rdi, 1 ; stdout')
                asm.emit(b'\x48\xc7\xc0\x01\x00\x00\x00', 'mov rax, 1 ; sys_write')
                asm.emit(b'\x0f\x05', 'syscall')
                asm.emit(b'\x58', 'pop rax ; restore string ptr')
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
        stream_type = result_type
        last_string_literal = None

    def compile_block_body():
        nonlocal stream_type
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
                emit_sub_call(consume('IDENT'))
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

    def compile_sub_def():
        nonlocal stream_type
        consume('::')
        name_tok = consume('IDENT')
        consume('[')
        if name_tok.val in defined_subs:
            raise SyntaxError(f"Duplicate subroutine definition '{name_tok.val}' at line {name_tok.line}:{name_tok.col}")
        defined_subs.add(name_tok.val)
        lbl_skip = gen_label(f'sub_skip_{name_tok.val}')
        asm.jmp(lbl_skip)
        asm.label(f'sub_{name_tok.val}')
        saved_type = stream_type
        stream_type = 'INT'
        compile_block_body()
        consume(']')
        asm.emit(b'\xc3', f'ret ; end ::{name_tok.val}')
        asm.label(lbl_skip)
        stream_type = saved_type

    def compile_loop():
        nonlocal stream_type
        consume('@')
        consume('[')
        cmp_tok = consume('CMP') if peek().type == 'CMP' else consume('>')
        cmp_val_tok = consume()
        consume(':')

        lbl_loop_top = gen_label('loop_top')
        lbl_loop_exit = gen_label('loop_exit')

        asm.label(lbl_loop_top)
        emit_cmp_rax(cmp_val_tok)

        inv_cond_map = {
            '<': (0x8D, 'jge'),
            '<=': (0x8F, 'jg'),
            '>': (0x8E, 'jle'),
            '>=': (0x8C, 'jl'),
            '==': (0x85, 'jne'),
            '!=': (0x84, 'je')
        }
        if cmp_tok.val not in inv_cond_map:
            raise SyntaxError(f"Unsupported loop comparison '{cmp_tok.val}' at line {cmp_tok.line}")
        inv_opc, inv_mnem = inv_cond_map[cmp_tok.val]
        asm.j_cond(inv_opc, lbl_loop_exit, inv_mnem)

        compile_block_body()

        consume(']')
        asm.jmp(lbl_loop_top)
        asm.label(lbl_loop_exit)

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
    asm.emit(b'\x0f\x05', 'syscall')

    if needs_print_int:
        emit_print_int_routine(asm, include_newline=True)
    if needs_print_int_raw:
        emit_print_int_routine(asm, include_newline=False)
    if needs_pow_int:
        emit_pow_int_routine(asm)

    code_offset = 128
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
        'symbols': symbols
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
        print("  --readelf        Decode and print ELF64 headers and segments")
        print("  --dump-asm       Print generated x86-64 assembly instructions")
        print("  --dump-hex       Print binary hexdump")
        print("  --dump-tokens    Display lexical token stream")
        print("  -v, --version    Display compiler version")
        sys.exit(0)

    if '-v' in args or '--version' in args:
        print(f"axilc v{VERSION}")
        sys.exit(0)

    input_file = None
    output_file = None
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
        src = f.read()

    if '--dump-tokens' in flags:
        print("--- Lexical Token Stream ---")
        for tok in lex(src):
            print(f"  {tok}")

    try:
        binary_bytes, meta = compile_source(src)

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
