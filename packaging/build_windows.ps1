$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

$Python = Join-Path $Root ".venv\Scripts\python.exe"
if (-not (Test-Path $Python)) {
    $Python = "python"
}

& $Python -m pip install -r requirements.txt -r requirements-build.txt
& $Python packaging\make_icon.py
& $Python -m PyInstaller packaging\texter.spec --noconfirm

$Candidates = @(
    "${env:ProgramFiles(x86)}\Inno Setup 6\ISCC.exe",
    "$env:ProgramFiles\Inno Setup 6\ISCC.exe"
)
$Iscc = $Candidates | Where-Object { Test-Path $_ } | Select-Object -First 1
if (-not $Iscc) {
    throw "Установите Inno Setup 6, чтобы получить TEXTER-Studio-Pro-Setup-Windows-x64.exe. Папка приложения уже лежит в dist\Texter."
}

& $Iscc "packaging\windows\texter.iss"
Write-Host "Готово: dist\TEXTER-Studio-Pro-Setup-Windows-x64.exe"
