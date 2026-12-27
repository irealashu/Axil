#!/usr/bin/env python3
"""axilpkg — Zero-dependency package manager, app scaffolder, builder & runner for Axil."""
import os
import re
import sys
import subprocess

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), '..'))
AXILC_PY = os.path.join(ROOT_DIR, 'src', 'axilc.py')
ELF_RUN = os.path.join(ROOT_DIR, 'src', 'elf64_run.py')

TEMPLATES = {
    'cli': (
        '# {name} — Axil CLI Application\n'
        '10 | + 32 > ans\n'
        '"Hello from {name}! Answer = {{ans}}\\n" | $\n'
    ),
    'mt': (
        '# {name} — Multi-Threaded Axil Application\n'
        '::worker [\n'
        '  > tid\n'
        '  tid | + 1 | * 10 > v\n'
        '  tid | * 8 | + 0x510000 > slot\n'
        '  v | ]8 slot\n'
        ']\n'
        '56 | $$ (&worker, 0) > h0\n'
        '56 | $$ (&worker, 1) > h1\n'
        '61 | $$ (h0)\n'
        '61 | $$ (h1)\n'
        '0x510000 | [8 > s\n'
        '0x510008 | [8 | + s | $\n'
    ),
    'ffi': (
        '# {name} — Native Win64 C ABI FFI Application\n'
        '300 | $$ ("msvcrt.dll") > h_crt\n'
        '301 | $$ (h_crt, "abs") > fn_abs\n'
        '302 | $$ (fn_abs, -42) | $\n'
    ),
    'android': (
        '# {name} — Android Native Library (arm64-v8a + x86_64 JNI, Zero NDK)\n'
        '# Exported automatically to Kotlin via com.axil.app.AxilNative\n\n'
        '::fastAdd(a, b) [\n'
        '  a | + b\n'
        ']\n\n'
        '::fastSumToN [\n'
        '  > n\n'
        '  n | + 1 | * n | /+ 2\n'
        ']\n\n'
        '::fastFib [\n'
        '  > n\n'
        '  0 > a\n'
        '  1 > b\n'
        '  n | @ [ > 0 :\n'
        '    a | + b > c\n'
        '    b > a\n'
        '    c > b\n'
        '    n | - 1 > n\n'
        '  ]\n'
        '  a\n'
        ']\n'
    ),
}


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


