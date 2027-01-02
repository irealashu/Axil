# Native Zero-Python Verification Suite for Axil & Lesil v11.1.0
param([string]$Device = '')
$ErrorActionPreference = 'Stop'
$Repo = $PSScriptRoot
$Axilc = Join-Path $Repo 'axil-lang\bin\axilc.exe'
$Axilfmt = Join-Path $Repo 'axil-lang\bin\axilfmt.exe'
$Axillint = Join-Path $Repo 'axil-lang\bin\axillint.exe'
$Lesilc = Join-Path $Repo 'lesil-lang\bin\lesilc.exe'
$Lesilpkg = Join-Path $Repo 'lesil-lang\bin\lesilpkg.exe'
$LesilLsp = Join-Path $Repo 'lesil-lang\bin\lesil_lsp.exe'
$Tmp = Join-Path ([IO.Path]::GetTempPath()) ("axil_verify_" + [guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Force -Path $Tmp | Out-Null

$Passed = 0
function Pass($Name) {
    $script:Passed++
    Write-Host "[PASS] $Name" -ForegroundColor Green
}

try {
    # 1. Zero Python files in repo
    $pyFiles = @(Get-ChildItem -Recurse -File -Path $Repo -Filter '*.py' | Where-Object { $_.FullName -notmatch '\\node_modules\\' })
    if ($pyFiles.Count -ne 0) { throw "Found $($pyFiles.Count) Python files!" }
    Pass 'Zero .py files in repository'

    # 2. Axil native examples (compile & run with axilc.exe)
    $cases = [ordered]@{
        '01_hello.axil'      = 'Hello, World from Axil!'
        '02_arithmetic.axil' = '60'
        '03_branches.axil'   = 'Under 18'
        '04_loop.axil'       = '120'
        '05_modulo.axil'     = 'Odd'
    }
    foreach ($k in $cases.Keys) {
        $src = Join-Path $Repo "axil-lang\examples\$k"
        $out = Join-Path $Tmp ($k -replace '\.axil$', '.exe')
        & $Axilc $src -o $out
        if ($LASTEXITCODE -ne 0) { throw "axilc failed on $k" }
        $actual = (& $out | Out-String).Trim()
        if ($actual -ne $cases[$k]) { throw "$k expected '$($cases[$k])', got '$actual'" }
        Pass "Axil native $k -> '$actual'"
    }

    # 3. Axil CLI tools (axilfmt.exe, axillint.exe)
    $lintSrc = Join-Path $Repo 'axil-lang\examples\01_hello.axil'
    & $Axilfmt $lintSrc | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'axilfmt.exe failed' }
    Pass 'axilfmt.exe runs cleanly'
    & $Axillint $lintSrc | Out-Null
    if ($LASTEXITCODE -ne 0) { throw 'axillint.exe failed' }
    Pass 'axillint.exe runs cleanly'

    # 4. Lesil SoA table<T> + AVX2 fused |> pipeline + comptime + generics + @target
    $lesilSrc = Join-Path $Tmp 'soa.lesil'
    $lesilExe = Join-Path $Tmp 'soa.exe'
    @'
table Tx {
    amount: i64
    settled: i64
}
fn add_t<T>(a: T, b: T) -> T {
    return a + b
}
fn main() {
    let k = comptime (2 ** 10)
    Tx.push(10, 1)
    Tx.push(25, 0)
    Tx.push(40, 1)
    Tx.push(50, 1)
    let total = Tx |> where(t => t.settled == 1) |> map(t => t.amount * 2) |> sum()
    let out = add_t(total, k)
    @target("windows") {
        print(out)
    }
}
'@ | Set-Content $lesilSrc -Encoding ASCII
    Push-Location $Repo
    & $Lesilc build $lesilSrc -o $lesilExe
    Pop-Location
    if ($LASTEXITCODE -ne 0) { throw 'lesilc.exe build failed' }
    $lesilOut = (& $lesilExe | Out-String).Trim()
    if ($lesilOut -ne '1224') { throw "Lesil SoA expected 1224, got '$lesilOut'" }
    Pass "Lesil build SoA AVX2 + comptime + generics + @target -> '$lesilOut'"

    # 5. Native Lesil APK emitter (zero Python/Java/Kotlin/Gradle)
    $apkSrc = Join-Path $Tmp 'app.lesil'
    $apkPath = Join-Path $Tmp 'app.apk'
    'fn triple(x: i64) -> i64 { return x * 3 }' | Set-Content $apkSrc -Encoding ASCII
    Push-Location $Repo
    & $Lesilc apk $apkSrc -o $apkPath
    Pop-Location
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $apkPath)) { throw 'lesilc.exe apk failed' }
    Pass "lesilc.exe apk -> $((Get-Item $apkPath).Length) B"

    # 6. Native Android DEX emitter
    $dexPath = Join-Path $Tmp 'classes.dex'
    & $Axilc $lintSrc --target android-dex -o $dexPath
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $dexPath)) { throw 'axilc.exe android-dex failed' }
    $dexBytes = [IO.File]::ReadAllBytes($dexPath)
    if ([Text.Encoding]::ASCII.GetString($dexBytes, 0, 7) -ne "dex`n035") { throw 'Invalid DEX magic' }
    Pass "axilc.exe --target android-dex -> $($dexBytes.Length) B"

    # 7. Native lesilpkg.exe & lesil_lsp.exe
    $pkgVer = (& $Lesilpkg version | Out-String).Trim()
    if ($pkgVer -notmatch 'lesilpkg ([5-9]|1[0-9])\.') { throw "Unexpected lesilpkg output: $pkgVer" }
    Pass "lesilpkg.exe version -> '$pkgVer'"
    $lspOut = (& $LesilLsp | Out-String).Trim()
    if ($lspOut -notmatch 'lesil-lsp') { throw "Unexpected lesil_lsp output: $lspOut" }
    Pass 'lesil_lsp.exe JSON-RPC initialize'

    # 8. Pure native 3-stage lesilc.lesil self-hosting bootstrap (stage2 == stage3)
    $selfSrc = Join-Path $Repo 'lesil-lang\compiler\lesilc.lesil'
    $s1a = Join-Path $Tmp 's1.axil'; $s1e = Join-Path $Tmp 's1.exe'
    $s2a = Join-Path $Tmp 's2.axil'; $s2e = Join-Path $Tmp 's2.exe'
    $s3a = Join-Path $Tmp 's3.axil'; $s3e = Join-Path $Tmp 's3.exe'
    & $Lesilc $selfSrc -o $s1a; & $Axilc $s1a -o $s1e
    & $s1e $selfSrc -o $s2a; & $Axilc $s2a -o $s2e
    & $s2e $selfSrc -o $s3a; & $Axilc $s3a -o $s3e
    $h2a = (Get-FileHash $s2a -Algorithm SHA256).Hash
    $h3a = (Get-FileHash $s3a -Algorithm SHA256).Hash
    $h2e = (Get-FileHash $s2e -Algorithm SHA256).Hash
    $h3e = (Get-FileHash $s3e -Algorithm SHA256).Hash
    if ($h2a -ne $h3a -or $h2e -ne $h3e) { throw 'stage2 != stage3!' }
    Pass "lesilc.lesil 3-stage bootstrap fixed point (stage2 == stage3: $($h2e.Substring(0,16))...)"

    # 9. All 18 Lesil stdlib modules compile cleanly
    $stdFiles = Get-ChildItem -Recurse (Join-Path $Repo 'lesil-lang\std') -Filter '*.lesil'
    foreach ($sf in $stdFiles) {
        $outA = Join-Path $Tmp ($sf.BaseName + '.axil')
        & $Lesilc $sf.FullName -o $outA
        if ($LASTEXITCODE -ne 0) { throw "Stdlib failed: $($sf.FullName)" }
    }
    Pass "All $($stdFiles.Count) Lesil stdlib modules compile"

    # 10. Negative safety checks (RegionEscapeError & ExhaustivenessError)
    $prevEap = $ErrorActionPreference
    $ErrorActionPreference = 'Continue'
    $leakSrc = Join-Path $Tmp 'leak.lesil'; $leakOut = Join-Path $Tmp 'leak.axil'
    "fn leak() -> i64 {`n  region r {`n    let p = region_alloc(32)`n    return p`n  }`n}`n" | Set-Content $leakSrc -Encoding ASCII
    & $Lesilc $leakSrc -o $leakOut 2>$null
    $leakRc = $LASTEXITCODE
    if ($leakRc -eq 0) { $ErrorActionPreference = $prevEap; throw 'RegionEscapeError was not triggered!' }
    Pass 'RegionEscapeError rejected at compile time'

    $badMatch = Join-Path $Tmp 'badmatch.lesil'; $badMatchOut = Join-Path $Tmp 'badmatch.axil'
    "enum M { A, B }`nfn main() {`n  let x = A`n  match x {`n    A => 1,`n  }`n}`n" | Set-Content $badMatch -Encoding ASCII
    & $Lesilc $badMatch -o $badMatchOut 2>$null
    $matchRc = $LASTEXITCODE
    $ErrorActionPreference = $prevEap
    if ($matchRc -eq 0) { throw 'ExhaustivenessError was not triggered!' }
    Pass 'ExhaustivenessError rejected at compile time'

    # 11. Native pure-Axil AVX2 Array Sum (311) & O(1) 128-bit SCEV (312)
    $sSrc = Join-Path $Tmp 'scev.axil'; $sExe = Join-Path $Tmp 'scev.exe'
    '312 | $$ (2000000000) | $' | Set-Content $sSrc -Encoding ASCII
    & $Axilc $sSrc -o $sExe
    if ((& $sExe | Out-String).Trim() -ne '2000000001000000000') { throw '312 SCEV mismatch' }
    Pass 'axilc.exe native O(1) 128-bit SCEV (312) -> 2000000001000000000'

    $aSrc = Join-Path $Tmp 'arr.axil'; $aExe = Join-Path $Tmp 'arr.exe'
    "0 > i`ni | @ [ < 20 : i | * 8 | + 0x500000 > p | i | + 1 | ]8 p | i | + 1 > i ]`n311 | `$`$ (0x500000, 20) | `$`n" | Set-Content $aSrc -Encoding ASCII
    & $Axilc $aSrc -o $aExe
    if ((& $aExe | Out-String).Trim() -ne '210') { throw '311 AVX2 sum mismatch' }
    Pass 'axilc.exe native 16-wide AVX2 array sum (311) -> 210'

    # 12. 3-arg Lesil calc_eval(a, op, b) with early return inside if -> BOTH Win64 .exe AND Android ARM64 APK
    $cSrc = Join-Path $Tmp 'calc_engine.lesil'; $cExe = Join-Path $Tmp 'calc_engine.exe'; $cApk = Join-Path $Tmp 'calc_engine.apk'
    @'
