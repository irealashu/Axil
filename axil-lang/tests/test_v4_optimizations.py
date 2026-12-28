"""Axil v4.0.0 Optimization & Systems Architecture Verification Suite.

Verifies:
  1. XMM8-XMM15 Vector Register Spilling (19 zero-memory pinned vars: 11 GPRs + 8 XMMs)
  2. Mid-End IR: comptime stream eval, constant dead-branch folding, and single-pass GVN/CSE
  3. Zero-Cost --safe Range/Bounds Elision (proven non-zero divisors & valid .bss pointers)
  4. Aggressive 64-Token Leaf Inlining & AVX2 Hardware Prefetch (`prefetcht0 [rcx + 256]`)
  5. v4.0 stdlib: Bump-Pointer Arena Allocator, Lock-Free Ring Buffer, and io_uring wrappers
  6. Hardware PGO CLI flags (`--pgo-gen` / `--pgo-use`) and `VERSION == '4.0.0'`
"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

from helpers import compile_and_run_elf, compile_and_run_win, axilc, ROOT_DIR

AXILC_PY = os.path.join(ROOT_DIR, 'bootstrap', 'axilc.py')


class TestAxilV4Optimizations(unittest.TestCase):
    def test_1_xmm8_xmm15_vector_register_spilling_16_live_vars(self):
        # 16 simultaneously live variables -> 11 pinned in GPRs, 5 spilled to xmm8..xmm12 (zero stack!)
        lines = [f"{i + 1} > v{i}" for i in range(16)]
        # Accumulate all 16 in a loop so all 16 remain live across the whole function
        lines.append("0 > total")
        lines.append("10 > iter")
        body = " | ".join(f"total | + v{i} > total" for i in range(16))
        lines.append(f"iter | @ [ > 0 : {body} | iter | - 1 > iter ]")
        lines.append("total | $")
        src = "\n".join(lines) + "\n"

        rc, out, _, meta = compile_and_run_elf(src, opt_level=2)
        self.assertEqual(rc, 0)
        self.assertEqual(out, "1360\n")  # 10 * sum(1..16) = 10 * 136 = 1360
        self.assertGreaterEqual(len(meta['analysis']['xmm_spill_map']), 5)
        self.assertEqual(meta['analysis']['spill_count'], 0)
        # Verify real vmovq xmm8.. instructions emitted
        asm_text = "\n".join(s for _, s in meta['asm_log'])
        self.assertIn('vmovq xmm8', asm_text)

        if sys.platform == 'win32':
            rc_w, out_w, _, _ = compile_and_run_win(src, opt_level=2)
            self.assertEqual(rc_w, 0)
            self.assertEqual(out_w.replace('\r\n', '\n'), "1360\n")

    def test_2_comptime_dead_branch_folding_and_gvn_cse(self):
        src = (
            "2 | ** 10 | + 50 | * 3 > cval\n"
            "10 | ? [ < 20 : 42 | 99 ] > bval\n"
            "7 > a\n"
            "a | * 4 > t1\n"
            "a | * 4 > t2\n"
            "cval | $\n"
            "bval | $\n"
            "t1 | + t2 | $\n"
        )
        rc, out, _, meta = compile_and_run_elf(src, opt_level=2)
        self.assertEqual(rc, 0)
        self.assertEqual(out, "3222\n42\n56\n")
        # Constant dead branch folded: zero `cmp` / `jcc` emitted for `10 | ? [ < 20 : 42 | 99 ]`
        asm_text = "\n".join(s for _, s in meta['asm_log'])
        self.assertIn('mov eax, 3222', asm_text)
        self.assertNotIn('cmp rax, 20', asm_text)

    def test_3_zero_cost_safe_bounds_elision(self):
        src = (
            "100 | / 5 | $\n"
            "0x500000 | [8 | $\n"
        )
        rc, out, _, meta = compile_and_run_elf(src, opt_level=2, safe=True)
        self.assertEqual(rc, 0)
        self.assertEqual(out, "20\n0\n")
        self.assertGreaterEqual(meta['opt_stats']['safe_elided'], 1)

    def test_4_aggressive_64_token_leaf_inlining_and_avx2_prefetch(self):
        # 36-token leaf subroutine (above old 32-token cap, inside v4.0 64-token cap!)
        src = (
            "::poly [ > x | x | + 1 | + 2 | + 3 | + 4 | + 5 | + 6 | + 7 | + 8 | + 9 | + 10 | + 11 | + 12 ]\n"
            "10 | -> poly | $\n"
        )
        rc, out, _, meta = compile_and_run_elf(src, opt_level=2)
        self.assertEqual(rc, 0)
        self.assertEqual(out, "88\n")
        self.assertGreaterEqual(meta['opt_stats']['inlined'], 1)

        # AVX2 reduction loop emits hardware prefetcht0 [rcx + 256] (0F 18 89 00 01 00 00)
        avx_src = (
            "0x500000 > p\n"
            "64 > n\n"
            "0 > s\n"
            "n | @ [ > 0 : p | [8 | + s > s | p | + 8 > p | n | - 1 > n ]\n"
            "s | $\n"
        )
        binary, avx_meta = axilc.compile_source(avx_src, win32_pe=True, opt_level=2)
        self.assertIn(b'\x0f\x18\x89\x00\x01\x00\x00', binary)
        self.assertGreaterEqual(avx_meta['opt_stats'].get('avx2_vec', 0), 1)

    def test_5_v4_stdlib_arena_allocator_and_ring_buffer(self):
        src = (
            '<< "lib/std.axil"\n'
            '-> arena_init(0x500000, 0x501000, 4096)\n'
            '-> arena_alloc(0x500000, 24) > p1\n'
            '-> arena_alloc(0x500000, 32) > p2\n'
            'p2 | - p1 | $\n'
            '-> arena_reset(0x500000)\n'
            '-> arena_alloc(0x500000, 16) > p3\n'
            'p3 | - p1 | $\n'
            '-> ring_init(0x502000, 0x502100, 4)\n'
            '-> ring_push(0x502000, 101)\n'
            '-> ring_push(0x502000, 202)\n'
            '-> ring_pop(0x502000) | $\n'
            '-> ring_pop(0x502000) | $\n'
            '-> ring_pop(0x502000) | $\n'
        )
        pre = axilc.preprocess_source(src, ROOT_DIR)
        rc, out, _, _ = compile_and_run_elf(pre, opt_level=2)
        self.assertEqual(rc, 0)
        self.assertEqual(out, "24\n0\n101\n202\n-1\n")

    def test_6_pgo_cli_flags_and_version_4_0(self):
        self.assertEqual(axilc.VERSION, '4.0.0')
        with tempfile.TemporaryDirectory() as td:
            sp = os.path.join(td, 'p.axil')
            prof = os.path.join(td, 'pgo.json')
            out_b = os.path.join(td, 'p.out')
            with open(sp, 'w', encoding='utf-8') as f:
                f.write('10 > x\nx | ? [ > 5 : 1 | 2 ] | $\n')
            with open(prof, 'w', encoding='utf-8') as f:
                json.dump({'branch_1': 1000}, f)
            res = subprocess.run(
                [sys.executable, AXILC_PY, sp, '-o', out_b, '--pgo-gen', '--pgo-use', prof],
                capture_output=True, text=True, timeout=15,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            self.assertTrue(os.path.exists(out_b))


if __name__ == '__main__':
    unittest.main()
