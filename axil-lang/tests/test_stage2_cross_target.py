"""Stage 2: Cross-Target Conformance & Binary Format Validation Suite."""
import os
import sys
import tempfile
import subprocess
import unittest
from helpers import axilc, compile_and_run_elf, compile_and_run_win
import targets


def run_wasm32(wasm_bytes):
    with tempfile.NamedTemporaryFile(suffix='.wasm', delete=False) as tf:
        tf.write(wasm_bytes)
        wpath = tf.name
    try:
        js = (
            "const fs=require('fs'),{WASI}=require('wasi');"
            "const w=new WASI({version:'preview1'});"
            "const m=new WebAssembly.Module(fs.readFileSync(process.argv[1]));"
            "const i=new WebAssembly.Instance(m,{wasi_snapshot_preview1:w.wasiImport});"
            "w.start(i);"
        )
        p = subprocess.run(['node', '--no-warnings', '-e', js, wpath], capture_output=True, text=True, timeout=15)
        return p.returncode, p.stdout.replace('\r\n', '\n')
    finally:
        try:
            os.remove(wpath)
        except OSError:
            pass


def run_pe32(pe_bytes):
    with tempfile.NamedTemporaryFile(suffix='.exe', delete=False) as tf:
        tf.write(pe_bytes)
        epath = tf.name
    try:
        p = subprocess.run([epath], capture_output=True, text=True, timeout=15)
        return p.returncode, p.stdout.replace('\r\n', '\n')
    finally:
        try:
            os.remove(epath)
        except OSError:
            pass


CONFORMANCE_PROGRAMS = [
    ("hello_str", '"Hello Axil Stage 2!\\n" | $\n', "Hello Axil Stage 2!\n"),
    ("arith_vars", "10 > a\n25 > b\na | + b | * 2 | - 5 | $\n", "65\n"),
    ("branch_cmp", "15 > x\nx | ? [ < 20 : 100 | 200 ] | $\nx | ? [ > 20 : 1 | 2 ] | $\n", "100\n2\n"),
    ("loop_fact", "6 > n\n1 > acc\nn | @ [ > 0 : acc | * n > acc | n | - 1 > n ]\nacc | $\n", "720\n"),
    ("modulo_div", "100 | / 7 | $\n100 | % 7 | $\n", "14\n2\n"),
]


class TestCrossTargetConformance(unittest.TestCase):
    def test_target_registry_complete(self):
        expected = {'linux-x86_64', 'windows-x86_64-native', 'windows-x86_64', 'darwin-arm64', 'darwin-x86_64', 'wasm32'}
        self.assertTrue(expected.issubset(set(targets.TARGET_REGISTRY.keys())))
        for name, info in targets.TARGET_REGISTRY.items():
            self.assertTrue(info['general_purpose'], f"Target {name} not marked general_purpose")
            self.assertTrue(callable(info['validator']))

    def test_conformance_across_all_6_targets(self):
        for prog_name, src, expected in CONFORMANCE_PROGRAMS:
            with self.subTest(program=prog_name):
                toks = axilc.lex(src)
                # 1. Linux ELF64 (validate + execute)
                elf_bytes, _ = axilc.compile_source(src, win32_pe=False)
                info_elf = targets.validate_elf64(elf_bytes)
                self.assertEqual(info_elf['format'], 'ELF64')
                rc_e, out_e, _, _ = compile_and_run_elf(src)
                self.assertEqual(rc_e, 0)
                self.assertEqual(out_e, expected)

                # 2. Windows PE32+ native (validate + execute on Windows)
                pe_nat, _ = axilc.compile_source(src, win32_pe=True)
                info_pe1 = targets.validate_pe32plus(pe_nat)
                self.assertEqual(info_pe1['format'], 'PE32+')
                if sys.platform == 'win32':
                    rc_w1, out_w1, _, _ = compile_and_run_win(src)
                    self.assertEqual(rc_w1, 0)
                    self.assertEqual(out_w1.replace('\r\n', '\n'), expected)

                # 3. Windows PE32+ standalone (validate + execute on Windows)
                pe_std, _ = targets.compile_windows_pe32plus(toks)
                info_pe2 = targets.validate_pe32plus(pe_std)
                self.assertEqual(info_pe2['format'], 'PE32+')
                if sys.platform == 'win32':
                    rc_w2, out_w2 = run_pe32(pe_std)
                    self.assertEqual(rc_w2, 0)
                    self.assertEqual(out_w2, expected)

                # 4. WASM32 + WASI (validate + execute in Node WASI)
                wasm_bytes, _ = targets.compile_wasm32(toks)
                info_w = targets.validate_wasm32(wasm_bytes)
                self.assertEqual(info_w['format'], 'WASM32')
                rc_wa, out_wa = run_wasm32(wasm_bytes)
                self.assertEqual(rc_wa, 0)
                self.assertEqual(out_wa, expected)

                # 5. macOS Mach-O arm64 (general-purpose codegen + SHA-256 CodeDirectory validation)
                m_arm, meta_arm = targets.compile_darwin_macho64(toks, arch='arm64')
                info_arm = targets.validate_macho64(m_arm, expected_arch='arm64')
                self.assertEqual(info_arm['arch'], 'arm64')
                self.assertGreater(meta_arm['code_size'], 16)

                # 6. macOS Mach-O x86_64 (general-purpose codegen + SHA-256 CodeDirectory validation)
                m_x64, meta_x64 = targets.compile_darwin_macho64(toks, arch='x86_64')
                info_x64 = targets.validate_macho64(m_x64, expected_arch='x86_64')
                self.assertEqual(info_x64['arch'], 'x86_64')
                self.assertGreater(meta_x64['code_size'], 16)

    def test_macho_subroutine_and_loop_general_purpose(self):
        src = '::dbl [ * 2 ]\n21 | -> dbl | $\n'
        toks = axilc.lex(src)
        for arch in ('arm64', 'x86_64'):
            macho, meta = targets.compile_darwin_macho64(toks, arch=arch)
            info = targets.validate_macho64(macho, expected_arch=arch)
            self.assertEqual(info['arch'], arch)
            self.assertGreater(meta['code_size'], 40)


if __name__ == '__main__':
    unittest.main()
