<#
Builds dist-installer\MAX-Lite-007-sticka.exe, which makes a USB stick on any computer with Windows.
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

Invoke-Step 'Windows-delen' { powershell -NoProfile -ExecutionPolicy Bypass -File "$PSScriptRoot\paketera-windows.ps1" }

$work = Join-Path $out 'arbete'
if (Test-Path $work) { Remove-Item $work -Recurse -Force }
New-Item -ItemType Directory $work | Out-Null
Invoke-Step 'Packar' {
    & "$env:SystemRoot\System32\tar.exe" -a -cf "$work\paket.zip" -C "$root\dist-windows" windows Starta-Windows.cmd LAS-MIG.txt LICENSER.txt
}

# The same models, addresses and checksums as on the Jetson.
$values = @{}
foreach ($line in [IO.File]::ReadAllLines("$root\installation\gemensamt.sh")) {
    if ($line -match '^((MODEL|VISION|SEARCH)(_URL|_SHA|_BYTES)?)=(\S+)$') { $values[$Matches[1]] = $Matches[4] }
}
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

$version = [regex]::Match([IO.File]::ReadAllText("$root\backend\src\max_lite\__init__.py"), '__version__ = "([\d.]+)"').Groups[1].Value
[IO.File]::WriteAllText("$work\version.cs", @"
[assembly: System.Reflection.AssemblyTitle("MAX Lite 007 - skapa USB-sticka")]
[assembly: System.Reflection.AssemblyProduct("MAX Lite 007")]
[assembly: System.Reflection.AssemblyVersion("$version.0")]
[assembly: System.Reflection.AssemblyFileVersion("$version.0")]
"@)
$exe = Join-Path $out 'MAX-Lite-007-sticka.exe'
Invoke-Step 'Bygger' {
    & $compiler /nologo /codepage:65001 /target:winexe /platform:x64 /optimize+ /warnaserror+ "/out:$exe" `
        "/win32icon:$source\ikon.ico" "/win32manifest:$source\Skapa-sticka.manifest" `
        "/resource:$work\paket.zip,paket.zip" "/resource:$work\modeller.txt,modeller.txt" `
        /r:System.dll /r:System.Core.dll /r:System.Drawing.dll /r:System.Windows.Forms.dll /r:System.Management.dll `
        /r:System.IO.Compression.dll "$source\Skapa-sticka.cs" "$work\version.cs"
}
Remove-Item $work -Recurse -Force
$sum = (Get-FileHash $exe -Algorithm SHA256).Hash.ToLower()
Write-Host "Klart: dist-installer\MAX-Lite-007-sticka.exe $version ($([math]::Round((Get-Item $exe).Length / 1MB)) MB)"
Write-Host "SHA-256: $sum"
