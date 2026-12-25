<#
Builds dist-android\MAX-Lite.apk (or MAX-Lite-007.apk), the app that runs everything on an Android phone.
Needs Node, uv, JDK 17 or later, Rust with the Android targets, and a folder with the Android SDK,
the NDK and Gradle (see README). What is downloaded here is locked with checksums.
-Emulator builds for the emulator on a PC instead. llama.cpp and pypdfium2 have no such build, so
their files must already be in <verktyg>\motor-x86_64 and <verktyg>\hamtat\hjul-x86_64.
#>
param([string]$Verktyg = 'D:\android-verktyg', [switch]$Emulator)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$root = Split-Path $PSScriptRoot
$made = "$root\android\app\bygge"
$fetched = "$Verktyg\hamtat"
$dist = "$root\dist-android"
$ndk = "$Verktyg\sdk\ndk\29.0.14206865\toolchains\llvm\prebuilt\windows-x86_64\bin"
$gradle = "$Verktyg\gradle-9.9.4\bin\gradle.bat"

if ($Emulator) { $abi = 'x86_64'; $triple = 'x86_64-linux-android' }
else { $abi = 'arm64-v8a'; $triple = 'aarch64-linux-android' }

# The same llama.cpp as on the stick for Windows.
$engine = @{ Name = 'llama-b13643-bin-android-arm64.tar.gz'
    Url = 'https://github.com/ggml-org/llama.cpp/releases/download/b13643/llama-b13643-bin-android-arm64.tar.gz'
    Sha = '4044209ab6e83a25e8d7ecda79b590321cd9440962bb85c703376b61b0c1290f' }
# pydantic-core has no ready package for Android, so it is built here, against the app's own Python.
$core = @{ Name = 'pydantic_core-2.50.5.tar.gz'
    Url = 'https://files.pythonhosted.org/packages/fb/63/0ceb815a7762576027ce388544c573d440574f95afb1302a2496b96db548/pydantic_core-2.50.5.tar.gz'
    Sha = '1e740886083ff95530d694e6a3f09ed914bcf92a496d16acd307c6c3484fc36d' }
$python = @{ 'arm64-v8a' = 'bcc3cb4edcff25c8c3103cf45ea35b66ef0a728bb2b3e7731d3c045093ff6d39'
    'x86_64' = '83a977b2b4b1bdb9c8a5a65571bf0ff865777ec8cfcc593de6696a6aaf859a60' }
$headers = @{ Name = "target-3.12.15-0-$abi.zip"
    Url = "https://repo.maven.apache.org/maven2/com/chaquo/python/target/3.12.15-0/target-3.12.15-0-$abi.zip"
    Sha = $python[$abi] }

function Invoke-Step([string]$What, [scriptblock]$Command) {
    Write-Host "== $What"
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$What misslyckades (kod $LASTEXITCODE)." }
}

function Get-Locked($File) {
    $path = Join-Path $fetched $File.Name
    if (-not (Test-Path $path)) { Invoke-WebRequest $File.Url -OutFile $path -UseBasicParsing }
    if ((Get-FileHash $path).Hash -ne $File.Sha) {
        Remove-Item $path
        throw "$($File.Name) har fel kontrollsumma."
    }
    $path
}

function Expand-Locked($File, [string]$Folder) {
    $path = Get-Locked $File
    if (Test-Path $Folder) { Remove-Item $Folder -Recurse -Force }
    New-Item -ItemType Directory $Folder | Out-Null
    Invoke-Step "Packar upp $($File.Name)" { & "$env:SystemRoot\System32\tar.exe" -xf $path -C $Folder }
}

foreach ($needed in $gradle, $ndk) { if (-not (Test-Path $needed)) { throw "Saknas: $needed. Se README." } }
New-Item -ItemType Directory $fetched, $dist -Force | Out-Null
if (Test-Path $made) { Remove-Item $made -Recurse -Force }
New-Item -ItemType Directory "$made\motor\$abi", "$made\hjul", "$made\python" | Out-Null

Push-Location "$root\frontend"
try {
    Invoke-Step 'Paket' { npm ci --no-audit --no-fund --loglevel error }
    Invoke-Step 'Gränssnittets test' { npm test --silent }
    Invoke-Step 'Gränssnitt' { npm run build --silent }
} finally { Pop-Location }

Push-Location "$root\backend"
try {
    Invoke-Step 'Backendens test' { uv run --quiet pytest -q -W ignore -n 4 }
    Invoke-Step 'Beroenden' { uv export -q --frozen --no-dev --no-emit-project --no-hashes --no-annotate --no-header -o "$made\allt.txt" }
} finally { Pop-Location }
# The same versions as on the Jetson, but Pillow only has 11.0.0 for Android. The rest is for the
# password on the stick, which the app does not have.
$packages = Get-Content "$made\allt.txt" |
    Where-Object { $_ -notmatch '^(cffi|cryptography|pycparser|sqlcipher3)==' } |
    ForEach-Object { $_ -replace '^pillow==.*', 'pillow==11.0.0' }
