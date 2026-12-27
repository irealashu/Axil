#!/usr/bin/env python3
"""Reproducible Axil benchmark harness (compile latency, binary size, and runtime)."""
import os
import sys
import time
import tempfile
import subprocess

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
BOOTSTRAP_DIR = os.path.join(ROOT_DIR, 'bootstrap')
if BOOTSTRAP_DIR not in sys.path:
    sys.path.insert(0, BOOTSTRAP_DIR)

import axilc

WORKLOADS = {
    'arith_loop': (
        '0 > s\n1000000 > n\nn | @ [ > 0 : s | + n > s | n | - 1 > n ]\ns | $\n',
        '500000500000\n',
    ),
    'bigint_pow9_81': (
        '0x500000 > buf\n1000 > reps\nreps | @ [ > 0 :\n'
        '  buf > p\n  9 > z\n  z | @ [ > 0 : 0 | ]8 p | p | + 8 > p | z | - 1 > z ]\n'
        '  1 | ]8 buf\n  81 > e\n  e | @ [ > 0 :\n'
        '    0 > carry\n    buf > p\n    9 > k\n    k | @ [ > 0 :\n'
        '      p | [8 | * 9 | + carry > val\n'
        '      val | /+ 1000000000 > carry\n'
        '      val | %+ 1000000000 | ]8 p\n'
        '      p | + 8 > p\n      k | - 1 > k\n    ]\n    e | - 1 > e\n  ]\n'
        '  reps | - 1 > reps\n]\nbuf | + 64 | [8 | $\n',
        '196627\n',
    ),
}


def run_benchmarks(win32=None):
    if win32 is None:
        win32 = (sys.platform == 'win32')
    results = []
    for name, (src, expected) in WORKLOADS.items():
        t0 = time.perf_counter()
        binary, meta = axilc.compile_source(src, win32_pe=win32, opt_level=2)
        compile_ms = (time.perf_counter() - t0) * 1000.0
        run_ms = None
        if win32:
            with tempfile.NamedTemporaryFile(suffix='.exe', delete=False) as tf:
                tf.write(binary)
                exe = tf.name
            try:
                t1 = time.perf_counter()
                proc = subprocess.run([exe], capture_output=True, text=True, timeout=30)
                run_ms = (time.perf_counter() - t1) * 1000.0
                out = proc.stdout.replace('\r\n', '\n')
                if proc.returncode != 0 or out != expected:
                    raise AssertionError(f"Benchmark {name} output mismatch: {out!r} != {expected!r}")
            finally:
                try:
                    os.remove(exe)
                except OSError:
                    pass
        results.append({
            'name': name,
            'compile_ms': round(compile_ms, 2),
            'size_bytes': len(binary),
            'run_ms': round(run_ms, 2) if run_ms is not None else None,
            'opt_stats': meta['opt_stats'],
        })
    return results


def main():
    print(f"{'Workload':<18} {'Compile (ms)':>12} {'Size (B)':>10} {'Run (ms)':>10}")
    print('-' * 54)
    for r in run_benchmarks():
        run_s = f"{r['run_ms']:.2f}" if r['run_ms'] is not None else 'n/a'
        print(f"{r['name']:<18} {r['compile_ms']:>12.2f} {r['size_bytes']:>10d} {run_s:>10}")


if __name__ == '__main__':
    main()
