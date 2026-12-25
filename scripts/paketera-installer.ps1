<#
Builds dist-installer\MAX-Lite-sticka.exe, or MAX-Lite-007-sticka.exe on that branch. It makes a USB stick
for both Windows and Jetson, on any computer with Windows.
Uses the compiler that is part of Windows, so nothing has to be installed.
  powershell -ExecutionPolicy Bypass -File scripts\paketera-installer.ps1
#>
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$out = Join-Path $root 'dist-installer'
$source = Join-Path $root 'installation\windows'
$compiler = "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe"

function Invoke-Step([string]$What, [scriptblock]$Command) {
    Write-Host "== $What"
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$What misslyckades (kod $LASTEXITCODE)." }
}

Invoke-Step 'Jetson-delen' { powershell -NoProfile -ExecutionPolicy Bypass -File "$PSScriptRoot\paketera.ps1" }
Invoke-Step 'Windows-delen' { powershell -NoProfile -ExecutionPolicy Bypass -File "$PSScriptRoot\paketera-windows.ps1" }

$work = Join-Path $out 'arbete'
if (Test-Path $work) { Remove-Item $work -Recurse -Force }
New-Item -ItemType Directory $work | Out-Null
Copy-Item "$root\dist\max-lite" "$work\program" -Recurse
Copy-Item "$work\program\starta-jetson.sh" $work
Invoke-Step 'Packar' {
    & "$env:SystemRoot\System32\tar.exe" -a -cf "$work\paket.zip" -C "$root\dist-windows" windows Starta-Windows.cmd LAS-MIG.txt LICENSER.txt -C $work program starta-jetson.sh
}

# The same models, addresses and checksums as on the Jetson.
$values = @{}
foreach ($line in [IO.File]::ReadAllLines("$root\installation\variant.sh") + [IO.File]::ReadAllLines("$root\installation\gemensamt.sh")) {
    if ($line -match '^([A-Z_]+)="?([^"]+)"?$') { $values[$Matches[1]] = $Matches[2] }
}
$product, $folder = $values.NAME, $values.FOLDER
$models = foreach ($name in 'SEARCH', 'VISION', 'MODEL') {
    $file = $values[$name]
    $url = $values["${name}_URL"].Replace("`$$name", $file)
    $sha, $bytes = $values["${name}_SHA"], $values["${name}_BYTES"]
    if ($url -notmatch '^https://[^$]+\.gguf$' -or $sha -notmatch '^[0-9a-f]{64}$' -or $bytes -notmatch '^\d+$') {
        throw "Uppgifterna om $file i gemensamt.sh gick inte att läsa."
    }
    "$file|$url|$sha|$bytes"
}
[IO.File]::WriteAllLines("$work\modeller.txt", [string[]]$models)
# The engine for the Jetson: motor.txt must be about the image that the Jetson uses.
if ($values.IMAGE -notmatch '^ghcr\.io/(\S+)@sha256:([0-9a-f]{64})$') { throw 'IMAGE i gemensamt.sh gick inte att läsa.' }
$repository, $digest = $Matches[1], $Matches[2]
$engine = [IO.File]::ReadAllLines("$root\installation\motor.txt")
if (-not $engine[0].StartsWith("blob|$digest|")) { throw 'motor.txt hör till en annan motor. Kör scripts\lista-motor.mjs.' }
[IO.File]::WriteAllLines("$work\motor.txt", [string[]](@("bild|$($values.IMAGE)|$repository") + $engine))

$version = [regex]::Match([IO.File]::ReadAllText("$root\backend\src\max_lite\__init__.py"), '__version__ = "([\d.]+)"').Groups[1].Value
[IO.File]::WriteAllText("$work\version.cs", @"
[assembly: System.Reflection.AssemblyTitle("$product - skapa USB-sticka")]
[assembly: System.Reflection.AssemblyProduct("$product")]
[assembly: System.Reflection.AssemblyVersion("$version.0")]
[assembly: System.Reflection.AssemblyFileVersion("$version.0")]
static class Variant { public const string Name = "$product", Folder = "$folder"; }
"@)
$exe = Join-Path $out "$folder-sticka.exe"
Invoke-Step 'Bygger' {
    & $compiler /nologo /codepage:65001 /target:winexe /platform:x64 /optimize+ /warnaserror+ "/out:$exe" `
        "/win32icon:$source\ikon.ico" "/win32manifest:$source\Skapa-sticka.manifest" `
        "/resource:$work\paket.zip,paket.zip" "/resource:$work\modeller.txt,modeller.txt" "/resource:$work\motor.txt,motor.txt" `
        /r:System.dll /r:System.Core.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:System.Management.dll `
        /r:System.IO.Compression.dll "$source\Skapa-sticka.cs" "$work\version.cs"
}
Remove-Item $work -Recurse -Force
$sum = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
Write-Host "Klart: dist-installer\$folder-sticka.exe $version ($([math]::Round((Get-Item $exe).Length / 1MB)) MB)"
Write-Host "SHA-256: $sum"
