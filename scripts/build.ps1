$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$buildRoot = Join-Path $root "build"
$venv = Join-Path $buildRoot "venv"
$temp = Join-Path $buildRoot "tmp"
$dist = Join-Path $root "dist"

New-Item -ItemType Directory -Path $buildRoot, $temp, $dist -Force | Out-Null
$env:TEMP = $temp
$env:TMP = $temp
$env:PIP_CACHE_DIR = Join-Path $buildRoot "pip-cache"
$env:PYTHONDONTWRITEBYTECODE = "1"
$env:PYINSTALLER_CONFIG_DIR = Join-Path $buildRoot "pyinstaller-config"

if (-not (Test-Path -LiteralPath (Join-Path $venv "Scripts\python.exe"))) {
    python -m venv $venv
    if ($LASTEXITCODE -ne 0) { throw "Could not create the build virtual environment." }
}

$python = Join-Path $venv "Scripts\python.exe"
& $python -m pip install --disable-pip-version-check pyinstaller
if ($LASTEXITCODE -ne 0) { throw "Could not install PyInstaller in the build environment." }

Push-Location $root
try {
    & $python -m PyInstaller --noconfirm --clean --onefile --name portdoc --distpath $dist --workpath (Join-Path $buildRoot "pyinstaller-work") --specpath $buildRoot --paths src src/portdoc_exe.py
    if ($LASTEXITCODE -ne 0) { throw "PyInstaller failed." }
} finally {
    Pop-Location
}

$program = Join-Path $dist "portdoc.exe"
if (-not (Test-Path -LiteralPath $program)) { throw "The expected portdoc.exe was not produced." }

$stage = Join-Path $buildRoot "release\portdoc-windows-x64"
if (Test-Path -LiteralPath $stage) {
    $resolved = [System.IO.Path]::GetFullPath($stage)
    if (-not $resolved.StartsWith([System.IO.Path]::GetFullPath($buildRoot) + [System.IO.Path]::DirectorySeparatorChar)) {
        throw "Refusing to clean a directory outside the build folder."
    }
    Remove-Item -LiteralPath $stage -Recurse -Force
}
New-Item -ItemType Directory -Path $stage -Force | Out-Null
Copy-Item -LiteralPath $program -Destination $stage
Copy-Item -LiteralPath (Join-Path $root "README.md"), (Join-Path $root "LICENSE") -Destination $stage
Compress-Archive -Path (Join-Path $stage "*") -DestinationPath (Join-Path $dist "portdoc-windows-x64.zip") -Force
Get-FileHash -LiteralPath $program, (Join-Path $dist "portdoc-windows-x64.zip") -Algorithm SHA256 | Format-List
