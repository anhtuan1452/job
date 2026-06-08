# Build User App — AI Subtitle Translator
# Dùng --standalone để Inno Setup có thể bundle toàn bộ thư mục dist

[CmdletBinding()]
param (
    [switch]$DevMode
)

Write-Host "Dang bien dich AI Subtitle Translator bang Nuitka..." -ForegroundColor Cyan

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
Set-Location $Root

# Dùng thư mục output ngắn để tránh Windows long-path limit (MAX_PATH=260)
# Nuitka tạo nhiều file .c trung gian có path rất dài
$BuildDir = "C:\nb"
$FinalDist = Join-Path $Root "dist"
New-Item -ItemType Directory -Force -Path $BuildDir | Out-Null
New-Item -ItemType Directory -Force -Path $FinalDist | Out-Null

$NuitkaArgs = @(
    '-m', 'nuitka',

    # Output — dùng path ngắn tránh long-path error
    "--output-dir=$BuildDir",
    "--output-filename=AISubtitleTranslator.exe",

    # Compiler — dùng Zig (tự động tải, không cần Visual Studio)
    '--zig',

    # Thường nên để nhiều cores, nhưng nếu lỗi __constants.h thì giữ --jobs=1
    # '--jobs=4',


    # Windows
    '--windows-console-mode=disable',

    # Metadata
    '--product-name=AI Subtitle Translator',
    '--product-version=1.0.0',
    '--file-description=AI Subtitle Translator',
    '--copyright=AI Subtitle Translator',

    # Icon (bỏ comment nếu có file icon)
    # "--windows-icon-from-ico=assets\icon.ico",

    # Plugins
    '--enable-plugin=pyqt6',

    # Packages cần include để tránh import error sau build
    '--include-package=ai_subtitle_translator',
    '--include-package=ui',
    '--include-package=video',
    '--include-package=ocr',
    '--include-package=subtitle',
    '--include-package=translator',
    '--include-package=ffmpeg',
    '--include-package=database',
    '--include-package=license_manager',
    '--include-package=workers',

    # Embed public key vào EXE — QUAN TRỌNG cho offline license verify
    "--include-data-files=license_manager\public_key.pem=license_manager\public_key.pem",

    # Entry point
    'main.py'
)

if (-not $DevMode) {
    $NuitkaArgs += '--standalone'
}

$PythonBin = ".\.venv\Scripts\python.exe"
& $PythonBin $NuitkaArgs


if ($LASTEXITCODE -ne 0) {
    Write-Host "Nuitka build that bai! Ma loi: $LASTEXITCODE" -ForegroundColor Red
    exit $LASTEXITCODE
}

# Copy kết quả về thư mục dist/ của project
$BuiltDir = "$BuildDir\main.dist"
$DestDir  = "$FinalDist\main.dist"
Write-Host ""
Write-Host "Copy ket qua tu $BuiltDir -> $DestDir ..." -ForegroundColor Cyan
if (Test-Path $DestDir) { Remove-Item -Recurse -Force $DestDir }
Copy-Item -Recurse $BuiltDir $DestDir

# ── Fix 1: Copy Qt Multimedia plugins (Nuitka bỏ sót) ──────────────────
Write-Host "Copy Qt Multimedia plugins..." -ForegroundColor Cyan
$MultimediaSrc = ".venv\Lib\site-packages\PyQt6\Qt6\plugins\multimedia"
$MultimediaDst = "$DestDir\PyQt6\Qt6\plugins\multimedia"
if (Test-Path $MultimediaSrc) {
    New-Item -ItemType Directory -Force -Path $MultimediaDst | Out-Null
    Copy-Item "$MultimediaSrc\*" $MultimediaDst -Force
    Write-Host "  -> Da copy: $((Get-ChildItem $MultimediaDst).Count) plugin(s)" -ForegroundColor Green
} else {
    Write-Host "  WARN: Khong tim thay multimedia plugins tai $MultimediaSrc" -ForegroundColor Yellow
}

# ── Fix 2: Embed public key mới nhất từ Admin store ────────────────────
Write-Host "Embed public key..." -ForegroundColor Cyan
$AdminKey = "$env:USERPROFILE\.ai_subtitle_translator_admin\public_key.pem"
$DestKey  = "$DestDir\license_manager\public_key.pem"
if (Test-Path $AdminKey) {
    New-Item -ItemType Directory -Force -Path (Split-Path $DestKey) | Out-Null
    Copy-Item $AdminKey $DestKey -Force
    Write-Host "  -> Da embed public key" -ForegroundColor Green
} else {
    Write-Host "  WARN: Chua co admin key. Chay python main_admin.py truoc." -ForegroundColor Yellow
}

# ── Fix 3: Copy PaddleOCR & PaddleX configs (Nuitka bỏ sót non-.py files) ──
Write-Host "Copy PaddleOCR & PaddleX configs..." -ForegroundColor Cyan
foreach ($pkg in @("paddleocr", "paddlex")) {
    $srcPkg = ".venv\Lib\site-packages\$pkg"
    $dstPkg = "$DestDir\$pkg"
    if (Test-Path $srcPkg) {
        if (-not (Test-Path $dstPkg)) { New-Item -ItemType Directory -Force -Path $dstPkg | Out-Null }
        Get-ChildItem $srcPkg -Recurse -File | Where-Object { $_.Extension -notin '.py','.pyc' } | ForEach-Object {
            $rel = $_.FullName.Substring((Resolve-Path $srcPkg).Path.Length + 1)
            $target = Join-Path $dstPkg $rel
            New-Item -ItemType Directory -Force -Path (Split-Path $target) | Out-Null
            Copy-Item $_.FullName $target -Force
        }
        Write-Host "  -> Da copy configs cho $pkg" -ForegroundColor Green
    }
}

Write-Host ""
Write-Host "Hoan tat! Thu muc output: dist\main.dist\" -ForegroundColor Green
Write-Host "EXE chinh: dist\main.dist\AISubtitleTranslator.exe" -ForegroundColor Green
Write-Host ""
Write-Host "Buoc tiep theo: iscc installer\AISubtitleTranslator.iss" -ForegroundColor Yellow