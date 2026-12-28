#!/usr/bin/env python3
"""
Minimal Linux x86-64 ELF64 Executor for Axil Verification.
Loads a real ELF64 binary (validating ELF64/PT_LOAD headers, zero-filled .bss,
and Linux _start argc/argv stack layout) and executes x86-64 machine code
with Linux x86-64 syscalls (read=0, write=1, close=3, exit=60, openat=257).
"""

import os
import struct
import sys

MASK64 = 0xFFFFFFFFFFFFFFFF
MASK32 = 0xFFFFFFFF
SIGN64 = 0x8000000000000000


def s64(v):
    v &= MASK64
    return v - (1 << 64) if (v & SIGN64) else v


def s32(v):
    v &= MASK32
    return v - (1 << 32) if (v & 0x80000000) else v


class ELF64CPU:
    def __init__(self, binary_bytes, argv, max_steps=50_000_000):
        self.max_steps = max_steps
        self.stdout_buf = bytearray()
        self.stderr_buf = bytearray()
        self.exit_code = None

        # Parse ELF64 header
        if len(binary_bytes) < 64 or binary_bytes[:4] != b'\x7fELF':
            raise ValueError("Not an ELF binary")
        ehdr = struct.unpack_from('<16sHHIQQQIHHHHHH', binary_bytes, 0)
        ident, e_type, e_mach, e_ver, e_entry, e_phoff, _, _, _, e_phentsize, e_phnum, _, _, _ = ehdr
        if ident[4] != 2 or e_mach != 0x3E or e_type != 2:
            raise ValueError(f"Unsupported ELF64 executable: class={ident[4]} mach={e_mach} type={e_type}")

        # Parse all PT_LOAD segments (supports W^X separated R-X code + RW- .bss)
        self.base_vaddr = None
        self.mem = None
        self.segments = []  # list of (vaddr, bytearray, p_flags)
        for i in range(e_phnum):
            ph = struct.unpack_from('<IIQQQQQQ', binary_bytes, e_phoff + i * e_phentsize)
            p_type, p_flags, p_offset, p_vaddr, p_paddr, p_filesz, p_memsz, p_align = ph
            if p_type == 1:
                seg_buf = bytearray(p_memsz)
                if p_filesz > 0:
                    seg_buf[:p_filesz] = binary_bytes[p_offset:p_offset + p_filesz]
                self.segments.append((p_vaddr, seg_buf, p_flags))
                if p_vaddr <= e_entry < p_vaddr + p_memsz:
                    self.base_vaddr = p_vaddr
                    self.mem = seg_buf
        if self.mem is None:
            raise ValueError("No executable PT_LOAD segment containing e_entry found")

        # Stack region: 0x7FFF0000 .. 0x80000000 (64 KB)
        self.stack_base = 0x7FFF0000
        self.stack_size = 0x10000
        self.stack = bytearray(self.stack_size)

        # Populate Linux _start stack: strings at top, then [argc, argv[0..], NULL]
        sp = self.stack_base + self.stack_size - 8
        arg_ptrs = []
        for a in argv:
            raw = a.encode('utf-8') + b'\x00'
            sp -= len(raw)
            self.write_mem(sp, raw)
            arg_ptrs.append(sp)
        sp &= ~0xF
        # Push NULL terminator, argv pointers in reverse, then argc
        entries = [len(argv)] + arg_ptrs + [0]
        sp -= 8 * len(entries)
        for idx, val in enumerate(entries):
            self.write_u64(sp + idx * 8, val)

        # Registers: rax=0, rcx=1, rdx=2, rbx=3, rsp=4, rbp=5, rsi=6, rdi=7, r8..r15=8..15
        self.regs = [0] * 16
        self.xmms = [0] * 16
        self.regs[4] = sp
        self.rip = e_entry

        # Flags
        self.zf = False
        self.sf = False
        self.of = False
        self.cf = False

        # Open file descriptors (fd >= 3)
        self.fds = {}
        self.next_fd = 3
        self.steps = 0

    def _resolve(self, addr, size, write=False):
        for sbase, sbuf, sflags in self.segments:
            if sbase <= addr and addr + size <= sbase + len(sbuf):
                if write and not (sflags & 2):
                    raise MemoryError(f"W^X write violation at read-only address 0x{addr:x} RIP=0x{self.rip:x}")
                return sbuf, addr - sbase
        if self.stack_base <= addr and addr + size <= self.stack_base + self.stack_size:
            return self.stack, addr - self.stack_base
        if hasattr(self, '_mmaps'):
            for mbase, mbuf in self._mmaps:
                if mbase <= addr and addr + size <= mbase + len(mbuf):
                    return mbuf, addr - mbase
        raise MemoryError(f"Segmentation fault at 0x{addr:x} (size={size}) RIP=0x{self.rip:x}")

    def read_mem(self, addr, size):
        buf, off = self._resolve(addr, size, write=False)
        return bytes(buf[off:off + size])

    def write_mem(self, addr, data):
        buf, off = self._resolve(addr, len(data), write=True)
        buf[off:off + len(data)] = data

    def write_u8(self, addr, val):
        buf, off = self._resolve(addr, 1, write=True)
        buf[off] = val & 0xFF

    def write_u16(self, addr, val):
        buf, off = self._resolve(addr, 2, write=True)
        struct.pack_into('<H', buf, off, val & 0xFFFF)

    def write_u32(self, addr, val):
        buf, off = self._resolve(addr, 4, write=True)
        struct.pack_into('<I', buf, off, val & MASK32)

    def write_u64(self, addr, val):
        buf, off = self._resolve(addr, 8, write=True)
        struct.pack_into('<Q', buf, off, val & MASK64)

    def read_u8(self, addr):
        buf, off = self._resolve(addr, 1)
        return buf[off]

    def read_u16(self, addr):
        buf, off = self._resolve(addr, 2)
        return struct.unpack_from('<H', buf, off)[0]

    def read_u32(self, addr):
        buf, off = self._resolve(addr, 4)
        return struct.unpack_from('<I', buf, off)[0]

    def read_u64(self, addr):
        buf, off = self._resolve(addr, 8)
        return struct.unpack_from('<Q', buf, off)[0]

    def read_cstr(self, addr):
        out = bytearray()
        while True:
            b = self.read_u8(addr)
            if b == 0:
                break
            out.append(b)
            addr += 1
        return out.decode('utf-8')

    def set_flags_cmp64(self, a, b):
        ua, ub = a & MASK64, b & MASK64
        sa, sb = s64(ua), s64(ub)
        res = (ua - ub) & MASK64
        sres = s64(res)
        self.zf = (res == 0)
        self.sf = (sres < 0)
        self.cf = (ua < ub)
        self.of = ((sa < 0) != (sb < 0)) and ((sa < 0) != (sres < 0))

    def set_flags_add64(self, a, b, cin=0):
        ua, ub = a & MASK64, b & MASK64
        sa, sb = s64(ua), s64(ub)
        full = ua + ub + (1 if cin else 0)
        res = full & MASK64
        sres = s64(res)
        self.zf = (res == 0)
        self.sf = (sres < 0)
        self.cf = (full > MASK64)
        self.of = ((sa >= 0) == (sb >= 0)) and ((sa >= 0) != (sres >= 0))
        return res

    def set_flags_sbb64(self, a, b, bin_cf=0):
        ua, ub = a & MASK64, b & MASK64
        sa, sb = s64(ua), s64(ub)
        borrow = 1 if bin_cf else 0
        res = (ua - ub - borrow) & MASK64
        sres = s64(res)
        self.zf = (res == 0)
        self.sf = (sres < 0)
        self.cf = (ua < (ub + borrow))
        self.of = ((sa < 0) != (sb < 0)) and ((sa < 0) != (sres < 0))
        return res

    def set_flags_incdec64(self, a, delta):
        ua = a & MASK64
        sa = s64(ua)
        res = (ua + delta) & MASK64
        sres = s64(res)
        self.zf = (res == 0)
        self.sf = (sres < 0)
        if delta > 0:
            self.of = (ua == 0x7FFFFFFFFFFFFFFF)
        else:
            self.of = (ua == 0x8000000000000000)
        return res

    def set_flags_logic(self, val, bits=64):
        if bits == 64:
            v = val & MASK64
            self.zf = (v == 0)
            self.sf = bool(v & SIGN64)
        elif bits == 32:
            v = val & MASK32
            self.zf = (v == 0)
            self.sf = bool(v & 0x80000000)
        else:
            v = val & 0xFF
            self.zf = (v == 0)
            self.sf = bool(v & 0x80)
        self.of = False
        self.cf = False

    def cond(self, cc):
        if cc == 0x0: return self.of                         # o
        if cc == 0x1: return not self.of                     # no
        if cc == 0x2: return self.cf                         # b/c/nae
        if cc == 0x3: return not self.cf                     # ae/nb/nc
        if cc == 0x4: return self.zf                         # e/z
        if cc == 0x5: return not self.zf                     # ne/nz
        if cc == 0x6: return self.cf or self.zf              # be/na
        if cc == 0x7: return (not self.cf) and (not self.zf) # a/nbe
        if cc == 0x8: return self.sf                         # s
        if cc == 0x9: return not self.sf                     # ns
        if cc == 0xC: return self.sf != self.of              # l
        if cc == 0xD: return self.sf == self.of              # ge
        if cc == 0xE: return self.zf or (self.sf != self.of) # le
        if cc == 0xF: return (not self.zf) and (self.sf == self.of) # g
        raise NotImplementedError(f"Condition code 0x{cc:x}")

    def handle_syscall(self):
        num = self.regs[0]
        rdi, rsi, rdx, r10 = self.regs[7], self.regs[6], self.regs[2], self.regs[10]
        r8, r9 = self.regs[8], self.regs[9]
        if num == 0:  # sys_read(fd, buf, count)
            if rdi in self.fds:
                data = self.fds[rdi].read(rdx)
                self.write_mem(rsi, data)
                self.regs[0] = len(data)
            else:
                self.regs[0] = (-9) & MASK64  # EBADF
        elif num == 1:  # sys_write(fd, buf, count)
            data = self.read_mem(rsi, rdx)
            if rdi == 1:
                self.stdout_buf.extend(data)
                self.regs[0] = len(data)
            elif rdi == 2:
                self.stderr_buf.extend(data)
                self.regs[0] = len(data)
            elif rdi in self.fds:
                self.fds[rdi].write(data)
                self.regs[0] = len(data)
            else:
                self.regs[0] = (-9) & MASK64
        elif num == 3:  # sys_close(fd)
            if rdi in self.fds:
                self.fds[rdi].close()
                del self.fds[rdi]
                self.regs[0] = 0
            else:
                self.regs[0] = (-9) & MASK64
        elif num == 9:  # sys_mmap(addr, length, prot, flags, fd, offset)
            if not hasattr(self, '_mmap_top'):
                self._mmap_top = 0x10000000
                self._mmaps = []
            length = (rsi + 0xFFF) & ~0xFFF if rsi else 0x1000
            addr = self._mmap_top
            self._mmap_top += length
            self._mmaps.append((addr, bytearray(length)))
            self.regs[0] = addr
        elif num == 60:  # sys_exit(code)
            self.exit_code = rdi & 0xFF
        elif num == 257:  # sys_openat(dirfd, path, flags, mode)
            path = self.read_cstr(rsi)
            # Linux flags: O_RDONLY=0, O_WRONLY=1, O_CREAT=0x40(64), O_TRUNC=0x200(512)
            # Note: 0o1101 = 577 = O_WRONLY | O_CREAT | O_TRUNC
            try:
                if (rdx & 3) == 0:
                    f = open(path, 'rb')
                else:
                    mode_str = 'wb' if (rdx & 0x240) else 'r+b'
                    parent = os.path.dirname(path)
                    if parent:
                        os.makedirs(parent, exist_ok=True)
                    f = open(path, mode_str)
                fd = self.next_fd
                self.next_fd += 1
                self.fds[fd] = f
                self.regs[0] = fd
            except OSError:
                self.regs[0] = (-2) & MASK64  # ENOENT
        else:
            raise NotImplementedError(f"Unsupported Linux syscall {num} at RIP=0x{self.rip:x}")

    def decode_modrm_ea(self, modrm, rex_b, rex_x):
        mod = (modrm >> 6) & 3
        rm = (modrm & 7) | (8 if rex_b else 0)
        if mod == 3:
            return None, rm
        if (rm & 7) == 4:  # SIB
            sib = self.read_u8(self.rip); self.rip += 1
            base = (sib & 7) | (8 if rex_b else 0)
            index = ((sib >> 3) & 7) | (8 if rex_x else 0)
            scale = 1 << ((sib >> 6) & 3)
            if mod == 0 and (sib & 7) == 5:
                ea = s32(self.read_u32(self.rip)); self.rip += 4
            else:
                ea = self.regs[base]
            if index != 4:
                ea += self.regs[index] * scale
        elif mod == 0 and (rm & 7) == 5:  # RIP-relative
            disp = s32(self.read_u32(self.rip)); self.rip += 4
            return (self.rip + disp) & MASK64, None
        else:
            ea = self.regs[rm]
        if mod == 1:
            d = self.read_u8(self.rip); self.rip += 1
            ea += d - 256 if d >= 128 else d
        elif mod == 2:
            ea += s32(self.read_u32(self.rip)); self.rip += 4
        return ea & MASK64, None

    def run(self):
        steps = 0
        mem = self.mem
        base = self.base_vaddr
        regs = self.regs

        while self.exit_code is None:
            steps += 1
            if steps > self.max_steps:
                raise RuntimeError(f"Execution exceeded {self.max_steps} steps at RIP=0x{self.rip:x}")

            ip = self.rip
            b = mem[ip - base]
            self.rip = ip + 1
            op_size_16 = False
            rep_prefix = False
            while b in (0xF0, 0x66, 0xF3):
                if b == 0x66:
                    op_size_16 = True
                elif b == 0xF3:
                    rep_prefix = True
                b = mem[self.rip - base]
                self.rip += 1

            rex_w = rex_r = rex_x = rex_b = 0
            if 0x40 <= b <= 0x4F:
                rex_w = (b >> 3) & 1
                rex_r = (b >> 2) & 1
                rex_x = (b >> 1) & 1
                rex_b = b & 1
                b = mem[self.rip - base]
                self.rip += 1

            if b == 0x90 or b == 0xFC:  # nop / cld
                continue
            elif b == 0xA4 and rep_prefix:  # rep movsb
                cnt = regs[1] & MASK64
                if cnt > 0:
                    data = self.read_mem(regs[6], cnt)
                    self.write_mem(regs[7], data)
                    regs[6] = (regs[6] + cnt) & MASK64
                    regs[7] = (regs[7] + cnt) & MASK64
                    regs[1] = 0
                continue
            elif 0x50 <= b <= 0x57:  # push r64
                r = (b - 0x50) | (8 if rex_b else 0)
                regs[4] = (regs[4] - 8) & MASK64
                self.write_u64(regs[4], regs[r])
            elif 0x58 <= b <= 0x5F:  # pop r64
                r = (b - 0x58) | (8 if rex_b else 0)
                regs[r] = self.read_u64(regs[4])
                regs[4] = (regs[4] + 8) & MASK64
            elif b == 0xC3:  # ret
                self.rip = self.read_u64(regs[4])
                regs[4] = (regs[4] + 8) & MASK64
            elif b == 0xE8:  # call rel32
                disp = s32(self.read_u32(self.rip)); self.rip += 4
                regs[4] = (regs[4] - 8) & MASK64
                self.write_u64(regs[4], self.rip)
                self.rip = (self.rip + disp) & MASK64
            elif b == 0xE9:  # jmp rel32
                disp = s32(self.read_u32(self.rip)); self.rip += 4
                self.rip = (self.rip + disp) & MASK64
            elif 0xB8 <= b <= 0xBF:  # mov r64, imm64 or mov r32, imm32
                r = (b - 0xB8) | (8 if rex_b else 0)
                if rex_w:
                    regs[r] = self.read_u64(self.rip); self.rip += 8
                else:
                    regs[r] = self.read_u32(self.rip); self.rip += 4
            elif b == 0xC7:  # mov r/m64, imm32 (sign-extended)
                modrm = mem[self.rip - base]; self.rip += 1
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                imm = s32(self.read_u32(self.rip)); self.rip += 4
                if ea is None:
                    regs[rm] = (imm & MASK64) if rex_w else (imm & MASK32)
                else:
                    if rex_w: self.write_u64(ea, imm)
                    else: self.write_u32(ea, imm)
            elif b == 0xC6:  # mov r/m8, imm8
                modrm = mem[self.rip - base]; self.rip += 1
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                imm = mem[self.rip - base]; self.rip += 1
                if ea is None:
                    regs[rm] = (regs[rm] & ~0xFF) | imm
                else:
                    self.write_u8(ea, imm)
            elif 0x70 <= b <= 0x7F:  # jcc rel8
                d = mem[self.rip - base]; self.rip += 1
                disp = d - 256 if d >= 128 else d
                if self.cond(b & 0xF):
                    self.rip = (self.rip + disp) & MASK64
            elif b == 0xC4:  # 3-byte VEX (vmovq xmm, r64 / vmovq r64, xmm)
                b1 = mem[self.rip - base]; b2 = mem[self.rip - base + 1]; opv = mem[self.rip - base + 2]; modrm = mem[self.rip - base + 3]
                self.rip += 4
                v_r = 0 if (b1 & 0x80) else 8
                v_b = 0 if (b1 & 0x20) else 8
                xreg = ((modrm >> 3) & 7) | v_r
                grm = (modrm & 7) | v_b
                if (b1 & 0x1F) == 1 and (b2 & 0x83) == 0x81 and (modrm >> 6) == 3 and opv == 0x6E:
                    self.xmms[xreg] = regs[grm] & MASK64
                elif (b1 & 0x1F) == 1 and (b2 & 0x83) == 0x81 and (modrm >> 6) == 3 and opv == 0x7E:
                    regs[grm] = self.xmms[xreg] & MASK64
                else:
                    raise NotImplementedError(f"Unsupported VEX 0xC4 op 0x{opv:02x} at RIP=0x{ip:x}")
            elif b == 0x89:  # mov r/m, r
                modrm = mem[self.rip - base]; self.rip += 1
                reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                if ea is None:
                    if op_size_16 and not rex_w:
                        regs[rm] = (regs[rm] & ~0xFFFF) | (regs[reg] & 0xFFFF)
                    else:
                        regs[rm] = regs[reg] if rex_w else (regs[reg] & MASK32)
                else:
                    if rex_w: self.write_u64(ea, regs[reg])
                    elif op_size_16: self.write_u16(ea, regs[reg])
                    else: self.write_u32(ea, regs[reg])
            elif b == 0x8B:  # mov r, r/m
                modrm = mem[self.rip - base]; self.rip += 1
                reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                if ea is None:
                    regs[reg] = regs[rm] if rex_w else (regs[rm] & MASK32)
                else:
                    regs[reg] = self.read_u64(ea) if rex_w else self.read_u32(ea)
            elif b == 0x88:  # mov r/m8, r8
                modrm = mem[self.rip - base]; self.rip += 1
                reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                val = regs[reg] & 0xFF
                if ea is None:
                    regs[rm] = (regs[rm] & ~0xFF) | val
                else:
                    self.write_u8(ea, val)
            elif b == 0x8D:  # lea r64, m
                modrm = mem[self.rip - base]; self.rip += 1
                reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                ea, _ = self.decode_modrm_ea(modrm, rex_b, rex_x)
                regs[reg] = ea
            elif b in (0x01, 0x09, 0x11, 0x19, 0x21, 0x29, 0x31, 0x39, 0x85):  # ALU r/m, r
                modrm = mem[self.rip - base]; self.rip += 1
                reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                dst = regs[rm] if ea is None else (self.read_u64(ea) if rex_w else self.read_u32(ea))
                src = regs[reg]
                if not rex_w:
                    dst &= MASK32; src &= MASK32
                if b == 0x01:   res = self.set_flags_add64(dst, src, 0)
                elif b == 0x11: res = self.set_flags_add64(dst, src, self.cf)
                elif b == 0x19: res = self.set_flags_sbb64(dst, src, self.cf)
                elif b == 0x09: res = dst | src; self.set_flags_logic(res, 64 if rex_w else 32)
                elif b == 0x21: res = dst & src; self.set_flags_logic(res, 64 if rex_w else 32)
                elif b == 0x29: self.set_flags_cmp64(dst, src); res = dst - src
                elif b == 0x31: res = dst ^ src; self.set_flags_logic(res, 64 if rex_w else 32)
                elif b == 0x39: self.set_flags_cmp64(dst, src); continue
                elif b == 0x85: self.set_flags_logic(dst & src, 64 if rex_w else 32); continue
                if ea is None:
                    regs[rm] = (res & MASK64) if rex_w else (res & MASK32)
                else:
                    if rex_w: self.write_u64(ea, res)
                    else: self.write_u32(ea, res)
            elif b in (0x03, 0x0B, 0x13, 0x1B, 0x23, 0x2B, 0x33, 0x3B):  # ALU r, r/m
                modrm = mem[self.rip - base]; self.rip += 1
                reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                src = regs[rm] if ea is None else (self.read_u64(ea) if rex_w else self.read_u32(ea))
                dst = regs[reg]
                if not rex_w:
                    dst &= MASK32; src &= MASK32
                if b == 0x03:   res = self.set_flags_add64(dst, src, 0)
                elif b == 0x13: res = self.set_flags_add64(dst, src, self.cf)
                elif b == 0x1B: res = self.set_flags_sbb64(dst, src, self.cf)
                elif b == 0x0B: res = dst | src; self.set_flags_logic(res, 64 if rex_w else 32)
                elif b == 0x23: res = dst & src; self.set_flags_logic(res, 64 if rex_w else 32)
                elif b == 0x2B: self.set_flags_cmp64(dst, src); res = dst - src
                elif b == 0x33: res = dst ^ src; self.set_flags_logic(res, 64 if rex_w else 32)
                elif b == 0x3B: self.set_flags_cmp64(dst, src); continue
                regs[reg] = (res & MASK64) if rex_w else (res & MASK32)
            elif b in (0x05, 0x0D, 0x25, 0x2D, 0x35, 0x3D):  # ALU rax, imm32 (sign-ext)
                imm = s32(self.read_u32(self.rip)); self.rip += 4
                dst = regs[0] if rex_w else (regs[0] & MASK32)
                if b == 0x05:   res = self.set_flags_add64(dst, imm, 0)
                elif b == 0x0D: res = dst | (imm & MASK64); self.set_flags_logic(res, 64 if rex_w else 32)
                elif b == 0x25: res = dst & (imm & MASK64); self.set_flags_logic(res, 64 if rex_w else 32)
                elif b == 0x2D: self.set_flags_cmp64(dst, imm); res = dst - imm
                elif b == 0x35: res = dst ^ (imm & MASK64); self.set_flags_logic(res, 64 if rex_w else 32)
                elif b == 0x3D: self.set_flags_cmp64(dst, imm); continue
                regs[0] = (res & MASK64) if rex_w else (res & MASK32)
            elif b in (0x69, 0x6B):  # imul r64, r/m64, imm32/imm8
                modrm = mem[self.rip - base]; self.rip += 1
                reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                src = regs[rm] if ea is None else self.read_u64(ea)
                if b == 0x69:
                    imm = s32(self.read_u32(self.rip)); self.rip += 4
                else:
                    d = mem[self.rip - base]; self.rip += 1
                    imm = d - 256 if d >= 128 else d
                regs[reg] = (s64(src) * imm) & MASK64
            elif b == 0xC1:  # shift r/m64, imm8
                modrm = mem[self.rip - base]; self.rip += 1
                sub = (modrm >> 3) & 7
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                cnt = mem[self.rip - base] & 63; self.rip += 1
                val = regs[rm] if ea is None else self.read_u64(ea)
                if sub == 4: res = (val << cnt) & MASK64
                elif sub == 5: res = (val & MASK64) >> cnt
                elif sub == 7: res = (s64(val) >> cnt) & MASK64
                else: raise NotImplementedError(f"0xC1 /{sub}")
                if ea is None: regs[rm] = res
                else: self.write_u64(ea, res)
            elif b in (0x81, 0x83):  # ALU r/m64, imm32/imm8
                modrm = mem[self.rip - base]; self.rip += 1
                sub = (modrm >> 3) & 7
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                if b == 0x81:
                    imm = s32(self.read_u32(self.rip)); self.rip += 4
                else:
                    d = mem[self.rip - base]; self.rip += 1
                    imm = d - 256 if d >= 128 else d
                dst = regs[rm] if ea is None else self.read_u64(ea)
                if sub == 0: res = self.set_flags_add64(dst, imm, 0)
                elif sub == 1: res = (dst | (imm & MASK64)) & MASK64; self.set_flags_logic(res, 64)
                elif sub == 2: res = self.set_flags_add64(dst, imm, self.cf)
                elif sub == 3: res = self.set_flags_sbb64(dst, imm, self.cf)
                elif sub == 4: res = (dst & (imm & MASK64)) & MASK64; self.set_flags_logic(res, 64)
                elif sub == 5: self.set_flags_cmp64(dst, imm); res = (dst - imm) & MASK64
                elif sub == 6: res = (dst ^ (imm & MASK64)) & MASK64; self.set_flags_logic(res, 64)
                elif sub == 7: self.set_flags_cmp64(dst, imm); continue
                else: raise NotImplementedError(f"0x{b:x} /{sub}")
                if ea is None: regs[rm] = res
                else: self.write_u64(ea, res)
            elif b == 0x80:  # ALU r/m8, imm8
                modrm = mem[self.rip - base]; self.rip += 1
                sub = (modrm >> 3) & 7
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                imm = mem[self.rip - base]; self.rip += 1
                if sub == 0 and ea is None:
                    regs[rm] = (regs[rm] & ~0xFF) | ((regs[rm] + imm) & 0xFF)
                else:
                    raise NotImplementedError(f"0x80 /{sub}")
            elif b == 0x99:  # cqo
                regs[2] = MASK64 if (regs[0] & SIGN64) else 0
            elif b == 0xD1:  # shr r/m64, 1
                modrm = mem[self.rip - base]; self.rip += 1
                sub = (modrm >> 3) & 7
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                if sub == 5 and ea is None:
                    regs[rm] = (regs[rm] & MASK64) >> 1
                else:
                    raise NotImplementedError(f"0xD1 /{sub}")
            elif b == 0xD3:  # shl/sar r/m64, cl
                modrm = mem[self.rip - base]; self.rip += 1
                sub = (modrm >> 3) & 7
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                cnt = regs[1] & 63
                if sub == 4 and ea is None:
                    regs[rm] = (regs[rm] << cnt) & MASK64
                elif sub == 7 and ea is None:
                    regs[rm] = (s64(regs[rm]) >> cnt) & MASK64
                else:
                    raise NotImplementedError(f"0xD3 /{sub}")
            elif b == 0xF6:  # test r/m8, imm8
                modrm = mem[self.rip - base]; self.rip += 1
                sub = (modrm >> 3) & 7
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                if sub == 0 and ea is None:
                    imm = mem[self.rip - base]; self.rip += 1
                    self.set_flags_logic((regs[rm] & 0xFF) & imm, 8)
                else:
                    raise NotImplementedError(f"0xF6 /{sub}")
            elif b == 0xF7:  # not / neg / div / idiv r/m64
                modrm = mem[self.rip - base]; self.rip += 1
                sub = (modrm >> 3) & 7
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                val = regs[rm] if ea is None else self.read_u64(ea)
                if sub == 2:  # not
                    regs[rm] = (~val) & MASK64
                elif sub == 3:  # neg
                    regs[rm] = (-s64(val)) & MASK64
                elif sub == 4:  # unsigned mul rdx:rax = rax * val
                    prod = (regs[0] & MASK64) * (val & MASK64)
                    regs[0] = prod & MASK64
                    regs[2] = (prod >> 64) & MASK64
                elif sub == 5:  # signed imul rdx:rax = rax * val
                    prod = s64(regs[0]) * s64(val)
                    regs[0] = prod & MASK64
                    regs[2] = (prod >> 64) & MASK64
                elif sub == 6:  # unsigned div rdx:rax / val
                    dividend = ((regs[2] & MASK64) << 64) | (regs[0] & MASK64)
                    regs[0] = (dividend // val) & MASK64
                    regs[2] = (dividend % val) & MASK64
                elif sub == 7:  # signed idiv rdx:rax / val
                    d_hi = s64(regs[2])
                    dividend = (d_hi << 64) | (regs[0] & MASK64)
                    divisor = s64(val)
                    # Truncate toward zero (x86-64 idiv semantics)
                    q = int(dividend / divisor) if abs(dividend) < (1 << 52) else (
                        -(abs(dividend) // abs(divisor)) if (dividend < 0) ^ (divisor < 0)
                        else (abs(dividend) // abs(divisor))
                    )
                    r = dividend - q * divisor
                    regs[0] = q & MASK64
                    regs[2] = r & MASK64
                else:
                    raise NotImplementedError(f"0xF7 /{sub}")
            elif b == 0xFF:  # inc / dec / push r/m64
                modrm = mem[self.rip - base]; self.rip += 1
                sub = (modrm >> 3) & 7
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                if sub == 0 and ea is None:
                    regs[rm] = self.set_flags_incdec64(regs[rm], 1)
                elif sub == 1 and ea is None:
                    regs[rm] = self.set_flags_incdec64(regs[rm], -1)
                elif sub == 6:  # push r/m64
                    val = regs[rm] if ea is None else self.read_u64(ea)
                    regs[4] = (regs[4] - 8) & MASK64
                    self.write_u64(regs[4], val)
                else:
                    raise NotImplementedError(f"0xFF /{sub}")
            elif b == 0x8F:  # pop r/m64
                modrm = mem[self.rip - base]; self.rip += 1
                sub = (modrm >> 3) & 7
                ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                if sub == 0:
                    val = self.read_u64(regs[4])
                    regs[4] = (regs[4] + 8) & MASK64
                    if ea is None:
                        regs[rm] = val
                    else:
                        self.write_u64(ea, val)
                else:
                    raise NotImplementedError(f"0x8F /{sub}")
            elif b == 0x0F:  # Two-byte opcodes
                op2 = mem[self.rip - base]; self.rip += 1
                if op2 == 0x05:  # syscall
                    self.handle_syscall()
                elif op2 == 0x0B:  # ud2 (hardware trap for --safe mode)
                    raise RuntimeError(f"Hardware trap (ud2) at RIP=0x{ip:x}")
                elif op2 == 0x18:  # prefetcht0/t1/t2/nta (hardware cache prefetch hint -> NOP)
                    modrm = mem[self.rip - base]; self.rip += 1
                    self.decode_modrm_ea(modrm, rex_b, rex_x)
                elif 0x40 <= op2 <= 0x4F:  # cmovcc r64, r/m64
                    modrm = mem[self.rip - base]; self.rip += 1
                    reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                    ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                    val = regs[rm] if ea is None else (self.read_u64(ea) if rex_w else self.read_u32(ea))
                    if self.cond(op2 & 0xF):
                        regs[reg] = val if rex_w else (val & MASK32)
                elif 0x80 <= op2 <= 0x8F:  # jcc rel32
                    disp = s32(self.read_u32(self.rip)); self.rip += 4
                    if self.cond(op2 & 0xF):
                        self.rip = (self.rip + disp) & MASK64
                elif 0x90 <= op2 <= 0x9F:  # setcc r/m8
                    modrm = mem[self.rip - base]; self.rip += 1
                    ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                    v = 1 if self.cond(op2 & 0xF) else 0
                    if ea is None: regs[rm] = (regs[rm] & ~0xFF) | v
                    else: self.write_u8(ea, v)
                elif op2 == 0xAC:  # shrd r/m64, r64, imm8
                    modrm = mem[self.rip - base]; self.rip += 1
                    reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                    ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                    cnt = mem[self.rip - base] & 63; self.rip += 1
                    dst = regs[rm] if ea is None else self.read_u64(ea)
                    src = regs[reg] & MASK64
                    res = ((dst >> cnt) | ((src << (64 - cnt)) & MASK64)) if cnt else dst
                    if ea is None: regs[rm] = res & MASK64
                    else: self.write_u64(ea, res & MASK64)
                elif op2 == 0xAF:  # imul r64, r/m64
                    modrm = mem[self.rip - base]; self.rip += 1
                    reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                    ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                    rhs = regs[rm] if ea is None else self.read_u64(ea)
                    regs[reg] = (s64(regs[reg]) * s64(rhs)) & MASK64
                elif op2 == 0xB6:  # movzx r64, r/m8
                    modrm = mem[self.rip - base]; self.rip += 1
                    reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                    ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                    val = (regs[rm] & 0xFF) if ea is None else self.read_u8(ea)
                    regs[reg] = val
                elif op2 == 0xB7:  # movzx r64/r32, r/m16
                    modrm = mem[self.rip - base]; self.rip += 1
                    reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                    ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                    val = (regs[rm] & 0xFFFF) if ea is None else self.read_u16(ea)
                    regs[reg] = val
                elif op2 == 0xC1:  # xadd r/m64, r64 (atomic fetch-add)
                    modrm = mem[self.rip - base]; self.rip += 1
                    reg = ((modrm >> 3) & 7) | (8 if rex_r else 0)
                    ea, rm = self.decode_modrm_ea(modrm, rex_b, rex_x)
                    old_v = regs[rm] if ea is None else self.read_u64(ea)
                    new_v = self.set_flags_add64(old_v, regs[reg], 0)
                    regs[reg] = old_v
                    if ea is None: regs[rm] = new_v
                    else: self.write_u64(ea, new_v)
                else:
                    raise NotImplementedError(f"Unsupported 0F {op2:02x} at RIP=0x{ip:x}")
            else:
                raise NotImplementedError(f"Unsupported opcode 0x{b:02x} at RIP=0x{ip:x}")

        self.steps = steps
        for f in self.fds.values():
            f.close()
        return self.exit_code


def main():
    if len(sys.argv) < 2:
        sys.stderr.write("Usage: python elf64_run.py <elf_binary> [args...]\n")
        sys.exit(2)
    bin_path = sys.argv[1]
    with open(bin_path, 'rb') as f:
        data = f.read()
    cpu = ELF64CPU(data, sys.argv[1:])
    rc = cpu.run()
    if cpu.stdout_buf:
        sys.stdout.buffer.write(cpu.stdout_buf)
        sys.stdout.buffer.flush()
    if cpu.stderr_buf:
        sys.stderr.buffer.write(cpu.stderr_buf)
        sys.stderr.buffer.flush()
    sys.exit(rc)


if __name__ == '__main__':
    main()
