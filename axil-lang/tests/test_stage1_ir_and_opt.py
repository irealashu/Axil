"""Stage 1.3 & 1.4: IR Verification and -O0 vs -O2 Differential Optimizer Tests."""
import unittest
from helpers import axilc, compile_and_run_elf, run_differential_o0_o2


class TestIRVerificationAndOptimizer(unittest.TestCase):
    def test_ir_verifier_accepts_valid_program(self):
        src = '10 > a\n20 > b\na | + b | * 3 | $\n'
        analysis = axilc.analyze_program(axilc.lex(src))
        self.assertTrue(axilc.verify_ir(analysis))

    def test_ir_verifier_rejects_invalid_opcode(self):
        analysis = axilc.analyze_program(axilc.lex('1 | $\n'))
        analysis['ir'].emit(0xFE, 0, 0, 0, line=99)
        with self.assertRaises(ValueError) as ctx:
            axilc.verify_ir(analysis)
        self.assertIn('invalid opcode', str(ctx.exception))

    def test_ir_verifier_rejects_invalid_liveness(self):
        analysis = axilc.analyze_program(axilc.lex('1 > x\nx | $\n'))
        analysis['intervals']['x'] = (10, 2, 1)
        with self.assertRaises(ValueError) as ctx:
            axilc.verify_ir(analysis)
        self.assertIn('liveness invalid', str(ctx.exception))

    def test_diff_strength_reduction_and_magic_divmod(self):
        src = """
        -100 > a
        100 > b
        a | / 7 | $
        a | % 7 | $
        b | / 7 | $
        b | % 7 | $
        -1 > neg1
        neg1 | / 3 | $
        neg1 | % 3 | $
        99999999999 > big
        big | /+ 1000000000 > q
        big | %+ 1000000000 > r
        q | $
        r | $
        7 > d
        b | /+ d | $
        b | %+ d | $
        13 | * 3 | $
        13 | * 5 | $
        13 | * 9 | $
        13 | * 10 | $
        """
        expected = "-14\n-2\n14\n2\n0\n-1\n99\n999999999\n14\n2\n39\n65\n117\n130\n"
        _, meta2 = run_differential_o0_o2(self, src, expected)
        self.assertGreaterEqual(meta2['opt_stats']['divmod_fused'], 1)

    def test_diff_cmovcc_all_comparisons(self):
        src = """
        5 > x
        x | ? [ < 10 : 1 | 0 ] | $
        x | ? [ <= 5 : 1 | 0 ] | $
        x | ? [ > 5 : 1 | 0 ] | $
        x | ? [ >= 5 : 1 | 0 ] | $
        x | ? [ == 5 : 1 | 0 ] | $
        x | ? [ != 5 : 1 | 0 ] | $
        """
        _, meta2 = run_differential_o0_o2(self, src, "1\n1\n0\n1\n1\n0\n")
        self.assertGreaterEqual(meta2['opt_stats']['cmov'], 6)

    def test_diff_dce_inlining_tco_and_recursion(self):
        src = """
        ::unused_dead [ 9999 | $ ]
        ::add_one [ + 1 ]
        ::big_target [ + 1 | + 2 | + 3 | + 4 | + 5 | + 6 | + 7 | + 8 | + 9 ]
        ::tail_wrap [ + 5 | -> big_target ]
        ::fact [
          > n
          n | ? [ <= 1 : 1 | n | - 1 | -> fact | * n ]
        ]
        10 | -> add_one | $
        10 | -> tail_wrap | $
        6 | -> fact | $
        """
        _, meta2 = run_differential_o0_o2(self, src, "11\n60\n720\n")
        self.assertEqual(meta2['opt_stats']['dce_subs'], 1)
        self.assertGreaterEqual(meta2['opt_stats']['inlined'], 1)
        self.assertGreaterEqual(meta2['opt_stats']['tco'], 1)

    def test_diff_scev_linear_and_constant(self):
        src = """
        0 > s
        100 > n
        n | @ [ > 0 : s | + n > s | n | - 1 > n ]
        s | $
        n | $
        0 > t
        50 > m
        m | @ [ > 0 : t | + 7 > t | m | - 1 > m ]
        t | $
        """
        run_differential_o0_o2(self, src, "5050\n0\n350\n")

    def test_scev_128bit_overflow_free(self):
        # n = 4,000,000,000 -> n*(n+1)/2 = 8,000,000,002,000,000,000 (fits signed 64-bit, overflows n*(n+1) in 64-bit!)
        src = """
        0 > s
        4000000000 > n
        n | @ [ > 0 : s | + n > s | n | - 1 > n ]
        s | $
        """
        rc, out, _, _ = compile_and_run_elf(src, opt_level=2)
        self.assertEqual(rc, 0)
        self.assertEqual(out, "8000000002000000000\n")

    def test_diff_full_unroll_sroa_and_spcdd_with_bailouts(self):
        # Exercises full_unroll (9), sroa_gpr (9^15), and SPCDD unroll_4x (with normal + bailout cases)
        src = """
        0x500000 > buf
        buf > p
        9 > z
        z | @ [ > 0 : 0 | ]8 p | p | + 8 > p | z | - 1 > z ]
        1 | ]8 buf
        15 > e
        e | @ [ > 0 :
          0 > carry
          buf > p
          9 > k
          k | @ [ > 0 :
            p | [8 | * 9 | + carry > val
            val | /+ 1000000000 > carry
            val | %+ 1000000000 | ]8 p
            p | + 8 > p
            k | - 1 > k
          ]
          e | - 1 > e
        ]
        buf | + 8 | [8 | $
        buf | [8 | $

        # SPCDD mid-chunk bailout test (limb[2] = 5e17 -> q2 = 1.5e9 >= 10^9-1)
        0 > carry
        buf > p
        10 | ]8 p
        p | + 8 > p
        20 | ]8 p
        p | + 8 > p
        500000000000000000 | ]8 p
        p | + 8 > p
        30 | ]8 p
        p | + 8 > p
        40 | ]8 p
        3 > m
        5 > n_limbs
        buf > p
        n_limbs > k
        k | @ [ > 0 :
          p | [8 | * m | + carry > val
          val | /+ 1000000000 > carry
          val | %+ 1000000000 | ]8 p
          p | + 8 > p
          k | - 1 > k
        ]
        carry | $
        buf | + 16 | [8 | $
        buf | + 24 | [8 | $
        buf | + 32 | [8 | $
        """
        v = 9 ** 15
        expected = f"{v // 10**9}\n{v % 10**9}\n0\n0\n500000090\n121\n"
        _, meta2 = run_differential_o0_o2(self, src, expected)
        self.assertGreaterEqual(meta2['opt_stats'].get('sroa_gpr', 0), 1)
        self.assertGreaterEqual(meta2['opt_stats'].get('spcdd', 0), 1)

    def test_diff_signed_64bit_boundaries(self):
        src = """
        9223372036854775807 > max64
        max64 | + 1 > min64
        max64 | $
        min64 | $
        min64 | - 1 | $
        """
        expected = "9223372036854775807\n-9223372036854775808\n9223372036854775807\n"
        run_differential_o0_o2(self, src, expected)


if __name__ == '__main__':
    unittest.main()
