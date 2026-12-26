"""Stage 6: Ownership/UAF, Typed Structs & Multi-Arg Subs, Heap/Vec/HashMap/Mutex, W^X Self-Host, C FFI, Debug Map & axilpkg."""
import json
import os
import sys
import tempfile
import subprocess
import unittest
from helpers import ROOT_DIR, axilc, compile_and_run_elf, compile_and_run_win, run_differential_o0_o2
import targets

TOOLS_DIR = os.path.join(ROOT_DIR, 'tools')
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import axilpkg


class TestSixRustGapUpgrades(unittest.TestCase):
    def test_1_static_ownership_use_after_free_and_double_free(self):
        src_uaf = '0x600000 > p\np | -> heap_free\np | [8 | $\n'
        errs_uaf = axilc.check_safety(axilc.lex(src_uaf))
        self.assertTrue(any('use-after-free' in e.lower() for e in errs_uaf), errs_uaf)

        src_df = '0x600000 > p\np | -> heap_free\np | -> heap_free\n'
        errs_df = axilc.check_safety(axilc.lex(src_df))
        self.assertTrue(any('double-free' in e.lower() for e in errs_df), errs_df)

    def test_2_typed_structs_and_multi_arg_subroutines(self):
        src = """
        ::Rect { x: i64, y: i64, tag: u8 }
        ::add3(a, b, c) [
          a | + b | + c
        ]
        Rect.x | $
        Rect.y | $
        Rect.tag | $
        Rect.size | $
        -> add3(10, 20, 12) | $
        """
        pre = axilc.preprocess_source(src)
        run_differential_o0_o2(self, pre, "0\n8\n16\n24\n42\n")

    def test_3_interference_graph_zero_spills_10_vars(self):
        src = "\n".join(f"{i} > v{i}" for i in range(10)) + "\nv0 | + v9 | $\n"
        an = axilc.analyze_program(axilc.lex(src))
        self.assertIn('interference', an)
        self.assertEqual(an['spill_count'], 0)

    def test_4_stdlib_heap_vec_hashmap_and_mutex(self):
        src = """
        << "lib/std.axil"
        # Vec test
        8 | -> vec_new > v
        v > _vp_vec
        10 | -> vec_push
        20 | -> vec_push
        30 | -> vec_push
        v | -> vec_len | $
        v > _vg_vec
        0 | -> vec_get | $
        2 | -> vec_get | $

        # HashMap test (cap = 16)
        16 | -> hm_new > m
        m > _hs_map
        101 > _hs_key
        999 | -> hm_set
        202 > _hs_key
        777 | -> hm_set
        101 > _hs_key
        888 | -> hm_set
        m > _hg_map
        101 | -> hm_get | $
        202 | -> hm_get | $
        999 | -> hm_get | $

        # Mutex spinlock test
        8 | -> heap_alloc > lk
        0 | ]8 lk
        lk | -> mutex_lock
        lk | -> mutex_unlock
        lk | [8 | $
        """
        pre = axilc.preprocess_source(src, ROOT_DIR)
        run_differential_o0_o2(self, pre, "3\n10\n30\n888\n777\n0\n0\n")

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(os.path.join(ROOT_DIR, 'bin', 'axilc.exe')),
                         "Requires native Windows axilc.exe")
    def test_5_self_hosted_compiler_emits_strict_wx_elf64(self):
        native_exe = os.path.join(ROOT_DIR, 'bin', 'axilc.exe')
        compiler_src = os.path.join(ROOT_DIR, 'src', 'axilc.axil')
        with tempfile.TemporaryDirectory() as td:
            s2_path = os.path.join(td, 'stage2_wx')
            p = subprocess.run([native_exe, compiler_src, '-o', s2_path], capture_output=True, text=True, timeout=30)
            self.assertEqual(p.returncode, 0, p.stderr)
            with open(s2_path, 'rb') as f:
                s2_bytes = f.read()
            info = targets.validate_elf64(s2_bytes, require_wx=True)
            self.assertEqual([s['flags'] for s in info['segments']], [5, 6])

    @unittest.skipUnless(sys.platform == 'win32', "Native Win64 C ABI FFI test")
    def test_6_win64_c_abi_ffi_msvcrt_abs_and_debug_and_axilpkg(self):
        # Dynamically load msvcrt.dll, resolve C `abs(int)`, call abs(-12345) == 12345!
        src = """
        300 | $$ ("msvcrt.dll") > h_crt
        301 | $$ (h_crt, "abs") > fn_abs
        302 | $$ (fn_abs, -12345) | $
        """
        rc, out, _, _ = compile_and_run_win(src, opt_level=2)
        self.assertEqual(rc, 0)
        self.assertEqual(out.replace('\r\n', '\n'), "12345\n")

        # Verify axilpkg init + build + --debug symbol map
        with tempfile.TemporaryDirectory() as td:
            axilpkg.cmd_init(td, name='demo_pkg')
            out_bin = axilpkg.cmd_build(td, target_override='linux-x86_64', extra_flags=['--debug'])
            self.assertTrue(os.path.exists(out_bin))
            dbg_path = out_bin + '.axildbg.json'
            self.assertTrue(os.path.exists(dbg_path))
            with open(dbg_path, 'r', encoding='utf-8') as f:
                dbg = json.load(f)
            self.assertEqual(dbg['target'], 'linux-x86_64')
            self.assertGreater(len(dbg['asm_lines']), 5)


if __name__ == '__main__':
    unittest.main()
