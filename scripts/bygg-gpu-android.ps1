<#
Builds the parts of llama.cpp that use the graphics chip of an Android phone: Vulkan for Exynos,
OpenCL for Snapdragon. The ready package for Android has neither. They are loaded by that package,
so they must come from the same version. Called by paketera-android.ps1, and only needed once.
Also needs Visual Studio Build Tools with C++ and CMake.
#>
param([string]$Verktyg = 'D:\android-verktyg', [switch]$Emulator)
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$fetched = "$Verktyg\hamtat"
$ndk = "$Verktyg\sdk\ndk\29.0.14206865"
$abi = if ($Emulator) { 'x86_64' } else { 'arm64-v8a' }
$out = "$fetched\gpu-$abi"
$build = "$fetched\gpu-bygge-$abi"
$source = "$fetched\gpu-kallor"
$github = 'https://github.com'

$archives = @(
    @{ Name = 'llama-src.tar.gz'; Folder = 'llama'; Url = "$github/ggml-org/llama.cpp/archive/refs/tags/b13643.tar.gz"
        Sha = 'e4faf92ace62d10bd71812825d5737dfdc1097e8299d5ea9ac5f19b16f0b4a2f' }
    @{ Name = 'vulkan-headers.tar.gz'; Folder = 'vulkan'; Url = "$github/KhronosGroup/Vulkan-Headers/archive/refs/tags/vulkan-sdk-1.4.370.0.tar.gz"
        Sha = 'e5c30210ffe513138552c12f5e3cc98224c9982df6ed93a4b7c76e7a8524ac1e' }
    @{ Name = 'spirv-headers.tar.gz'; Folder = 'spirv'; Url = "$github/KhronosGroup/SPIRV-Headers/archive/refs/tags/vulkan-sdk-1.4.370.0.tar.gz"
        Sha = '81774784df75dbb93a5eb0561e66e90f656bf412f5ddd232cce7360e13fe0263' }
    @{ Name = 'opencl-headers.tar.gz'; Folder = 'opencl'; Url = "$github/KhronosGroup/OpenCL-Headers/archive/refs/tags/v2026.05.29.tar.gz"
        Sha = 'd9e6c48357de5002da11ce45de600e0c3ffe6ab4f628a3b9fe2b38603161658a' }
    @{ Name = 'opencl-loader.tar.gz'; Folder = 'opencl-loader'; Url = "$github/KhronosGroup/OpenCL-ICD-Loader/archive/refs/tags/v2026.05.29.tar.gz"
        Sha = '48fd0c5181db7cd046f4f731d5955694892e10998d49d09ee0d997e7e04fd939' }
)

function Invoke-Step([string]$What, [scriptblock]$Command) {
    Write-Host "== $What"
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$What misslyckades (kod $LASTEXITCODE)." }
}

foreach ($archive in $archives) {
    $path = "$fetched\$($archive.Name)"
    if (-not (Test-Path $path)) { Invoke-WebRequest $archive.Url -OutFile $path -UseBasicParsing }
    if ((Get-FileHash $path).Hash -ne $archive.Sha) { Remove-Item $path; throw "$($archive.Name) har fel kontrollsumma." }
    $folder = "$source\$($archive.Folder)"
    if (Test-Path $folder) { continue }
    New-Item -ItemType Directory "$folder.del" -Force | Out-Null
    Invoke-Step "Packar upp $($archive.Name)" { & "$env:SystemRoot\System32\tar.exe" -xf $path -C "$folder.del" --strip-components=1 }
    Rename-Item "$folder.del" $archive.Folder
}

# The shaders are made by a program that runs here, so the compiler for Windows is needed too.
$studio = & "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * `
    -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
if (-not $studio) { throw 'Saknas: Visual Studio Build Tools med C++.' }
cmd /c "`"$studio\VC\Auxiliary\Build\vcvars64.bat`" >nul && set" | ForEach-Object {
    if ($_ -match '^([^=]+)=(.*)$') { Set-Item "env:$($Matches[1])" $Matches[2] }
}
$tools = "$studio\Common7\IDE\CommonExtensions\Microsoft\CMake"
$env:Path = "$tools\Ninja;$env:Path"
$cmake = "$tools\CMake\bin\cmake.exe"
$system = "$ndk\toolchains\llvm\prebuilt\windows-x86_64\sysroot\usr\lib"
$triple = if ($Emulator) { 'x86_64-linux-android' } else { 'aarch64-linux-android' }
$python = uv python find 3.12
$common = @('-G', 'Ninja', "-DCMAKE_TOOLCHAIN_FILE=$ndk\build\cmake\android.toolchain.cmake", "-DANDROID_ABI=$abi",
    '-DANDROID_PLATFORM=android-30', '-DCMAKE_BUILD_TYPE=Release')

# Only to link against. The phone has its own.
Invoke-Step 'OpenCL' {
    & $cmake -S "$source\opencl-loader" -B "$build\opencl" @common "-DOPENCL_ICD_LOADER_HEADERS_DIR=$source\opencl" -DBUILD_TESTING=OFF
}
Invoke-Step 'Bygger OpenCL' { & $cmake --build "$build\opencl" --target OpenCL }

Invoke-Step 'llama.cpp' {
    & $cmake -S "$source\llama" -B "$build\llama" @common -DBUILD_SHARED_LIBS=ON -DGGML_BACKEND_DL=ON -DGGML_NATIVE=OFF `
        -DGGML_OPENMP=OFF -DLLAMA_OPENSSL=OFF -DLLAMA_BUILD_TESTS=OFF -DLLAMA_BUILD_EXAMPLES=OFF -DLLAMA_BUILD_UI=OFF `
        -DGGML_VULKAN=ON "-DVulkan_INCLUDE_DIR=$source\vulkan\include" "-DVulkan_LIBRARY=$system\$triple\30\libvulkan.so" `
        "-DVulkan_GLSLC_EXECUTABLE=$ndk\shader-tools\windows-x86_64\glslc.exe" "-DCMAKE_CXX_FLAGS=-I$($source.Replace('\', '/'))/spirv/include" `
        -DGGML_OPENCL=ON -DGGML_OPENCL_EMBED_KERNELS=ON -DGGML_OPENCL_USE_ADRENO_KERNELS=ON -DGGML_OPENCL_ADRENO_BIN_KERNELS_FETCH=OFF `
        "-DOpenCL_INCLUDE_DIR=$source\opencl" "-DOpenCL_LIBRARY=$build\opencl\libOpenCL.so" "-DPython3_EXECUTABLE=$python"
}
Invoke-Step 'Bygger GPU-delarna' { & $cmake --build "$build\llama" --target ggml-vulkan ggml-opencl -j 6 }

New-Item -ItemType Directory $out -Force | Out-Null
Copy-Item "$build\llama\bin\libggml-vulkan.so", "$build\llama\bin\libggml-opencl.so" $out
Write-Host "Klart: $out"