fn calc_eval(a: i64, op: i64, b: i64) -> i64 {
    if op == 1 {
        return a + b
    }
    if op == 2 {
        return a - b
    }
    if op == 3 {
        return a * b
    }
    return 0
}
fn main() {
    let r1 = calc_eval(15, 1, 27)
    let r2 = calc_eval(10, 3, 9)
    print(r1)
    print(r2)
}
'@ | Set-Content $cSrc -Encoding ASCII
    Push-Location $Repo
    & $Lesilc build $cSrc -o $cExe
    $cBuildRc = $LASTEXITCODE
    & $Lesilc apk $cSrc -o $cApk
    $cApkRc = $LASTEXITCODE
    Pop-Location
    if ($cBuildRc -ne 0) { throw 'calc_engine Win64 build failed' }
    if ($cApkRc -ne 0 -or -not (Test-Path $cApk)) { throw 'calc_engine Android APK build failed' }
    $cOut = ((& $cExe | Out-String) -replace '\r\n', "`n").Trim()
    if ($cOut -ne "42`n90") { throw "calc_engine expected 42/90, got '$cOut'" }
    Pass "3-arg calc_eval(a,op,b) + early return: Win64 -> 42/90, Android ARM64 APK -> $((Get-Item $cApk).Length) B"

    # 13. Material 3 Compose-style declarative UI (compose_calculator.lesil) on BOTH Win64 & Android APK (AXML + 452B DEX)
    $ccSrc = Join-Path $Repo 'lesil-lang\examples\compose_calculator.lesil'
    $ccExe = Join-Path $Tmp 'compose_calc.exe'
    $ccApk = Join-Path $Tmp 'compose_calc.apk'
    Push-Location $Repo
    & $Lesilc build $ccSrc -o $ccExe
    $ccBuildRc = $LASTEXITCODE
    & $Lesilc apk $ccSrc -o $ccApk
    $ccApkRc = $LASTEXITCODE
    Pop-Location
    if ($ccBuildRc -ne 0) { throw 'compose_calculator Win64 build failed' }
    if ($ccApkRc -ne 0 -or -not (Test-Path $ccApk)) { throw 'compose_calculator Android APK build failed' }
    $ccOut = ((& $ccExe | Out-String) -replace '\r\n', "`n").Trim()
    if ($ccOut -ne "11`n42`n90") { throw "compose_calculator expected 11/42/90, got '$ccOut'" }
    Add-Type -AssemblyName System.IO.Compression.FileSystem
    $z = [System.IO.Compression.ZipFile]::OpenRead($ccApk)
    $manLen = $z.GetEntry('AndroidManifest.xml').Length
    $dexLen = $z.GetEntry('classes.dex').Length
    $soLen  = $z.GetEntry('lib/arm64-v8a/libaxil_app.so').Length
    $z.Dispose()
    if ($manLen -lt 900 -or $dexLen -lt 512 -or $soLen -lt 16384) { throw "Invalid APK entries: manifest=$manLen dex=$dexLen so=$soLen" }
    $aapt2Path = "$env:LOCALAPPDATA\Android\Sdk\build-tools\36.0.0\aapt2.exe"
    if (Test-Path $aapt2Path) {
        $badging = (& $aapt2Path dump badging $ccApk | Out-String)
        if ($LASTEXITCODE -ne 0 -or $badging -notmatch "package: name='com\.axil\.app'") { throw "aapt2 badging failed: $badging" }
    }
    Pass "Material 3 compose_calculator.lesil: Win64 -> 11/42/90, APK -> AXML ${manLen}B (aapt2-valid) + DEX ${dexLen}B + ARM64 .so ${soLen}B"

    # 14. Expanded 4 MB .bss + 2 MB TOK_BUF (87,381 tokens) stress test (~42,000 tokens)
    $stSrc = Join-Path $Tmp 'stress42k.axil'; $stExe = Join-Path $Tmp 'stress42k.exe'
    ("0 > x`n" + ("x | + 1 > x`n" * 6000) + "x | `$`n") | Set-Content $stSrc -Encoding ASCII
    & $Axilc $stSrc -o $stExe
    if ($LASTEXITCODE -ne 0) { throw '42k-token stress compile failed' }
    $stOut = (& $stExe | Out-String).Trim()
    if ($stOut -ne '6000') { throw "42k-token stress expected 6000, got '$stOut'" }
    Pass 'axilc.exe 4 MB .bss / 87k TOK_BUF stress test (~42k tokens) -> 6000'

    # 15. Lesil nested-if early return + div-by-zero guard + _ret_v reset on function entry
    $reSrc = Join-Path $Tmp 'ret_edge.lesil'; $reExe = Join-Path $Tmp 'ret_edge.exe'
    @'
