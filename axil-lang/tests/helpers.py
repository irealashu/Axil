"""Shared test helpers for the Axil compiler verification suite."""
import os
import sys
import tempfile
import subprocess

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BOOTSTRAP_DIR = os.path.join(ROOT_DIR, 'bootstrap')
if BOOTSTRAP_DIR not in sys.path:
    sys.path.insert(0, BOOTSTRAP_DIR)

import axilc
import elf64_run


def compile_and_run_elf(src, opt_level=2, safe=False, args=None):
    """Compile Axil source to Linux ELF64 and execute it in elf64_run.ELF64CPU."""
    binary, meta = axilc.compile_source(src, safe=safe, win32_pe=False, opt_level=opt_level)
    cpu = elf64_run.ELF64CPU(binary, ['test.elf'] + (args or []))
    rc = cpu.run()
    out = cpu.stdout_buf.decode('utf-8', errors='replace')
    err = cpu.stderr_buf.decode('utf-8', errors='replace')
    return rc, out, err, meta


def compile_and_run_win(src, opt_level=2, safe=False, args=None):
    """Compile Axil source to native Windows PE32+ and execute it natively."""
    binary, meta = axilc.compile_source(src, safe=safe, win32_pe=True, opt_level=opt_level)
    with tempfile.NamedTemporaryFile(suffix='.exe', delete=False) as tf:
        tf.write(binary)
        exe_path = tf.name
    try:
        proc = subprocess.run(
            [exe_path] + (args or []),
            capture_output=True,
            text=True,
            timeout=15,
        )
        return proc.returncode, proc.stdout, proc.stderr, meta
    finally:
        try:
            os.remove(exe_path)
        except OSError:
            pass


def run_differential_o0_o2(testcase, src, expected_stdout=None, expected_rc=0, run_native_win=True):
    """
    Compile and execute `src` at BOTH -O0 and -O2 on ELF64 (and native Win64 if on Windows),
    asserting bit-for-bit identical stdout and exit code.
    """
    rc0, out0, err0, meta0 = compile_and_run_elf(src, opt_level=0)
    rc2, out2, err2, meta2 = compile_and_run_elf(src, opt_level=2)
    testcase.assertEqual(rc0, expected_rc, f"-O0 ELF exit code mismatch: {rc0} (stderr={err0!r})")
    testcase.assertEqual(rc2, expected_rc, f"-O2 ELF exit code mismatch: {rc2} (stderr={err2!r})")
    testcase.assertEqual(out0, out2, f"Differential mismatch -O0 vs -O2!\n-O0: {out0!r}\n-O2: {out2!r}")
    if expected_stdout is not None:
        testcase.assertEqual(out2, expected_stdout)
    if run_native_win and sys.platform == 'win32':
        rcw0, outw0, _, _ = compile_and_run_win(src, opt_level=0)
        rcw2, outw2, _, _ = compile_and_run_win(src, opt_level=2)
        outw0_n = outw0.replace('\r\n', '\n')
        outw2_n = outw2.replace('\r\n', '\n')
        testcase.assertEqual(rcw0, expected_rc)
        testcase.assertEqual(rcw2, expected_rc)
        testcase.assertEqual(outw0_n, out0, f"Win -O0 vs ELF mismatch: {outw0_n!r} vs {out0!r}")
        testcase.assertEqual(outw2_n, out2, f"Win -O2 vs ELF mismatch: {outw2_n!r} vs {out2!r}")
    return meta0, meta2
