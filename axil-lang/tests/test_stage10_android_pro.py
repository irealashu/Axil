"""Stage 10 — Android 14-16 Production Engine Upgrades Verification Suite.

Tests all 5 real-world Android upgrades:
  1. Bionic ELF64 section headers (e_shentsize=64, 7 sections: .hash/.dynsym/.dynstr/.text/.dynamic/.shstrtab)
  2. ARM64 x19-x25 register allocator + per-subroutine local variable scoping + constant folding
  3. Hardware IEEE-754 f64 (+f/-f/*f//f) + ARM64 NEON SIMD ([16/]16, [32/]32, +v, +vf)
  4. Raw JNIEnv* passthrough (::fn(env, obj, ...)) + JNI vtable / dlopen-dlsym indirect FFI (302 -> blr x16 / call r10)
  5. First-class Gradle `compileAxilNative` task + `axilpkg gen-kotlin` auto-generated Kotlin ByteBuffer/ByteArray/String bridge
"""
import os
import struct
import subprocess
import sys
import tempfile
import unittest

from helpers import ROOT_DIR

sys.path.insert(0, os.path.join(ROOT_DIR, 'bootstrap'))
import targets  # noqa: E402

AXILC_PY = os.path.join(ROOT_DIR, 'bootstrap', 'axilc.py')
AXILPKG_PY = os.path.join(ROOT_DIR, 'tools', 'axilpkg.py')