if (($packages -match '^pydantic-core==') -ne 'pydantic-core==2.50.5') { throw 'pydantic-core har en ny version. Ändra den här också.' }
$packages | Set-Content "$made\krav.txt" -Encoding ascii

Copy-Item "$root\backend\src\max_lite" "$made\python" -Recurse
Get-ChildItem "$made\python" -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

# Android only unpacks files that are called lib*.so, so the program gets such a name.
if ($Emulator) { $from = "$Verktyg\motor-x86_64" }
else { Expand-Locked $engine "$fetched\motor"; $from = "$fetched\motor\llama-b13643" }
$libraries = 'libggml.so', 'libggml-base.so', 'libggml-cpu*.so', 'libllama.so', 'libllama-common.so', 'libllama-server-impl.so', 'libmtmd.so'
foreach ($name in $libraries) { Copy-Item "$from\$name" "$made\motor\$abi" }
Copy-Item "$from\llama-server" "$made\motor\$abi\libllama-server.so"

# The parts for the graphics chip are built here, once.
if (-not (Test-Path "$fetched\gpu-$abi\libggml-opencl.so")) {
    & "$PSScriptRoot\bygg-gpu-android.ps1" -Verktyg $Verktyg -Emulator:$Emulator
}
Copy-Item "$fetched\gpu-$abi\*.so" "$made\motor\$abi"

$wheels = "$fetched\hjul-$abi"
if (-not (Test-Path "$wheels\pydantic_core-2.50.5-*.whl")) {
    Expand-Locked $headers "$fetched\python-$abi"
    Expand-Locked $core "$fetched\pydantic-core"
    $linker = 'CARGO_TARGET_{0}_LINKER' -f $triple.ToUpper().Replace('-', '_')
    Set-Item "env:$linker" "$ndk\${triple}30-clang.cmd"
    # Describes the Python in the app, which cannot be run here to answer for itself.
    $env:PYO3_CONFIG_FILE = "$fetched\pydantic-core\pyo3.txt"
    @('implementation=CPython', 'version=3.12', 'shared=true', 'abi3=false', 'lib_name=python3.12',
        "lib_dir=$fetched\python-$abi\jniLibs\$abi", 'pointer_width=64', 'build_flags=',
        'suppress_build_script_link_lines=false') | Set-Content $env:PYO3_CONFIG_FILE -Encoding ascii
    $env:ANDROID_API_LEVEL = '24'
    Push-Location "$fetched\pydantic-core\pydantic_core-2.50.5"
    try {
        Invoke-Step 'Bygger pydantic-core' {
            uvx 'maturin==1.16.0' build --release --locked --target $triple -i python3.12 --out "$fetched\pydantic-core\hjul"
        }
        # maturin gives the module a name that the Python in the app does not look for.
        Invoke-Step 'Packar om pydantic-core' {
            uvx 'wheel==0.45.1' unpack (Get-Item "$fetched\pydantic-core\hjul\*.whl").FullName --dest "$fetched\pydantic-core\om"
        }
        Get-Item "$fetched\pydantic-core\om\*\pydantic_core\_pydantic_core.*.so" | Rename-Item -NewName '_pydantic_core.so'
        New-Item -ItemType Directory $wheels -Force | Out-Null
        Invoke-Step 'Packar ihop' { uvx 'wheel==0.45.1' pack (Get-Item "$fetched\pydantic-core\om\*").FullName --dest-dir $wheels }
    } finally {
        Pop-Location
        Remove-Item "env:$linker", env:PYO3_CONFIG_FILE, env:ANDROID_API_LEVEL
    }
}
Copy-Item "$wheels\*.whl" "$made\hjul"

$env:ANDROID_HOME = "$Verktyg\sdk"
$buildPython = (uv python find 3.12).Replace('\', '/')
$extra = @(if ($Emulator) { '-Pemulator' })
Invoke-Step 'Appen' { & $gradle -p "$root\android" --no-daemon --console=plain -q "-PbuildPython=$buildPython" @extra assembleRelease }
$variant = Get-Content "$root\installation\variant.sh" | Where-Object { $_ -match '^FOLDER=(\S+)$' } | ForEach-Object { $Matches[1] }
if (-not $variant) { throw 'FOLDER saknas i installation\variant.sh.' }
$name = if ($Emulator) { "$variant-emulator.apk" } else { "$variant.apk" }
Copy-Item "$root\android\app\build\outputs\apk\release\app-release.apk" "$dist\$name" -Force
Write-Host "Klart: dist-android\$name ($([math]::Round((Get-Item "$dist\$name").Length / 1MB, 1)) MB)"
