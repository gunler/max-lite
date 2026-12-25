<#
Builds dist-windows, the part of the USB stick that runs on Windows, and puts it on a stick
that was made on the Jetson with "max-lite sticka". Never formats, and never touches data.
    powershell -ExecutionPolicy Bypass -File scripts\paketera-windows.ps1 [-Sticka F:]
#>
param([string]$Sticka = '')
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$cache = Join-Path $root 'hamtat'
$out = Join-Path $root 'dist-windows'
$new = Join-Path $out 'windows'

# Exactly what was tested. Downloaded once.
$files = @(
    @{ Name = 'llama-b13643-bin-win-vulkan-x64.zip'; Folder = 'llama'
       Url = 'https://github.com/ggml-org/llama.cpp/releases/download/b13643/llama-b13643-bin-win-vulkan-x64.zip'
       Sha = 'e7748b63021cde260fcc03f2b7b3780b456f83924c7796f9d0b6e74a56a876db' },
    @{ Name = 'python-3.12.10-embed-amd64.zip'; Folder = 'python'
       Url = 'https://www.python.org/ftp/python/3.12.10/python-3.12.10-embed-amd64.zip'
       Sha = '4acbed6dd1c744b0376e3b1cf57ce906f9dc9e95e68824584c8099a63025a3c3' }
)
function Invoke-Step([string]$What, [scriptblock]$Command) {
    Write-Host "== $What"
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$What misslyckades (kod $LASTEXITCODE)." }
}

# The same names and models as on the Jetson.
$values = @{}
foreach ($line in [IO.File]::ReadAllLines("$root\installation\variant.sh") + [IO.File]::ReadAllLines("$root\installation\gemensamt.sh")) {
    if ($line -match '^([A-Z_]+)="?([^"$]+)"?$') { $values[$Matches[1]] = $Matches[2] }
}