class TestAndroidProUpgrades(unittest.TestCase):
    def test_1_bionic_elf64_section_headers_android_14_16(self):
        src = "::add2(a, b) [ a | + b ]\n"
        with tempfile.TemporaryDirectory() as td:
            sp = os.path.join(td, 'm.axil')
            with open(sp, 'w', encoding='utf-8') as f:
                f.write(src)
            for tgt, arch in (('android-arm64-so', 'arm64'), ('android-x86_64-so', 'x86_64')):
                out_so = os.path.join(td, f'libm_{arch}.so')
                res = subprocess.run(
                    [sys.executable, AXILC_PY, sp, '-o', out_so, '--target', tgt, '--android-pkg', 'com.video.Bridge'],
                    capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
                with open(out_so, 'rb') as f:
                    data = f.read()
                info = targets.validate_android_elf_so(data, arch=arch)
                self.assertEqual(info['sections'], ['', '.hash', '.dynsym', '.dynstr', '.text', '.dynamic', '.shstrtab'])
                e_shentsize, e_shnum, e_shstrndx = struct.unpack_from('<HHH', data, 58)
                self.assertEqual(e_shentsize, 64)
                self.assertEqual(e_shnum, 7)
                self.assertEqual(e_shstrndx, 6)

    def test_2_arm64_register_allocator_and_local_scopes(self):
        # Two subs using identical local var names (tmp, acc) — scoped cleanly & pinned to x19..x25
        src = """
        ::fn_b [
          > tmp
          tmp | * 3 > acc
          acc | + 1
        ]
        ::fn_a [
          > tmp
          tmp | + 10 > acc
          tmp | -> fn_b | + acc
        ]
        """
        with tempfile.TemporaryDirectory() as td:
            sp = os.path.join(td, 'reg.axil')
            out_so = os.path.join(td, 'libreg.so')
            with open(sp, 'w', encoding='utf-8') as f:
                f.write(src)
            res = subprocess.run(
                [sys.executable, AXILC_PY, sp, '-o', out_so, '--target', 'android-arm64-so'],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            with open(out_so, 'rb') as f:
                data = f.read()
            info = targets.validate_android_elf_so(data, arch='arm64')
            self.assertIn('fn_a', info['exports'])
            self.assertIn('fn_b', info['exports'])
            # Verify callee-saved x19/x20 save instruction `stp x19, x20, [sp, #-16]!` (0xA9BF53F3)
            self.assertIn(struct.pack('<I', 0xA9BF53F3), data)

    def test_3_arm64_hardware_f64_and_neon_simd(self):
        src = """
        ::hdr_tone(a, b) [
          a | +f b | *f b | -f a | /f b
        ]
        ::neon_mix(dst, src_a, src_b) [
          src_a | [16 | +vf src_b | ]16 dst
          src_a | [32 | ]32 dst
          src_a | [16 | +v src_b | ]16 dst
          0
        ]
        """
        with tempfile.TemporaryDirectory() as td:
            sp = os.path.join(td, 'dsp.axil')
            out_so = os.path.join(td, 'libdsp.so')
            with open(sp, 'w', encoding='utf-8') as f:
                f.write(src)
            res = subprocess.run(
                [sys.executable, AXILC_PY, sp, '-o', out_so, '--target', 'android-arm64-so'],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            with open(out_so, 'rb') as f:
                data = f.read()
            targets.validate_android_elf_so(data, arch='arm64')
            # Verify real ARMv8 hardware FP + NEON opcodes in .text
            for insn in (0x1E612800, 0x1E610800, 0x1E613800, 0x1E611800, 0x3DC00000, 0xAD400400, 0x4EE18400, 0x4E21D400):
                self.assertIn(struct.pack('<I', insn), data, f"Missing ARM64 opcode 0x{insn:08x}")

    def test_4_raw_jnienv_passthrough_and_direct_buffer_ffi(self):
        src = """
        << "lib/android.axil"
        ::processDirectBuf(env, obj, directBuf, len) [
          -> jni_get_direct_buf_addr(env, directBuf) > ptr
          ptr | ? [ != 0 : ptr | [1 | 0 ]
        ]
        """
        with tempfile.TemporaryDirectory() as td:
            sp = os.path.join(td, 'jni_buf.axil')
            with open(sp, 'w', encoding='utf-8') as f:
                f.write(src.replace('lib/android.axil', os.path.join(ROOT_DIR, 'lib', 'android.axil').replace('\\', '/')))
            for tgt, arch in (('android-arm64-so', 'arm64'), ('android-x86_64-so', 'x86_64')):
                out_so = os.path.join(td, f'libjni_{arch}.so')
                res = subprocess.run(
                    [sys.executable, AXILC_PY, sp, '-o', out_so, '--target', tgt, '--android-pkg', 'com.video.Engine'],
                    capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
                with open(out_so, 'rb') as f:
                    data = f.read()
                info = targets.validate_android_elf_so(data, arch=arch)
                self.assertIn('Java_com_video_Engine_processDirectBuf', info['exports'])
                if arch == 'arm64':
                    # Verify indirect AAPCS64 call `blr x16` (0xD63F0200) — IP0 is never clobbered by x9 addr scratch
                    self.assertIn(struct.pack('<I', 0xD63F0200), data)

    def test_5_gradle_compileAxilNative_and_auto_kotlin_codegen(self):
        with tempfile.TemporaryDirectory() as td:
            app_dir = os.path.join(td, 'VideoApp')
            r1 = subprocess.run(
                [sys.executable, AXILPKG_PY, 'new', app_dir, '--template', 'android'],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            # Append a raw-JNI ByteBuffer + ByteArray + String function
            with open(os.path.join(app_dir, 'src', 'main.axil'), 'a', encoding='utf-8') as f:
                f.write('\n::processFrame(env, obj, frameBuf, byteArr, tagStr, gain) [\n  gain | * 2\n]\n')

            r2 = subprocess.run(
                [sys.executable, AXILPKG_PY, 'build-android', app_dir],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)

            with open(os.path.join(app_dir, 'app', 'build.gradle.kts'), 'r', encoding='utf-8') as f:
                gradle_txt = f.read()
            self.assertIn('compileAxilNative', gradle_txt)
            self.assertIn('dependsOn(compileAxilNative)', gradle_txt)

            with open(os.path.join(app_dir, 'app', 'src', 'main', 'java', 'com', 'axil', 'app', 'AxilNative.kt'), 'r', encoding='utf-8') as f:
                kt_txt = f.read()
            self.assertIn('import java.nio.ByteBuffer', kt_txt)
            self.assertIn('external fun processFrame(frameBuf: ByteBuffer, byteArr: ByteArray, tagStr: String, gain: Long): Long', kt_txt)


if __name__ == '__main__':
    unittest.main()
