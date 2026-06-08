# AI Subtitle Translator

AI Subtitle Translator is a PyQt6 desktop application for extracting subtitles from video, translating them into Vietnamese with DeepSeek, and exporting SRT files or burned-in video.

## Features

- Video playback with play, pause, seek, timestamp display, and drag-and-drop loading.
- Subtitle region selection with a mouse-drawn ROI overlay.
- OCR extraction with PaddleOCR on the selected subtitle area.
- Speech-to-text extraction with OpenAI Whisper when subtitles are not visible.
- Hybrid mode that chooses OCR or Whisper based on the extracted result quality.
- Subtitle merging, duplicate suppression, and timestamp generation.
- DeepSeek batch translation with retry handling and progress reporting.
- SRT export, bilingual export, and FFmpeg-based subtitle burning.
- Manual subtitle correction directly in the table/editor.
- Batch video processing.
- SQLite cache storage for subtitle export metadata.
- Dark theme and configurable OCR/Whisper/translation settings.

## Project Structure

```text
project/
├── main.py
├── main_admin.py
├── ai_subtitle_translator/
│   ├── app.py
│   ├── admin_app.py
│   ├── config.py
│   ├── logging_config.py
│   ├── models.py
│   └── version.py
├── ui/
│   ├── __init__.py
│   ├── main_window.py
│   ├── admin_window.py
│   ├── license_dialog.py
│   └── roi_overlay.py
├── license_manager/
│   ├── __init__.py
│   ├── core.py
│   ├── license_core.py
│   └── public_key.pem
├── video/
│   ├── __init__.py
│   ├── frame_reader.py
│   └── player_widget.py
├── ocr/
│   ├── __init__.py
│   ├── paddle_engine.py
│   └── whisper_engine.py
├── subtitle/
│   ├── __init__.py
│   ├── extractor.py
│   ├── processing.py
│   └── srt.py
├── translator/
│   ├── __init__.py
│   └── deepseek_client.py
├── ffmpeg/
│   ├── __init__.py
│   ├── burner.py
│   └── runner.py
├── database/
│   ├── __init__.py
│   └── cache.py
├── scripts/
│   ├── build_user_nuitka.ps1
│   └── build_admin_nuitka.ps1
├── installer/
│   ├── AISubtitleTranslator.iss
│   └── AISubtitleTranslatorAdmin.iss
├── assets/
├── requirements.txt
├── config.example.json
└── .env.example
```

## Architecture

The app is organized around a small set of services and a PyQt6 UI layer:

- `ui/` owns the main window, ROI overlay, license dialog, and admin window.
- `video/` handles video playback and the embedded player.
- `subtitle/` owns subtitle normalization, SRT formatting, and OCR/Whisper extraction orchestration.
- `ocr/` contains the PaddleOCR and Whisper adapters.
- `translator/` contains the DeepSeek client.
- `ffmpeg/` contains subtitle-burning helpers.
- `database/` stores optional cache metadata.
- `license_manager/` handles RSA key generation, signing, and offline verification.
- `ai_subtitle_translator/` handles shared config, logging, and the data model.

### OCR Workflow

1. Load a video.
2. Pause and draw the subtitle ROI.
3. Run extraction in a background thread.
4. Sample every N frames.
5. OCR the cropped region.
6. Merge repeated detections into segments.
7. Emit timestamped subtitle segments.

### Whisper Workflow

1. Extract full-video speech transcription with Whisper.
2. Convert Whisper segments into subtitle objects.
3. Use Whisper directly in speech mode or when hybrid mode finds OCR too weak.

### Hybrid Mode

Hybrid mode compares OCR and Whisper outputs and selects the better result using simple quality heuristics. OCR is preferred when subtitle text is clearly visible; Whisper is preferred when no visible subtitle is detected or OCR quality is weak.

## Database Schema

SQLite is optional and mainly stores subtitle export metadata.

### `subtitle_cache`

- `id` INTEGER PRIMARY KEY
- `video_path` TEXT NOT NULL
- `roi_hash` TEXT NOT NULL
- `mode` TEXT NOT NULL
- `content_hash` TEXT NOT NULL
- `srt_path` TEXT NOT NULL
- `created_at` TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
- UNIQUE(`video_path`, `roi_hash`, `mode`)

### `app_settings`

- `key` TEXT PRIMARY KEY
- `value` TEXT NOT NULL
- `updated_at` TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP

## Requirements

- Python 3.12
- FFmpeg installed and available on `PATH`, or configured in Settings
- DeepSeek API key for translation (entered inside the app)
- Optional: NVIDIA/CPU setup appropriate for PyTorch, PaddleOCR, and Whisper

## Setup

### 1. Create a virtual environment

```bash
python -m venv .venv
.venv\Scripts\activate
```

### 2. Install dependencies

```bash
pip install -r requirements.txt
```

### 3. Run the app

```bash
python main.py
```

DeepSeek API key is entered inside the app under **Settings**.

