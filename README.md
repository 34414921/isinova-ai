# Işınova AI

**A local-first Turkish AI assistant with a web-based 3D avatar interface.**

Işınova AI is an experimental assistant project developed by **Işınova Teknoloji**. It combines a FastAPI backend, a locally served language model through Ollama, speech components, SQLite-backed conversation storage, and a browser-based 3D avatar interface.

> This repository documents the current implementation. Planned capabilities are not represented as finished features.

## Current features

- FastAPI backend and browser-based interface
- Local language-model integration through Ollama (`qwen2.5:3b` by default)
- Turkish speech-to-text integration using Faster Whisper (`base`, CPU, `int8`)
- Text-to-speech integration using Piper
- SQLite-backed conversation and memory storage
- Intent-aware response preparation and prompt/knowledge files
- Three.js-based frontend with a VRM avatar
- Health and status endpoints

## Technology stack

| Area | Technology |
|---|---|
| Backend | Python, FastAPI, Uvicorn |
| Local LLM runtime | Ollama |
| Default LLM | `qwen2.5:3b` |
| Speech-to-text | Faster Whisper |
| Text-to-speech | Piper |
| Storage | SQLite |
| Frontend | HTML, CSS, JavaScript, Three.js, VRM |

## Repository layout

```text
.
├── backend/
│   ├── intelligence/
│   ├── knowledge/
│   ├── memory/
│   ├── prompts/
│   ├── speech/
│   └── main.py
├── frontend/
│   ├── css/
│   ├── js/
│   └── index.html
├── requirements.txt
└── .gitignore
```

Local databases, generated audio, and model binaries are intentionally excluded from Git.

## Requirements

- Windows, Linux, or macOS
- Python 3.11
- [Ollama](https://ollama.com/)
- A machine with enough memory and compute resources for the selected local model

## Setup

### 1. Clone the repository

```bash
git clone https://github.com/34414921/isinova-ai.git
cd isinova-ai
```

### 2. Create and activate a virtual environment

**Windows PowerShell**

```powershell
py -3.11 -m venv .venv
.\.venv\Scripts\Activate.ps1
```

**Linux / macOS**

```bash
python3.11 -m venv .venv
source .venv/bin/activate
```

### 3. Install Python dependencies

```bash
python -m pip install --upgrade pip
pip install -r requirements.txt
```

### 4. Prepare Ollama

Install and start Ollama, then pull the default model:

```bash
ollama pull qwen2.5:3b
```

Make sure the Ollama service is running before starting the application.

### 5. Add optional model assets

Model files are not included in this repository. Obtain them separately and make sure their licenses permit your intended use.

**Piper voice model**

Place the matching model and its configuration sidecar here:

```text
backend/models/piper/ilkiz.onnx
backend/models/piper/ilkiz.onnx.json
```

The application can start without the Piper model, but text-to-speech will be unavailable.

**VRM avatar**

Place the avatar file here:

```text
frontend/models/isinova.vrm
```

The avatar is a separate asset and is not included in the repository.

The Faster Whisper `base` model is configured for CPU `int8` operation and is loaded by the speech component when needed. Its model files are managed by the underlying library rather than committed to this repository.

### 6. Run the application

Run this command from the repository root:

```bash
python -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
```

Open:

- Web interface: http://127.0.0.1:8000
- API documentation: http://127.0.0.1:8000/docs
- Status endpoint: http://127.0.0.1:8000/api/status
- Health endpoint: http://127.0.0.1:8000/api/health

## API endpoints

| Method | Endpoint | Purpose |
|---|---|---|
| GET | `/` | Serves the web interface |
| GET | `/api/status` | Application and component status |
| GET | `/api/health` | Health check |
| POST | `/api/transcribe` | Audio transcription |
| POST | `/api/speech` | Text-to-speech |
| POST | `/api/chat` | Chat completion |

Refer to `/docs` for request and response schemas.

## Configuration notes

The default model is currently declared in `backend/main.py`:

```python
OLLAMA_MODEL = "qwen2.5:3b"
```

Change it only to a model that is available in your local Ollama installation.

## Privacy and local data

Conversation and memory data are stored locally using SQLite. The database directory and generated audio are excluded from version control by `.gitignore`.

Do not commit:
- SQLite databases or user conversation data
- API keys, credentials, or environment-specific secrets
- Generated audio recordings
- Model binaries or assets unless their redistribution terms have been checked

## Project status and roadmap

Işınova AI is under active development. Features such as broader web research, PACS image interpretation, and autonomous model training should be considered future work unless they are explicitly implemented and documented in the source code.

## Organization

Developed by **Işınova Teknoloji**.

For project information, see the knowledge files in `backend/knowledge/`.
