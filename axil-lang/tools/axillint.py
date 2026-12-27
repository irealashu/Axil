#!/usr/bin/env python3
"""axillint — Static analyzer and linter for Axil (.axil) programs."""
import os
import sys

BOOTSTRAP_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', 'bootstrap'))
if BOOTSTRAP_DIR not in sys.path:
    sys.path.insert(0, BOOTSTRAP_DIR)

import axilc


def lint_source(src: str, disallow_syscalls: bool = False):
    """Returns a list of diagnostic dicts: {severity, line, col, message}."""
    diags = []
    try:
        tokens = axilc.lex(src)
    except (SyntaxError, ValueError) as e:
        diags.append({'severity': 'error', 'line': 1, 'col': 1, 'message': str(e)})
        return diags

    for msg in axilc.check_safety(tokens, disallow_syscalls=disallow_syscalls):
        diags.append({'severity': 'error', 'line': 1, 'col': 1, 'message': msg})

    analysis = axilc.analyze_program(tokens)
    try:
        axilc.verify_ir(analysis)
    except ValueError as e:
        diags.append({'severity': 'error', 'line': 1, 'col': 1, 'message': str(e)})

    # Warn on unreachable (dead) subroutines
    all_subs = set(analysis['sub_writes'].keys())
    dead = sorted(all_subs - analysis['reachable_subs'])
    for sub in dead:
        diags.append({'severity': 'warning', 'line': 1, 'col': 1, 'message': f"Unused subroutine '::{sub}'"})

    return diags


def main():
    args = sys.argv[1:]
    disallow_sys = '--no-raw-syscall' in args
    files = [a for a in args if not a.startswith('--')]
    if not files:
        sys.stderr.write("Usage: python axillint.py [--no-raw-syscall] <file.axil>...\n")
        sys.exit(2)
    has_err = False
    for path in files:
        with open(path, 'r', encoding='utf-8') as f:
            src = axilc.preprocess_source(f.read(), os.path.dirname(os.path.abspath(path)))
        for d in lint_source(src, disallow_syscalls=disallow_sys):
            print(f"{path}:{d['line']}:{d['col']}: {d['severity']}: {d['message']}")
            if d['severity'] == 'error':
                has_err = True
    sys.exit(1 if has_err else 0)


if __name__ == '__main__':
    main()
