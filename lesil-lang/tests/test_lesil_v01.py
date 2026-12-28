"""Lesil v0.1.0 100% Zero-Python Native Compiler (lesilc.exe -> axilc.exe) Test Suite."""
import json
import os
import subprocess
import sys
import tempfile
import unittest

LESIL_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
REPO_ROOT = os.path.abspath(os.path.join(LESIL_ROOT, '..'))
LESILC_EXE = os.path.join(LESIL_ROOT, 'bin', 'lesilc.exe')
LESIL_LSP_EXE = os.path.join(LESIL_ROOT, 'bin', 'lesil_lsp.exe')
AXILC_EXE = os.path.join(REPO_ROOT, 'axil-lang', 'bin', 'axilc.exe')

sys.path.insert(0, os.path.join(REPO_ROOT, 'axil-lang', 'bootstrap'))
import targets  # noqa: E402


class TestLesilZeroPythonNative(unittest.TestCase):
    def test_1_zero_python_files_in_lesil_compiler_lsp_std(self):
        for sub in ('compiler', 'lsp', 'std', 'examples'):
            d = os.path.join(LESIL_ROOT, sub)
            for root, _dirs, files in os.walk(d):
                for fn in files:
                    self.assertFalse(fn.endswith('.py'), f"Unexpected Python file in lesil-lang/{sub}: {fn}")

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(LESILC_EXE), "Requires native Windows lesilc.exe")
    def test_2_zero_python_pipeline_lesil_to_axil_to_native_win64_exe(self):
        src = (
            "// 100% Zero-Python Lesil -> Axil -> Native Win64 .exe\n"
            "import std.io\n\n"
            "fn double_it(x: i64) -> i64 {\n"
            "    return x * 2\n"
            "}\n\n"
            "fn add_ten(x: i64) -> i64 {\n"
            "    return x + 10\n"
            "}\n\n"
            "fn main() {\n"
            "    let a = 16 |> double_it() |> add_ten()\n"
            "    io.print(a)\n"
            "    let mut n = 5\n"
            "    let mut acc = 1\n"
            "    while n > 0 {\n"
            "        acc = acc * n\n"
            "        n = n - 1\n"
            "    }\n"
            "    io.print(acc)\n"
            "    region scratch {\n"
            "        let buf = region_alloc(64)\n"
            "        let raw = 0\n"
            "        axil {\n"
            "            7 | * 6 > raw\n"
            "        }\n"
            "        io.print(raw)\n"
            "    }\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as td:
            lesil_p = os.path.join(td, 'app.lesil')
            axil_p = os.path.join(td, 'app.axil')
            exe_p = os.path.join(td, 'app.exe')
            with open(lesil_p, 'w', encoding='utf-8') as f:
                f.write(src)

            # Step 1: Pure-Axil lesilc.exe (.lesil -> .axil) — ZERO Python!
            r1 = subprocess.run([LESILC_EXE, lesil_p, '-o', axil_p], capture_output=True, text=True, timeout=15)
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)

            # Step 2: Pure-Axil axilc.exe (.axil -> .exe) — ZERO Python!
            r2 = subprocess.run([AXILC_EXE, axil_p, '-o', exe_p], capture_output=True, text=True, timeout=15)
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)

            # Step 3: Execute standalone native .exe!
            r3 = subprocess.run([exe_p], capture_output=True, text=True, timeout=15)
            self.assertEqual(r3.returncode, 0, r3.stderr)
            self.assertEqual(r3.stdout.replace('\r\n', '\n'), "42\n120\n42\n")

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(LESILC_EXE), "Requires native Windows lesilc.exe")
    def test_3_zero_python_region_escape_checker_rejects_leak(self):
        bad_src = (
            "fn leak() -> i64 {\n"
            "    region r {\n"
            "        let p = region_alloc(32)\n"
            "        return p\n"
            "    }\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as td:
            lesil_p = os.path.join(td, 'leak.lesil')
            axil_p = os.path.join(td, 'leak.axil')
            with open(lesil_p, 'w', encoding='utf-8') as f:
                f.write(bad_src)
            r = subprocess.run([LESILC_EXE, lesil_p, '-o', axil_p], capture_output=True, text=True, timeout=15)
            self.assertEqual(r.returncode, 1)
            self.assertIn('RegionEscapeError', r.stderr)

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(LESILC_EXE), "Requires native Windows lesilc.exe")
    def test_4_zero_python_lesil_to_android_arm64_so_with_jni_pkg(self):
        src = (
            "fn triple(x: i64) -> i64 {\n"
            "    return x * 3\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as td:
            lesil_p = os.path.join(td, 'eng.lesil')
            axil_p = os.path.join(td, 'eng.axil')
            so_p = os.path.join(td, 'libeng.so')
            with open(lesil_p, 'w', encoding='utf-8') as f:
                f.write(src)
            r1 = subprocess.run([LESILC_EXE, lesil_p, '-o', axil_p], capture_output=True, text=True, timeout=15)
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            r2 = subprocess.run(
                [AXILC_EXE, axil_p, '--target', 'android-arm64-so', '--android-pkg', 'com.lesil.Engine', '-o', so_p],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
            with open(so_p, 'rb') as f:
                so_bytes = f.read()
            info = targets.validate_android_elf_so(so_bytes, arch='arm64')
            self.assertEqual(info['page_align'], 0x4000)
            self.assertIn('Java_com_lesil_Engine_triple', info['exports'])

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(LESIL_LSP_EXE), "Requires native Windows lesil_lsp.exe")
    def test_5_zero_python_lesil_lsp_exe(self):
        r = subprocess.run([LESIL_LSP_EXE], capture_output=True, text=True, timeout=15)
        self.assertEqual(r.returncode, 0, r.stderr)
        data = json.loads(r.stdout)
        self.assertEqual(data['result']['serverInfo']['name'], 'lesil-lsp')
        self.assertEqual(data['result']['serverInfo']['runtime'], 'pure-axil')


if __name__ == '__main__':
    unittest.main()
