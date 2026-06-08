# Setup venv moi voi Python 3.13.5
# Chay sau khi pyenv install 3.13.5 hoan tat

$env:PYENV = "$env:USERPROFILE\.pyenv\pyenv-win"
$env:PYENV_ROOT = "$env:USERPROFILE\.pyenv\pyenv-win"
$env:PYENV_HOME = "$env:USERPROFILE\.pyenv\pyenv-win"
$env:PATH = "$env:PYENV\bin;$env:PYENV\shims;$env:PATH"

$ErrorActionPreference = 'Stop'

Write-Host "=== Kiem tra Python 3.13.5 ===" -ForegroundColor Cyan
pyenv versions

$Python313 = "$env:USERPROFILE\.pyenv\pyenv-win\versions\3.13.5\python.exe"
if (-not (Test-Path $Python313)) {
    Write-Host "Khong tim thay Python 3.13.5 tai: $Python313" -ForegroundColor Red
    Write-Host "Chay: pyenv install 3.13.5 truoc" -ForegroundColor Yellow
    exit 1
}

Write-Host "Tim thay: $Python313" -ForegroundColor Green
& $Python313 --version

Write-Host ""
Write-Host "=== Xoa venv cu ===" -ForegroundColor Cyan
if (Test-Path ".venv") {
    Remove-Item -Recurse -Force ".venv"
    Write-Host "Da xoa .venv cu" -ForegroundColor Yellow
}

Write-Host ""
Write-Host "=== Tao venv moi voi Python 3.13.5 ===" -ForegroundColor Cyan
& $Python313 -m venv .venv
Write-Host "Tao .venv hoan tat" -ForegroundColor Green

Write-Host ""
Write-Host "=== Cai dat requirements ===" -ForegroundColor Cyan
& ".venv\Scripts\python.exe" -m pip install --upgrade pip
& ".venv\Scripts\pip.exe" install -r requirements.txt

Write-Host ""
Write-Host "=== Kiem tra Nuitka ===" -ForegroundColor Cyan
& ".venv\Scripts\python.exe" -m nuitka --version

Write-Host ""
Write-Host "HOAN TAT! Gio co the chay build:" -ForegroundColor Green
Write-Host "  .\.venv\Scripts\activate" -ForegroundColor Yellow
Write-Host "  .\scripts\build_user_nuitka.ps1" -ForegroundColor Yellow
