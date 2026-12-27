"""Stage 9 — Complete Android Native Support Verification Suite (Zero NDK).

Tests:
  1. --target android-arm64-so (arm64-v8a ELF64 ET_DYN .so, 16 KB aligned, W^X, NX stack, SysV .hash, JNI trampolines)
  2. --target android-x86_64-so (x86_64 Emulator ELF64 ET_DYN .so, 16 KB aligned, W^X, JNI trampolines)
  3. --target android-arm64 (arm64-v8a PIE CLI executable for `adb push` / `/data/local/tmp`)
  4. lib/android.axil stdlib + `axilpkg new --template android` & `build-android` (full Gradle/Kotlin + dual ABI jniLibs)
  5. TARGET_REGISTRY registration for all 3 Android targets
"""
import os
import subprocess
import sys
import tempfile
import unittest

from helpers import run_differential_o0_o2, axilc, ROOT_DIR

sys.path.insert(0, os.path.join(ROOT_DIR, 'bootstrap'))
import targets  # noqa: E402

AXILC_PY = os.path.join(ROOT_DIR, 'bootstrap', 'axilc.py')
AXILPKG_PY = os.path.join(ROOT_DIR, 'tools', 'axilpkg.py')


class TestAndroidSupport(unittest.TestCase):
    def test_1_android_arm64_so_16kb_aligned_and_jni_exports(self):
        src = """
        ::fastAdd(a, b) [ a | + b ]
        ::fast_clamp(x, lo) [
          x | ? [ < lo : { lo | + 0 } | { x | + 0 } ]
        ]
        ::sumU16(ptr, count) [
          0 > acc
          count > n
          ptr > p
          n | @ [ > 0 :
            p | [2 | + acc > acc
            p | + 2 > p
            n | - 1 > n
          ]
          acc
        ]
        """
        with tempfile.TemporaryDirectory() as td:
            src_path = os.path.join(td, 'eng.axil')
            so_path = os.path.join(td, 'libeng.so')
            with open(src_path, 'w', encoding='utf-8') as f:
                f.write(src)
            res = subprocess.run(
                [
                    sys.executable, AXILC_PY, src_path,
                    '-o', so_path,
                    '--target', 'android-arm64-so',
                    '--android-pkg', 'com.example.app.AxilNative',
                ],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            with open(so_path, 'rb') as f:
                data = f.read()
            info = targets.validate_android_elf_so(data, arch='arm64')
            self.assertEqual(info['page_align'], 0x4000)
            exp = info['exports']
            self.assertIn('fastAdd', exp)
            self.assertIn('fast_clamp', exp)
            self.assertIn('sumU16', exp)
            self.assertIn('Java_com_example_app_AxilNative_fastAdd', exp)
            self.assertIn('Java_com_example_app_AxilNative_fast_1clamp', exp)
            self.assertIn('Java_com_example_app_AxilNative_sumU16', exp)

    def test_2_android_x86_64_so_16kb_aligned_and_jni_exports(self):
        src = """
        ::fastAdd(a, b) [ a | + b ]
        ::fastFib [
          > n
          0 > a
          1 > b
          n | @ [ > 0 :
            a | + b > c
            b > a
            c > b
            n | - 1 > n
          ]
          a
        ]
        """
        with tempfile.TemporaryDirectory() as td:
            src_path = os.path.join(td, 'eng.axil')
            so_path = os.path.join(td, 'libeng_x64.so')
            with open(src_path, 'w', encoding='utf-8') as f:
                f.write(src)
            res = subprocess.run(
                [
                    sys.executable, AXILC_PY, src_path,
                    '-o', so_path,
                    '--target', 'android-x86_64-so',
                    '--android-pkg', 'com.example.app.AxilNative',
                ],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            with open(so_path, 'rb') as f:
                data = f.read()
            info = targets.validate_android_elf_so(data, arch='x86_64')
            self.assertEqual(info['page_align'], 0x4000)
            exp = info['exports']
            self.assertIn('fastAdd', exp)
            self.assertIn('fastFib', exp)
            self.assertIn('Java_com_example_app_AxilNative_fastAdd', exp)
            self.assertIn('Java_com_example_app_AxilNative_fastFib', exp)

    def test_3_android_arm64_pie_cli_executable(self):
        src = """
        0 > s
        10 > n
        n | @ [ > 0 : s | + n > s | n | - 1 > n ]
        s | $
        """
        with tempfile.TemporaryDirectory() as td:
            src_path = os.path.join(td, 'cli.axil')
            out_path = os.path.join(td, 'cli_android_arm64')
            with open(src_path, 'w', encoding='utf-8') as f:
                f.write(src)
            res = subprocess.run(
                [sys.executable, AXILC_PY, src_path, '-o', out_path, '--target', 'android-arm64'],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            with open(out_path, 'rb') as f:
                data = f.read()
            info = targets.validate_android_elf_so(data, arch='arm64', is_pie_exe=True)
            self.assertEqual(info['format'], 'ELF64 PIE')
            self.assertEqual(info['page_align'], 0x4000)

    def test_4_android_stdlib_and_axilpkg_gradle_project_scaffold_and_build(self):
        # 1. Verify lib/android.axil stdlib helpers differentially
        src_std = """
        << "lib/android.axil"
        100 | -> android_sum_to_n | $
        -> android_clamp(50, 0, 20) | $
        -> android_clamp(-5, 0, 20) | $
        -> android_clamp(12, 0, 20) | $
        0x518000 > buf
        65 | ]1 buf
        buf | + 1 > buf1
        66 | ]1 buf1
        -> android_fnv1a(buf, 2) | $
        """
        # FNV-1a("AB") = ((2166136261 ^ 65) * 16777619 & 0xffffffff ^ 66) * 16777619 & 0xffffffff
        h = ((2166136261 ^ 65) * 16777619) & 0xFFFFFFFF
        h = ((h ^ 66) * 16777619) & 0xFFFFFFFF
        pre = axilc.preprocess_source(src_std, ROOT_DIR)
        run_differential_o0_o2(self, pre, f"5050\n20\n0\n12\n{h}\n")

        # 2. Verify `axilpkg new --template android` + `build-android` generates valid dual-ABI jniLibs
        with tempfile.TemporaryDirectory() as td:
            app_dir = os.path.join(td, 'MyAxilAndroidApp')
            r1 = subprocess.run(
                [sys.executable, AXILPKG_PY, 'new', app_dir, '--template', 'android'],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            for rel in (
                'axil.toml',
                'src/main.axil',
                'settings.gradle.kts',
                'build.gradle.kts',
                'app/build.gradle.kts',
                'app/src/main/AndroidManifest.xml',
                'app/src/main/java/com/axil/app/AxilNative.kt',
                'app/src/main/java/com/axil/app/MainActivity.kt',
            ):
                self.assertTrue(os.path.exists(os.path.join(app_dir, rel)), f"Missing {rel}")

            r2 = subprocess.run(
                [sys.executable, AXILPKG_PY, 'build-android', app_dir],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)

            arm_so = os.path.join(app_dir, 'app', 'src', 'main', 'jniLibs', 'arm64-v8a', 'libaxil_engine.so')
            x64_so = os.path.join(app_dir, 'app', 'src', 'main', 'jniLibs', 'x86_64', 'libaxil_engine.so')
            self.assertTrue(os.path.exists(arm_so))
            self.assertTrue(os.path.exists(x64_so))

            with open(arm_so, 'rb') as f:
                arm_info = targets.validate_android_elf_so(f.read(), arch='arm64')
            with open(x64_so, 'rb') as f:
                x64_info = targets.validate_android_elf_so(f.read(), arch='x86_64')
            for info in (arm_info, x64_info):
                self.assertIn('Java_com_axil_app_AxilNative_fastAdd', info['exports'])
                self.assertIn('Java_com_axil_app_AxilNative_fastSumToN', info['exports'])
                self.assertIn('Java_com_axil_app_AxilNative_fastFib', info['exports'])

    def test_5_android_target_registry_entries(self):
        for tname in ('android-arm64-so', 'android-x86_64-so', 'android-arm64'):
            self.assertIn(tname, targets.TARGET_REGISTRY)
            self.assertEqual(targets.TARGET_REGISTRY[tname]['os'], 'android')
            self.assertTrue(targets.TARGET_REGISTRY[tname]['general_purpose'])

    def test_6_audit_regressions_jni6_arm64_ops_and_loop_braces(self):
        # 1. Verify 6-arg JNI x86_64 trampoline loads stack args [rsp+8]->r8 and [rsp+16]->r9
        src6 = "::sumSix(a, b, c, d, e, f) [ a | + b | + c | + d | + e | + f ]\n"
        pre6 = axilc.preprocess_source(src6, ROOT_DIR)
        so6, meta6 = axilc.compile_source(
            pre6, android_x86_64_so=True, android_pkg='com.example.App', soname='libsum6.so'
        )
        asm6 = '\n'.join(line for _, line in meta6['asm_log'])
        self.assertIn('mov r8, [rsp+8]  ; jni arg4', asm6)
        self.assertIn('mov r9, [rsp+16] ; jni arg5', asm6)
        info6 = targets.validate_android_elf_so(so6, arch='x86_64')
        self.assertIn('Java_com_example_App_sumSix', info6['exports'])

        # 2. Verify Android ARM64 ~, !, raw $$ syscall, and >128-var dynamic stack frame
        lines = ["::ops [ > x | x | ~ | ! | 64 | $$ (1, 0, 0) ]"]
        lines.append("::manyVars [")
        for k in range(1, 140):
            lines.append(f"  {k} > v{k}")
        lines.append("  v1 | + v139")
        lines.append("]")
        so_arm, _ = targets.compile_android_arm64(
            axilc.lex('\n'.join(lines)), android_pkg='com.example.App', soname='libarm.so'
        )
        info_arm = targets.validate_android_elf_so(so_arm, arch='arm64')
        self.assertIn('Java_com_example_App_manyVars', info_arm['exports'])
        self.assertIn('Java_com_example_App_ops', info_arm['exports'])

        # 3. Verify { ... } grouping works inside @ loops too
        src_br = """
        0 > s
        5 > i
        i | @ [ > 0 : { s | + i > s | i | - 1 > i } ]
        s | $
        """
        run_differential_o0_o2(self, src_br, "15\n")


if __name__ == '__main__':
    unittest.main()