def _scaffold_android_gradle(project_dir, proj_name, pkg_class='com.axil.app.AxilNative', lib_name='axil_engine'):
    pkg_name = '.'.join(pkg_class.split('.')[:-1])
    cls_name = pkg_class.split('.')[-1]
    java_dir = os.path.join(project_dir, 'app', 'src', 'main', 'java', *pkg_name.split('.'))
    os.makedirs(java_dir, exist_ok=True)
    os.makedirs(os.path.join(project_dir, 'app', 'src', 'main', 'jniLibs', 'arm64-v8a'), exist_ok=True)
    os.makedirs(os.path.join(project_dir, 'app', 'src', 'main', 'jniLibs', 'x86_64'), exist_ok=True)

    with open(os.path.join(project_dir, 'settings.gradle.kts'), 'w', encoding='utf-8') as f:
        f.write(
            'pluginManagement {\n'
            '    repositories { google(); mavenCentral(); gradlePluginPortal() }\n'
            '}\n'
            'dependencyResolutionManagement {\n'
            '    repositoriesMode.set(RepositoriesMode.FAIL_ON_PROJECT_REPOS)\n'
            '    repositories { google(); mavenCentral() }\n'
            '}\n'
            f'rootProject.name = "{proj_name}"\n'
            'include(":app")\n'
        )

    with open(os.path.join(project_dir, 'build.gradle.kts'), 'w', encoding='utf-8') as f:
        f.write(
            'plugins {\n'
            '    id("com.android.application") version "8.7.0" apply false\n'
            '    id("org.jetbrains.kotlin.android") version "2.0.21" apply false\n'
            '}\n'
        )

    with open(os.path.join(project_dir, 'app', 'build.gradle.kts'), 'w', encoding='utf-8') as f:
        f.write(
            'plugins {\n'
            '    id("com.android.application")\n'
            '    id("org.jetbrains.kotlin.android")\n'
            '}\n\n'
            'android {\n'
            f'    namespace = "{pkg_name}"\n'
            '    compileSdk = 35\n\n'
            '    defaultConfig {\n'
            f'        applicationId = "{pkg_name}"\n'
            '        minSdk = 24\n'
            '        targetSdk = 35\n'
            '        versionCode = 1\n'
            '        versionName = "1.0"\n'
            '        ndk { abiFilters += listOf("arm64-v8a", "x86_64") }\n'
            '    }\n'
            '    compileOptions {\n'
            '        sourceCompatibility = JavaVersion.VERSION_17\n'
            '        targetCompatibility = JavaVersion.VERSION_17\n'
            '    }\n'
            '    kotlinOptions { jvmTarget = "17" }\n'
            '}\n\n'
            '// First-class Axil Gradle task: compiles src/*.axil -> jniLibs/{arm64-v8a,x86_64} & regenerates Kotlin bridge\n'
            'val compileAxilNative by tasks.registering(Exec::class) {\n'
            '    workingDir = rootDir\n'
            f'    commandLine("python", "{AXILC_PY.replace(os.sep, "/").replace("src/axilc.py", "tools/axilpkg.py")}", "build-android", ".")\n'
            '}\n'
            'tasks.matching { it.name == "preBuild" }.configureEach {\n'
            '    dependsOn(compileAxilNative)\n'
            '}\n\n'
            'dependencies {\n'
            '    implementation("androidx.core:core-ktx:1.15.0")\n'
            '    implementation("androidx.appcompat:appcompat:1.7.0")\n'
            '}\n'
        )

    with open(os.path.join(project_dir, 'app', 'src', 'main', 'AndroidManifest.xml'), 'w', encoding='utf-8') as f:
        f.write(
            '<?xml version="1.0" encoding="utf-8"?>\n'
            '<manifest xmlns:android="http://schemas.android.com/apk/res/android">\n'
            f'    <application android:label="{proj_name}" android:theme="@style/Theme.AppCompat.Light.DarkActionBar">\n'
            '        <activity android:name=".MainActivity" android:exported="true">\n'
            '            <intent-filter>\n'
            '                <action android:name="android.intent.action.MAIN" />\n'
            '                <category android:name="android.intent.category.LAUNCHER" />\n'
            '            </intent-filter>\n'
            '        </activity>\n'
            '    </application>\n'
            '</manifest>\n'
        )

    with open(os.path.join(java_dir, f'{cls_name}.kt'), 'w', encoding='utf-8') as f:
        f.write(
            f'package {pkg_name}\n\n'
            f'object {cls_name} {{\n'
            '    init {\n'
            f'        System.loadLibrary("{lib_name}")\n'
            '    }\n\n'
            '    external fun fastAdd(a: Long, b: Long): Long\n'
            '    external fun fastSumToN(n: Long): Long\n'
            '    external fun fastFib(n: Long): Long\n'
            '}\n'
        )

    with open(os.path.join(java_dir, 'MainActivity.kt'), 'w', encoding='utf-8') as f:
        f.write(
            f'package {pkg_name}\n\n'
            'import android.os.Bundle\n'
            'import android.widget.TextView\n'
            'import androidx.appcompat.app.AppCompatActivity\n\n'
            'class MainActivity : AppCompatActivity() {\n'
            '    override fun onCreate(savedInstanceState: Bundle?) {\n'
            '        super.onCreate(savedInstanceState)\n'
            f'        val sum = {cls_name}.fastAdd(20, 22)\n'
            f'        val tri = {cls_name}.fastSumToN(1000)\n'
            f'        val fib = {cls_name}.fastFib(40)\n'
            '        val tv = TextView(this).apply {\n'
            '            textSize = 20f\n'
            '            setPadding(48, 96, 48, 48)\n'
            '            text = "Axil Native Android Engine (Zero NDK)\\n\\n" +\n'
            '                "fastAdd(20, 22) = $sum\\n" +\n'
            '                "fastSumToN(1000) = $tri\\n" +\n'
            '                "fastFib(40) = $fib"\n'
            '        }\n'
            '        setContentView(tv)\n'
            '    }\n'
            '}\n'
        )


def cmd_init(project_dir, name=None, template='cli', target=None):
    os.makedirs(os.path.join(project_dir, 'src'), exist_ok=True)
    proj_name = name or os.path.basename(os.path.abspath(project_dir))
    if template == 'android':
        default_tgt = target or 'android'
        manifest = (
            f'[package]\nname = "{proj_name}"\nversion = "0.1.0"\n'
            f'entry = "src/main.axil"\ntarget = "{default_tgt}"\n'
            f'android_pkg = "com.axil.app.AxilNative"\n'
            f'android_lib = "axil_engine"\n\n[dependencies]\n'
        )
        _scaffold_android_gradle(project_dir, proj_name)
    else:
        default_tgt = target or ('windows-x86_64-native' if sys.platform == 'win32' else 'linux-x86_64')
        manifest = (
            f'[package]\nname = "{proj_name}"\nversion = "0.1.0"\n'
            f'entry = "src/main.axil"\ntarget = "{default_tgt}"\n\n[dependencies]\n'
        )
    with open(os.path.join(project_dir, 'axil.toml'), 'w', encoding='utf-8') as f:
        f.write(manifest)
    main_axil = os.path.join(project_dir, 'src', 'main.axil')
    if not os.path.exists(main_axil):
        body = TEMPLATES.get(template, TEMPLATES['cli']).format(name=proj_name)
        with open(main_axil, 'w', encoding='utf-8') as f:
            f.write(body)
    return os.path.join(project_dir, 'axil.toml')


