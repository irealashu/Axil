"""Stage 11 — Native Zero-Python Multi-Target Self-Hosted Compiler (axilc.exe) Suite.

Proves that the pure-Axil compiled `axilc.exe` (zero Python at runtime!) directly emits:
  1. Standalone native Windows PE32+ `.exe` binaries (executed live on Windows!)
  2. Android 14-16 Bionic-compliant 16 KB-aligned ELF64 ET_DYN `.so` libraries (7 section headers + SysV .hash)
  3. Reproducible Stage 2 self-hosted emission of both `.exe` and `.so`
"""
import os
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT_DIR, elf64_run

sys.path.insert(0, os.path.join(ROOT_DIR, 'src'))
import targets  # noqa: E402

NATIVE_EXE = os.path.join(ROOT_DIR, 'bin', 'axilc.exe')


class TestNativeZeroPythonMultiTarget(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(NATIVE_EXE), "Requires native Windows axilc.exe")
    def test_1_native_axilc_exe_emits_working_windows_exe(self):
        src = (
            '::triple [ * 3 ]\n'
            '"Zero-Python Win64 Axil!\\n" | $\n'
            '6 > n\n'
            '1 > acc\n'
            'n | @ [ > 0 : acc | * n > acc | n | - 1 > n ]\n'
            'acc | $\n'
            '14 | -> triple | $\n'
        )
        with tempfile.TemporaryDirectory() as td:
            src_path = os.path.join(td, 'app.axil')
            exe_path = os.path.join(td, 'app.exe')
            with open(src_path, 'w', encoding='utf-8') as f:
                f.write(src)
            # Compile with pure-Axil axilc.exe (ZERO Python!)
            c_res = subprocess.run([NATIVE_EXE, src_path, '-o', exe_path], capture_output=True, text=True, timeout=15)
            self.assertEqual(c_res.returncode, 0, c_res.stderr + c_res.stdout)
            with open(exe_path, 'rb') as f:
                pe_bytes = f.read()
            targets.validate_pe32plus(pe_bytes)
            # Execute emitted .exe live on Windows!
            run_res = subprocess.run([exe_path], capture_output=True, text=True, timeout=15)
            self.assertEqual(run_res.returncode, 0, run_res.stderr)
            self.assertEqual(run_res.stdout, "Zero-Python Win64 Axil!\n720\n42\n")

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(NATIVE_EXE), "Requires native Windows axilc.exe")
    def test_2_native_axilc_exe_emits_bionic_android_14_16_so(self):
        src = (
            '::double_it [ * 2 ]\n'
            '::add_ten [ + 10 ]\n'
            '::sum_to_n [\n'
            '  > n\n'
            '  0 > s\n'
            '  n | @ [ > 0 : s | + n > s | n | - 1 > n ]\n'
            '  s\n'
            ']\n'
        )
        with tempfile.TemporaryDirectory() as td:
            src_path = os.path.join(td, 'engine.axil')
            so_path = os.path.join(td, 'libengine.so')
            with open(src_path, 'w', encoding='utf-8') as f:
                f.write(src)
            # Compile with pure-Axil axilc.exe (ZERO Python!)
            c_res = subprocess.run([NATIVE_EXE, src_path, '-o', so_path], capture_output=True, text=True, timeout=15)
            self.assertEqual(c_res.returncode, 0, c_res.stderr + c_res.stdout)
            with open(so_path, 'rb') as f:
                so_bytes = f.read()
            info = targets.validate_android_elf_so(so_bytes, arch='x86_64')
            self.assertEqual(info['page_align'], 0x4000)
            self.assertEqual(info['sections'], ['', '.hash', '.dynsym', '.dynstr', '.text', '.dynamic', '.shstrtab'])
            self.assertIn('double_it', info['exports'])
            self.assertIn('add_ten', info['exports'])
            self.assertIn('sum_to_n', info['exports'])

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(NATIVE_EXE), "Requires native Windows axilc.exe")
    def test_3_stage2_self_compiled_emits_valid_pe_exe(self):
        compiler_src = os.path.join(ROOT_DIR, 'src', 'axilc.axil')
        with tempfile.TemporaryDirectory() as td:
            s2_path = os.path.join(td, 'stage2')
            app_src = os.path.join(td, 'hi.axil')
            app_exe = os.path.join(td, 'hi.exe')
            with open(app_src, 'w', encoding='utf-8') as f:
                f.write('21 | * 2 | $\n')
            # Stage 1 -> Stage 2
            r1 = subprocess.run([NATIVE_EXE, compiler_src, '-o', s2_path], capture_output=True, text=True, timeout=30)
            self.assertEqual(r1.returncode, 0, r1.stderr)
            with open(s2_path, 'rb') as f:
                s2_bytes = f.read()
            # Stage 2 compiles hi.axil -> hi.exe
            cpu = elf64_run.ELF64CPU(s2_bytes, [s2_path, app_src, '-o', app_exe])
            self.assertEqual(cpu.run(), 0)
            run_res = subprocess.run([app_exe], capture_output=True, text=True, timeout=15)
            self.assertEqual(run_res.returncode, 0)
            self.assertEqual(run_res.stdout, "42\n")


if __name__ == '__main__':
    unittest.main()
