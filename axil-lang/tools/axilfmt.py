#!/usr/bin/env python3
"""axilfmt — Canonical source formatter for Axil (.axil) files."""
import sys


def format_axil(src: str) -> str:
    """Formats Axil source with consistent 2-space block indentation and clean whitespace."""
    out = []
    indent = 0
    for raw_line in src.splitlines():
        line = raw_line.strip()
        if not line:
            if out and out[-1] != "":
                out.append("")
            continue
        # Dedent closing brackets at start of line
        if line.startswith(']'):
            indent = max(0, indent - 1)
        out.append(("  " * indent) + line)
        # Adjust indent based on net bracket balance outside strings and comments
        in_str = False
        esc = False
        delta = 0
        for idx, ch in enumerate(line):
            if esc:
                esc = False
                continue
            if ch == '\\' and in_str:
                esc = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str:
                if ch == '#':
                    break
                if ch == '[':
                    delta += 1
                elif ch == ']':
                    if idx == 0:
                        continue
                    delta -= 1
        indent = max(0, indent + delta)
    while out and out[-1] == "":
        out.pop()
    return "\n".join(out) + ("\n" if out else "")


def main():
    args = sys.argv[1:]
    check = '--check' in args
    files = [a for a in args if not a.startswith('--')]
    if not files:
        sys.stdout.write(format_axil(sys.stdin.read()))
        return
    dirty = False
    for path in files:
        with open(path, 'r', encoding='utf-8') as f:
            orig = f.read()
        formatted = format_axil(orig)
        if check:
            if formatted != orig:
                sys.stderr.write(f"axilfmt: {path} needs formatting\n")
                dirty = True
        else:
            with open(path, 'w', encoding='utf-8', newline='\n') as f:
                f.write(formatted)
    if dirty:
        sys.exit(1)


if __name__ == '__main__':
    main()
