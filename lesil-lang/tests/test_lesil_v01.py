"""Lesil v0.1.0 End-to-End Compiler, Safety, SoA Fusion & Multi-Target Test Suite."""
import os
import subprocess
import sys
import tempfile
import unittest

LESIL_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
REPO_ROOT = os.path.abspath(os.path.join(LESIL_ROOT, '..'))
sys.path.insert(0, os.path.join(LESIL_ROOT, 'compiler'))
sys.path.insert(0, os.path.join(LESIL_ROOT, 'lsp'))
sys.path.insert(0, os.path.join(REPO_ROOT, 'axil-lang', 'bootstrap'))

import lesilc  # noqa: E402
import lesil_lsp  # noqa: E402
import elf64_run  # noqa: E402
import targets  # noqa: E402


def run_lesil_elf(src: str):
    binary, meta = lesilc.compile_lesil(src, target='linux-x86_64')
    cpu = elf64_run.ELF64CPU(binary, ['lesil.elf'])
    rc = cpu.run()
    out = cpu.stdout_buf.decode('utf-8', errors='replace')
    return rc, out, meta


def run_lesil_win(src: str):
    binary, meta = lesilc.compile_lesil(src, target='windows-x86_64-native')
    with tempfile.NamedTemporaryFile(suffix='.exe', delete=False) as tf:
        tf.write(binary)
        exe_p = tf.name
    try:
        p = subprocess.run([exe_p], capture_output=True, text=True, timeout=15)
        return p.returncode, p.stdout.replace('\r\n', '\n'), meta
    finally:
        try:
            os.remove(exe_p)
        except OSError:
            pass


class TestLesilV01(unittest.TestCase):
    def test_1_hello_pipeline_comptime_and_monomorphized_generics(self):
        with open(os.path.join(LESIL_ROOT, 'examples', 'hello_pipeline.lesil'), 'r', encoding='utf-8') as f:
            src = f.read()
        rc, out, meta = run_lesil_elf(src)
        self.assertEqual(rc, 0)
        self.assertEqual(out, "1 KB = 1024 bytes\nPiped = 42, Max = 99\n")
        # Verify comptime folded `2 ** 10` -> `1024` in lowered Axil
        self.assertIn('1024 > kb', meta['axil_source'])
        self.assertIn('::max_val__i64', meta['axil_source'])
        if sys.platform == 'win32':
            rc_w, out_w, _ = run_lesil_win(src)
            self.assertEqual(rc_w, 0)
            self.assertEqual(out_w, out)

    def test_2_lexical_region_arena_and_error_unions_catch_match(self):
        with open(os.path.join(LESIL_ROOT, 'examples', 'region_and_errors.lesil'), 'r', encoding='utf-8') as f:
            src = f.read()
        rc, out, meta = run_lesil_elf(src)
        self.assertEqual(rc, 0)
        self.assertEqual(out, "ok=50, err_line=42\n")
        self.assertIn('# 1-cycle region batch_arena reset', meta['axil_source'])
        if sys.platform == 'win32':
            rc_w, out_w, _ = run_lesil_win(src)
            self.assertEqual(rc_w, 0)
            self.assertEqual(out_w, out)

    def test_3_region_escape_analysis_rejects_leaking_pointers(self):
        bad_return = """
        fn leak() -> i64 {
            region r {
                let p = region_alloc(32)
                return p
            }
        }
        """
        with self.assertRaises(lesilc.RegionEscapeError):
            lesilc.compile_lesil_to_axil(bad_return)

        bad_assign = """
        fn main() {
            let mut outer = 0
            region r {
                let p = region_alloc(32)
                outer = p
            }
        }
        """
        with self.assertRaises(lesilc.RegionEscapeError):
            lesilc.compile_lesil_to_axil(bad_assign)

    def test_4_exhaustive_match_checker_rejects_missing_variant(self):
        bad_match = """
        enum Color { Red, Green, Blue }
        fn main() {
            let c = Red
            let v = match c {
                Red => 1,
                Green => 2,
            }
            io.print("{v}\\n")
        }
        """
        with self.assertRaises(lesilc.ExhaustivenessError):
            lesilc.compile_lesil_to_axil(bad_match)

    def test_5_soa_table_and_zero_allocation_fused_stream_pipeline(self):
        with open(os.path.join(LESIL_ROOT, 'examples', 'table_analytics.lesil'), 'r', encoding='utf-8') as f:
            src = f.read()
        rc, out, meta = run_lesil_elf(src)
        self.assertEqual(rc, 0)
        # Settled rows: 100 + 400 + 50 = 550; doubled = 1100; count = 3
        self.assertEqual(out, "Settled count=3, Doubled Volume=1100\n")
        if sys.platform == 'win32':
            rc_w, out_w, _ = run_lesil_win(src)
            self.assertEqual(rc_w, 0)
            self.assertEqual(out_w, out)

    def test_6_compile_time_target_pal_and_inline_axil_block(self):
        src = """
        fn main() {
            let mut tag = 0
            @target("linux") { tag = 1 }
            @target("windows") { tag = 2 }
            @target("android") { tag = 3 }
            let raw = 0
            axil {
                21 | * 2 > raw
            }
            io.print("os={tag}, raw={raw}\\n")
        }
        """
        rc_l, out_l, _ = run_lesil_elf(src)
        self.assertEqual(rc_l, 0)
        self.assertEqual(out_l, "os=1, raw=42\n")
        if sys.platform == 'win32':
            rc_w, out_w, _ = run_lesil_win(src)
            self.assertEqual(rc_w, 0)
            self.assertEqual(out_w, "os=2, raw=42\n")

    def test_7_android_arm64_so_and_java_free_dalvik_dex_from_lesil(self):
        src = """
        fn nativeOnCreate(env: i64, cls: i64, activity: i64, bundle: i64) -> i64 {
            return 0
        }
        fn fastScore(a: i64, b: i64) -> i64 {
            return a * 3 + b
        }
        """
        so_bytes, _ = lesilc.compile_lesil(src, target='android-arm64-so', android_pkg='com.lesil.app.MainActivity')
        so_info = targets.validate_android_elf_so(so_bytes, arch='arm64')
        self.assertEqual(so_info['page_align'], 0x4000)
        self.assertIn('Java_com_lesil_app_MainActivity_nativeOnCreate', so_info['exports'])
        self.assertIn('Java_com_lesil_app_MainActivity_fastScore', so_info['exports'])

        dex_bytes, _ = lesilc.compile_lesil(src, target='android-dex', android_pkg='com.lesil.app.MainActivity')
        dex_info = targets.validate_dex(dex_bytes)
        self.assertIn('Lcom/lesil/app/MainActivity;', dex_info['strings'])
        self.assertIn('Landroid/app/Activity;', dex_info['strings'])
        self.assertIn('onCreate', dex_info['strings'])

    def test_8_lesil_lsp_initialize_and_region_escape_diagnostic(self):
        init_res = lesil_lsp.handle_request({'id': 1, 'method': 'initialize'})
        self.assertEqual(init_res['result']['serverInfo']['name'], 'lesil-lsp')
        diag_res = lesil_lsp.handle_request({
            'method': 'textDocument/didOpen',
            'params': {'textDocument': {'text': 'fn f() -> i64 { region r { let p = region_alloc(16)\n return p } }'}},
        })
        diags = diag_res['params']['diagnostics']
        self.assertEqual(len(diags), 1)
        self.assertIn('Region escape error', diags[0]['message'])


if __name__ == '__main__':
    unittest.main()