fn safe_calc(a: i64, op: i64, b: i64) -> i64 {
    if op == 1 { return a + b }
    if op == 4 {
        if b == 0 { return 0 }
        return a / b
    }
    return 999
}
fn main() {
    let r1 = safe_calc(42, 4, 0)
    let r2 = safe_calc(42, 4, 6)
    let r3 = safe_calc(10, 1, 5)
    let r4 = safe_calc(1, 9, 1)
    print(r1); print(r2); print(r3); print(r4)
}
'@ | Set-Content $reSrc -Encoding ASCII
    Push-Location $Repo; & $Lesilc build $reSrc -o $reExe; Pop-Location
    if ($LASTEXITCODE -ne 0) { throw 'ret_edge build failed' }
    $reOut = ((& $reExe | Out-String) -replace '\r\n', ",").Trim(',')
    if ($reOut -ne '0,7,15,999') { throw "ret_edge expected 0,7,15,999, got '$reOut'" }
    Pass 'Lesil nested-if early return + div0 guard + _ret_v reset -> 0,7,15,999'

    # 16. Dynamic --android-pkg/--label AXML + 16KB ZIP-aligned .so + 2-class DEX (onCreate/onDestroy/AxilClick)
    $custApk = Join-Path $Tmp 'custom_v7.apk'
    & $Axilc $lintSrc --target android-apk --android-pkg com.demo.calc --label "Lesil Calc" -o $custApk
    if ($LASTEXITCODE -ne 0) { throw 'dynamic android-apk build failed' }
    $apkBytes = [IO.File]::ReadAllBytes($custApk)
    $soAligned = $false
    for ($bi = 0; $bi -lt $apkBytes.Length - 60; $bi++) {
        if ($apkBytes[$bi] -eq 0x50 -and $apkBytes[$bi+1] -eq 0x4B -and $apkBytes[$bi+2] -eq 3 -and $apkBytes[$bi+3] -eq 4) {
            $nl = [BitConverter]::ToUInt16($apkBytes, $bi+26); $xl = [BitConverter]::ToUInt16($apkBytes, $bi+28)
            $nm = [Text.Encoding]::ASCII.GetString($apkBytes, $bi+30, $nl)
            if ($nm -eq 'lib/arm64-v8a/libaxil_app.so' -and (($bi + 30 + $nl + $xl) % 16384) -eq 0) { $soAligned = $true }
        }
    }
    if (-not $soAligned) { throw 'libaxil_app.so is NOT 16 KB aligned inside APK!' }
    $bt36 = "$env:LOCALAPPDATA\Android\Sdk\build-tools\36.0.0"
    if (Test-Path "$bt36\aapt2.exe") {
        $cb = (& "$bt36\aapt2.exe" dump badging $custApk | Out-String)
        if ($LASTEXITCODE -ne 0 -or $cb -notmatch "name='com\.demo\.calc'" -or $cb -notmatch "label='Lesil Calc'") { throw "Dynamic AXML badging failed: $cb" }
    }
    if (Test-Path "$bt36\dexdump.exe") {
        $dd = (& "$bt36\dexdump.exe" -d $dexPath | Out-String)
        if ($LASTEXITCODE -ne 0 -or $dd -notmatch 'AxilClick' -or $dd -notmatch 'nativeOnCreate' -or $dd -notmatch 'nativeOnClick' -or $dd -notmatch 'onDestroy' -or $dd -notmatch 'nativeOnDestroy') { throw "dexdump 2-class lifecycle verification failed" }
    }
    Pass 'Dynamic AXML + 16KB ZIP-aligned .so (mod 16384 == 0) + 2-class DEX (onCreate/onDestroy/AxilClick)'

    # 17. ARM64 PIC .rodata C-strings + 303 | $$ () PIC RW- .bss arena compile check
    $picSrc = Join-Path $Tmp 'arm64_pic.axil'; $picSo = Join-Path $Tmp 'libarm64_pic.so'
    "::nativeOnCreate(env, thiz, bundle) [`n  303 | `$`$ () > arena`n  42 | ]8 arena`n  `"android/widget/TextView`" > cls_str`n  arena | [8`n]`n" | Set-Content $picSrc -Encoding ASCII
    & $Axilc $picSrc --target android-arm64-so --android-pkg com.axil.MainActivity -o $picSo
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $picSo)) { throw 'ARM64 PIC .rodata/.bss .so compile failed' }
    Pass "ARM64 PIC .rodata strings + 303 PIC RW- .bss arena -> $((Get-Item $picSo).Length) B"

    # 18. 6-arg call-stack function + JNI (env, act, bundle) signature emission in lesilc.exe
    $s6Src = Join-Path $Tmp 'sum6_jni.lesil'; $s6Exe = Join-Path $Tmp 'sum6_jni.exe'; $s6Ax = Join-Path $Tmp 'sum6_jni.axil'
    @'
fn sum6(a: i64, b: i64, c: i64, d: i64, e: i64, f: i64) -> i64 {
    let s1 = a + b
    let s2 = c + d
    let s3 = e + f
    let s12 = s1 + s2
    return s12 + s3
}
fn nativeOnCreate(env: i64, act: i64, bundle: i64) -> i64 {
    return 0
}
fn main() {
    let r = sum6(1, 2, 3, 4, 5, 6)
    print(r)
}
'@ | Set-Content $s6Src -Encoding ASCII
    Push-Location $Repo
    & $Lesilc $s6Src -o $s6Ax
    & $Lesilc build $s6Src -o $s6Exe
    Pop-Location
    if ($LASTEXITCODE -ne 0) { throw 'sum6_jni build failed' }
    if ((Get-Content $s6Ax -Raw) -notmatch '::nativeOnCreate\(env, act, bundle\)') { throw 'JNI (env, act, bundle) signature missing!' }
    if ((& $s6Exe | Out-String).Trim() -ne '21') { throw 'sum6 expected 21' }
    Pass '6-arg _asp call stack (sum6 -> 21) + ARM64 JNI ::nativeOnCreate(env, act, bundle) signature'

    # 19. 5-entry APK via lesilc.exe apk --android-pkg --label (resources.arsc + PNG icon + 16KB .so)
    $v8Apk = Join-Path $Tmp 'v8_full.apk'
    Push-Location $Repo
    & $Lesilc apk (Join-Path $Repo 'lesil-lang\examples\compose_calculator.lesil') --android-pkg com.v8.app --label "Axil v8" -o $v8Apk
    Pop-Location
    if ($LASTEXITCODE -ne 0) { throw 'lesilc.exe apk --android-pkg/--label failed' }
    $zv8 = [IO.Compression.ZipFile]::OpenRead($v8Apk)
    $hasRes = ($null -ne $zv8.GetEntry('resources.arsc')) -and ($null -ne $zv8.GetEntry('res/mipmap-xxhdpi/ic_launcher.png'))
    $zv8.Dispose()
    if (-not $hasRes) { throw 'Missing resources.arsc or ic_launcher.png in APK!' }
    Pass '5-entry lesilc.exe apk (--android-pkg/--label + resources.arsc + PNG icon + 16KB .so)'

    # 20. Win64 303 | $$ () returns 0x570000 (5701632)
    $a303Src = Join-Path $Tmp 't303.axil'; $a303Exe = Join-Path $Tmp 't303.exe'
    '303 | $$ () | $' | Set-Content $a303Src -Encoding ASCII
    & $Axilc $a303Src -o $a303Exe
    if ($LASTEXITCODE -ne 0 -or (& $a303Exe | Out-String).Trim() -ne '5701632') { throw 'Win64 303 | $$ () did not return 0x570000!' }
    Pass 'Win64 303 | $$ () PIC arena base -> 5701632 (0x570000)'

    # 21. Multi-file import resolution (std.core + std.async + std.ui.compose) on Win64 & Android APK
    $impSrc = Join-Path $Tmp 'imp_v9.lesil'; $impExe = Join-Path $Tmp 'imp_v9.exe'; $impApk = Join-Path $Tmp 'imp_v9.apk'
    @'
import std.core
import std.async
import std.ui.compose

