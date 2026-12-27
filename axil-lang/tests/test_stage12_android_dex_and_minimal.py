"""Stage 12 — Zero-Bloat Android DEX, Direct APK Packager, Full JNIEnv* & Compiler Fixes.

Tests:
  1. --target android-dex (native Dalvik classes.dex, dex\\n035\\0, Adler-32, SHA-1, <clinit> System.loadLibrary, typed native methods)
  2. Full JNIEnv* framework bridge in lib/android.axil + fast native android_fnv1a_lower & android_str_contains
  3. Negative integer literals (-1 > x after { / ] / start), rodata string dedup, and f64 JNI returns (fmov d0,x0 / movq xmm0,rax)
  4. axilpkg new --template android-minimal (pure Java, Android 15/16 WindowInsets & Predictive Back, R8, ABI splits) + direct `pack-apk` (16 KB-aligned .apk without Gradle!)
"""
import os
import struct
import subprocess
import sys
import tempfile
import unittest
import zipfile

from helpers import run_differential_o0_o2, axilc, ROOT_DIR

sys.path.insert(0, os.path.join(ROOT_DIR, 'bootstrap'))
import targets  # noqa: E402

AXILC_PY = os.path.join(ROOT_DIR, 'bootstrap', 'axilc.py')
AXILPKG_PY = os.path.join(ROOT_DIR, 'tools', 'axilpkg.py')


