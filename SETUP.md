# Setup and Integration Guide

MoneyPrinterTurbo — video generation with talking-photo support.

---

## Requirements

- Python 3.11 or 3.12 (Python 3.13 is not supported — `ctranslate2`, required by `faster-whisper`, has no 3.13 wheel yet)
- FFmpeg (auto-downloaded by `imageio-ffmpeg` on first run; or set `ffmpeg_path` in `config.toml`)
- Windows, macOS, or Linux

---

## Quick Start (from a clean checkout, using cmd on Windows)

### 1. Install uv (if not already installed)

```cmd
pip install uv
```

### 2. Create virtual environment with Python 3.11

uv will download Python 3.11 automatically if it is not on your system:

```cmd
cd C:\path\to\talk-ai
uv venv .venv --python 3.11
```

### 3. Activate the virtual environment

```cmd
.venv\Scripts\activate
```

All subsequent commands in this guide assume the virtual environment is active.

### 4. Install dependencies

```cmd
uv sync --frozen
```

Or with pip if uv network is unreliable:

```cmd
.venv\Scripts\python.exe -m pip install --timeout 300 --retries 10 -r requirements.txt
```

### 5. Configure

Copy the example config and fill in your API keys:

```cmd
copy config.example.toml config.toml
```

Open `config.toml` in a text editor. At minimum set one LLM provider and one video source key (see sections below).

### 6. Start the API server

```cmd
.venv\Scripts\python.exe main.py
```

Server starts on `http://0.0.0.0:8080` by default. Interactive API docs at `http://localhost:8080/docs`.

### 7. Start the WebUI (Streamlit)

In a separate terminal:

```cmd
webui.bat
```

WebUI opens in your browser at `http://127.0.0.1:8501` (or the next available port in 8501–8599).

---

## Integration Configuration

### LLM (Script Generation)

Set `llm_provider` in `config.toml` under `[app]`. Supported providers:

| Provider | Keys required |
|---|---|
| `moonshot` | `moonshot_api_key` |
| `openai` | `openai_api_key` |
| `gemini` | `gemini_api_key` |
| `deepseek` | `deepseek_api_key` |
| `groq` | `groq_api_key` |
| `ollama` | none (local) |
| `azure` | `azure_api_key`, `azure_base_url`, `azure_model_name` |
| `qwen` | `qwen_api_key` |
| `minimax` | `minimax_api_key` |
| `grok` | `grok_api_key` |
| `litellm` | env var for your provider (e.g. `ANTHROPIC_API_KEY`) |
| `pollinations` | none (free, no key required) |

**LLM fallback chain** (optional): set `enable_llm_fallback = true` under `[app]` to automatically fall through OpenRouter → Ollama → LiteLLM if the primary provider fails. Configure `[openrouter]` with its `api_key`.

### Video Stock Footage Sources

At least one source key is required for online video generation:

```toml
[app]
pexels_api_keys = ["your-pexels-key"]     # https://www.pexels.com/api/
pixabay_api_keys = ["your-pixabay-key"]   # https://pixabay.com/api/docs/
coverr_api_keys = ["your-coverr-key"]     # https://coverr.co/developers
```

Multiple keys per source are supported for rotation. Use `video_source = "pexels"` (or `"pixabay"` or `"coverr"`) to pick the default source.

### TTS — Azure Edge TTS (free, default)

No configuration required. Edge TTS works out of the box via `edge-tts`. Set `voice_name` in your request to any Azure Neural voice (e.g. `en-US-JennyNeural-Female`).

Timeout is configurable: `edge_tts_timeout = 30` (seconds, 0 = disabled).

### TTS — ElevenLabs (paid)

```toml
[elevenlabs]
api_key = "your-elevenlabs-key"
model_id = "eleven_multilingual_v2"   # or eleven_flash_v2_5, eleven_v3
```

Mark voices as Favorites in the ElevenLabs dashboard to make them appear in the WebUI dropdown.

### TTS — SiliconFlow (paid)

```toml
[siliconflow]
api_key = "your-siliconflow-key"
```

### TTS — Chatterbox (self-hosted, free)

