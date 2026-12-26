"""Stage 1.2 & 1.5: Language Semantics and Stress Tests."""
import unittest
from helpers import compile_and_run_elf, run_differential_o0_o2


class TestSemanticsAndStress(unittest.TestCase):
    def test_strict_left_to_right_associativity(self):
        # 2 + 3 * 4 in Axil is (2 + 3) * 4 = 20, NOT 14!
        run_differential_o0_o2(self, '2 | + 3 | * 4 | $\n', '20\n')

    def test_bitwise_unary_and_power(self):
        src = """
        12 | & 10 | $
        12 | || 10 | $
        12 | ^ 10 | $
        1 | << 8 | >> 2 | $
        0 | ! | $
        5 | ! | $
        10 | ++ | ++ | -- | $
        0 | ~ | $
        2 | ** 10 | $
        """
        run_differential_o0_o2(self, src, "8\n14\n6\n64\n1\n0\n11\n-1\n1024\n")

    def test_memory_apertures_1_4_8_bytes(self):
        src = """
        0x500000 > p
        0x1122334455667788 | ]8 p
        p | [8 | $
        p | [4 | $
        p | [1 | $
        0xAA | ]1 p
        p | [1 | $
        0x12345678 | ]4 p
        p | [4 | $
        """
        expected = f"{0x1122334455667788}\n{0x55667788}\n{0x88}\n{0xAA}\n{0x12345678}\n"
        run_differential_o0_o2(self, src, expected)

    def test_pattern_matching_and_string_interpolation(self):
        src = """
        2 > code
        code | ? [
          0 : "ZERO\\n"
          1 : "ONE\\n"
          2 : "TWO\\n"
          _ : "OTHER\\n"
        ] | $
        42 > ans
        "val={ans}\\n" | $
        """
        run_differential_o0_o2(self, src, "TWO\nval=42\n")

    def test_custom_exit_code(self):
        rc, out, _, _ = compile_and_run_elf('7 | !!\n')
        self.assertEqual(rc, 7)
        self.assertEqual(out, '')

    def test_stress_60_variables_spilling_past_pinned_regs(self):
        lines = [f"{i} > v{i}" for i in range(60)]
        lines.append("0 > sum")
        for i in range(60):
            lines.append(f"sum | + v{i} > sum")
        lines.append("sum | $")
        src = "\n".join(lines) + "\n"
        expected = f"{sum(range(60))}\n"
        run_differential_o0_o2(self, src, expected)

    def test_stress_deeply_nested_conditions(self):
        # 10 levels of nested conditional branches
        expr = "1"
        for _ in range(10):
            expr = f"1 | ? [ == 1 : {expr} | 0 ]"
        src = expr + " | $\n"
        run_differential_o0_o2(self, src, "1\n")

    def test_stress_deep_recursion(self):
        src = """
        ::sum_rec [
          > n
          n | ? [ <= 0 : 0 | n | - 1 | -> sum_rec | + n ]
        ]
        150 | -> sum_rec | $
        """
        run_differential_o0_o2(self, src, f"{150 * 151 // 2}\n")

    def test_stress_large_string_literal(self):
        payload = "A" * 2048
        src = f'"{payload}\\n" | $\n'
        rc, out, _, _ = compile_and_run_elf(src)
        self.assertEqual(rc, 0)
        self.assertEqual(out, payload + "\n")


if __name__ == '__main__':
    unittest.main()