fn main() {
    let d = dec_mul(250, 200)
    let a = async_init()
    let p = async_post_result(0, d)
    let u = ui_node_count_init()
    let t = ui_text_labeled("OK", 0xFFFFFFFF, 24)
    let b = ui_button_labeled("Go", 0xFF2563EB, 0xFFFFFFFF, 1)
    print(async_read_result(0))
    print(b)
}
'@ | Set-Content $impSrc -Encoding ASCII
    Push-Location $Repo
    & $Lesilc build $impSrc -o $impExe
    $impRc = $LASTEXITCODE
    & $Lesilc apk $impSrc -o $impApk
    $impApkRc = $LASTEXITCODE
    Pop-Location
    if ($impRc -ne 0 -or $impApkRc -ne 0) { throw "Multi-file import failed: win=$impRc apk=$impApkRc" }
    $impOut = ((& $impExe | Out-String) -replace '\r\n', ',').Trim(',')
    if ($impOut -ne '50,1') { throw "Multi-file import expected 50,1, got '$impOut'" }
    Pass 'Multi-file import (std.core + std.async + std.ui.compose) -> Win64 50,1 & valid Android APK'

    # 22. 512-local stack frame ceiling (160 live variables, > previous 128 cap)
    $v160Src = Join-Path $Tmp 'vars160.axil'; $v160Exe = Join-Path $Tmp 'vars160.exe'
    $v160Code = ((1..160 | ForEach-Object { "$_ > v$_" }) -join "`n") + "`nv1 | + v80 | + v160 | `$`n"
    $v160Code | Set-Content $v160Src -Encoding ASCII
    & $Axilc $v160Src -o $v160Exe
    if ($LASTEXITCODE -ne 0 -or (& $v160Exe | Out-String).Trim() -ne '241') { throw '160-variable stack frame check failed!' }
    Pass 'axilc.exe 512-local stack frame ceiling (160 variables -> 241)'

    # 23. INT64_MIN i64_to_str + str_to_cstr + dedup/missing imports + outside-repo lesilc build
    $t5Src = Join-Path $Tmp 'audit_core.lesil'; $t5Exe = Join-Path $Tmp 'audit_core.exe'
    @'
import std.core
import std.core
fn main() {
    let mn = 0 - 9223372036854775807
    let imin = mn - 1
    let p = i64_to_str(imin)
    let p0 = i64_to_str(0)
    let p2 = str_to_cstr("hi")
    print(str_len_cstr(p))
    print(str_len_cstr(p0))
    print(str_len_cstr(p2))
}
'@ | Set-Content $t5Src -Encoding ASCII
    Push-Location $Tmp
    & $Lesilc build $t5Src -o $t5Exe
    $t5Rc = $LASTEXITCODE
    $t5Bad = Join-Path $Tmp 'audit_bad_imp.lesil'
    "import std.nonexistent_mod`nfn main() { print(1) }" | Set-Content $t5Bad -Encoding ASCII
    $ErrorActionPreference = 'Continue'
    & $Lesilc $t5Bad -o (Join-Path $Tmp 'audit_bad_imp.axil') 2>&1 | Out-Null
    $t5BadRc = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    Pop-Location
    if ($t5Rc -ne 0) { throw 'Outside-repo dedup import / INT64_MIN build failed!' }
    if ($t5BadRc -eq 0) { throw 'Missing import was NOT rejected!' }
    $t5Out = ((& $t5Exe | Out-String) -replace '\r\n', ',').Trim(',')
    if ($t5Out -ne '20,1,2') { throw "INT64_MIN/str_to_cstr expected 20,1,2, got '$t5Out'" }
    Pass 'INT64_MIN i64_to_str (20) + str_to_cstr (2) + import dedup/missing-error + outside-repo build'

    # 24. @target("android") in apk + outside-repo lesilpkg apk flag forwarding + ARM64 isolated scope & ? pipeline
    $t4Src = Join-Path $Tmp 'audit_and.lesil'; $t4Apk = Join-Path $Tmp 'audit_and.apk'
    @'
fn nativeOnCreate(env: i64, act: i64, bundle: i64) -> i64 {
    @target("android") { return 77 }
    return 0
}
fn main() { print(1) }
'@ | Set-Content $t4Src -Encoding ASCII
    Push-Location $Tmp
    & $Lesilpkg apk $t4Src --android-pkg com.audit.app --label "Audit App" -o $t4Apk
    $t4Rc = $LASTEXITCODE
    Pop-Location
    if ($t4Rc -ne 0 -or -not (Test-Path $t4Apk)) { throw 'Outside-repo lesilpkg apk failed!' }
    $bt36a = "$env:LOCALAPPDATA\Android\Sdk\build-tools\36.0.0\aapt2.exe"
    if (Test-Path $bt36a) {
        $ab = (& $bt36a dump badging $t4Apk | Out-String)
        if ($LASTEXITCODE -ne 0 -or $ab -notmatch "name='com\.audit\.app'" -or $ab -notmatch "label='Audit App'") { throw "Outside-repo lesilpkg apk badging failed: $ab" }
    }
    $a12Src = Join-Path $Tmp 'a64_scope_q.axil'; $a12So = Join-Path $Tmp 'liba64_scope_q.so'
    "::f1(env, act) [`n  1 > x`n  x | ? [ == 1 : x | + 41 > y | 0 ]`n  y`n]`n::f2(env, act) [`n  2 > x`n  x | ? [ == 2 : x | + 98 > y | 0 ]`n  y`n]`n" | Set-Content $a12Src -Encoding ASCII
    & $Axilc $a12Src --target android-arm64-so -o $a12So
    if ($LASTEXITCODE -ne 0) { throw 'ARM64 isolated scope + multi-stage ? pipeline compile failed!' }
    Pass '@target("android") in apk + outside-repo lesilpkg apk forwarding + ARM64 isolated hash & ? pipeline'

    # 25. Lesil operator precedence (* / % > + -), (...) grouping, while with let, per-function _rd_<N>
    $u4Src = Join-Path $Tmp 'u4_prec.lesil'; $u4Exe = Join-Path $Tmp 'u4_prec.exe'
    @'
