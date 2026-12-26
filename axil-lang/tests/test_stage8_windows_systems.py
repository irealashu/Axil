"""Stage 8 — Windows Systems Engineering Upgrades Verification Suite.

Tests all 6 Windows systems upgrades end-to-end (including live Win64 execution):
  1. Native PE32+ Shared Library (--target windows-x86_64-dll) loaded in-process via ctypes (P/Invoke ABI)
  2. Full Win64 C ABI FFI (up to 12 args + direct `call r10` thunk) calling kernel32!FindFirstFileExW (6 args)
  3. 16-bit memory apertures ([2 / ]2), bulk memcpy (303 -> rep movsb), and AVX2 UTF-16LE->ASCII pack (304)
  4. Scoped { ... } sub-blocks inside ? [ ... ] + aggressive leaf inlining (<= 32 tokens)
  5. Per-subroutine local variable scopes (zero clobbering) + removing the 128-variable limit (200 vars)
  6. [base + disp] addressing fold, magic /+ 10 & %+ 10 (zero hardware div), and wide GetCommandLineW() UTF-8 CLI args
"""
import ctypes
import os
import subprocess
import sys
import tempfile
import unittest

from helpers import compile_and_run_elf, run_differential_o0_o2, axilc, ROOT_DIR


class TestWindowsSystemsUpgrades(unittest.TestCase):
    def test_1_native_windows_pe_dll_inprocess_ctypes(self):
        if sys.platform != 'win32':
            self.skipTest("Windows-only native DLL test")
        src = """
        ::double_it [ * 2 ]
        ::mul_add(a, b, c) [ a | * b | + c ]
        ::sum_six(a, b, c, d, e, f) [ a | + b | + c | + d | + e | + f ]
        ::sum_u16_buf(ptr, count) [
          0 > acc
          count > n
          ptr > p
          n | @ [ > 0 :
            p | [2 | + acc > acc
            p | + 2 > p
            n | - 1 > n
          ]
          acc
        ]
        """
        pre = axilc.preprocess_source(src, ROOT_DIR)
        binary, meta = axilc.compile_source(pre, win32_dll=True, opt_level=2)
        self.assertEqual(meta['target'], 'windows-x86_64-dll')
        self.assertIn('double_it', meta['exports'])
        self.assertIn('mul_add', meta['exports'])
        self.assertIn('sum_six', meta['exports'])
        self.assertIn('sum_u16_buf', meta['exports'])

        with tempfile.TemporaryDirectory() as td:
            dll_path = os.path.join(td, 'axil_test.dll')
            with open(dll_path, 'wb') as f:
                f.write(binary)
            dll = ctypes.CDLL(dll_path)
            dll.double_it.argtypes = [ctypes.c_int64]
            dll.double_it.restype = ctypes.c_int64
            dll.mul_add.argtypes = [ctypes.c_int64, ctypes.c_int64, ctypes.c_int64]
            dll.mul_add.restype = ctypes.c_int64
            dll.sum_six.argtypes = [ctypes.c_int64] * 6
            dll.sum_six.restype = ctypes.c_int64
            dll.sum_u16_buf.argtypes = [ctypes.c_void_p, ctypes.c_int64]
            dll.sum_u16_buf.restype = ctypes.c_int64

            self.assertEqual(dll.double_it(21), 42)
            self.assertEqual(dll.mul_add(6, 7, 10), 52)
            self.assertEqual(dll.sum_six(1, 2, 3, 4, 5, 6), 21)
            arr = (ctypes.c_uint16 * 4)(100, 200, 300, 400)
            self.assertEqual(dll.sum_u16_buf(ctypes.addressof(arr), 4), 1000)
            # Release DLL handle so TemporaryDirectory cleanup succeeds on Windows
            ctypes.windll.kernel32.FreeLibrary(ctypes.c_void_p(dll._handle))

    def test_2_direct_12arg_win64_ffi_findfirstfileexw(self):
        if sys.platform != 'win32':
            self.skipTest("Windows-only native FFI test")
        # Calls kernel32!FindFirstFileExW (6 C arguments!) directly via `302 | $$ (fn, a1..a6)`
        src = """
        300 | $$ ("kernel32.dll") > k32
        301 | $$ (k32, "FindFirstFileExW") > fn_find
        301 | $$ (k32, "FindClose") > fn_close

        # Write UTF-16LE pattern "*" (0x002A, 0x0000) at 0x520000
        0x520000 > pat
        42 | ]2 pat
        pat | + 2 > pat2
        0 | ]2 pat2

        # WIN32_FIND_DATAW buffer at 0x521000 (592 bytes)
        0x521000 > fdata

        # FindFirstFileExW(pat, FindExInfoBasic=1, fdata, FindExSearchNameMatch=0, 0, FIND_FIRST_EX_LARGE_FETCH=2)
        302 | $$ (fn_find, pat, 1, fdata, 0, 0, 2) > hfind
        hfind | ? [ != -1 : 1 | 0 ] | $
        # Read first UTF-16LE char of cFileName (offset 44 in WIN32_FIND_DATAW) via folded [base + 44] [2
        fdata | + 44 | [2 | ? [ > 0 : 1 | 0 ] | $
        302 | $$ (fn_close, hfind)
        """
        binary, meta = axilc.compile_source(src, win32_pe=True, opt_level=2)
        asm_text = '\n'.join(line for _, line in meta['asm_log'])
        self.assertIn('call r10 ; direct Win64 C ABI call', asm_text)
        with tempfile.TemporaryDirectory() as td:
            exe = os.path.join(td, 'find_exw.exe')
            with open(exe, 'wb') as f:
                f.write(binary)
            res = subprocess.run([exe], capture_output=True, text=True, timeout=15)
            self.assertEqual(res.returncode, 0, res.stderr)
            self.assertEqual(res.stdout, "1\n1\n")

    def test_3_16bit_apertures_memcpy_and_avx2_utf16_pack(self):
        # 1. [2 / ]2 and bulk memcpy (303) verified differentially (-O0 vs -O2) on ELF64
        src_elf = """
        0x510000 > a
        0x510100 > b
        0x1234 | ]2 a
        a | + 2 > a2
        0xABCD | ]2 a2
        a | [2 | $
        a | + 2 | [2 | $
        303 | $$ (b, a, 4)
        b | [2 | $
        b | + 2 | [2 | $
        """
        run_differential_o0_o2(self, src_elf, f"{0x1234}\n{0xABCD}\n{0x1234}\n{0xABCD}\n")

        # 2. Live Windows AVX2 UTF-16LE -> ASCII fast pack (304)
        if sys.platform == 'win32':
            src_avx = """
            0x530000 > u16buf
            0x530100 > outbuf
            # Fill 16 ASCII u16 chars: 'A'..'P' (65..80)
            0 > i
            i | @ [ < 16 :
              i | * 2 | + u16buf > dstp
              i | + 65 | ]2 dstp
              i | + 1 > i
            ]
            304 | $$ (outbuf, u16buf) | $
            outbuf | [1 | $
            outbuf | + 15 | [1 | $

            # Put non-ASCII Devanagari U+0905 (2309) at index 3 -> mask must be non-zero
            u16buf | + 6 > p3
            2309 | ]2 p3
            304 | $$ (outbuf, u16buf) | ? [ != 0 : 1 | 0 ] | $

            # Restore index 3 to 'D', put CJK U+9000 (36864 >= 0x8000) at index 10 -> mask must be non-zero
            68 | ]2 p3
            u16buf | + 20 > p10
            36864 | ]2 p10
            304 | $$ (outbuf, u16buf) | ? [ != 0 : 1 | 0 ] | $
            """
            binary, _ = axilc.compile_source(src_avx, win32_pe=True, opt_level=2)
            with tempfile.TemporaryDirectory() as td:
                exe = os.path.join(td, 'avx_u16.exe')
                with open(exe, 'wb') as f:
                    f.write(binary)
                res = subprocess.run([exe], capture_output=True, text=True, timeout=15)
                self.assertEqual(res.returncode, 0, res.stderr)
                self.assertEqual(res.stdout, "0\n65\n80\n1\n1\n")

    def test_4_scoped_braces_in_branch_and_aggressive_leaf_inlining(self):
        src = """
        ::u16_helper [
          > p
          p | [2 | + 1 | + 2 | + 3 | + 4 | + 5 | + 6 | + 7 | + 8 | + 9
        ]
        0x512000 > buf
        100 | ]2 buf
        buf | -> u16_helper | $

        15 > x
        0 > out
        x | ? [ > 10 : { x | * 2 | + 5 > out | out | + 1 } | { x | + 3 > out | out | * 10 } ] | $
        out | $
        5 > x
        x | ? [ > 10 : { x | * 2 | + 5 > out | out | + 1 } | { x | + 3 > out | out | * 10 } ] | $
        out | $
        """
        _, meta2 = run_differential_o0_o2(self, src, "145\n36\n35\n80\n8\n")
        self.assertGreaterEqual(meta2['opt_stats']['inlined'], 1)

    def test_5_per_subroutine_local_scopes_and_200_variables(self):
        # 1. Per-subroutine local scoping: sub_a calls sub_b, both use local `t0` and `t1` with zero clobbering
        src_scope = """
        ::sub_b [
          > t0
          t0 | * 10 > t1
          t1 | + 7
        ]
        ::sub_a [
          > t0
          t0 | + 5 > t1
          t0 | -> sub_b | + t1
        ]
        3 | -> sub_a | $
        """
        # sub_a(3): t0=3, t1=8, sub_b(3)=37, 37 + 8 = 45 (if t1 were clobbered by sub_b, it would be 37 + 30 = 67!)
        run_differential_o0_o2(self, src_scope, "45\n")

        # 2. 200 distinct variables (> old 128-var stack frame cap!)
        lines = [f"{i} > v_{i}" for i in range(1, 201)]
        lines.append("0 > total")
        for i in range(1, 201):
            lines.append(f"total | + v_{i} > total")
        lines.append("total | $")
        rc, out, _, _ = compile_and_run_elf('\n'.join(lines), opt_level=2)
        self.assertEqual(rc, 0)
        self.assertEqual(out, f"{200 * 201 // 2}\n")

    def test_6_base_disp_folding_udiv10_and_wide_utf8_cmdline(self):
        # 1. [base + disp] addressing fold + magic /+ 10 & %+ 10 (zero hardware div!)
        src = """
        0x514000 > rec
        rec | + 28 > p28
        987654 | ]4 p28
        rec | + 28 | [4 > v
        v | /+ 10 | $
        v | %+ 10 | $
        """
        _, meta2 = run_differential_o0_o2(self, src, "98765\n4\n")
        self.assertGreaterEqual(meta2['opt_stats'].get('base_disp', 0), 1)
        asm_text = '\n'.join(line for _, line in meta2['asm_log'])
        self.assertNotIn('div rbx', asm_text)

        # 2. Wide GetCommandLineW() -> UTF-8 CLI args (Hindi + Emoji!) live on Windows
        if sys.platform == 'win32':
            src_utf8 = """
            arg1 > p
            0 > n
            p | [1 > ch
            ch | @ [ != 0 :
              n | + 1 > n
              p | + 1 > p
              p | [1 > ch
              ch
            ]
            1 | $$ (1, arg1, n)
            """
            binary, _ = axilc.compile_source(src_utf8, win32_pe=True, opt_level=2)
            with tempfile.TemporaryDirectory() as td:
                exe = os.path.join(td, 'utf8_cli.exe')
                with open(exe, 'wb') as f:
                    f.write(binary)
                test_arg = "नमस्ते_🚀_Axil"
                res = subprocess.run([exe, test_arg], capture_output=True, timeout=15)
                self.assertEqual(res.returncode, 0)
                self.assertEqual(res.stdout.decode('utf-8'), test_arg)


if __name__ == '__main__':
    unittest.main()
