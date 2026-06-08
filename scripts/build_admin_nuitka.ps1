# Build Admin App — AI Subtitle Translator Admin (License Manager)
# Dùng --standalone để Inno Setup có thể bundle toàn bộ thư mục dist
Write-Host "Dang bien dich Admin Key Manager bang Nuitka..." -ForegroundColor Cyan

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

New-Item -ItemType Directory -Force -Path "dist" | Out-Null

$NuitkaArgs = @(
    '-m', 'nuitka',

    # Output
    '--standalone',
    "--output-dir=dist",
    "--output-filename=AISubtitleTranslatorAdmin.exe",

    # Compiler — dung Zig (tu dong tai, khong can Visual Studio)
    '--zig',

    # Windows
    '--windows-console-mode=disable',

    # Metadata
    '--product-name=AI Subtitle Translator Admin',
    '--product-version=1.0.0',
    '--file-description=AI Subtitle Translator License Manager',
    '--copyright=AI Subtitle Translator',

    # Icon (bỏ comment nếu có file icon)
    # "--windows-icon-from-ico=assets\icon_admin.ico",

    # Plugins
    '--enable-plugin=pyqt6',

    # Packages
    '--include-package=ai_subtitle_translator',
    '--include-package=ui',
    '--include-package=license_manager',

    # Entry point
    'main_admin.py'
)

python @NuitkaArgs

if ($LASTEXITCODE -ne 0) {
    Write-Host "Nuitka build that bai! Ma loi: $LASTEXITCODE" -ForegroundColor Red
    exit $LASTEXITCODE
}

Write-Host ""
Write-Host "Hoan tat! Thu muc output: dist\main_admin.dist\" -ForegroundColor Green
Write-Host "EXE chinh: dist\main_admin.dist\AISubtitleTranslatorAdmin.exe" -ForegroundColor Green
Write-Host ""
Write-Host "Buoc tiep theo: iscc installer\AISubtitleTranslatorAdmin.iss" -ForegroundColor Yellow