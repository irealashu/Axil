"""Stage 1.1: Lexer, Parser, Preprocessor, and Diagnostics test suite."""
import unittest
from helpers import axilc, compile_and_run_elf


class TestLexerAndParser(unittest.TestCase):
    def test_lex_all_core_tokens(self):
        src = '0x10 > a\n-42 | + a | * 3 | /+ 2 | %+ 2 | & 7 | || 1 | ^ 2 | << 1 | >> 1 | ~ | ! | ++ | -- | $\n'
        toks = axilc.lex(src)
        types = [t.type for t in toks if t.type not in ('NEWLINE', 'EOF')]
        self.assertIn('INT', types)
        for op in ('>', '|', '+', '*', '/+', '%+', '&', '||', '^', '<<', '>>', '~', '!', '++', '--', '$'):
            self.assertIn(op, types)

    def test_lex_string_escapes_and_comments(self):
        src = '# leading comment\n"line1\\n\\t\\"quoted\\"\\\\end\\n" | $ # trailing comment\n'
        rc, out, _, _ = compile_and_run_elf(src)
        self.assertEqual(rc, 0)
        self.assertEqual(out, 'line1\n\t"quoted"\\end\n')

    def test_lex_hex_and_negative_ints(self):
        src = '0xFF | + -5 | $\n'
        rc, out, _, _ = compile_and_run_elf(src)
        self.assertEqual(rc, 0)
        self.assertEqual(out, '250\n')

    def test_struct_offset_preprocessing(self):
        src = '::Node { next: 0, val: 8, size: 16 }\n0x500000 > p\n77 | ]8 p\np | + Node.val > q\n99 | ]8 q\np | + Node.val | [8 | $\nNode.size | $\n'
        pre = axilc.preprocess_source(src)
        rc, out, _, _ = compile_and_run_elf(pre)
        self.assertEqual(rc, 0)
        self.assertEqual(out, '99\n16\n')

    def test_negative_unterminated_string_has_location(self):
        with self.assertRaises(SyntaxError) as ctx:
            axilc.lex('10 > x\n"unterminated\n')
        self.assertIn('2:', str(ctx.exception))

    def test_negative_unexpected_character_has_location(self):
        with self.assertRaises(SyntaxError) as ctx:
            axilc.lex('10 > x\n`bad`\n')
        self.assertIn('2:', str(ctx.exception))

    def test_negative_undefined_identifier_has_location(self):
        with self.assertRaises(NameError) as ctx:
            axilc.compile_source('10 > x\nmissing_var | $\n')
        msg = str(ctx.exception)
        self.assertIn('missing_var', msg)
        self.assertIn('2:', msg)

    def test_negative_duplicate_subroutine(self):
        src = '::foo [ 1 ]\n::foo [ 2 ]\n-> foo | $\n'
        with self.assertRaises(SyntaxError) as ctx:
            axilc.compile_source(src)
        self.assertIn('Duplicate subroutine', str(ctx.exception))

    def test_negative_undefined_subroutine_call(self):
        with self.assertRaises(NameError) as ctx:
            axilc.compile_source('-> nonexistent | $\n')
        self.assertIn('nonexistent', str(ctx.exception))

    def test_negative_truncated_branch_and_loop(self):
        for bad in [
            '1 | ? [ == 1 : 2 ]',          # missing false arm
            '1 | ? [ == 1 :',              # truncated branch
            '1 | @ [ > 0 :',               # truncated loop
            '1 | +',                       # missing binary operand
            '1 |',                         # trailing pipe
        ]:
            with self.subTest(bad=bad):
                with self.assertRaises((SyntaxError, IndexError)):
                    axilc.compile_source(bad)


if __name__ == '__main__':
    unittest.main()
