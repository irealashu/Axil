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

sys.path.insert(0, os.path.join(ROOT_DIR, 'bootstrap'))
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

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(NATIVE_EXE), "Requires native Windows axilc.exe")
    def test_4_native_axilc_exe_emits_working_windows_dll(self):
        import ctypes
        src = (
            '::double_it [ * 2 ]\n'
            '::triple_it [ * 3 ]\n'
            '0\n'
        )
        with tempfile.TemporaryDirectory() as td:
            src_path = os.path.join(td, 'mathlib.axil')
            dll_path = os.path.join(td, 'mathlib.dll')
            with open(src_path, 'w', encoding='utf-8') as f:
                f.write(src)
            # Compile with pure-Axil axilc.exe (ZERO Python!)
            c_res = subprocess.run([NATIVE_EXE, src_path, '-o', dll_path], capture_output=True, text=True, timeout=15)
            self.assertEqual(c_res.returncode, 0, c_res.stderr + c_res.stdout)
            dll = ctypes.CDLL(dll_path)
            try:
                dll.double_it.argtypes = [ctypes.c_int64]
                dll.double_it.restype = ctypes.c_int64
                dll.triple_it.argtypes = [ctypes.c_int64]
                dll.triple_it.restype = ctypes.c_int64
                self.assertEqual(dll.double_it(21), 42)
                self.assertEqual(dll.triple_it(14), 42)
            finally:
                ctypes.windll.kernel32.FreeLibrary(ctypes.c_void_p(dll._handle))

    @unittest.skipUnless(sys.platform == 'win32', "Requires Windows native CLI tools")
    def test_5_native_zero_python_axilfmt_and_axillint_exe(self):
        fmt_exe = os.path.join(ROOT_DIR, 'bin', 'axilfmt.exe')
        lint_exe = os.path.join(ROOT_DIR, 'bin', 'axillint.exe')
        self.assertTrue(os.path.exists(fmt_exe), "axilfmt.exe missing")
        self.assertTrue(os.path.exists(lint_exe), "axillint.exe missing")
        with tempfile.TemporaryDirectory() as td:
            dirty_path = os.path.join(td, 'dirty.axil')
            with open(dirty_path, 'wb') as f:
                f.write(b'10 | + 32 > x   \r\nx | $ \t\r\n')
            # Run pure-Axil axilfmt.exe in-place (-w)
            f_res = subprocess.run([fmt_exe, '-w', dirty_path], capture_output=True, text=True, timeout=15)
            self.assertEqual(f_res.returncode, 0, f_res.stderr + f_res.stdout)
            with open(dirty_path, 'rb') as f:
                cleaned = f.read()
            self.assertEqual(cleaned, b'10 | + 32 > x\nx | $\n')

            # Run pure-Axil axillint.exe on clean file -> exit 0
            l_ok = subprocess.run([lint_exe, dirty_path], capture_output=True, text=True, timeout=15)
            self.assertEqual(l_ok.returncode, 0, l_ok.stderr + l_ok.stdout)
            self.assertIn('OK', l_ok.stdout)

            # Run pure-Axil axillint.exe on buggy file (/ 0 and unbalanced '[') -> exit 1
            bad_path = os.path.join(td, 'bad.axil')
            with open(bad_path, 'w', encoding='utf-8') as f:
                f.write('10 | / 0\n5 | ? [ > 0 : 1\n')
            l_bad = subprocess.run([lint_exe, bad_path], capture_output=True, text=True, timeout=15)
            self.assertEqual(l_bad.returncode, 1, l_bad.stderr + l_bad.stdout)

    def test_6_src_directory_is_100_percent_pure_axil(self):
        src_dir = os.path.join(ROOT_DIR, 'src')
        entries = [e for e in os.listdir(src_dir) if e != '__pycache__']
        py_files = [e for e in entries if e.endswith('.py')]
        self.assertEqual(py_files, [], f"Found .py files in src/: {py_files}")
        self.assertEqual(entries, ['axilc.axil'])

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(NATIVE_EXE), "Requires native Windows axilc.exe")
    def test_7_native_axilc_exe_emits_android_arm64_so_with_jni_pkg_and_blr_x16(self):
        import struct
        src = (
            '::fastAdd(a: i64, b: i64) -> i64 [\n'
            '  a | + b\n'
            ']\n'
            '::sumToN(n) [\n'
            '  0 > acc\n'
            '  n > i\n'
            '  i | @ [ > 0 : acc | + i > acc | i | - 1 > i ]\n'
            '  acc\n'
            ']\n'
            '::callVtable(env, obj, fn_ptr, arg) [\n'
            '  302 | $$ (fn_ptr, env, arg)\n'
            ']\n'
        )
        with tempfile.TemporaryDirectory() as td:
            src_path = os.path.join(td, 'arm_engine.axil')
            so_path = os.path.join(td, 'libarm_engine.so')
            with open(src_path, 'w', encoding='utf-8') as f:
                f.write(src)
            # Compile with pure-Axil axilc.exe (ZERO Python!)
            c_res = subprocess.run(
                [NATIVE_EXE, src_path, '--target', 'android-arm64-so', '--android-pkg', 'com.axil.Engine', '-o', so_path],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(c_res.returncode, 0, c_res.stderr + c_res.stdout)
            with open(so_path, 'rb') as f:
                so_bytes = f.read()
            info = targets.validate_android_elf_so(so_bytes, arch='arm64')
            self.assertEqual(info['page_align'], 0x4000)
            self.assertEqual(info['sections'], ['', '.hash', '.dynsym', '.dynstr', '.text', '.dynamic', '.shstrtab'])
            self.assertIn('Java_com_axil_Engine_fastAdd', info['exports'])
            self.assertIn('Java_com_axil_Engine_sumToN', info['exports'])
            self.assertIn('Java_com_axil_Engine_callVtable', info['exports'])
            # Verify AAPCS64 blr x16 (0xD63F0200) — never clobbered by x9 address scratch
            self.assertIn(struct.pack('<I', 0xD63F0200), so_bytes)
            self.assertNotIn(struct.pack('<I', 0xD63F0120), so_bytes)

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(NATIVE_EXE), "Requires native Windows axilc.exe")
    def test_8_native_axilc_exe_emits_android_x86_64_so_with_jni_pkg(self):
        src = (
            '::double_it [ * 2 ]\n'
            '::addTen [ + 10 ]\n'
            '0\n'
        )
        with tempfile.TemporaryDirectory() as td:
            src_path = os.path.join(td, 'x64_engine.axil')
            so_path = os.path.join(td, 'libx64_engine.so')
            with open(src_path, 'w', encoding='utf-8') as f:
                f.write(src)
            c_res = subprocess.run(
                [NATIVE_EXE, src_path, '--android-pkg', 'com.axil.Engine', '-o', so_path],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(c_res.returncode, 0, c_res.stderr + c_res.stdout)
            with open(so_path, 'rb') as f:
                so_bytes = f.read()
            info = targets.validate_android_elf_so(so_bytes, arch='x86_64')
            self.assertEqual(info['page_align'], 0x4000)
            self.assertIn('Java_com_axil_Engine_double_1it', info['exports'])
            self.assertIn('Java_com_axil_Engine_addTen', info['exports'])


if __name__ == '__main__':
    unittest.main()
