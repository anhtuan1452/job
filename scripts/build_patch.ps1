# Build Update Patch - Chỉ lấy các file thực thi đã thay đổi
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

Write-Host "1. Dang build lai code bang Nuitka (co su dung cache)..." -ForegroundColor Cyan
& ".\scripts\build_user_nuitka.ps1"

if ($LASTEXITCODE -ne 0) {
    Write-Host "Build that bai, dung tao patch!" -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host "2. Dang tao file Patch Update..." -ForegroundColor Cyan
$PatchDir = "dist\patch_temp"
$PatchZip = "dist\AISubtitleTranslator_UpdatePatch.zip"

if (Test-Path $PatchDir) { Remove-Item -Recurse -Force $PatchDir }
if (Test-Path $PatchZip) { Remove-Item -Force $PatchZip }
New-Item -ItemType Directory -Force -Path $PatchDir | Out-Null

# Chỉ copy file EXE (chứa code đã biên dịch) và public_key
Copy-Item "dist\main.dist\AISubtitleTranslator.exe" $PatchDir\
New-Item -ItemType Directory -Force -Path "$PatchDir\license_manager" | Out-Null
Copy-Item "dist\main.dist\license_manager\public_key.pem" "$PatchDir\license_manager\"

# Nén thành file zip
Compress-Archive -Path "$PatchDir\*" -DestinationPath $PatchZip -CompressionLevel Optimal

# Dọn dẹp
Remove-Item -Recurse -Force $PatchDir

Write-Host ""
Write-Host "=========================================" -ForegroundColor Green
Write-Host "TAO PATCH THANH CONG!" -ForegroundColor Green
Write-Host "File cap nhat: $PatchZip" -ForegroundColor Yellow
Write-Host "=========================================" -ForegroundColor Green
Write-Host "Huong dan cho khach: 'Giai nen file zip nay de de len thu muc cai dat cua app de cap nhat.'"