Run a Chatterbox server locally (e.g. [travisvn/chatterbox-tts-api](https://github.com/travisvn/chatterbox-tts-api)):

```toml
[chatterbox]
base_url = "http://127.0.0.1:4123/v1"
api_key = ""
model_id = "chatterbox"
voices = ["default-Female"]
```

Select "Chatterbox TTS" in the WebUI, or pass `voice_name = "chatterbox:default-Female"` via API.

### TTS — Open-Source Fallback (Coqui / Bark)

Enabled when `enable_tts_fallback = true` under `[app]`. The fallback chain tries Coqui then Bark if Edge TTS fails.

**Coqui TTS:**
```toml
[coqui_tts]
enabled = true
model_name = "tts_models/multilingual/multi-dataset/xtts_v2"
language = "en"
```
Install: `pip install TTS`  
Model downloads automatically on first use (~1.8 GB).

**Bark TTS:**
```toml
[bark_tts]
enabled = true
model_name = "suno/bark-small"
use_small_models = true
```
Install: `pip install git+https://github.com/suno-ai/bark.git soundfile`  
Model downloads automatically from Hugging Face on first use.

### Azure Speech TTS (v2, paid)

```toml
[azure]
speech_key = "your-azure-speech-key"
speech_region = "eastus"
```

Select an Azure v2 voice in the WebUI (voices ending in `-V2`).

### D-ID Talking Photo (paid API, primary)

```toml
[d_id]
api_key = "your-did-key"           # https://d-id.com/
base_url = "https://api.d-id.com"
presenter_id = ""                  # optional: cached presenter ID
voice_id = ""                      # optional: default D-ID voice ID
```

Get your key at [d-id.com](https://d-id.com/). Leave `presenter_id` empty — an image is uploaded per request.

### Talking Head — Open-Source Fallback

Activated automatically when D-ID is unconfigured or fails. Tries SadTalker → Wav2Lip → LivePortrait in order. Enable each in config and point to model weights:

**SadTalker:**
```toml
[sadtalker]
enabled = true
model_path = "./models/SadTalker"
use_enhancer = true
enhancer_model = "gfpgan"
```
Follow [SadTalker installation](https://github.com/OpenTalker/SadTalker) and place weights in `./models/SadTalker`.

**Wav2Lip:**
```toml
[wav2lip]
enabled = true
model_path = "./models/Wav2Lip"
use_gan = true
```
Follow [Wav2Lip installation](https://github.com/Rudrabha/Wav2Lip). Download `wav2lip_gan.pth` to `./models/Wav2Lip/`.

**LivePortrait:**
```toml
[liveportrait]
enabled = true
model_path = "./models/LivePortrait"
```
Follow [LivePortrait installation](https://github.com/KwaiVGI/LivePortrait). Place weights in `./models/LivePortrait`.

**Swapping fallback at runtime:** set `enabled = false` for any model you want to skip. The chain tries the remaining enabled models in order. If none are enabled and D-ID fails, the task returns an error.

### Subtitle Generation

```toml
[app]
subtitle_provider = "edge"   # "edge" (uses TTS word boundaries) or "whisper"
```

**Whisper** (more accurate, slower, requires model download on first run):
```toml
subtitle_provider = "whisper"

[whisper]
model_size = "large-v3"   # tiny, base, small, medium, large-v3
device = "cpu"            # "cpu" or "cuda"
compute_type = "int8"
```

Model downloads automatically to `./models/whisper-<size>/` on first use.

### Redis (optional, for multi-process task state)

```toml
[app]
enable_redis = true
redis_host = "localhost"
redis_port = 6379
redis_db = 0
redis_password = ""
```

Default is in-memory state (no Redis needed for single-process use).

---

## WebUI

Start: `webui.bat` (Windows) or `./webui.sh` (Linux/macOS)

Default address: `http://127.0.0.1:8501`

Custom host/port:
```cmd
set MPT_WEBUI_HOST=0.0.0.0
set MPT_WEBUI_PORT=8502
webui.bat
```

The WebUI exposes both video generation and talking photo generation. All fallback paths (open-source TTS, open-source talking head) are reachable from the UI — select the appropriate TTS server from the dropdown and the fallback chain activates automatically when the paid API is unconfigured or fails.

---

## API Endpoints

All endpoints are under `/api/v1`. Full interactive docs at `http://localhost:8080/docs`.

| Method | Path | Description |
|---|---|---|
| POST | `/api/v1/videos` | Generate a short video |
| POST | `/api/v1/subtitle` | Generate subtitle only |
| POST | `/api/v1/audio` | Generate audio only |
| GET | `/api/v1/tasks` | List all tasks |
| GET | `/api/v1/tasks/{task_id}` | Get task status |
| DELETE | `/api/v1/tasks/{task_id}` | Delete a task |
| GET | `/api/v1/musics` | List BGM files |
| POST | `/api/v1/musics` | Upload BGM file |
| GET | `/api/v1/video_materials` | List local video materials |
| POST | `/api/v1/video_materials` | Upload video material |
| GET | `/api/v1/stream/{file_path}` | Stream a video file |
| GET | `/api/v1/download/{file_path}` | Download a video file |
| POST | `/api/v1/scripts` | Generate a video script |
| POST | `/api/v1/terms` | Generate search terms |
| POST | `/api/v1/social-metadata` | Generate social metadata |
| POST | `/api/v1/talking-photo/upload-image` | Upload image for talking photo |
| POST | `/api/v1/talking-photo/generate` | Generate talking photo video |
| GET | `/api/v1/talking-photo/status/{task_id}` | Get talking photo task status |
| GET | `/api/v1/talking-photo/download/{task_id}` | Download talking photo result |
| GET | `/api/v1/talking-photo/voices` | List available voices |

---

## CLI

```cmd
.venv\Scripts\python.exe cli.py --video-subject "How compound interest works" --video-source pexels --stop-at video
```

Key options:
```
--video-subject       Topic / keyword (required)
--video-source        pexels | pixabay | coverr | local
--stop-at             script | terms | audio | subtitle | materials | video
--voice-name          e.g. en-US-JennyNeural-Female
--subtitle-enabled / --no-subtitle-enabled
--font-name           Font file name from resource/fonts/
--video-count         Number of output videos
```

Run `python cli.py --help` for the full list.

---

## Fonts

Available subtitle fonts (in `resource/fonts/`):

| File | Use case |
|---|---|
| `BeVietnamPro-Medium.ttf` | Default — clean Latin/English subtitles |
| `BeVietnamPro-Bold.ttf` | Bold variant |
| `Charm-Regular.ttf` | Decorative |
| `Charm-Bold.ttf` | Decorative bold |
| `UTM Kabel KT.ttf` | Alternative Latin |

Chinese fonts were removed. For CJK subtitles, add a `.ttc`/`.ttf` font file to `resource/fonts/` and select it in `config.toml` or the WebUI dropdown.

---

## Troubleshooting

### App fails to start: `No module named X`
Dependencies not installed. Run `uv sync --frozen` or `pip install -r requirements.txt`.

### `ctranslate2` install fails on Python 3.13
`ctranslate2` (required by `faster-whisper`) has no Python 3.13 wheel. Use Python 3.11 or 3.12. Create the venv with: `uv venv .venv --python 3.11`

### FFmpeg not found
Either install FFmpeg system-wide or set the path in `config.toml`:
```toml
ffmpeg_path = "C:\\path\\to\\ffmpeg.exe"
```

### Subtitle font not found / garbled subtitles
The default font `BeVietnamPro-Medium.ttf` only covers Latin characters. For non-Latin subtitles, add an appropriate font to `resource/fonts/` and set `font_name` in your request or `config.toml`.

### D-ID returns error / talking photo falls back to open-source
Check that `[d_id] api_key` is set. If D-ID is intentionally unused, ensure at least one open-source talking head model (`sadtalker`, `wav2lip`, or `liveportrait`) is `enabled = true` with a valid `model_path` pointing to downloaded weights.

### Open-source talking head models fail (SadTalker / Wav2Lip / LivePortrait)
These models require their weights to be downloaded separately. The app checks `model_path` at runtime — if the path does not exist the model is skipped. Follow the installation links in the config section above and place weights in the configured `model_path`.

### Edge TTS hangs / times out
Increase or disable the timeout: `edge_tts_timeout = 60` (or `0` to disable). Check network connectivity. Some voices fail on certain text lengths — try a different voice.

### WebUI port already in use
`webui.bat` scans 8501–8599 and picks the first available port. If all fail, check `netsh interface ipv4 show excludedportrange protocol=tcp` for Hyper-V reserved ranges.

### Tasks stuck in processing state after restart
In-memory task state is lost on restart. Use Redis (`enable_redis = true`) for persistent state across restarts.

### Video generation fails with codec error
Set `video_codec = "libx264"` in `config.toml` to use the CPU software encoder, which is always available. Hardware encoders (nvenc, amf, qsv) require compatible GPU and drivers.