## DeepSeek API Example

The app uses the OpenAI-compatible DeepSeek chat completions endpoint:

```python
import requests

payload = {
    "model": "deepseek-chat",
    "messages": [
        {"role": "system", "content": "You are a subtitle translator."},
        {"role": "user", "content": "Translate: Hello everyone."}
    ],
    "temperature": 0.2,
}

response = requests.post(
    "https://api.deepseek.com/chat/completions",
    headers={
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    },
    json=payload,
    timeout=120,
)
```

## FFmpeg Integration Example

Burn translated subtitles into a video:

```bash
ffmpeg -y -i input.mp4 -vf subtitles='translated_vi.srt' -c:a copy output.mp4
```

The app builds this command automatically from the Burn Video action.

## Configuration

The app loads settings from `~/.ai_subtitle_translator/config.json`.

Key fields:

- `video_frame_step`: OCR sample interval.
- `ocr_language`: PaddleOCR language code.
- `ocr_confidence_threshold`: Ignore low-confidence OCR detections.
- `subtitle_similarity_threshold`: Duplicate merge threshold.
- `whisper_model`: Whisper model size.
- `deepseek_model`: DeepSeek model name.
- `deepseek_api_key`: Stored locally, never shipped in the EXE.
- `bilingual_export`: Export original and Vietnamese lines together.
- `ffmpeg_path`: FFmpeg executable path.
- `update_download_url`: URL shown in Help → Check for Updates.

## V1 Release Stack

- EXE is built with Nuitka (`--standalone`).
- Installer is built with Inno Setup.
- Offline license keys are verified with RSA (no internet required for activation).
- DeepSeek API is entered by each user inside the app (Settings dialog).
- Updates are manual: ship a newer installer and configure the download URL in Settings.

## RSA License Keys

The admin app keeps the RSA private key on your workstation:

```bash
python main_admin.py
# or
python main.py --admin
```

Use **Copy Public Key** in the admin app, then place that public key at:

```text
license_manager/public_key.pem
```

> **Build the user EXE only after the public key is in place.** The Nuitka script
> automatically embeds `license_manager/public_key.pem` into the standalone build.

User licenses are stored locally at `~/.ai_subtitle_translator/license.json`.
Customer API keys and settings stay at `~/.ai_subtitle_translator/config.json`.

## Packaging With Nuitka

```powershell
# Activate venv first
.venv\Scripts\activate

# Build user app (outputs to dist\main.dist\)
.\scripts\build_user_nuitka.ps1

# Build admin app (outputs to dist\main_admin.dist\)
.\scripts\build_admin_nuitka.ps1
```

Both scripts use `--standalone` so Inno Setup can bundle the full directory tree.

## Installer With Inno Setup

Install [Inno Setup](https://jrsoftware.org/isinfo.php) on Windows, then compile:

```powershell
# User installer → dist\AISubtitleTranslator_Setup_1.0.0.exe
iscc .\installer\AISubtitleTranslator.iss

# Admin installer → dist\AISubtitleTranslatorAdmin_Setup_1.0.0.exe
iscc .\installer\AISubtitleTranslatorAdmin.iss
```

Full V1 release workflow:

```
1. python main.py --admin        # generate RSA key pair (first run only)
2. Copy Public Key button        # saves public_key.pem to clipboard
3. Paste into license_manager\public_key.pem
4. .\scripts\build_user_nuitka.ps1
5. iscc .\installer\AISubtitleTranslator.iss
6. Distribute dist\AISubtitleTranslator_Setup_1.0.0.exe to customers
7. python main.py --admin        # issue license keys for each customer
8. Send customer their key string (starts with AISL1.)
```

## Manual Update Flow

1. Set the download URL in **Settings → Update URL** (e.g. a GitHub Releases page or Google Drive link).
2. Users go to **Help → Check for Updates** to see the current version and open the download page.
3. Users download the newer installer and run it — the installer upgrades in place.

## User And Admin Modes

- User app: `python main.py`
- Admin key manager: `python main_admin.py`, or `python main.py --admin`
- User data: `~/.ai_subtitle_translator/`
- Admin key registry: `~/.ai_subtitle_translator_admin/licenses.json`
- Admin private key: `~/.ai_subtitle_translator_admin/private_key.pem`
- Admin public key: `~/.ai_subtitle_translator_admin/public_key.pem`

For development, you can override local storage paths:

```bash
set AI_SUBTITLE_HOME=E:\Job\.user_data
set AI_SUBTITLE_ADMIN_HOME=E:\Job\.admin_data
```

If you package the app, FFmpeg must be present on the system PATH or the user must configure it in Settings.

## Notes

- PaddleOCR and Whisper can both be heavy the first time they load. This app keeps them behind background workers so the GUI stays responsive.
- OCR quality depends heavily on subtitle contrast and ROI accuracy.
- Whisper is best used when subtitles are not visible or are hard to OCR.
