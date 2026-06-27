# Vocal Bridge 🎬⚡ — AI Video Dubbing Pipeline

A 4-stage AI pipeline that automatically downloads, transcribes, translates (with diacritization), voice-clones, assembles, and muxes video content into multiple languages — producing a ready-to-download dubbed `.mp4` file.

## 🚀 Pipeline Stages

```text
Download → Transcribe → Translate & Diacritize → Voice Generation (Resegment → Speak → Assemble) → Mux Video
```

| # | Stage | Description |
|---|-------|-------------|
| 1 | **Download** | Fetch video from URL or ingest local file, extract audio track |
| 2 | **Transcribe** | Convert speech to SRT subtitles using faster-whisper (local, CPU-friendly) |
| 3 | **Translate & Diacritize** | Translate subtitles to target language. For Arabic: unified context-aware translation + full tashkeel diacritization via Google Gemini API. All other languages use Groq (Llama-4-Scout) batched translation. |
| 4 | **Voice Generation** | Resegment → TTS (Edge-TTS / ElevenLabs) → Assemble → Mux into final MP4 (original audio muted) |

## ✨ Key Features

- **🌟 Unified Arabic AI**: Single Google Gemini API call handles translation + diacritization (tashkeel) with sliding context window for dialogue coherence
- **🎙️ Multi-Backend TTS**: Edge-TTS (free) or ElevenLabs for voice cloning
- **📝 SRT-Native**: Entire pipeline operates on SRT subtitle entries for precise timing
- **⏱️ Duration-Aware**: Translation word budgets match original segment durations
- **🎬 Video Muxing**: Final stage replaces original audio with dubbed track using ffmpeg, outputs `.mp4`
- **📡 Real-Time Progress**: WebSocket-based live updates
- **🌍 13+ Languages**: Arabic, French, German, Spanish, and more
- **🔄 Multi-Backend Transcription**: Auto-detects faster-whisper, WhisperX, transformers, or openai-whisper

## 🏗️ Quick Start

### Prerequisites

- Python 3.10+
- ffmpeg is bundled automatically via `imageio-ffmpeg` — no system-level installation needed.

### Installation

1. Clone the repository:
```bash
git clone https://github.com/ahmednashat619/Vocal-Bridge.git
cd Vocal-Bridge
```

2. Create and activate a virtual environment:
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Mac/Linux
source venv/bin/activate
```

3. Install dependencies:
```bash
pip install -r requirements.txt
```

4. Copy `.env.example` to `.env` and fill in your API keys:
```bash
cp .env.example .env
```

### Running

```bash
python main.py
```

The server starts at `http://localhost:8000`

- **Web UI**: http://localhost:8000
- **API Docs**: http://localhost:8000/docs

## 🔧 Environment Variables

Create a `.env` file in the project root with the following variables:

```env
# ─── Server ───
HOST=0.0.0.0
PORT=8000
DEBUG=true

# ─── Whisper (Transcription) ───
# Options: tiny, base, small, medium, large
WHISPER_MODEL=small
# Override backend: faster_whisper | whisperx | openai_whisper | transformers_whisper
# WHISPER_BACKEND=faster_whisper

# ─── Google Gemini API (Arabic Translation + Diacritization) ───
# Required for Arabic target language. Get your key at: https://aistudio.google.com/apikey
GOOGLE_API_KEY=your_google_api_key_here

# ─── Groq API (Translation for non-Arabic languages) ───
# Get your key at: https://console.groq.com/keys
GROQ_API_KEY_TRANSLATION=your_groq_api_key_here

# ─── ElevenLabs TTS (Optional: voice cloning) ───
# Get your API key at: https://elevenlabs.io/app/settings/api-keys
ELEVENLABS_API_KEY=
ELEVENLABS_VOICE_ID=

# ─── OpenAI (Optional: thumbnails, describe stages) ───
OPENAI_API_KEY=

# ─── Limits ───
MAX_UPLOAD_SIZE_MB=500
MAX_CONCURRENT_JOBS=2
```

### Required vs. Optional Keys

| Variable | Required | Purpose |
|----------|----------|---------|
| `GOOGLE_API_KEY` | **Yes** (for Arabic) | Unified translation + diacritization via Gemini |
| `GROQ_API_KEY_TRANSLATION` | **Yes** (for non-Arabic) | Subtitle translation via Llama-4-Scout |
| `ELEVENLABS_API_KEY` | Optional | Premium voice cloning (falls back to Edge-TTS if not set) |
| `OPENAI_API_KEY` | Optional | Thumbnail ranking and video description stages |

## 🌍 Supported Languages

| Code | Language | Code | Language |
|------|----------|------|----------|
| en | English | ru | Russian |
| ar | Arabic 🌟 | zh | Chinese |
| fr | French | ja | Japanese |
| de | German | ko | Korean |
| es | Spanish | hi | Hindi |
| it | Italian | tr | Turkish |
| pt | Portuguese | | |

> 🌟 Arabic uses the unified **Gemini API** for dubbing-quality translation with full tashkeel diacritization.

## 📡 API Endpoints

| Method | Endpoint | Description |
|--------|----------|-------------|
| POST | `/api/dub` | Start a new dubbing job (file upload) |
| POST | `/api/dub/link` | Start a new dubbing job (URL/YouTube link) |
| GET | `/api/dub/{job_id}` | Get job status and progress |
| GET | `/api/dub/{job_id}/download` | Download dubbed `.mp4` video |
| GET | `/api/dub` | List all jobs |
| GET | `/api/languages` | List supported languages |
| GET | `/api/health` | Health check |
| WS | `/ws/{job_id}` | WebSocket real-time progress updates |

## 📁 Project Structure

```
vocal-bridge/
├── main.py                  # Entry point — starts FastAPI server
├── config.py                # Central configuration (reads from .env)
├── requirements.txt         # Python dependencies
├── .env.example             # Template for environment variables
├── api/                     # FastAPI routes & WebSocket
│   ├── app.py
│   ├── websocket.py
│   └── routes/
│       ├── dubbing.py       # Core dubbing endpoints
│       ├── health.py
│       └── languages.py
├── pipeline/                # Pipeline stage modules
│   ├── vocal_bridge.py      # Orchestrator (4-stage pipeline)
│   ├── cache.py             # Stage caching
│   ├── download.py          # Stage 1: Ingest & audio extraction
│   ├── transcribe.py        # Stage 2: Speech recognition
│   ├── translate_srt.py     # Stage 3: Translation (Gemini for AR, Groq for others)
│   ├── diacritize.py        # Legacy: Arabic diacritization (preserved, not called)
│   ├── remerge.py           # Deterministic SRT remerging
│   ├── resegment.py         # Subtitle split/optimize for TTS
│   ├── speak.py             # TTS: Edge-TTS / ElevenLabs
│   ├── assemble.py          # Timeline assembly
│   └── subtitle.py          # Stage 4 final: mux audio into video (ffmpeg)
├── models/                  # Pydantic schemas
├── utils/                   # SRT, audio, video, file, logger utilities
├── frontend/                # Web UI (HTML/CSS/JS)
├── uploads/                 # Input videos (git-ignored)
├── outputs/                 # Dubbed video output (git-ignored)
├── temp/                    # Pipeline working files (git-ignored)
└── tests/                   # Test suite (pytest)
```

## 🧪 Running Tests

```bash
python -m pytest
```

## 📄 License

MIT License — feel free to use this project for any purpose.