class TestAndroidDexAndMinimal(unittest.TestCase):
    def test_1_native_android_dex_target_and_validator(self):
        src = """
        ::fastAdd(a: i64, b: i64) -> i64 [ a | + b ]
        ::hdrGain(x: f64, g: f64) -> f64 [ x | *f g ]
        ::processBuf(env, obj, buf: buf, n: i32) -> i64 [ n ]
        """
        with tempfile.TemporaryDirectory() as td:
            sp = os.path.join(td, 'app.axil')
            dex_p = os.path.join(td, 'classes.dex')
            with open(sp, 'w', encoding='utf-8') as f:
                f.write(src)
            res = subprocess.run(
                [
                    sys.executable, AXILC_PY, sp, '-o', dex_p,
                    '--target', 'android-dex',
                    '--android-pkg', 'com.axil.demo.AxilBridge',
                    '--soname', 'libaxil_demo.so',
                ],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(res.returncode, 0, res.stderr + res.stdout)
            with open(dex_p, 'rb') as f:
                dex_bytes = f.read()
            info = targets.validate_dex(dex_bytes)
            self.assertEqual(info['format'], 'Dalvik DEX (035)')
            self.assertLess(info['file_size'], 1024)
            self.assertIn('Lcom/axil/demo/AxilBridge;', info['strings'])
            self.assertIn('axil_demo', info['strings'])
            self.assertIn('loadLibrary', info['strings'])
            self.assertIn('fastAdd', info['strings'])
            self.assertIn('hdrGain', info['strings'])
            self.assertIn('processBuf', info['strings'])
            self.assertIn('Ljava/nio/ByteBuffer;', info['strings'])
            self.assertIn('DDD', info['strings'])  # (DD)D shorty for hdrGain

    def test_2_full_jnienv_bridge_and_fast_string_helpers(self):
        # 1. Test android_fnv1a_lower and android_str_contains differentially (-O0 vs -O2)
        src_str = """
        << "lib/android.axil"
        0x518000 > s1
        65 | ]1 s1
        s1 | + 1 > p1 ; 120 | ]1 p1
        s1 | + 2 > p2 ; 73 | ]1 p2
        s1 | + 3 > p3 ; 108 | ]1 p3

        0x518020 > s2
        97 | ]1 s2
        s2 | + 1 > q1 ; 120 | ]1 q1
        s2 | + 2 > q2 ; 105 | ]1 q2
        s2 | + 3 > q3 ; 108 | ]1 q3

        -> android_fnv1a_lower(s1, 4) > h1
        -> android_fnv1a(s2, 4) > h2
        h1 | ? [ == h2 : 1 | 0 ] | $

        0x518040 > ndl
        120 | ]1 ndl
        ndl | + 1 > n1 ; 105 | ]1 n1
        -> android_str_contains(s2, 4, ndl, 2) | $
        90 | ]1 ndl
        -> android_str_contains(s2, 4, ndl, 2) | $
        """
        pre = axilc.preprocess_source(src_str, ROOT_DIR)
        run_differential_o0_o2(self, pre, "1\n1\n0\n")

        # 2. Compile full JNIEnv* framework calls on both arm64-v8a and x86_64
        src_jni = """
        << "lib/android.axil"
        ::callJavaBridge(env, obj, jstr, fn_log) [
          -> jni_get_string_utf(env, jstr) > cstr
          -> android_log_write(fn_log, AndroidLog.INFO, "Axil", cstr)
          -> jni_release_string_utf(env, jstr, cstr)
          -> jni_exception_check(env) | ? [ != 0 : -> jni_exception_clear(env) | 0 ]
          0
        ]
        """
        with tempfile.TemporaryDirectory() as td:
            sp = os.path.join(td, 'jfull.axil')
            with open(sp, 'w', encoding='utf-8') as f:
                f.write(src_jni.replace('lib/android.axil', os.path.join(ROOT_DIR, 'lib', 'android.axil').replace('\\', '/')))
            for tgt, arch in (('android-arm64-so', 'arm64'), ('android-x86_64-so', 'x86_64')):
                so_p = os.path.join(td, f'libjfull_{arch}.so')
                r = subprocess.run(
                    [sys.executable, AXILC_PY, sp, '-o', so_p, '--target', tgt, '--android-pkg', 'com.axil.Full'],
                    capture_output=True, text=True, timeout=30,
                )
                self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
                with open(so_p, 'rb') as f:
                    info = targets.validate_android_elf_so(f.read(), arch=arch)
                self.assertIn('Java_com_axil_Full_callJavaBridge', info['exports'])

    def test_3_negative_literals_rodata_dedup_and_f64_jni_return(self):
        # 1. Negative literals at expression start, after {, and after ]
        src_neg = """
        -1 > err
        err | $
        0 > flag
        flag | ? [ == 0 : { -1 > err | err } | { 1 > err | err } ] | $
        err | $
        """
        run_differential_o0_o2(self, src_neg, "-1\n-1\n-1\n")

        # 2. Rodata string deduplication
        src_dedup = '"duplicate_tag" | $\n"duplicate_tag" | $\n'
        _, meta_d = axilc.compile_source(src_dedup, opt_level=2)
        self.assertEqual(meta_d['rodata'].count(b'duplicate_tag'), 1)

        # 3. f64 JNI return (fmov d0, x0 on ARM64; movq xmm0, rax on x86_64)
        src_f64 = "::hdrGain(x: f64, g: f64) -> f64 [ x | *f g ]\n"
        with tempfile.TemporaryDirectory() as td:
            sp = os.path.join(td, 'f64.axil')
            with open(sp, 'w', encoding='utf-8') as f:
                f.write(src_f64)
            arm_so = os.path.join(td, 'libf64_arm.so')
            x64_so = os.path.join(td, 'libf64_x64.so')
            subprocess.run([sys.executable, AXILC_PY, sp, '-o', arm_so, '--target', 'android-arm64-so'], check=True)
            subprocess.run([sys.executable, AXILC_PY, sp, '-o', x64_so, '--target', 'android-x86_64-so'], check=True)
            with open(arm_so, 'rb') as f:
                self.assertIn(struct.pack('<I', 0x9E670000), f.read())  # fmov d0, x0
            with open(x64_so, 'rb') as f:
                self.assertIn(b'\x66\x48\x0f\x6e\xc0', f.read())        # movq xmm0, rax

    def test_4_axilpkg_android_minimal_pure_java_and_direct_pack_apk(self):
        with tempfile.TemporaryDirectory() as td:
            app_dir = os.path.join(td, 'TinyAndroidApp')
            r1 = subprocess.run(
                [sys.executable, AXILPKG_PY, 'new', app_dir, '--template', 'android-minimal'],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)
            # Verify pure-Java bridge (zero Kotlin!), R8 rules, WindowInsets & Predictive Back
            java_bridge = os.path.join(app_dir, 'app', 'src', 'main', 'java', 'com', 'axil', 'app', 'AxilNative.java')
            main_act = os.path.join(app_dir, 'app', 'src', 'main', 'java', 'com', 'axil', 'app', 'MainActivity.java')
            r8_file = os.path.join(app_dir, 'app', 'proguard-rules.pro')
            self.assertTrue(os.path.exists(java_bridge))
            with open(java_bridge, 'r', encoding='utf-8') as f:
                jb = f.read()
            self.assertIn('public static native long fastAdd(long a, long b);', jb)
            with open(main_act, 'r', encoding='utf-8') as f:
                ma = f.read()
            self.assertIn('WindowInsets.Type.systemBars()', ma)
            self.assertIn('OnBackInvokedDispatcher', ma)
            with open(r8_file, 'r', encoding='utf-8') as f:
                self.assertIn('-repackageclasses ""', f.read())

            # Zero-Gradle direct APK packager (`axilpkg pack-apk`)
            r2 = subprocess.run(
                [sys.executable, AXILPKG_PY, 'pack-apk', app_dir],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)
            apk_path = os.path.join(app_dir, 'target', 'TinyAndroidApp.apk')
            self.assertTrue(os.path.exists(apk_path))
            with zipfile.ZipFile(apk_path, 'r') as zf:
                names = set(zf.namelist())
                self.assertEqual(names, {
                    'AndroidManifest.xml',
                    'classes.dex',
                    'lib/arm64-v8a/libaxil_engine.so',
                    'lib/x86_64/libaxil_engine.so',
                })
                # Validate AXML header, DEX, and both 16 KB-aligned uncompressed .so files inside the APK!
                self.assertEqual(struct.unpack_from('<H', zf.read('AndroidManifest.xml'), 0)[0], 0x0003)
                targets.validate_dex(zf.read('classes.dex'))
                targets.validate_android_elf_so(zf.read('lib/arm64-v8a/libaxil_engine.so'), arch='arm64')
                targets.validate_android_elf_so(zf.read('lib/x86_64/libaxil_engine.so'), arch='x86_64')
                for so_arc in ('lib/arm64-v8a/libaxil_engine.so', 'lib/x86_64/libaxil_engine.so'):
                    zi = zf.getinfo(so_arc)
                    self.assertEqual(zi.compress_type, zipfile.ZIP_STORED)
                    data_off = zi.header_offset + 30 + len(so_arc.encode('utf-8')) + len(zi.extra)
                    self.assertEqual(data_off % 0x4000, 0, f"{so_arc} not 16 KB aligned in APK: offset=0x{data_off:x}")

    def test_5_audit_f64_abi_live_dll_and_zero_arg_subs(self):
        # 1. Verify 0-arg subroutine `::getVersion() -> i64 [ 310 ]` + `f64` params/returns LIVE on Win64 DLL
        src = """
        ::getVersion() -> i64 [ 310 ]
        ::hdrGain(x: f64, g: f64) -> f64 [ x | *f g ]
        """
        pre = axilc.preprocess_source(src, ROOT_DIR)
        if sys.platform == 'win32':
            import ctypes
            dll_bytes, meta = axilc.compile_source(pre, win32_dll=True, opt_level=2)
            with tempfile.TemporaryDirectory() as td:
                dp = os.path.join(td, 'f64_abi.dll')
                with open(dp, 'wb') as f:
                    f.write(dll_bytes)
                dll = ctypes.CDLL(dp)
                dll.getVersion.argtypes = []
                dll.getVersion.restype = ctypes.c_int64
                dll.hdrGain.argtypes = [ctypes.c_double, ctypes.c_double]
                dll.hdrGain.restype = ctypes.c_double
                self.assertEqual(dll.getVersion(), 310)
                self.assertAlmostEqual(dll.hdrGain(2.5, 3.0), 7.5, places=9)
                ctypes.windll.kernel32.FreeLibrary(ctypes.c_void_p(dll._handle))

        # 2. Verify ARM64 fmov x9, d0 (0x9E660009) & fmov x9, d1 (0x9E660029) + x86_64 movq rax, xmm0/xmm1
        so_x64, _ = axilc.compile_source(pre, android_x86_64_so=True, android_pkg='com.axil.Abi', opt_level=2)
        self.assertIn(b'\x66\x48\x0f\x7e\xc0', so_x64)  # movq rax, xmm0
        self.assertIn(b'\x66\x48\x0f\x7e\xc8', so_x64)  # movq rax, xmm1
        pmap = {'getVersion': [], 'hdrGain': ['x', 'g']}
        smap = {'getVersion': ([], 'i64'), 'hdrGain': (['f64', 'f64'], 'f64')}
        so_arm, _ = targets.compile_android_arm64(axilc.lex(pre), param_map=pmap, sig_map=smap, android_pkg='com.axil.Abi')
        self.assertIn(struct.pack('<I', 0x9E660009), so_arm)  # fmov x9, d0
        self.assertIn(struct.pack('<I', 0x9E660029), so_arm)  # fmov x9, d1

        # 3. Verify 0-arg method in DEX
        dex_b, _ = targets.compile_android_dex(pre, android_pkg='com.axil.Abi', lib_name='abi')
        dinfo = targets.validate_dex(dex_b)
        self.assertIn('getVersion', dinfo['strings'])
        self.assertEqual(axilc.VERSION, '3.5.0')

    def test_6_java_free_pure_axil_android_activity_webview_dex_and_apk(self):
        with tempfile.TemporaryDirectory() as td:
            app_dir = os.path.join(td, 'PureAxilBrowser')
            r1 = subprocess.run(
                [sys.executable, AXILPKG_PY, 'new', app_dir, '--template', 'android-pure-axil'],
                capture_output=True, text=True, timeout=30,
            )
            self.assertEqual(r1.returncode, 0, r1.stderr + r1.stdout)

            # Assert ZERO .java and ZERO .kt files anywhere in the project!
            for root, _dirs, files in os.walk(app_dir):
                for fn in files:
                    self.assertFalse(fn.endswith('.java'), f"Unexpected Java file: {fn}")
                    self.assertFalse(fn.endswith('.kt'), f"Unexpected Kotlin file: {fn}")

            # Pack directly into a 16 KB-aligned APK with ZERO Gradle, ZERO Java, ZERO Kotlin!
            r2 = subprocess.run(
                [sys.executable, AXILPKG_PY, 'pack-apk', app_dir],
                capture_output=True, text=True, timeout=45,
            )
            self.assertEqual(r2.returncode, 0, r2.stderr + r2.stdout)

            dex_path = os.path.join(app_dir, 'target', 'classes.dex')
            apk_path = os.path.join(app_dir, 'target', 'PureAxilBrowser.apk')
            self.assertTrue(os.path.exists(dex_path))
            self.assertTrue(os.path.exists(apk_path))

            # Validate 3-class DEX (MainActivity + AxilWebViewClient + AxilWebChromeClient)
            with open(dex_path, 'rb') as f:
                dex_bytes = f.read()
            dinfo = targets.validate_dex(dex_bytes)
            self.assertEqual(dinfo['class_count'], 3)
            for req in (
                'Lcom/axil/app/MainActivity;',
                'Landroid/app/Activity;',
                'Lcom/axil/app/AxilWebViewClient;',
                'Landroid/webkit/WebViewClient;',
                'Lcom/axil/app/AxilWebChromeClient;',
                'Landroid/webkit/WebChromeClient;',
                'onCreate',
                'onBackPressed',
                'onDestroy',
                'shouldOverrideUrlLoading',
                'onPageFinished',
                'onProgressChanged',
                'onReceivedTitle',
                'nativeOnCreate',
            ):
                self.assertIn(req, dinfo['strings'], f"Missing DEX symbol: {req}")

            # Verify APK contains 16 KB-aligned arm64-v8a & x86_64 .so + classes.dex
            with zipfile.ZipFile(apk_path, 'r') as zf:
                names = zf.namelist()
                self.assertIn('classes.dex', names)
                self.assertIn('lib/arm64-v8a/libaxil_engine.so', names)
                self.assertIn('lib/x86_64/libaxil_engine.so', names)
                arm_info = targets.validate_android_elf_so(zf.read('lib/arm64-v8a/libaxil_engine.so'), arch='arm64')
                self.assertIn('Java_com_axil_app_MainActivity_nativeOnCreate', arm_info['exports'])


if __name__ == '__main__':
    unittest.main()