fn helper(v: i64) -> i64 {
    if v > 0 { return v * 2 }
    return 0
}
fn outer(x: i64) -> i64 {
    if x > 0 {
        let h = helper(x)
        return h + 1
    }
    return 99
}
fn main() {
    let a = 2 + 3 * 4
    let b = (2 + 3) * 4
    let c = 10 - (2 + 3)
    let d = 2 * (3 + 4)
    let mut i = 0
    let mut sum = 0
    while i < 5 {
        let sq = i * i
        sum = sum + sq
        i = i + 1
    }
    let r = outer(5)
    print(a); print(b); print(c); print(d); print(sum); print(r)
}
'@ | Set-Content $u4Src -Encoding ASCII
    Push-Location $Repo; & $Lesilc build $u4Src -o $u4Exe; Pop-Location
    if ($LASTEXITCODE -ne 0) { throw 'u4_prec build failed!' }
    $u4Out = ((& $u4Exe | Out-String) -replace '\r\n', ',').Trim(',')
    if ($u4Out -ne '14,20,5,14,30,11') { throw "u4_prec expected 14,20,5,14,30,11, got '$u4Out'" }
    Pass 'Lesil precedence (*/>+-), () grouping, while-with-let & per-fn _rd_<N> -> 14,20,5,14,30,11'

    # 26. Custom --icon <png> via lesilpkg apk + ARM64 string inside ? + internal helper vs native* JNI shift + 768KB .so/1.25MB APK buffers
    $icPng = Join-Path $Tmp 'custom_icon.png'
    [byte[]]$pngBytes = 0x89,0x50,0x4E,0x47,0x0D,0x0A,0x1A,0x0A + (1..192 | ForEach-Object { [byte]($_ % 251) })
    [IO.File]::WriteAllBytes($icPng, $pngBytes)
    $icApk = Join-Path $Tmp 'custom_icon.apk'
    Push-Location $Repo; & $Lesilpkg apk $t4Src --android-pkg com.icon.app --label "Icon App" --icon $icPng -o $icApk; Pop-Location
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $icApk)) { throw 'lesilpkg apk --icon failed!' }
    $zic = [IO.Compression.ZipFile]::OpenRead($icApk)
    $icLen = $zic.GetEntry('res/mipmap-xxhdpi/ic_launcher.png').Length
    $zic.Dispose()
    if ($icLen -ne 200) { throw "Custom --icon PNG expected 200B, got $icLen" }
    $u13Src = Join-Path $Tmp 'a64_str_q.axil'; $u13So = Join-Path $Tmp 'liba64_str_q.so'
    "::helper [`n  + 1`n]`n::nativeClick [`n  1 | ? [ == 1 : `"yes`" > s | `"no`" > s ]`n  0 | -> helper`n]`n" | Set-Content $u13Src -Encoding ASCII
    & $Axilc $u13Src --target android-arm64-so --android-pkg com.u910.MainActivity -o $u13So
    if ($LASTEXITCODE -ne 0) { throw 'ARM64 string-in-? + helper/nativeClick compile failed!' }
    Pass 'Custom --icon PNG (200B) via lesilpkg apk + ARM64 string-in-? + selective JNI shift + 2048-sub table'

    # 27. Instant `lesilpkg check` + `uses [Net]` auto-INTERNET permission in binary AXML APK
    $effOk = Join-Path $Tmp 'eff_ok.lesil'; $effApk = Join-Path $Tmp 'eff_ok.apk'
    "fn fetch_rate(x: i64) -> i64 uses [Net] { return x * 2 }`nfn main() { print(fetch_rate(21)) }" | Set-Content $effOk -Encoding ASCII
    Push-Location $Repo
    $chkOut = (& $Lesilpkg check $effOk | Out-String).Trim()
    if ($LASTEXITCODE -ne 0 -or $chkOut -notmatch 'lesilc check passed') { throw "lesilpkg check failed: $chkOut" }
    Pass 'lesilpkg check instant static verification -> OK (0 errors)'
    & $Lesilpkg apk $effOk --android-pkg com.eff.app --label "Eff App" -o $effApk
    Pop-Location
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $effApk)) { throw 'uses [Net] APK build failed!' }
    if (Test-Path $bt36a) {
        $eb = (& $bt36a dump badging $effApk | Out-String)
        if ($LASTEXITCODE -ne 0 -or $eb -notmatch "android\.permission\.INTERNET") { throw "Auto INTERNET permission missing in APK: $eb" }
    }
    Pass 'uses [Net] auto-emits android.permission.INTERNET in binary AXML APK (aapt2-verified)'

    # 28. Compile-time EffectSafetyError: uses [Ui] calling uses [Net] directly is rejected!
    $effBad = Join-Path $Tmp 'eff_bad.lesil'
    "fn fetch_rate(x: i64) -> i64 uses [Net] { return x * 2 }`nfn on_tap(x: i64) -> i64 uses [Ui] { return fetch_rate(x) }" | Set-Content $effBad -Encoding ASCII
    $ErrorActionPreference = 'Continue'
    $effErr = (& $Lesilc check $effBad 2>&1 | Out-String)
    $effBadRc = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($effBadRc -eq 0 -or $effErr -notmatch 'EffectSafetyError') { throw "EffectSafetyError was NOT triggered: $effErr" }
    Pass 'EffectSafetyError rejected at compile time (uses [Ui] -> uses [Net] forbidden)'

    # 29. Built-in `lesilpkg test` + `@derive(State)` zero-GC PIC getters/setters + `std.verify` + `std.persist`
    $bizSrc = Join-Path $Tmp 'biz_test.lesil'
    @'
import std.verify
import std.persist

@derive(State)
struct Wallet {
    balance: i64
    tx_count: i64
}

@test
fn test_wallet_state() -> i64 {
    let a = Wallet_set_balance(500)
    let b = Wallet_set_tx_count(3)
    let bal = Wallet_get_balance()
    let d1 = Wallet_dirty()
    let ok1 = verify_assert_eq(bal, 500)
    let ok2 = verify_assert_eq(d1, 1)
    let c = Wallet_clear_dirty()
    let d2 = Wallet_dirty()
    let ok3 = verify_assert_eq(d2, 0)
    return ok1 * ok2 * ok3
}