def cmd_gen_kotlin(project_dir):
    """Auto-generates the Kotlin external fun JNI bridge from `::fn(...)` signatures in src/*.axil."""
    manifest_path = os.path.join(project_dir, 'axil.toml')
    if not os.path.exists(manifest_path):
        raise FileNotFoundError(f"No axil.toml found in {project_dir}")
    cfg = parse_manifest(manifest_path)
    entry = os.path.join(project_dir, cfg['entry'])
    pkg_class = cfg.get('android_pkg', 'com.axil.app.AxilNative')
    lib_name = cfg.get('android_lib', 'axil_engine')
    pkg_name = '.'.join(pkg_class.split('.')[:-1])
    cls_name = pkg_class.split('.')[-1]

    with open(entry, 'r', encoding='utf-8') as f:
        src = f.read()

    decls = []
    needs_bytebuf = False
    for m in re.finditer(r'::([A-Za-z_][A-Za-z0-9_]*)\s*(?:\(([^)]*)\))?\s*\[', src):
        fn_name = m.group(1)
        if fn_name.startswith('_'):
            continue
        raw_params = m.group(2)
        if raw_params is not None:
            params = [p.strip() for p in raw_params.split(',') if p.strip()]
            if params and params[0] == 'env':
                # Raw JNI export: skip (env, obj) in Kotlin signature; map `buf` -> ByteBuffer
                kt_params = []
                for p in params[2:]:
                    if 'buf' in p.lower():
                        needs_bytebuf = True
                        kt_params.append(f'{p}: ByteBuffer')
                    elif 'arr' in p.lower():
                        kt_params.append(f'{p}: ByteArray')
                    elif 'str' in p.lower():
                        kt_params.append(f'{p}: String')
                    else:
                        kt_params.append(f'{p}: Long')
                decls.append(f'    external fun {fn_name}({", ".join(kt_params)}): Long')
            else:
                kt_params = [f'{p}: Long' for p in params]
                decls.append(f'    external fun {fn_name}({", ".join(kt_params)}): Long')
        else:
            decls.append(f'    external fun {fn_name}(x: Long): Long')

    java_dir = os.path.join(project_dir, 'app', 'src', 'main', 'java', *pkg_name.split('.'))
    os.makedirs(java_dir, exist_ok=True)
    kt_path = os.path.join(java_dir, f'{cls_name}.kt')
    imports = 'import java.nio.ByteBuffer\n\n' if needs_bytebuf else ''
    body = (
        f'// Auto-generated by axilpkg gen-kotlin from {cfg["entry"]}\n'
        f'package {pkg_name}\n\n'
        f'{imports}'
        f'object {cls_name} {{\n'
        f'    init {{\n'
        f'        System.loadLibrary("{lib_name}")\n'
        f'    }}\n\n'
        + '\n'.join(decls) + '\n'
        '}\n'
    )
    with open(kt_path, 'w', encoding='utf-8') as f:
        f.write(body)
    return kt_path


def cmd_build_android(project_dir, extra_flags=None):
    """Builds BOTH arm64-v8a and x86_64 Android .so libraries directly into app/src/main/jniLibs/ and refreshes Kotlin bindings."""
    manifest_path = os.path.join(project_dir, 'axil.toml')
    if not os.path.exists(manifest_path):
        raise FileNotFoundError(f"No axil.toml found in {project_dir}")
    cfg = parse_manifest(manifest_path)
    entry = os.path.join(project_dir, cfg['entry'])
    android_pkg = cfg.get('android_pkg', 'com.axil.app.AxilNative')
    lib_name = cfg.get('android_lib', 'axil_engine')
    soname = f'lib{lib_name}.so'
    outputs = []
    for abi, tgt in (('arm64-v8a', 'android-arm64-so'), ('x86_64', 'android-x86_64-so')):
        out_dir = os.path.join(project_dir, 'app', 'src', 'main', 'jniLibs', abi)
        os.makedirs(out_dir, exist_ok=True)
        out_so = os.path.join(out_dir, soname)
        cmd = [
            sys.executable, AXILC_PY, entry,
            '-o', out_so, '--target', tgt,
            '--android-pkg', android_pkg, '--soname', soname,
        ] + (extra_flags or [])
        res = subprocess.run(cmd, capture_output=True, text=True)
        if res.returncode != 0:
            raise RuntimeError(res.stderr or res.stdout)
        outputs.append(out_so)
    cmd_gen_kotlin(project_dir)
    return outputs


