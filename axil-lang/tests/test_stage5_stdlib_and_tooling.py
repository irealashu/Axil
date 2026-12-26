"""Stage 5: Standard Library, Formatter, Linter, LSP, VS Code Grammar, and Benchmarks."""
import json
import os
import sys
import unittest
from helpers import ROOT_DIR, axilc, run_differential_o0_o2

TOOLS_DIR = os.path.join(ROOT_DIR, 'tools')
BENCH_DIR = os.path.join(ROOT_DIR, 'benchmarks')
for d in (TOOLS_DIR, BENCH_DIR):
    if d not in sys.path:
        sys.path.insert(0, d)

import axilfmt
import axillint
import axil_lsp
import run_benchmarks


class TestStdlibAndTooling(unittest.TestCase):
    def test_stdlib_math_gcd_and_sum8(self):
        src = """
        << "lib/std.axil"
        -17 | -> abs | $
        6 | -> square | $
        3 | -> cube | $
        5 | -> pow2 | $
        -9 | -> sign | $
        0 | -> sign | $
        9 | -> sign | $
        48 > _gcd_a
        18 | -> gcd | $
        0x500000 > _sum_ptr
        10 | ]8 _sum_ptr
        _sum_ptr | + 8 > p2
        20 | ]8 p2
        _sum_ptr | + 16 > p3
        30 | ]8 p3
        3 | -> sum8 | $
        """
        pre = axilc.preprocess_source(src, ROOT_DIR)
        run_differential_o0_o2(self, pre, "17\n36\n27\n32\n-1\n0\n1\n6\n60\n")

    def test_formatter_idempotency(self):
        messy = "5 > n\nn | @ [ > 0 :\n  n | $\n    n | - 1 > n\n]\n"
        once = axilfmt.format_axil(messy)
        twice = axilfmt.format_axil(once)
        self.assertEqual(once, twice)
        self.assertIn("  n | $\n  n | - 1 > n\n", once)

    def test_linter_detects_div0_and_dead_sub(self):
        diags = axillint.lint_source("::dead_fn [ 1 ]\n10 | / 0 | $\n")
        msgs = [d['message'] for d in diags]
        self.assertTrue(any('zero' in m.lower() for m in msgs), msgs)
        self.assertTrue(any('dead_fn' in m for m in msgs), msgs)

    def test_lsp_initialize_diagnostics_and_hover(self):
        docs = {}
        r_init = axil_lsp.handle_message({'jsonrpc': '2.0', 'id': 1, 'method': 'initialize', 'params': {}}, docs)
        self.assertEqual(r_init[0]['result']['serverInfo']['name'], 'axil-lsp')

        r_open = axil_lsp.handle_message({
            'jsonrpc': '2.0', 'method': 'textDocument/didOpen',
            'params': {'textDocument': {'uri': 'file:///a.axil', 'text': '10 | / 0 | $\n'}},
        }, docs)
        self.assertEqual(r_open[0]['method'], 'textDocument/publishDiagnostics')
        self.assertGreaterEqual(len(r_open[0]['params']['diagnostics']), 1)

        r_hover = axil_lsp.handle_message({
            'jsonrpc': '2.0', 'id': 2, 'method': 'textDocument/hover',
            'params': {'textDocument': {'uri': 'file:///a.axil'}, 'position': {'line': 0, 'character': 11}},
        }, docs)
        self.assertIn('Stdout sink', r_hover[0]['result']['contents']['value'])

    def test_vscode_grammar_valid_json(self):
        pkg_path = os.path.join(ROOT_DIR, 'editors', 'vscode', 'package.json')
        tm_path = os.path.join(ROOT_DIR, 'editors', 'vscode', 'syntaxes', 'axil.tmLanguage.json')
        with open(pkg_path, 'r', encoding='utf-8') as f:
            pkg = json.load(f)
        with open(tm_path, 'r', encoding='utf-8') as f:
            tm = json.load(f)
        self.assertEqual(pkg['name'], 'axil-lang')
        self.assertEqual(tm['scopeName'], 'source.axil')

    def test_benchmark_harness_smoke(self):
        res = run_benchmarks.run_benchmarks()
        self.assertEqual(len(res), 2)
        for r in res:
            self.assertGreater(r['size_bytes'], 100)

    @unittest.skipUnless(sys.platform == 'win32', "Native Win64 CreateThread/WaitForSingleObject test")
    def test_native_os_multithreading_and_inplace_alu(self):
        from helpers import compile_and_run_win
        src = """
        ::t_worker [
          > tid
          tid | + 1 | * 100 > res
          tid | * 8 | + 0x510000 > slot
          res | ]8 slot
        ]
        56 | $$ (&t_worker, 0) > h0
        56 | $$ (&t_worker, 1) > h1
        61 | $$ (h0)
        61 | $$ (h1)
        0x510000 | [8 > s
        0x510008 | [8 | + s > s
        s | $
        """
        rc, out, _, _ = compile_and_run_win(src, opt_level=2)
        self.assertEqual(rc, 0)
        self.assertEqual(out.replace('\r\n', '\n'), "300\n")


if __name__ == '__main__':
    unittest.main()
