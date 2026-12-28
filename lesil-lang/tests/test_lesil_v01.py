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
LESILPKG_EXE = os.path.join(LESIL_ROOT, 'bin', 'lesilpkg.exe')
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

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(LESILC_EXE), "Requires native Windows lesilc.exe")
    def test_6_single_command_build_if_for_comptime_generics_struct_target(self):
        src = (
            "struct Point { x: i64, y: i64 }\n"
            "fn add_t<T>(a: T, b: T) -> T {\n"
            "    return a + b\n"
            "}\n"
            "fn main() {\n"
            "    let k = comptime (2 ** 10)\n"
            "    let mut acc = 0\n"
            "    for i in 0..5 {\n"
            "        acc = acc + i\n"
            "    }\n"
            "    if acc == 10 {\n"
            "        acc = add_t(acc, k)\n"
            "    } else {\n"
            "        acc = 0\n"
            "    }\n"
            "    @target(\"windows\") {\n"
            "        acc = acc + 7\n"
            "    }\n"
            "    @target(\"linux\") {\n"
            "        acc = acc + 999\n"
            "    }\n"
            "    print(acc)\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as td:
            lesil_p = os.path.join(td, 'core.lesil')
            exe_p = os.path.join(td, 'core.exe')
            with open(lesil_p, 'w', encoding='utf-8') as f:
                f.write(src)
            r1 = subprocess.run(
                [LESILC_EXE, 'build', lesil_p, '-o', exe_p],
                cwd=REPO_ROOT, capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            r2 = subprocess.run([exe_p], capture_output=True, text=True, timeout=15)
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(r2.stdout.strip(), "1041")

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(LESILC_EXE), "Requires native Windows lesilc.exe")
    def test_7_enum_exhaustive_match_and_error_rejection(self):
        good_src = (
            "enum Mode { Fast, Safe }\n"
            "fn check_mode(m: Mode) -> i64 {\n"
            "    match m {\n"
            "        Fast => 100,\n"
            "        Safe => 200,\n"
            "    }\n"
            "}\n"
            "fn main() {\n"
            "    let r = check_mode(Safe)\n"
            "    print(r)\n"
            "}\n"
        )
        bad_src = (
            "enum Mode { Fast, Safe }\n"
            "fn main() {\n"
            "    let m = Fast\n"
            "    match m {\n"
            "        Fast => 100,\n"
            "    }\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as td:
            gp = os.path.join(td, 'good.lesil')
            ge = os.path.join(td, 'good.exe')
            bp = os.path.join(td, 'bad.lesil')
            ba = os.path.join(td, 'bad.axil')
            with open(gp, 'w', encoding='utf-8') as f:
                f.write(good_src)
            with open(bp, 'w', encoding='utf-8') as f:
                f.write(bad_src)
            r1 = subprocess.run(
                [LESILC_EXE, 'build', gp, '-o', ge],
                cwd=REPO_ROOT, capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            r2 = subprocess.run([ge], capture_output=True, text=True, timeout=15)
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(r2.stdout.strip(), "200")

            rb = subprocess.run([LESILC_EXE, bp, '-o', ba], capture_output=True, text=True, timeout=15)
            self.assertEqual(rb.returncode, 1)
            self.assertIn('ExhaustivenessError', rb.stderr)

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(LESILC_EXE), "Requires native Windows lesilc.exe")
    def test_8_soa_table_and_fused_stream_pipeline(self):
        src = (
            "table Tx {\n"
            "    amount: i64\n"
            "    settled: i64\n"
            "}\n"
            "fn main() {\n"
            "    Tx.push(10, 1)\n"
            "    Tx.push(25, 0)\n"
            "    Tx.push(40, 1)\n"
            "    Tx.push(50, 1)\n"
            "    let total = Tx |> where(t => t.settled == 1) |> map(t => t.amount * 2) |> sum()\n"
            "    let cnt = Tx |> where(t => t.settled == 1) |> count()\n"
            "    print(total)\n"
            "    print(cnt)\n"
            "}\n"
        )
        with tempfile.TemporaryDirectory() as td:
            lp = os.path.join(td, 'tbl.lesil')
            ep = os.path.join(td, 'tbl.exe')
            with open(lp, 'w', encoding='utf-8') as f:
                f.write(src)
            r1 = subprocess.run(
                [LESILC_EXE, 'build', lp, '-o', ep],
                cwd=REPO_ROOT, capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            r2 = subprocess.run([ep], capture_output=True, text=True, timeout=15)
            self.assertEqual(r2.returncode, 0, r2.stderr)
            self.assertEqual(r2.stdout.replace('\r\n', '\n'), "200\n3\n")

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(LESILC_EXE), "Requires native Windows lesilc.exe")
    def test_9_all_lesil_stdlib_modules_compile(self):
        std_dir = os.path.join(LESIL_ROOT, 'std')
        std_files = []
        for root, _dirs, files in os.walk(std_dir):
            for fn in files:
                if fn.endswith('.lesil'):
                    std_files.append(os.path.join(root, fn))
        self.assertGreaterEqual(len(std_files), 14)
        with tempfile.TemporaryDirectory() as td:
            for sf in std_files:
                out_axil = os.path.join(td, os.path.basename(sf) + '.axil')
                r = subprocess.run([LESILC_EXE, sf, '-o', out_axil], capture_output=True, text=True, timeout=15)
                self.assertEqual(r.returncode, 0, f"Failed to compile {sf}: {r.stderr}")

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(LESILC_EXE), "Requires native Windows lesilc.exe")
    def test_10_self_hosted_lesilc_lesil_zero_python_stage2_equals_stage3(self):
        import hashlib
        lesilc_src = os.path.join(LESIL_ROOT, 'compiler', 'lesilc.lesil')
        with tempfile.TemporaryDirectory() as td:
            s1_a = os.path.join(td, 's1.axil')
            s1_e = os.path.join(td, 's1.exe')
            s2_a = os.path.join(td, 's2.axil')
            s2_e = os.path.join(td, 's2.exe')
            s3_a = os.path.join(td, 's3.axil')
            s3_e = os.path.join(td, 's3.exe')

            # 100% ZERO-PYTHON 3-stage bootstrap using ONLY lesilc.exe + axilc.exe!
            self.assertEqual(subprocess.run([LESILC_EXE, lesilc_src, '-o', s1_a], timeout=15).returncode, 0)
            self.assertEqual(subprocess.run([AXILC_EXE, s1_a, '-o', s1_e], timeout=15).returncode, 0)
            self.assertEqual(subprocess.run([s1_e, lesilc_src, '-o', s2_a], timeout=15).returncode, 0)
            self.assertEqual(subprocess.run([AXILC_EXE, s2_a, '-o', s2_e], timeout=15).returncode, 0)
            self.assertEqual(subprocess.run([s2_e, lesilc_src, '-o', s3_a], timeout=15).returncode, 0)
            self.assertEqual(subprocess.run([AXILC_EXE, s3_a, '-o', s3_e], timeout=15).returncode, 0)

            def _sha(path):
                with open(path, 'rb') as f:
                    return hashlib.sha256(f.read()).hexdigest()

            h2a, h3a = _sha(s2_a), _sha(s3_a)
            h2e, h3e = _sha(s2_e), _sha(s3_e)
            self.assertEqual(h2a, h3a, "stage2.axil != stage3.axil")
            self.assertEqual(h2e, h3e, "stage2.exe != stage3.exe")

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(LESILC_EXE), "Requires native Windows lesilc.exe")
    def test_11_zero_python_native_android_dex_and_apk(self):
        import struct
        import zipfile
        import zlib
        with tempfile.TemporaryDirectory() as td:
            src_p = os.path.join(td, 'mob.lesil')
            apk_p = os.path.join(td, 'mob.apk')
            dex_p = os.path.join(td, 'native.dex')
            with open(src_p, 'w', encoding='utf-8') as f:
                f.write("fn triple(x: i64) -> i64 { return x * 3 }\n")

            r_dex = subprocess.run(
                [AXILC_EXE, os.path.join(REPO_ROOT, 'axil-lang', 'examples', '01_hello.axil'), '--target', 'android-dex', '-o', dex_p],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(r_dex.returncode, 0, r_dex.stderr)
            with open(dex_p, 'rb') as f:
                dex = f.read()
            self.assertEqual(dex[:8], b'dex\n035\x00')
            self.assertEqual(struct.unpack_from('<I', dex, 8)[0], zlib.adler32(dex[12:]) & 0xFFFFFFFF)

            r_apk = subprocess.run(
                [LESILC_EXE, 'apk', src_p, '-o', apk_p],
                cwd=REPO_ROOT, capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(r_apk.returncode, 0, r_apk.stderr + r_apk.stdout)
            with zipfile.ZipFile(apk_p, 'r') as zf:
                self.assertIsNone(zf.testzip())
                self.assertIn('AndroidManifest.xml', zf.namelist())
                self.assertIn('classes.dex', zf.namelist())
                self.assertIn('lib/arm64-v8a/libaxil_app.so', zf.namelist())
                so_info = targets.validate_android_elf_so(zf.read('lib/arm64-v8a/libaxil_app.so'), arch='arm64')
                self.assertEqual(so_info['page_align'], 0x4000)
                self.assertIn('triple', so_info['exports'])

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(LESILPKG_EXE), "Requires native Windows lesilpkg.exe")
    def test_12_zero_python_lesilpkg_exe_and_vscode_grammar(self):
        rv = subprocess.run([LESILPKG_EXE, 'version'], capture_output=True, text=True, timeout=15)
        self.assertEqual(rv.returncode, 0, rv.stderr)
        self.assertIn('lesilpkg 5.0.0', rv.stdout)
        with tempfile.TemporaryDirectory() as td:
            proj = os.path.join(td, 'myapp')
            exe_p = os.path.join(td, 'myapp.exe')
            self.assertEqual(subprocess.run([LESILPKG_EXE, 'new', proj], cwd=REPO_ROOT, timeout=15).returncode, 0)
            self.assertTrue(os.path.exists(os.path.join(proj, 'lesil.toml')))
            self.assertEqual(
                subprocess.run([LESILPKG_EXE, 'build', os.path.join(proj, 'main.lesil'), '-o', exe_p], cwd=REPO_ROOT, timeout=15).returncode,
                0,
            )
            r_run = subprocess.run([exe_p], capture_output=True, text=True, timeout=15)
            self.assertEqual(r_run.stdout.strip(), '1024')
        grammar_p = os.path.join(LESIL_ROOT, 'editors', 'vscode', 'syntaxes', 'lesil.tmLanguage.json')
        with open(grammar_p, 'r', encoding='utf-8') as f:
            g = json.load(f)
        self.assertEqual(g['scopeName'], 'source.lesil')


if __name__ == '__main__':
    unittest.main()