def cmd_build(project_dir, target_override=None, extra_flags=None):
    manifest_path = os.path.join(project_dir, 'axil.toml')
    if not os.path.exists(manifest_path):
        raise FileNotFoundError(f"No axil.toml found in {project_dir}")
    cfg = parse_manifest(manifest_path)
    target = target_override or cfg['target']
    if target == 'android':
        return ', '.join(cmd_build_android(project_dir, extra_flags=extra_flags))
    entry = os.path.join(project_dir, cfg['entry'])
    ext = '.dll' if target == 'windows-x86_64-dll' else (
        '.exe' if target.startswith('windows') else (
            '.so' if target.endswith('-so') else ('.wasm' if target == 'wasm32' else '')
        )
    )
    out_dir = os.path.join(project_dir, 'target')
    os.makedirs(out_dir, exist_ok=True)
    out_bin = os.path.join(out_dir, cfg['name'] + ext)
    cmd = [sys.executable, AXILC_PY, entry, '-o', out_bin, '--target', target] + (extra_flags or [])
    res = subprocess.run(cmd, capture_output=True, text=True)
    if res.returncode != 0:
        raise RuntimeError(res.stderr or res.stdout)
    return out_bin


def cmd_run(project_dir, target_override=None, extra_flags=None):
    out_bin = cmd_build(project_dir, target_override=target_override, extra_flags=extra_flags)
    if out_bin.endswith('.exe'):
        proc = subprocess.run([out_bin], capture_output=True, text=True, timeout=30)
    elif out_bin.endswith('.wasm'):
        js = (
            "const fs=require('fs'),{WASI}=require('wasi');"
            "const w=new WASI({version:'preview1'});"
            "const m=new WebAssembly.Module(fs.readFileSync(process.argv[1]));"
            "const i=new WebAssembly.Instance(m,{wasi_snapshot_preview1:w.wasiImport});"
            "w.start(i);"
        )
        proc = subprocess.run(['node', '--no-warnings', '-e', js, out_bin], capture_output=True, text=True, timeout=30)
    else:
        proc = subprocess.run([sys.executable, ELF_RUN, out_bin], capture_output=True, text=True, timeout=30)
    return proc.returncode, proc.stdout, proc.stderr


def main():
    args = sys.argv[1:]
    if not args or args[0] in ('-h', '--help'):
        print("axilpkg — Axil Package Manager, App Scaffolder & Runner")
        print("Usage: python axilpkg.py <init|new|build|build-android|run|test> [dir] [--template cli|mt|ffi|android] [--target t]")
        sys.exit(0)
    sub = args[0]
    pdir = '.'
    tgt = None
    tmpl = 'cli'
    i = 1
    while i < len(args):
        if args[i] == '--target' and i + 1 < len(args):
            tgt = args[i + 1]; i += 2
        elif args[i] == '--template' and i + 1 < len(args):
            tmpl = args[i + 1]; i += 2
        else:
            pdir = args[i]; i += 1

    if sub in ('init', 'new'):
        mpath = cmd_init(pdir, template=tmpl, target=tgt)
        print(f"Initialized Axil package ({tmpl}) at {mpath}")
    elif sub == 'build':
        out_bin = cmd_build(pdir, target_override=tgt)
        print(f"Built {out_bin}")
    elif sub == 'build-android':
        outs = cmd_build_android(pdir)
        for o in outs:
            print(f"Built {o}")
    elif sub == 'gen-kotlin':
        kt = cmd_gen_kotlin(pdir)
        print(f"Generated {kt}")
    elif sub == 'run':
        rc, out, err = cmd_run(pdir, target_override=tgt)
        if out: sys.stdout.write(out)
        if err: sys.stderr.write(err)
        sys.exit(rc)
    elif sub == 'test':
        res = subprocess.run([sys.executable, '-m', 'unittest', 'discover', '-s', os.path.join(ROOT_DIR, 'tests'), '-v'])
        sys.exit(res.returncode)
    else:
        sys.stderr.write(f"Unknown command: {sub}\n")
        sys.exit(2)


if __name__ == '__main__':
    main()
