# Setup Guide

This guide covers everything needed to run the project from a clean checkout on Windows using CMD.

---

## Requirements

- Python 3.11 or 3.12 (Python 3.13 is **not supported** — `ctranslate2`, required by `faster-whisper`, has no Python 3.13 wheel yet)
- [uv](https://docs.astral.sh/uv/) package manager, or pip as a fallback
- ffmpeg (auto-downloaded on first run via imageio-ffmpeg; or set `ffmpeg_path` in config.toml)

---

## 1. Virtual Environment and Dependencies

### Option A — uv (recommended, handles Python version automatically)

```cmd
cd C:\path\to\talk-ai

:: Install uv if you don't have it
pip install uv

:: Create venv with Python 3.11
uv venv .venv --python 3.11

:: Install all dependencies from the lock file
uv sync --frozen
```

Activate the environment for subsequent commands:

```cmd
.venv\Scripts\activate
```

### Option B — pip with existing Python 3.11/3.12

```cmd
cd C:\path\to\talk-ai
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
```

---

## 2. Configuration

Copy the example config and fill in your keys:

```cmd
copy config.example.toml config.toml
```

Then open `config.toml` and set the values you need. The minimum required keys depend on which features you use — see the sections below.

---

## 3. Feature Configuration

### 3.1 LLM (Script Generation) — required for video generation

Set `llm_provider` under `[app]` to one of the supported providers, then fill in the corresponding key:

| Provider | Key(s) required |
|---|---|
| `openai` | `openai_api_key` |
| `moonshot` | `moonshot_api_key` |
| `gemini` | `gemini_api_key` |
| `deepseek` | `deepseek_api_key` |
| `groq` | `groq_api_key` |
| `ollama` | none (local) — set `ollama_model_name` |
| `azure` | `azure_api_key`, `azure_base_url`, `azure_model_name`, `azure_api_version` |
| `qwen` | `qwen_api_key` |
| `grok` | `grok_api_key` |
| `minimax` | `minimax_api_key` |
| `volcengine` | `volcengine_api_key` |
| `mimo` | `mimo_api_key` |
| `aihubmix` | `aihubmix_api_key` |
| `aimlapi` | `aimlapi_api_key` |
| `evolink` | `evolink_api_key` |
| `oneapi` | `oneapi_api_key`, `oneapi_base_url` |
| `cloudflare` | `cloudflare_api_key`, `cloudflare_account_id` |
| `ernie` | `ernie_api_key`, `ernie_secret_key`, `ernie_base_url` |
| `modelscope` | `modelscope_api_key` |
| `litellm` | set env var for your provider (e.g. `OPENAI_API_KEY`) |
| `pollinations` | none (free, no key required) |

**LLM Fallback chain** — set `enable_llm_fallback = true` to automatically try OpenRouter → Ollama → LiteLLM if the primary provider fails:

```toml
enable_llm_fallback = true

[openrouter]
api_key = "sk-or-..."
model_name = "meta-llama/llama-3.1-8b-instruct:free"
```

### 3.2 Stock Video (B-roll) — required for video generation

Set `video_source` to one of: `pexels`, `pixabay`, `coverr`, or `local`.

| Provider | Key(s) required |
|---|---|
| Pexels | `pexels_api_keys = ["your_key"]` |
| Pixabay | `pixabay_api_keys = ["your_key"]` |
| Coverr | `coverr_api_keys = ["your_key"]` |
| Local | Upload files via the API or WebUI; no key needed |

### 3.3 TTS (Text-to-Speech)

The default TTS is **Edge TTS** (Azure free tier, no key required). It is used automatically unless you pick a different provider by setting `voice_name` in your request to one of the prefixed formats below.

| Provider | Voice name prefix | Key required |
|---|---|---|
| Edge TTS | `en-US-JennyNeural-Female` (no prefix) | None |
| Azure Speech v2 | `en-US-JennyNeural-V2-Female` | `azure.speech_key` + `speech_region` |
| SiliconFlow | `siliconflow:model:voice-Gender` | `siliconflow.api_key` |
| ElevenLabs | `elevenlabs:voice_id:name` | `elevenlabs.api_key` |
| Gemini TTS | `gemini:Zephyr-Female` | `gemini_api_key` |
| MiMo TTS | `mimo:Mia-Female` | `mimo_api_key` |
| Chatterbox | `chatterbox:voice-name` | self-hosted server |
| Coqui (open-source) | `coqui:en-Female` | none (local, see below) |
| Bark (open-source) | `bark:default-Female` | none (local, see below) |
| No voice | `no-voice` | None |

**Open-source TTS fallback** — triggers automatically when Edge TTS fails, if enabled:

```toml
# in [app] section
enable_tts_fallback = true

[coqui_tts]
enabled = true
model_name = "tts_models/multilingual/multi-dataset/xtts_v2"
language = "en"

[bark_tts]
enabled = true
use_small_models = true
```

Install Coqui: `pip install TTS`
Install Bark: `pip install git+https://github.com/suno-ai/bark.git`

Models download automatically on first use (~1-3 GB each).

### 3.4 Talking Photo (Image → Talking Video)

**Paid path — D-ID API:**

```toml
[d_id]
api_key = "your_basic_auth_key"   # base64(email:password) from d-id.com
```

Get a key at [https://d-id.com](https://d-id.com). The free tier includes trial credits.

**Open-source fallback** — used automatically when D-ID has no key or fails. Priority: SadTalker → Wav2Lip → LivePortrait.

Each model must be enabled in config and have its weights downloaded:

```toml
[sadtalker]
enabled = true
model_path = "./models/SadTalker"

[wav2lip]
enabled = true
model_path = "./models/Wav2Lip"

[liveportrait]
enabled = true
model_path = "./models/LivePortrait"
```

Download instructions:
- **SadTalker**: [github.com/OpenTalker/SadTalker](https://github.com/OpenTalker/SadTalker) — follow the README to download checkpoints into `./models/SadTalker`
- **Wav2Lip**: [github.com/Rudrabha/Wav2Lip](https://github.com/Rudrabha/Wav2Lip) — download `wav2lip_gan.pth` into `./models/Wav2Lip`
- **LivePortrait**: [github.com/KwaiVGI/LivePortrait](https://github.com/KwaiVGI/LivePortrait) — follow the README to download into `./models/LivePortrait`

If no model is enabled and D-ID has no key, the task will fail with a clear error message explaining what needs to be configured.

### 3.5 Subtitle Generation

```toml
subtitle_provider = "edge"    # fast, uses TTS word boundaries
# subtitle_provider = "whisper"  # accurate, requires faster-whisper model
```

For Whisper, the model downloads automatically on first use:

```toml
[whisper]
model_size = "large-v3"   # or "small", "medium" for lower resource usage
device = "cpu"            # or "cuda" for GPU
compute_type = "int8"
```

---

## 4. Start the API Server

```cmd
.venv\Scripts\activate
python main.py
```

The API starts on `http://127.0.0.1:8080` by default. Interactive docs at `http://127.0.0.1:8080/docs`.

To change the host or port, add to `config.toml`:

```toml
listen_host = "0.0.0.0"
listen_port = 8080
```

---

## 5. Start the WebUI (Streamlit)

```cmd
webui.bat
```

Opens at `http://127.0.0.1:8501` by default. The script auto-detects the venv at `.venv\Scripts\python.exe`.

To run on a different host or port:

```cmd
set MPT_WEBUI_HOST=0.0.0.0
set MPT_WEBUI_PORT=8502
webui.bat
```

---

## 6. First Request (API)

Generate a short video via the REST API:

```cmd
curl -X POST http://127.0.0.1:8080/api/v1/videos ^
  -H "Content-Type: application/json" ^
  -d "{\"video_subject\": \"The benefits of morning exercise\", \"voice_name\": \"en-US-JennyNeural-Female\", \"video_source\": \"pexels\"}"
```

Poll for status:

```cmd
curl http://127.0.0.1:8080/api/v1/tasks/{task_id}
```

Generate a talking photo:

```cmd
:: 1. Upload image
curl -X POST http://127.0.0.1:8080/api/v1/talking-photo/upload-image ^
  -F "file=@portrait.jpg"

:: 2. Generate video
curl -X POST http://127.0.0.1:8080/api/v1/talking-photo/generate ^
  -F "script=Hello, this is a talking photo demo." ^
  -F "voice_name=en-US-JennyNeural-Female" ^
  -F "image_name=portrait.jpg"

:: 3. Poll status
curl http://127.0.0.1:8080/api/v1/talking-photo/status/{task_id}

:: 4. Download
curl -O http://127.0.0.1:8080/api/v1/talking-photo/download/{task_id}
```

---

## 7. Fonts

Available subtitle fonts (in `resource/fonts/`):

| File | Style |
|---|---|
| `BeVietnamPro-Bold.ttf` | Bold, clean, good for subtitles |
| `BeVietnamPro-Medium.ttf` | Medium weight (default) |
| `Charm-Bold.ttf` | Decorative bold |
| `Charm-Regular.ttf` | Decorative regular |
| `UTM Kabel KT.ttf` | Sans-serif |

Set in config or per-request: `font_name = "BeVietnamPro-Bold.ttf"`

---

## 8. Troubleshooting

### App fails to start — `No ffmpeg exe could be found`

ffmpeg is usually auto-downloaded by `imageio-ffmpeg`. If that fails (e.g., no internet):

1. Download ffmpeg from [gyan.dev/ffmpeg/builds](https://www.gyan.dev/ffmpeg/builds/)
2. Set the path in `config.toml`:
   ```toml
   ffmpeg_path = "C:\\tools\\ffmpeg.exe"
   ```

### Talking photo task fails with "not configured" error

You need either a D-ID API key or at least one open-source model enabled with its weights downloaded. See section 3.4 above.

### TTS produces no audio / task fails at audio step

- Check that the voice name matches the provider (e.g., `en-US-JennyNeural-Female` requires network access to Edge TTS)
- Try `voice_name = "en-US-JennyNeural-Female"` explicitly rather than leaving it blank
- If on a slow/restricted network, Edge TTS may timeout — increase `edge_tts_timeout = 60` in `config.toml`
- Enable TTS fallback and configure Coqui or Bark for fully offline operation

### Subtitle file empty / subtitles missing from video

- If `subtitle_provider = "edge"`, the subtitle relies on TTS word-boundary events. Some voices or languages may not return them — switch to `subtitle_provider = "whisper"` for reliable results
- Whisper model downloads ~1.5 GB on first run for `large-v3`. Use `model_size = "small"` to reduce this

### WebUI language switcher shows languages other than English

The language switcher is intentional and lets users select their preferred UI language. English (`en`) is the default. The i18n files for other languages (zh, de, es, etc.) are kept for completeness but do not affect the video generation output.

### `ctranslate2` install fails on Python 3.13

Python 3.13 is not supported. Use Python 3.11 or 3.12. With `uv`:
```cmd
uv venv .venv --python 3.11
uv sync --frozen
```

### Config keys for removed features (TwelveLabs, Upload-Post) in old config.toml

If you have an existing `config.toml` from before the size reduction, remove these keys manually — they reference features that no longer exist:
- `twelvelabs_api_keys`, `twelvelabs_rerank_terms`, `twelvelabs_marengo_model`, `twelvelabs_pegasus_model`
- `upload_post_enabled`, `upload_post_api_key`, `upload_post_username`, `upload_post_platforms`, `upload_post_auto_upload`, `upload_post_youtube_privacy_status`
- The entire `[video_understanding]` and `[yt_dlp]` sections

Or simply delete `config.toml` and copy a fresh one from `config.example.toml`.
