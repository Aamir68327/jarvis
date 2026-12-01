# JARVIS Ã¢â‚¬â€ Windows AI Assistant

> A production-grade, multimodal AI operating system layer for Windows 11.

## Quick Start

### Prerequisites

- Python 3.11+
- Docker Desktop (for PostgreSQL, Redis, Qdrant, Ollama)
- NVIDIA GPU (recommended, not required)
- Microphone and speakers
- Windows 11

### Installation

```powershell
# 1. Clone and enter the project
cd jarvis

# 2. Copy environment config
Copy-Item .env.example .env
# Edit .env with your API keys and preferences

# 3. Start infrastructure services
docker compose up -d postgres redis qdrant ollama

# 4. Create virtual environment and install
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -e ".[dev]"

# 5. Initialize database
python -m alembic upgrade head

# 6. Download AI models
python scripts/download_models.py

# 7. Install Playwright browsers
playwright install chromium

# 8. Start JARVIS
jarvis
# or: python -m jarvis
```

### Docker (Full Stack)

```powershell
docker compose up -d
```

## Architecture

JARVIS is built as a modular system with 10 subsystems:

| Subsystem | Description |
|-----------|-------------|
| **Voice** | Wake word, STT, TTS, interruption handling |
| **Intelligence** | Planning, reasoning, reflection, orchestration |
| **Memory** | Short-term, long-term, semantic, episodic, RAG |
| **Vision** | Camera, screen capture, OCR, object detection |
| **Computer** | Mouse, keyboard, apps, windows, browser |
| **Agents** | Research, coding, email, planning, automation |
| **Tools** | Files, shell, browser, search, APIs |
| **Smart Home** | Home Assistant, IoT, device discovery |
| **Security** | Permissions, audit, encryption, sandboxing |
| **Personality** | Persona, context, humor, modes |

## API

The REST API runs on `http://localhost:8000`.

- API Docs: `http://localhost:8000/docs`
- WebSocket: `ws://localhost:8000/ws`

## Development

```powershell
# Run tests
pytest tests/ -v

# Run with coverage
pytest tests/ --cov=jarvis --cov-report=html

# Lint
ruff check jarvis/

# Type check
mypy jarvis/

# Security scan
bandit -r jarvis/ -ll
```

## License

MIT
wsl --shutdown
Start-Service com.docker.service