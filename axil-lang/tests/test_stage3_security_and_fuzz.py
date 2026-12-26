"""Stage 3: Security, W^X ELF64 Enforcement, Safe/Strict/Unsafe Modes, and Fuzzing."""
import random
import unittest
from helpers import axilc, compile_and_run_elf
import targets


class TestSecurityAndFuzzing(unittest.TestCase):
    def test_elf64_strict_wx_no_rwx_segments(self):
        src = '0x500000 > p\n42 | ]8 p\np | [8 | $\n'
        elf_bytes, _ = axilc.compile_source(src, win32_pe=False)
        info = targets.validate_elf64(elf_bytes, require_wx=True)
        self.assertEqual(len(info['segments']), 2)
        flags = [s['flags'] for s in info['segments']]
        self.assertEqual(flags, [5, 6])  # R-X (5) and RW- (6), zero RWX (7)!

    def test_elf64_wx_blocks_code_overwrite_at_runtime(self):
        # Attempting to write to R-X code segment (0x4000C0) must fault!
        src = '0x4000C0 > p\n99 | ]8 p\n'
        with self.assertRaises(MemoryError) as ctx:
            compile_and_run_elf(src)
        self.assertIn('W^X write violation', str(ctx.exception))

    def test_safe_mode_traps_div_by_zero_and_null_deref(self):
        # Division by zero in --safe mode must emit ud2 trap
        src_div0 = '0 > z\n10 | / z | $\n'
        with self.assertRaises(RuntimeError) as ctx1:
            compile_and_run_elf(src_div0, safe=True)
        self.assertIn('ud2', str(ctx1.exception))

        # Null/low-address dereference in --safe mode must emit ud2 trap
        src_null = '0 > p\np | [8 | $\n'
        with self.assertRaises(RuntimeError) as ctx2:
            compile_and_run_elf(src_null, safe=True)
        self.assertIn('ud2', str(ctx2.exception))

    def test_strict_mode_checks_and_syscall_policy(self):
        # Div by zero literal
        errs1 = axilc.check_safety(axilc.lex('10 | / 0 | $\n'))
        self.assertTrue(any('zero' in e.lower() for e in errs1), errs1)

        # Arena out-of-bounds literal
        errs2 = axilc.check_safety(axilc.lex('1 | ]8 0x100\n'))
        self.assertTrue(any('arena' in e.lower() for e in errs2), errs2)

        # Raw syscall restriction under --no-raw-syscall
        src_sys = '60 | $$ (0)\n'
        errs_blocked = axilc.check_safety(axilc.lex(src_sys), disallow_syscalls=True)
        self.assertTrue(any('raw syscall' in e.lower() for e in errs_blocked), errs_blocked)
        errs_allowed = axilc.check_safety(axilc.lex(src_sys), disallow_syscalls=False)
        self.assertEqual(errs_allowed, [])

    def test_compiler_hardening_source_size_limit(self):
        huge = "1\n" * (axilc.MAX_SOURCE_BYTES // 2 + 10)
        with self.assertRaises(ValueError) as ctx:
            axilc.lex(huge)
        self.assertIn('exceeds compiler limit', str(ctx.exception))

    def test_fuzz_lexer_parser_compiler_200_random_inputs(self):
        rng = random.Random(20261226)
        alphabet = [
            '0', '1', '-5', '0x10', 'a', 'b', 'x', '"hi"', '"unterm',
            '|', '>', '+', '-', '*', '/', '%', '/+', '%+', '&', '||', '^',
            '?', '@', '[', ']', ':', '::', '->', '$', '!$', '!!', '$$',
            '(', ')', ',', '\n', ';', '#', '[8', ']8', '==', '<=', '++',
        ]
        allowed_errors = (SyntaxError, NameError, TypeError, ValueError, MemoryError, IndexError)
        for _ in range(200):
            length = rng.randint(1, 25)
            src = ' '.join(rng.choice(alphabet) for _ in range(length))
            try:
                axilc.compile_source(src)
            except allowed_errors:
                pass


if __name__ == '__main__':
    unittest.main()
