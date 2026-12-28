<#
Builds dist\max-lite-uno-q.tar.gz, the file that is copied to the Arduino UNO Q.
The Python packages for ARM go in the file, so the board needs neither pip nor Node.
#>
$ErrorActionPreference = 'Stop'
$root = Split-Path $PSScriptRoot
$dist = Join-Path $root 'dist'
$package = Join-Path $dist 'max-lite-uno-q'

function Invoke-Step([string]$What, [scriptblock]$Command) {
    Write-Host "== $What"
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$What misslyckades (kod $LASTEXITCODE)." }
}

if (Test-Path $dist) { Remove-Item $dist -Recurse -Force }
New-Item -ItemType Directory "$package\bibliotek" | Out-Null

Push-Location "$root\frontend"
try {
    Invoke-Step 'Paket' { npm ci --no-audit --no-fund --loglevel error }
    Invoke-Step 'Gränssnittets test' { npm test --silent }
    Invoke-Step 'Gränssnitt' { npm run build --silent }
} finally { Pop-Location }

Push-Location "$root\backend"
try {
    Invoke-Step 'Backendens test' { uv run --quiet pytest -q -W ignore -n 4 }
    Invoke-Step 'Beroenden' { uv export -q --frozen --no-dev --no-emit-project -o "$dist\krav.txt" }
    Invoke-Step 'Python-paket för ARM' {
        uv pip install -q --python-platform aarch64-manylinux_2_39 --python-version 3.13 `
            --only-binary :all: --require-hashes --target "$package\bibliotek" -r "$dist\krav.txt"
    }
} finally { Pop-Location }

Copy-Item "$root\backend\src\max_lite" "$package\bibliotek" -Recurse
Get-ChildItem $package -Recurse -Directory -Filter '__pycache__' | Remove-Item -Recurse -Force
foreach ($file in 'installera.sh', 'uppdatera.sh', 'sandlada.sh', 'gemensamt.sh', 'variant.sh', 'max-lite.sh', 'ansikte.sh', 'LAS-MIG.txt') {
    Copy-Item "$root\installation\$file" $package
}
Copy-Item "$root\installation\ansikte" $package -Recurse
Invoke-Step 'Licenser' { uv run --quiet --project "$root\backend" python "$PSScriptRoot\licenser.py" $package "$dist\LICENSER.txt" }
Invoke-Step 'Packar' { & "$env:SystemRoot\System32\tar.exe" -czf "$dist\max-lite-uno-q.tar.gz" -C $dist 'max-lite-uno-q' }
$size = [math]::Round((Get-Item "$dist\max-lite-uno-q.tar.gz").Length / 1MB, 1)
Write-Host "Klart: dist\max-lite-uno-q.tar.gz ($size MB)"
