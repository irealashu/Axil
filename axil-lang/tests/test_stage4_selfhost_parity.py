"""Stage 4: Python vs. Native Self-Hosted Compiler Parity & Reproducible 3-Stage Bootstrap."""
import hashlib
import os
import sys
import tempfile
import subprocess
import unittest
from helpers import ROOT_DIR, axilc, elf64_run, compile_and_run_elf
import targets


SELFHOST_CONFORMANCE = [
    ("hello", '"Hello Self-Hosted Axil!\\n" | $\n', "Hello Self-Hosted Axil!\n"),
    ("arith", "10 > a\n25 > b\na | + b | * 2 | - 5 | $\n", "65\n"),
    ("branch", "15 > x\nx | ? [ < 20 : 100 | 200 ] | $\nx | ? [ > 20 : 1 | 2 ] | $\n", "100\n2\n"),
    ("loop_fact", "6 > n\n1 > acc\nn | @ [ > 0 : acc | * n > acc | n | - 1 > n ]\nacc | $\n", "720\n"),
    ("modulo", "100 | / 7 | $\n100 | % 7 | $\n", "14\n2\n"),
    ("subroutine", "::triple [ * 3 ]\n14 | -> triple | $\n", "42\n"),
    ("memory", "0x500000 > p\n123456 | ]8 p\np | [8 | $\n", "123456\n"),
]


class TestSelfHostingParityAndBootstrap(unittest.TestCase):
    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(os.path.join(ROOT_DIR, 'bin', 'axilc.exe')),
                         "Requires native Windows axilc.exe")
    def test_python_and_native_compiler_semantic_parity(self):
        native_exe = os.path.join(ROOT_DIR, 'bin', 'axilc.exe')
        with tempfile.TemporaryDirectory() as td:
            for name, src, expected in SELFHOST_CONFORMANCE:
                with self.subTest(program=name):
                    src_path = os.path.join(td, f'{name}.axil')
                    elf_path = os.path.join(td, f'{name}_native.elf')
                    with open(src_path, 'w', encoding='utf-8') as f:
                        f.write(src)
                    # 1. Compile with Python axilc.py and run
                    rc_py, out_py, _, _ = compile_and_run_elf(src)
                    self.assertEqual(rc_py, 0)
                    self.assertEqual(out_py, expected)
                    # 2. Compile with native self-hosted axilc.exe (ZERO Python!) and run
                    proc = subprocess.run([native_exe, src_path, '-o', elf_path], capture_output=True, text=True, timeout=15)
                    self.assertEqual(proc.returncode, 0, f"axilc.exe failed on {name}: {proc.stderr}")
                    with open(elf_path, 'rb') as f:
                        native_elf = f.read()
                    targets.validate_elf64(native_elf)
                    cpu = elf64_run.ELF64CPU(native_elf, [elf_path])
                    rc_nat = cpu.run()
                    out_nat = cpu.stdout_buf.decode('utf-8', errors='replace')
                    self.assertEqual(rc_nat, 0)
                    self.assertEqual(out_nat, out_py, f"Parity mismatch on {name}: native={out_nat!r} vs py={out_py!r}")

    @unittest.skipUnless(sys.platform == 'win32' and os.path.exists(os.path.join(ROOT_DIR, 'bin', 'axilc.exe')),
                         "Requires native Windows axilc.exe")
    def test_reproducible_three_stage_bootstrap_fixed_point(self):
        native_exe = os.path.join(ROOT_DIR, 'bin', 'axilc.exe')
        compiler_src = os.path.join(ROOT_DIR, 'src', 'axilc.axil')
        with tempfile.TemporaryDirectory() as td:
            s2_path = os.path.join(td, 'stage2')
            s3_path = os.path.join(td, 'stage3')
            # Stage 1 (native axilc.exe) -> Stage 2
            p2 = subprocess.run([native_exe, compiler_src, '-o', s2_path], capture_output=True, text=True, timeout=30)
            self.assertEqual(p2.returncode, 0, f"stage1->stage2 failed: {p2.stderr}")
            with open(s2_path, 'rb') as f:
                s2_bytes = f.read()
            targets.validate_elf64(s2_bytes)
            # Stage 2 (ELF64) -> Stage 3
            cpu = elf64_run.ELF64CPU(s2_bytes, [s2_path, compiler_src, '-o', s3_path])
            rc3 = cpu.run()
            self.assertEqual(rc3, 0, f"stage2->stage3 failed: {cpu.stderr_buf.decode('utf-8', errors='replace')}")
            with open(s3_path, 'rb') as f:
                s3_bytes = f.read()
            # Reproducibility: Stage 2 == Stage 3 bit-for-bit!
            h2 = hashlib.sha256(s2_bytes).hexdigest()
            h3 = hashlib.sha256(s3_bytes).hexdigest()
            self.assertEqual(len(s2_bytes), len(s3_bytes))
            self.assertEqual(h2, h3, f"Bootstrap fixed-point mismatch: stage2={h2} vs stage3={h3}")


if __name__ == '__main__':
    unittest.main()
