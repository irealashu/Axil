"""Stage 7: Complete Platform Verification — Borrow Checker, Enums, Generics, Reclaiming Heap, UTF-8 Strings, Result, Constant Folding, Winsock FFI & axilpkg App Templates."""
import os
import sys
import tempfile
import unittest
from helpers import ROOT_DIR, axilc, compile_and_run_win, run_differential_o0_o2

TOOLS_DIR = os.path.join(ROOT_DIR, 'tools')
if TOOLS_DIR not in sys.path:
    sys.path.insert(0, TOOLS_DIR)

import axilpkg


class TestCompletePlatform(unittest.TestCase):
    def test_1_static_borrow_checker_conflicts_and_mutation(self):
        # Exclusive mutable borrow while already immutably borrowed
        e1 = axilc.check_safety(axilc.lex('10 > x\n&x\n&!x\n'))
        self.assertTrue(any('borrow error' in e.lower() for e in e1), e1)

        # Mutating variable while immutably borrowed
        e2 = axilc.check_safety(axilc.lex('10 > x\n&x\n20 > x\n'))
        self.assertTrue(any('cannot mutate' in e.lower() for e in e2), e2)

        # Freeing a borrowed pointer
        e3 = axilc.check_safety(axilc.lex('0x600000 > p\n&p\np | -> heap_free\n'))
        self.assertTrue(any('cannot free borrowed' in e.lower() for e in e3), e3)

    def test_2_tagged_enums_and_monomorphized_generics(self):
        src = """
        ::Color { RED, GREEN, BLUE }
        ::Status { OK = 0, ERR = 5, RETRY = 6 }
        ::max<T>(a, b) [
          a | ? [ > b : a | b ]
        ]
        Color.RED | $
        Color.GREEN | $
        Color.BLUE | $
        Status.ERR | $
        Status.RETRY | $
        -> max<i64>(15, 42) | $
        -> max<u64>(99, 12) | $
        """
        pre = axilc.preprocess_source(src)
        run_differential_o0_o2(self, pre, "0\n1\n2\n5\n6\n42\n99\n")

    def test_3_reclaiming_freelist_heap_allocator_reuses_memory(self):
        src = """
        << "lib/std.axil"
        32 | -> heap_alloc > p1
        32 | -> heap_alloc > p2
        p1 | -> heap_free
        32 | -> heap_alloc > p3
        # Reclaimed p3 MUST equal p1 (exact address reuse)!
        p3 | ? [ == p1 : 1 | 0 ] | $
        # p2 must still be distinct from p3
        p2 | ? [ != p3 : 1 | 0 ] | $
        """
        pre = axilc.preprocess_source(src, ROOT_DIR)
        run_differential_o0_o2(self, pre, "1\n1\n")

    def test_4_utf8_string_utils_and_result_helpers(self):
        src = """
        << "lib/std.axil"
        # Build "hi" in heap buffer a, copy to b, compare a vs b
        16 | -> heap_alloc > sa
        16 | -> heap_alloc > sb
        104 | ]1 sa
        sa | + 1 > sa1
        105 | ]1 sa1
        sa | + 2 > sa2
        0 | ]1 sa2
        sa > _scp_src
        sb | -> cstr_cpy
        sb | -> cstr_len | $
        sa > _sc_a
        sb | -> cstr_cmp | $

        # Result Ok / Err + unwrap_or
        42 | -> result_ok > r_ok
        r_ok > _ru_res
        -1 | -> result_unwrap_or | $
        99 | -> result_err > r_err
        r_err > _ru_res
        -1 | -> result_unwrap_or | $
        """
        pre = axilc.preprocess_source(src, ROOT_DIR)
        run_differential_o0_o2(self, pre, "2\n0\n42\n-1\n")

    def test_5_middle_end_constant_folding_and_algebraic_identities(self):
        src = '10 | + 20 | * 3 | + 0 | - 0 | * 1 | ^ 0 | $\n'
        folded = axilc.fold_constant_tokens(axilc.lex(src))
        ints = [t.val for t in folded if t.type == 'INT']
        self.assertEqual(ints, [90])
        run_differential_o0_o2(self, src, "90\n")

    @unittest.skipUnless(sys.platform == 'win32', "Native Win64 Winsock FFI & axilpkg run test")
    def test_6_win64_winsock_ffi_and_axilpkg_templates(self):
        # Verify Winsock2 loads and initializes cleanly via C ABI FFI (ws2_32.dll!WSAStartup)
        src = """
        << "lib/std.axil"
        -> net_init_winsock | ? [ != 0 : 1 | 0 ] | $
        """
        pre = axilc.preprocess_source(src, ROOT_DIR)
        rc, out, _, _ = compile_and_run_win(pre, opt_level=2)
        self.assertEqual(rc, 0)
        self.assertEqual(out.replace('\r\n', '\n'), "1\n")

        # Verify axilpkg end-to-end app creation, build, and execution for cli, mt, and ffi templates!
        for tmpl, expected in [('cli', 'Hello from app_cli! Answer = 42\n'), ('mt', '30\n'), ('ffi', '42\n')]:
            with tempfile.TemporaryDirectory() as td:
                axilpkg.cmd_init(td, name=f'app_{tmpl}', template=tmpl, target='windows-x86_64-native')
                rc_r, out_r, err_r = axilpkg.cmd_run(td)
                self.assertEqual(rc_r, 0, f"axilpkg run ({tmpl}) failed: {err_r}")
                self.assertEqual(out_r.replace('\r\n', '\n'), expected)


if __name__ == '__main__':
    unittest.main()
