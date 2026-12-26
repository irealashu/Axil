#!/usr/bin/env python3
"""axilpkg — Zero-dependency package manager and build tool for Axil projects."""
import os
import sys
import subprocess

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
AXILC_PY = os.path.join(ROOT_DIR, 'src', 'axilc.py')


def parse_manifest(path):
    """Minimal zero-dependency parser for axil.toml manifests."""
    cfg = {'name': 'app', 'version': '0.1.0', 'entry': 'src/main.axil', 'target': 'linux-x86_64', 'deps': {}}
    section = None
    with open(path, 'r', encoding='utf-8') as f:
        for raw in f:
            line = raw.split('#', 1)[0].strip()
            if not line:
                continue
            if line.startswith('[') and line.endswith(']'):
                section = line[1:-1].strip()
                continue
            if '=' in line:
                k, _, v = line.partition('=')
                k = k.strip()
                v = v.strip().strip('"').strip("'")
                if section == 'dependencies':
                    cfg['deps'][k] = v
                else:
                    cfg[k] = v
    return cfg


def cmd_init(project_dir, name=None):
    os.makedirs(os.path.join(project_dir, 'src'), exist_ok=True)
    proj_name = name or os.path.basename(os.path.abspath(project_dir))
    manifest = (
        f'[package]\nname = "{proj_name}"\nversion = "0.1.0"\n'
        f'entry = "src/main.axil"\ntarget = "linux-x86_64"\n\n[dependencies]\n'
    )
    with open(os.path.join(project_dir, 'axil.toml'), 'w', encoding='utf-8') as f:
        f.write(manifest)
    main_axil = os.path.join(project_dir, 'src', 'main.axil')
    if not os.path.exists(main_axil):
        with open(main_axil, 'w', encoding='utf-8') as f:
            f.write(f'"Hello from {proj_name}!\\n" | $\n')
    return os.path.join(project_dir, 'axil.toml')


def cmd_build(project_dir, target_override=None, extra_flags=None):
    manifest_path = os.path.join(project_dir, 'axil.toml')
    if not os.path.exists(manifest_path):
        raise FileNotFoundError(f"No axil.toml found in {project_dir}")
    cfg = parse_manifest(manifest_path)
    entry = os.path.join(project_dir, cfg['entry'])
    target = target_override or cfg['target']
    ext = '.exe' if target.startswith('windows') else ('.wasm' if target == 'wasm32' else '')
    out_dir = os.path.join(project_dir, 'target')
    os.makedirs(out_dir, exist_ok=True)
    out_bin = os.path.join(out_dir, cfg['name'] + ext)
    cmd = [sys.executable, AXILC_PY, entry, '-o', out_bin, '--target', target] + (extra_flags or [])
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(res.stderr or res.stdout)
    return out_bin


def main():
    args = sys.argv[1:]
    if not args or args[0] in ('-h', '--help'):
        print("axilpkg — Axil Package Manager & Build Tool")
        print("Usage: python axilpkg.py <init [dir]|build [dir] [--target t]>")
        sys.exit(0)
    sub = args[0]
    if sub == 'init':
        pdir = args[1] if len(args) > 1 else '.'
        mpath = cmd_init(pdir)
        print(f"Initialized Axil package at {mpath}")
    elif sub == 'build':
        pdir = '.'
        tgt = None
        i = 1
        while i < len(args):
            if args[i] == '--target' and i + 1 < len(args):
                tgt = args[i + 1]; i += 2
            else:
                pdir = args[i]; i += 1
        out_bin = cmd_build(pdir, target_override=tgt)
        print(f"Built {out_bin}")
    else:
        sys.stderr.write(f"Unknown command: {sub}\n")
        sys.exit(2)


if __name__ == '__main__':
    main()