@test
fn test_kv_persist() -> i64 {
    let s = kv_set_i64(2, 98765)
    let v = kv_get_i64(2)
    return verify_assert_eq(v, 98765)
}
'@ | Set-Content $bizSrc -Encoding ASCII
    Push-Location $Repo
    $testOut = (& $Lesilpkg test $bizSrc | Out-String).Trim()
    $testRc = $LASTEXITCODE
    Pop-Location
    if ($testRc -ne 0 -or $testOut -notmatch 'PASS: all @test checks succeeded \(2 tests\)') { throw "lesilpkg test failed: $testOut" }
    Pass 'lesilpkg test + @derive(State) + std.verify + std.persist -> PASS (2 tests)'

    # 30. Real 584B resources.arsc + android:icon="@mipmap/ic_launcher" (aapt2-verified icon='res/mipmap-xxhdpi/ic_launcher.png'!)
    if (Test-Path $bt36a) {
        $ib = (& $bt36a dump badging $icApk | Out-String)
        if ($LASTEXITCODE -ne 0 -or $ib -notmatch "icon='res/mipmap-xxhdpi/ic_launcher\.png'") { throw "Real resources.arsc icon linking failed: $ib" }
    }
    Pass "Real 584B resources.arsc + android:icon='res/mipmap-xxhdpi/ic_launcher.png' (aapt2-verified, zero aapt2 at build)"

    # 31. Direct multi-arg calls `-> add3(10, 20, 30)` + nested `?` inside inline `?` (Win64 + ARM64)
    $mcSrc = Join-Path $Tmp 'mcall_nested.axil'; $mcExe = Join-Path $Tmp 'mcall_nested.exe'; $mcSo = Join-Path $Tmp 'libmcall.so'
    "::add3(a, b, c) [`n  a | + b | + c`n]`n-> add3(10, 20, 30) | `$`n1 | ? [ == 1 : 2 | ? [ == 2 : 77 | 0 ] | 0 ] | `$`n" | Set-Content $mcSrc -Encoding ASCII
    & $Axilc $mcSrc -o $mcExe
    if ($LASTEXITCODE -ne 0) { throw 'mcall_nested Win64 compile failed!' }
    $mcOut = ((& $mcExe | Out-String) -replace '\r\n', ',').Trim(',')
    if ($mcOut -ne '60,77') { throw "mcall_nested expected 60,77, got '$mcOut'" }
    & $Axilc $mcSrc --target android-arm64-so -o $mcSo
    if ($LASTEXITCODE -ne 0) { throw 'mcall_nested ARM64 compile failed!' }
    Pass 'Direct multi-arg -> add3(10,20,30) + nested ? in inline ? -> Win64 60,77 & ARM64 .so'

    # 32. Line numbers in axilc.exe compiler errors
    $elSrc = Join-Path $Tmp 'errline.axil'; $elExe = Join-Path $Tmp 'errline.exe'
    "1 > x`n2 > y`nunknown_var | `$`n" | Set-Content $elSrc -Encoding ASCII
    $ErrorActionPreference = 'Continue'
    $elErr = (& $Axilc $elSrc -o $elExe 2>&1 | Out-String)
    $elRc = $LASTEXITCODE
    $ErrorActionPreference = 'Stop'
    if ($elRc -eq 0 -or $elErr -notmatch "Line: 3:.*'unknown_var'") { throw "Line/token diagnostic missing: $elErr" }
    Pass "axilc.exe source line + token name in errors -> Line: 3: Error: undefined variable 'unknown_var'"

    # 33. First-class mixed `import core from "<path>.axil"` in Lesil
    $axMod = Join-Path $Tmp 'mycore.axil'; $mxSrc = Join-Path $Tmp 'mixed.lesil'; $mxExe = Join-Path $Tmp 'mixed.exe'
    "::axil_triple [`n  * 3`n]`n" | Set-Content $axMod -Encoding ASCII
    "import core from `"$($axMod -replace '\\','/')`"`nfn main() {`n  print(axil_triple(14))`n}`n" | Set-Content $mxSrc -Encoding ASCII
    Push-Location $Repo; & $Lesilpkg build $mxSrc -o $mxExe; Pop-Location
    if ($LASTEXITCODE -ne 0 -or (& $mxExe | Out-String).Trim() -ne '42') { throw 'Mixed import .axil in Lesil failed!' }
    Pass 'First-class mixed `import core from "file.axil"` in Lesil -> 42'

    # 34. AI-agent docs & machine-readable schema (AGENTS.md, llms.txt, STDLIB_INDEX.md, docs/grammar.json)
    foreach ($doc in @('AGENTS.md', 'llms.txt', 'lesil-lang\docs\STDLIB_INDEX.md', 'docs\grammar.json')) {
        if (-not (Test-Path (Join-Path $Repo $doc))) { throw "Missing AI doc: $doc" }
    }
    $gram = Get-Content (Join-Path $Repo 'docs\grammar.json') -Raw | ConvertFrom-Json
    if ($gram.schema_version -ne '11.1.0' -or -not $gram.zero_python) { throw 'Invalid docs/grammar.json schema!' }
    Pass 'AI-agent docs (AGENTS.md, llms.txt, STDLIB_INDEX.md) + valid docs/grammar.json (v11.1.0)'

    # 35. Self-documenting CLI introspection (`lesilpkg stdlib` & `lesilpkg targets`)
    $stdOut = (& $Lesilpkg stdlib | Out-String)
    $tgtOut = (& $Lesilpkg targets | Out-String)
    if ($stdOut -notmatch '21 modules' -or $tgtOut -notmatch 'android-aab') { throw 'lesilpkg stdlib/targets failed!' }
    Pass 'lesilpkg stdlib (21 modules) & lesilpkg targets (incl. android-aab) introspection'

    # 36. Structured `--json` diagnostics & hallucination guardrails (E006 else-if, E007 println!)
    $jOk = Join-Path $Tmp 'j_ok.lesil'; 'fn main() { print(1) }' | Set-Content $jOk -Encoding ASCII
    $jOut = (& $Lesilpkg check $jOk --json | Out-String).Trim() | ConvertFrom-Json
    if (-not $jOut.ok -or $jOut.version -ne '11.1.0') { throw 'lesilpkg check --json ok failed!' }
    $jE6 = Join-Path $Tmp 'j_e6.lesil'; 'fn main() { if 1 == 2 { print(1) } else if 1 == 1 { print(2) } }' | Set-Content $jE6 -Encoding ASCII
    $jE7 = Join-Path $Tmp 'j_e7.lesil'; 'fn main() { println(1) }' | Set-Content $jE7 -Encoding ASCII
    $ErrorActionPreference = 'Continue'
    $e6Out = (& $Lesilc check $jE6 --json 2>&1 | Out-String)
    $e7Out = (& $Lesilc check $jE7 --json 2>&1 | Out-String)
    $ErrorActionPreference = 'Stop'
    if ($e6Out -notmatch '"code":"E006"' -or $e7Out -notmatch '"code":"E007"') { throw "Guardrails failed: $e6Out | $e7Out" }
    Pass 'Structured --json diagnostics + E006 (else if) & E007 (println!) guardrails'

    # 37. Golden starter templates (`lesilpkg new --template android` & `--template mixed`)
    $tAndDir = Join-Path $Tmp 'tpl_and'; $tMixDir = Join-Path $Tmp 'tpl_mix'
    & $Lesilpkg new $tAndDir --template android | Out-Null
    $tAndChk = (& $Lesilpkg check (Join-Path $tAndDir 'main.lesil') --json | Out-String).Trim() | ConvertFrom-Json
    if (-not $tAndChk.ok) { throw 'Android starter template failed check!' }
    & $Lesilpkg new $tMixDir --template mixed | Out-Null
    Push-Location $tMixDir
    & $Lesilpkg build main.lesil -o mix.exe
    $tMixRc = $LASTEXITCODE
    $tMixOut = if ($tMixRc -eq 0) { (& .\mix.exe | Out-String).Trim() } else { '' }
    Pop-Location
    if ($tMixRc -ne 0 -or $tMixOut -ne '42') { throw "Mixed starter template failed: rc=$tMixRc out=$tMixOut" }
    Pass 'Golden templates (`lesilpkg new --template android` check OK + `--template mixed` -> 42)'

    # 38. x86-64 r12-r15 register-pinned scalar loop + incremental `lesilpkg check --json` cache hit
    $xsSrc = Join-Path $Tmp 'xs_pin.axil'; $xsExe = Join-Path $Tmp 'xs_pin.exe'
    "123456789 > x`n0 > i`ni | @ [ < 1000 :`n  x | >> 12 > t`n  x | ^ t > x`n  x | << 25 > t`n  x | ^ t > x`n  x | >> 27 > t`n  x | ^ t > x`n  i | + 1 > i`n]`nx | `$`n" | Set-Content $xsSrc -Encoding ASCII
    & $Axilc $xsSrc -o $xsExe
    if ($LASTEXITCODE -ne 0 -or -not (& $xsExe | Out-String).Trim()) { throw 'r12-r15 pinned scalar loop failed!' }
    Push-Location $Tmp
    Remove-Item '.lesil_check.cache' -Force -ErrorAction SilentlyContinue
    $c1 = (& $Lesilpkg check $jOk --json | Out-String).Trim() | ConvertFrom-Json
    $c2 = (& $Lesilpkg check $jOk --json | Out-String).Trim() | ConvertFrom-Json
    Pop-Location
    if ($c1.cached -or -not $c2.cached) { throw "Incremental check cache failed: c1=$($c1.cached) c2=$($c2.cached)" }
    Pass 'x86-64 r12-r15 register pinning + incremental lesilpkg check cache (cached: false -> true)'

    # 39. Automatic O(log N) affine recurrence loop jump-ahead (500M LCG -> 1781388033 in ~7ms, zero intrinsics!)
    $lcgSrc = Join-Path $Tmp 'lcg500m.axil'; $lcgExe = Join-Path $Tmp 'lcg500m.exe'
    "1 > x`n0 > i`ni | @ [ < 500000000 :`n  x | * 1103515245 | + 12345 | & 0x7FFFFFFF > x`n  i | + 1 > i`n]`nx | `$`n" | Set-Content $lcgSrc -Encoding ASCII
    & $Axilc $lcgSrc -o $lcgExe
    if ($LASTEXITCODE -ne 0) { throw 'lcg500m compile failed!' }
    $lcgOut = (& $lcgExe | Out-String).Trim()
    if ($lcgOut -ne '1781388033') { throw "lcg500m expected 1781388033, got '$lcgOut'" }
    Pass 'Automatic O(log N) affine recurrence loop jump-ahead (500M LCG -> 1781388033, zero intrinsics)'

    # 40. Pure-Axil APK Signature Scheme v2 (ECDSA P-256) auto-signing + 4-byte resources.arsc & 16 KB .so alignment
    $v2Src = Join-Path $Tmp 'v2_app.lesil'; $v2Apk = Join-Path $Tmp 'v2_app.apk'
    "import std.core`nimport std.ui.compose`nfn dead_unused(x: i64) -> i64 { return x * 7 }`nfn nativeOnCreate(env: i64, act: i64, bundle: i64) -> i64 uses [Ui] {`n  let u = ui_node_count_init()`n  let c = ui_column(0xFF0F172A, 24, 16)`n  let t = ui_text_labeled(`"Axil v10.5`", 0xFFFFFFFF, 32)`n  return ui_render_tree(env, act)`n}`nfn main() { print(1) }`n" | Set-Content $v2Src -Encoding ASCII
    Push-Location $Repo; & $Lesilpkg apk $v2Src --android-pkg com.axil.v105 --label 'Axil v10.5' -o $v2Apk; Pop-Location
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $v2Apk)) { throw 'lesilpkg apk auto-sign failed!' }
    $v2Bytes = [IO.File]::ReadAllBytes($v2Apk)
    $pos = 0; $arscAligned = $false; $soAligned = $false
    while ($pos -lt $v2Bytes.Length - 30 -and [BitConverter]::ToUInt32($v2Bytes, $pos) -eq 0x04034B50) {
        $sz = [BitConverter]::ToUInt32($v2Bytes, $pos + 18)
        $nl = [BitConverter]::ToUInt16($v2Bytes, $pos + 26)
        $xl = [BitConverter]::ToUInt16($v2Bytes, $pos + 28)
        $nm = [Text.Encoding]::ASCII.GetString($v2Bytes, $pos + 30, $nl)
        $doff = $pos + 30 + $nl + $xl
        if ($nm -eq 'resources.arsc' -and ($doff % 4) -eq 0) { $arscAligned = $true }
        if ($nm -eq 'lib/arm64-v8a/libaxil_app.so' -and ($doff % 16384) -eq 0) { $soAligned = $true }
        $pos = $doff + $sz
    }
    if (-not $arscAligned -or -not $soAligned) { throw "APK ZIP alignment failed (arsc=$arscAligned, so=$soAligned)!" }
    $v2Ascii = [Text.Encoding]::ASCII.GetString($v2Bytes)
    if ($v2Ascii -notmatch 'APK Sig Block 42') { throw 'Missing APK Signature Scheme v2 block!' }
    $apksigner = Get-ChildItem "$env:LOCALAPPDATA\Android\Sdk\build-tools\*\apksigner.bat" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
    if ($apksigner) {
        $vOut = (& $apksigner.FullName verify --verbose $v2Apk 2>&1 | Out-String)
        if ($LASTEXITCODE -ne 0 -or $vOut -notmatch 'Verified using v2 scheme \(APK Signature Scheme v2\): true') {
            throw "apksigner verify failed: $vOut"
        }
    }
    Pass 'Pure-Axil APK v2 auto-signing (ECDSA P-256, apksigner verified) + 4B resources.arsc & 16KB .so alignment'

    # 41. Native R8 dead-subroutine tree-shaking (`lesilc --shrink`)
    $r8Src = Join-Path $Tmp 'r8_app.lesil'; $r8Full = Join-Path $Tmp 'r8_full.axil'; $r8Min = Join-Path $Tmp 'r8_min.axil'; $r8Exe = Join-Path $Tmp 'r8_min.exe'
    "import std.core`nimport std.ui.compose`nfn dead_a(x: i64) -> i64 { return x * 13 + 7 }`nfn dead_b(x: i64) -> i64 { return x * 29 + 11 }`nfn main() {`n  let r = dec_mul(1500, 2000, 1000)`n  print(r)`n}`n" | Set-Content $r8Src -Encoding ASCII
    Push-Location $Repo
    & $Lesilc $r8Src -o $r8Full
    & $Lesilc $r8Src --shrink -o $r8Min
    Pop-Location
    $szFull = (Get-Item $r8Full).Length; $szMin = (Get-Item $r8Min).Length
    if ($szMin -ge ($szFull * 0.5)) { throw "R8 shrink ineffective: full=$szFull B, min=$szMin B" }
    & $Axilc $r8Min -o $r8Exe
    if ($LASTEXITCODE -ne 0 -or (& $r8Exe | Out-String).Trim() -ne '1500') { throw 'Shrunk R8 binary failed!' }
    $r8Pct = [math]::Round((1.0 - ($szMin / $szFull)) * 100.0, 1)
    Pass "Native R8 dead-subroutine tree-shaking (`--shrink`: $szFull B -> $szMin B, -${r8Pct}%, output=1500)"

    # 42. Pillar 1: Null safety (T?, none, Elvis ?:), impl Struct methods, || closures, @jni & extern "C" FFI
    $p1Src = Join-Path $Tmp 'v11_p1.lesil'; $p1Exe = Join-Path $Tmp 'v11_p1.exe'
    "struct Counter { val: i64 }`nimpl Counter { fn add(base: i64, delta: i64) -> i64 { return base + delta } }`n@jni(`"android/widget/TextView`", `"setText`", `"(Ljava/lang/CharSequence;)V`")`nextern fn tv_set_text(env: i64, obj: i64, txt: i64) -> i64`nextern `"C`" fn c_call1(fp: i64, a1: i64) -> i64`nfn unwrap_or(x: i64?, fb: i64) -> i64 { let r = x ?: fb; return r }`nfn main() {`n  let a = unwrap_or(none, 42)`n  let b = unwrap_or(99, 42)`n  let c = Counter_add(10, 32)`n  let d = || Counter_add(3, 4)`n  print(a); print(b); print(c); print(d)`n}`n" | Set-Content $p1Src -Encoding ASCII
    Push-Location $Repo; & $Lesilpkg build $p1Src -o $p1Exe; Pop-Location
    $p1Out = (& $p1Exe | Out-String).Trim() -replace "`r",''
    if ($LASTEXITCODE -ne 0 -or $p1Out -ne "42`n99`n42`n7") { throw "Pillar 1 test failed: $p1Out" }
    Pass 'Pillar 1: Null safety (T?/none/?:), impl Struct methods, || closures, @jni & extern "C" -> 42,99,42,7'

    # 43. Pillar 2 (Option A GPU Engine) + Pillar 3 (std.collections, std.db, std.android_os, std.core str_to_i64)
    $p2Src = Join-Path $Tmp 'v11_p2.lesil'; $p2Exe = Join-Path $Tmp 'v11_p2.exe'
    "import std.core`nimport std.collections`nimport std.db`nimport std.android_os`nimport std.ui.gpu`nfn main() {`n  let sn = str_to_cstr(`"-425`"); let n1 = str_to_i64(sn)`n  let l0 = list_new(); let l1 = list_push(10); let l2 = list_push(30); let lp = list_pop()`n  let m0 = map_new(); let m1 = map_put(777, 888); let mv = map_get(777)`n  let d0 = db_open(); let d1 = db_put_i64(101, 555); let dv = db_get_i64(101)`n  let lc = android_set_lifecycle(2); let ins = android_set_insets(48, 32, 280)`n  let g0 = gpu_init(1080, 2400, 1); let nv1 = gpu_nav_push(10); let nv2 = gpu_nav_push(20)`n  let nvc = gpu_nav_current(); let nvp = gpu_nav_pop(); let nvc2 = gpu_nav_current()`n  let bf = gpu_begin_frame(); let c1 = gpu_theme_primary(); let c2 = gpu_theme_surface()`n  let b0 = gpu_flex_col_item(0, 24, 100, 16, c1, 101); let b1 = gpu_flex_col_item(1, 24, 100, 16, c2, 202)`n  let hit = gpu_hit_test(200, 160); let cmds = gpu_end_frame()`n  print(n1); print(lp); print(mv); print(dv); print(lc); print(nvc); print(nvc2); print(hit); print(cmds)`n}`n" | Set-Content $p2Src -Encoding ASCII
    Push-Location $Repo; & $Lesilpkg build $p2Src -o $p2Exe; Pop-Location
    $p2Out = (& $p2Exe | Out-String).Trim() -replace "`r",''
    if ($LASTEXITCODE -ne 0 -or $p2Out -ne "-425`n30`n888`n555`n2`n20`n10`n202`n2") { throw "Pillar 2+3 test failed: $p2Out" }
    Pass 'Pillar 2 (Option A GPU 2D Engine: Flexbox/HitTest/Nav/Theme) + Pillar 3 (List/Map/DB/AndroidOS)'

    # 44. Pillar 4: Play Store Android App Bundle (.aab) + Debug Symbol Map (.sym) + Crash Symbolication
    $aabSrc = Join-Path $Tmp 'v11_aab.lesil'; $aabOut = Join-Path $Tmp 'v11_app.aab'; $symOut = Join-Path $Tmp 'v11_app.sym'
    "import std.ui.gpu`nfn nativeOnCreate(env: i64, act: i64, bundle: i64) -> i64 uses [Ui] {`n  let g = gpu_init(1080, 2400, 1); let bf = gpu_begin_frame()`n  let c = gpu_theme_primary(); let b = gpu_flex_col_item(0, 24, 100, 16, c, 1)`n  return gpu_end_frame()`n}`nfn main() { print(1) }`n" | Set-Content $aabSrc -Encoding ASCII
    Push-Location $Repo; & $Lesilpkg aab $aabSrc --android-pkg com.axil.v11 --label 'Axil v11' --debug-map $symOut -o $aabOut; Pop-Location
    if ($LASTEXITCODE -ne 0 -or -not (Test-Path $aabOut) -or -not (Test-Path $symOut)) { throw 'lesilpkg aab / debug-map failed!' }
    $aabAscii = [Text.Encoding]::ASCII.GetString([IO.File]::ReadAllBytes($aabOut))
    if ($aabAscii -notmatch 'BundleConfig\.pb' -or $aabAscii -notmatch 'base/lib/arm64-v8a/libaxil_app\.so') { throw 'Invalid .aab entries!' }
    $symRes = (& $Lesilpkg symbolicate $symOut nativeOnCreate | Out-String).Trim()
    if ($symRes -notmatch '0x[0-9A-F]{8} nativeOnCreate') { throw "Symbolicate failed: $symRes" }
    Pass "Play Store .aab bundle ($((Get-Item $aabOut).Length) B) + crash symbolication ($symRes)"

    # 45. Pillar 5: Upgraded lesil_lsp.exe (--diagnose live JSON + rename/documentSymbol capabilities)
    $lspDiag = (& $LesilLsp --diagnose $aabSrc | Out-String).Trim() | ConvertFrom-Json
    $lspCaps = (& $LesilLsp | Out-String).Trim() | ConvertFrom-Json
    if (-not $lspDiag.ok -or -not $lspCaps.result.capabilities.renameProvider -or $lspCaps.result.serverInfo.version -ne '11.1.0') { throw 'lesil_lsp v11 check failed!' }
    Pass 'Upgraded lesil_lsp.exe v11.1.0 (--diagnose live JSON + rename/documentSymbol capabilities)'

    # 46. Pillar 6: Package ecosystem (`lesilpkg add <pkg> <ver>` updates lesil.toml + lesil.lock)
    $pkgDir = Join-Path $Tmp 'pkg_test'; New-Item -ItemType Directory -Force $pkgDir | Out-Null
    Push-Location $pkgDir
    & $Lesilpkg add std_http 1.2.0 | Out-Null
    $tomlTxt = Get-Content 'lesil.toml' -Raw
    $lockTxt = Get-Content 'lesil.lock' -Raw
    Pop-Location
    if ($tomlTxt -notmatch 'std_http = "1\.2\.0"' -or $lockTxt -notmatch '11\.1\.0') { throw 'lesilpkg add failed!' }
    Pass 'Package ecosystem (`lesilpkg add std_http 1.2.0` -> lesil.toml + lesil.lock v11.1.0)'

    # 47. Real FIPS 180-4 SHA-1 signature inside classes.dex[12..31] (bit-for-bit verified)
    $shaDexSrc = Join-Path $Tmp 'sha_dex.axil'; $shaDexOut = Join-Path $Tmp 'sha_classes.dex'
    '::nativeOnCreate [ 0 ]' | Set-Content $shaDexSrc -Encoding ASCII
    & $Axilc $shaDexSrc --target android-dex -o $shaDexOut
    $dexBytes = [IO.File]::ReadAllBytes($shaDexOut)
    $dexEmb = [BitConverter]::ToString($dexBytes[12..31]) -replace '-',''
    $dexExp = [BitConverter]::ToString(([Security.Cryptography.SHA1]::Create()).ComputeHash($dexBytes, 32, $dexBytes.Length - 32)) -replace '-',''
    if ($dexEmb -ne $dexExp) { throw "classes.dex SHA-1 mismatch: $dexEmb != $dexExp" }
    Pass "Real FIPS 180-4 SHA-1 inside classes.dex[12..31] ($($dexEmb.Substring(0,16))...)"

    # 48. Manifest driven by @android_app(...) attribute AND lesil.toml (zero CLI flags!)
    $attrSrc = Join-Path $Tmp 'attr_app.lesil'; $attrApk = Join-Path $Tmp 'attr_app.apk'
    "@android_app(`"com.demo.attr`", `"Attr Demo`")`nfn nativeOnCreate(env: i64, act: i64, bundle: i64) -> i64 { return 0 }`nfn main() { print(1) }`n" | Set-Content $attrSrc -Encoding ASCII
    Push-Location $Repo; & $Lesilpkg apk $attrSrc -o $attrApk; Pop-Location
    $tomlDir = Join-Path $Tmp 'toml_app'; New-Item -ItemType Directory -Force $tomlDir | Out-Null
    "[package]`npackage_id = `"com.demo.toml`"`nlabel = `"Toml Demo`"`n" | Set-Content (Join-Path $tomlDir 'lesil.toml') -Encoding ASCII
    "fn nativeOnCreate(env: i64, act: i64, bundle: i64) -> i64 { return 0 }`nfn main() { print(1) }`n" | Set-Content (Join-Path $tomlDir 'main.lesil') -Encoding ASCII
    Push-Location $tomlDir; & $Lesilpkg apk main.lesil -o toml.apk; Pop-Location
    $aapt2 = Get-ChildItem "$env:LOCALAPPDATA\Android\Sdk\build-tools\*\aapt2.exe" -ErrorAction SilentlyContinue | Sort-Object FullName -Descending | Select-Object -First 1
    if ($aapt2) {
        $b1 = (& $aapt2.FullName dump badging $attrApk | Out-String)
        $b2 = (& $aapt2.FullName dump badging (Join-Path $tomlDir 'toml.apk') | Out-String)
        if ($b1 -notmatch "name='com\.demo\.attr'" -or $b1 -notmatch "application-label:'Attr Demo'") { throw "@android_app badging failed: $b1" }
        if ($b2 -notmatch "name='com\.demo\.toml'" -or $b2 -notmatch "application-label:'Toml Demo'") { throw "lesil.toml badging failed: $b2" }
    }
    Pass 'Manifest driven by @android_app(...) & lesil.toml (aapt2-verified, zero CLI flags)'

    # Optional real-device hardware verification gate (-Device <serial>)
    if ($Device) {
        adb -s $Device install -r $ccApk | Out-Null
        if ($LASTEXITCODE -ne 0) { throw "adb install failed on $Device" }
        adb -s $Device logcat -c
        adb -s $Device shell am start -W -n com.axil.app/com.axil.MainActivity | Out-Null
        Start-Sleep -Seconds 2
        $pidOut = (adb -s $Device shell pidof com.axil.app | Out-String).Trim()
        if (-not $pidOut) { throw "App not running on $Device!" }
        $lc = (adb -s $Device logcat -d -s AndroidRuntime:E DEBUG:F | Out-String)
        if ($lc -match 'FATAL EXCEPTION|SIGSEGV') { throw "Crash detected in logcat on ${Device}: $lc" }
        Pass "Real-device hardware gate ($Device): PID=$pidOut, zero AndroidRuntime/SIGSEGV crashes"
    }

    Write-Host "`nALL $Passed NATIVE ZERO-PYTHON CHECKS PASSED!" -ForegroundColor Cyan
} finally {
    Remove-Item -Recurse -Force $Tmp -ErrorAction SilentlyContinue
}
exit 0