if ($Sticka) {
    $stick = Join-Path ($Sticka.TrimEnd('\') + '\') $values.FOLDER
    if (-not (Test-Path "$stick\modeller")) { throw "Hittar inte $stick\modeller. Gör stickan på din Jetson först: max-lite sticka" }
}

Write-Host '== Hämtade filer'
foreach ($file in $files) {
    $path = Join-Path (Join-Path $cache $file.Folder) $file.Name
    if (-not (Test-Path $path)) {
        New-Item -ItemType Directory -Force (Split-Path $path) | Out-Null
        & "$env:SystemRoot\System32\curl.exe" -fL --retry 3 -o $path $file.Url
        if ($LASTEXITCODE -ne 0) { throw "Kunde inte hämta $($file.Name)." }
    }
    if ((Get-FileHash $path -Algorithm SHA256).Hash -ne $file.Sha) { throw "$path har fel kontrollsumma." }
    $file.Path = $path
}

if (Test-Path $out) { Remove-Item $out -Recurse -Force }
New-Item -ItemType Directory "$new\motor", "$new\python", "$new\bibliotek" | Out-Null

Write-Host '== Motorn och Python'
$all = Join-Path $out 'allt'
Expand-Archive $files[0].Path $all
Copy-Item "$all\llama-server.exe", "$all\*.dll", "$all\LICENSE*" "$new\motor"
# Not used: other programs, and work shared between computers.
Get-ChildItem "$new\motor" -Filter '*-impl.dll' | Where-Object Name -ne 'llama-server-impl.dll' | Remove-Item
Remove-Item "$new\motor\ggml-rpc.dll"
Remove-Item $all -Recurse -Force
Expand-Archive $files[1].Path "$new\python"
# The engine needs Microsoft's C++ library, which a new computer may lack. Python brings the
# rest. Microsoft lets those with a licensed Visual Studio (Community is free) spread the file
# from its Redist folder. Its terms do not mention the copy in Windows, used without one.
$cpp = "$env:SystemRoot\System32\msvcp140.dll"
$vswhere = "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe"
$studio = 'Community', 'Professional', 'Enterprise' | ForEach-Object { "Microsoft.VisualStudio.Product.$_" }
$found = if (Test-Path $vswhere) {
    & $vswhere -products $studio -property installationPath |
        ForEach-Object { Get-Item "$_\VC\Redist\MSVC\*\x64\Microsoft.VC*.CRT\msvcp140.dll" -ErrorAction SilentlyContinue } |
        Sort-Object { [version]$_.VersionInfo.FileVersionRaw } | Select-Object -Last 1
}
if ($found) { $cpp = $found.FullName }
else { Write-Warning 'Visual Studio saknas. msvcp140.dll tas från Windows, vilket Microsofts villkor inte nämner.' }
if ((Get-AuthenticodeSignature $cpp).Status -ne 'Valid') { throw "$cpp har ingen giltig signatur." }
Copy-Item $cpp, "$new\python\vcruntime140.dll", "$new\python\vcruntime140_1.dll" "$new\motor"
[IO.File]::WriteAllText("$new\python\python312._pth", "python312.zip`n.`n..\bibliotek`n")

Push-Location "$root\frontend"
try {
    if (-not (Test-Path node_modules)) { Invoke-Step 'Paket' { npm ci --no-audit --no-fund --loglevel error } }
    Invoke-Step 'Gränssnitt' { npm run build --silent }
} finally { Pop-Location }
Push-Location "$root\backend"
try {
    Invoke-Step 'Beroenden' { uv export -q --frozen --no-dev --no-emit-project -o "$out\krav.txt" }
    Invoke-Step 'Python-paket för Windows' {
        uv pip install -q --python-platform x86_64-pc-windows-msvc --python-version 3.12 `
            --only-binary :all: --require-hashes --target "$new\bibliotek" -r "$out\krav.txt"
    }
} finally { Pop-Location }
Copy-Item "$root\backend\src\max_lite" "$new\bibliotek" -Recurse
Get-ChildItem $new -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force

$json = @{ chat = $values.MODEL; vision = $values.VISION; search = $values.SEARCH } | ConvertTo-Json
[IO.File]::WriteAllText("$new\modeller.json", $json)
$ports = [int]$values.WINDOWS_PORT, [int]$values.WINDOWS_MODEL_PORT, [int]$values.WINDOWS_SEARCH_PORT
$json = @{ name = $values.NAME; id = $values.ID; ports = $ports } | ConvertTo-Json
[IO.File]::WriteAllText("$new\variant.json", $json)
Copy-Item "$root\installation\windows\starta.py" $new
Copy-Item "$root\installation\windows\Starta-Windows.cmd", "$root\installation\LAS-MIG.txt" $out
Invoke-Step 'Licenser' { & "$new\python\python.exe" "$PSScriptRoot\licenser.py" $new "$out\LICENSER.txt" }
Invoke-Step 'Provar' { & "$new\python\python.exe" -c 'import max_lite.app; print(max_lite.app.__version__)' }
Get-ChildItem $new -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
$size = [math]::Round((Get-ChildItem $new -Recurse -File | Measure-Object Length -Sum).Sum / 1MB)
Write-Host "Klart: dist-windows ($size MB)"

if ($Sticka) {
    Write-Host "== Kopierar till $stick"
    # Copied beside the old one first, so a stick pulled out too early still has a whole one.
    if (Test-Path "$stick\windows.ny") { Remove-Item "$stick\windows.ny" -Recurse -Force }
    Copy-Item $new "$stick\windows.ny" -Recurse
    if (Test-Path "$stick\windows") { Remove-Item "$stick\windows" -Recurse -Force }
    Rename-Item "$stick\windows.ny" 'windows'
    Copy-Item "$out\Starta-Windows.cmd", "$out\LAS-MIG.txt", "$out\LICENSER.txt" $stick
    Write-Host "Klart. Starta med $stick\Starta-Windows.cmd"
}
