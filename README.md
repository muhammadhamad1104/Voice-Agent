# NeonAgent

> **Local-first voice desktop agent** that controls your own PC with explicit consent.  
> Built with Python 3.11+, LangGraph, FastAPI, FastMCP, PySide6.

---

## Architecture Overview

```
┌──────────────────────────────────────────────────────────────┐
│                      NeonAgent                                │
│                                                               │
│  ┌─────────┐   ┌──────────┐   ┌───────────┐   ┌──────────┐  │
│  │  Audio   │──▶│   STT    │──▶│ Orchestr. │──▶│   TTS    │  │
│  │ (mic+VAD)│   │(Whisper) │   │(LangGraph)│   │(pyttsx3) │  │
│  └─────────┘   └──────────┘   └─────┬─────┘   └──────────┘  │
│                                      │                        │
│                              ┌───────▼────────┐              │
│                              │  LLM Router    │              │
│                              │ Gemini → Groq  │              │
│                              └───────┬────────┘              │
│                                      │                        │
│                    ┌─────────────────┼─────────────────┐     │
│                    ▼                 ▼                  ▼     │
│              ┌──────────┐   ┌──────────┐   ┌──────────────┐  │
│              │ Desktop  │   │  Files   │   │   System     │  │
│              │  Tools   │   │  Tools   │   │   Tools      │  │
│              └──────────┘   └──────────┘   └──────────────┘  │
│                                                               │
│  ┌──────────┐   ┌──────────┐   ┌─────────┐                  │
│  │ FastAPI  │   │  SQLite  │   │ PySide6 │                  │
│  │ (local)  │   │ (audit)  │   │(overlay)│                  │
│  └──────────┘   └──────────┘   └─────────┘                  │
└──────────────────────────────────────────────────────────────┘
```

### Key Design Decisions

| Principle | Implementation |
|-----------|---------------|
| **Local-first** | All services bind to `127.0.0.1` only |
| **Fail-closed** | Planner output is JSON-schema validated; unknown tools are denied |
| **Allowlisting** | Only pre-registered tools can execute; no arbitrary command execution |
| **Confirmation gates** | High-risk actions (delete, shell, shutdown) require explicit user approval |
| **Observability** | Structured JSON logs, trace IDs, SQLite audit log of every tool call |
| **Provider routing** | Gemini API primary → Groq API fallback; secrets via env vars only |
| **Dry-run mode** | Simulates all tool calls for CI/testing without side effects |

---

## Quick Start

### Prerequisites

- Python 3.11+
- Windows 10/11 (primary target; macOS/Linux have stubs)
- API keys for Gemini and/or Groq

### Installation

```powershell
cd neonagent

# Create virtual environment
python -m venv .venv
.venv\Scripts\Activate.ps1

# Install with dev dependencies
pip install -e ".[dev]"

# Copy and configure environment
cp .env.example .env
# Edit .env with your API keys
```

### Running

```powershell
# Full application (API + overlay UI)
python -m neonagent

# API server only
uvicorn neonagent.api:app --host 127.0.0.1 --port 9300 --reload

# Dry-run mode (no real tool execution)
python neonagent/scripts/dry_run.py

# Test overlay UI standalone
python neonagent/scripts/test_overlay.py
```

### Using the API

```powershell
# Health check
curl http://127.0.0.1:9300/v1/health

# Send a command
curl -X POST http://127.0.0.1:9300/v1/chat `
  -H "Content-Type: application/json" `
  -d '{"message": "Open notepad"}'

# List allowed tools
curl http://127.0.0.1:9300/v1/tools

# View audit log
curl http://127.0.0.1:9300/v1/audit

# Swagger docs
# Open: http://127.0.0.1:9300/docs
```

### Running Tests

```powershell
# All tests (dry-run mode enforced)
pytest neonagent/tests/ -v

# Unit tests only
pytest neonagent/tests/unit/ -v

# Integration tests only
pytest neonagent/tests/integration/ -v -m integration

# With coverage
pytest neonagent/tests/ -v --cov=neonagent --cov-report=term-missing
```

---

## Project Structure

```
neonagent/
├── neonagent/
│   ├── __init__.py            # Package root
│   ├── __main__.py            # CLI entry point
│   ├── app.py                 # Bootstrap (API + UI)
│   ├── api.py                 # FastAPI local service
│   │
│   ├── core/
│   │   ├── __init__.py
│   │   ├── settings.py        # Centralised config from env vars
│   │   ├── schemas.py         # Pydantic schemas (PlannerOutput, AuditRecord, etc.)
│   │   ├── policies.py        # Safety policies, allowlisting, blocked patterns
│   │   ├── router.py          # LLM adapter interface (Gemini/Groq routing)
│   │   ├── orchestrator.py    # LangGraph state machine
│   │   └── logging.py         # Structured JSON logging
│   │
│   ├── audio/
│   │   ├── __init__.py
│   │   ├── mic.py             # Microphone capture (sounddevice)
│   │   ├── vad.py             # Voice Activity Detection (WebRTC)
│   │   └── wake_word.py       # Wake-word detection
│   │
│   ├── stt/
│   │   ├── __init__.py
│   │   └── transcription.py   # Whisper (local) + Groq Whisper (API)
│   │
│   ├── tts/
│   │   ├── __init__.py
│   │   └── synthesis.py       # pyttsx3 (offline) + edge-tts (neural)
│   │
│   ├── mcp_servers/
│   │   ├── __init__.py
│   │   ├── base.py            # MCP tool registration
│   │   ├── desktop.py         # App control, keyboard, volume, screenshot
│   │   ├── files.py           # File I/O with path validation
│   │   ├── browser.py         # Open URLs, web search
│   │   └── system.py          # Processes, shell, shutdown, restart
│   │
│   ├── ui/
│   │   ├── __init__.py
│   │   └── overlay.py         # PySide6 neon circle indicator
│   │
│   ├── storage/
│   │   ├── __init__.py
│   │   └── database.py        # SQLite audit log + conversations
│   │
│   ├── tests/
│   │   ├── conftest.py        # Shared fixtures (force dry-run)
│   │   ├── unit/
│   │   │   ├── test_policies.py
│   │   │   ├── test_schemas.py
│   │   │   ├── test_router.py
│   │   │   ├── test_audio.py
│   │   │   ├── test_files.py
│   │   │   └── test_database.py
│   │   └── integration/
│   │       └── test_api.py
│   │
│   └── scripts/
│       ├── dry_run.py         # Launch in simulation mode
│       └── test_overlay.py    # Test overlay UI
│
├── pyproject.toml             # Project metadata + deps
├── Makefile                   # Task runner
├── .env.example               # Environment template
├── .gitignore
└── README.md                  # ← You are here
```

---

## Agent State Machine (LangGraph)

```
 ┌────────┐
 │RECEIVE │  (user text / transcription)
 └───┬────┘
     ▼
 ┌────────┐     Policy          ┌─────────────┐
 │  PLAN  │────denied──────────▶│   RESPOND   │
 └───┬────┘                     │  (error msg) │
     │                          └──────────────┘
     │ Policy OK
     ▼
 ┌────────────┐   needs_confirm   ┌───────────┐
 │ CHECK RISK │──────────────────▶│  AWAIT    │
 └─────┬──────┘                   │ CONFIRM   │
       │ no confirmation needed   └─────┬─────┘
       ▼                                │ user confirms
 ┌──────────┐                          │
 │ EXECUTE  │◀─────────────────────────┘
 └─────┬────┘
       ▼
 ┌──────────┐
 │ RESPOND  │ → audit log → TTS → done
 └──────────┘
```

---

## Allowed Tools

| Tool | Risk | Confirmation | Description |
|------|------|-------------|-------------|
| `open_application` | Low | No | Open an installed app |
| `close_application` | Low | No | Close a running app |
| `set_volume` | Low | No | Set system volume 0-100 |
| `type_text` | Low | No | Type text at cursor |
| `press_keys` | Low | No | Press keyboard shortcut |
| `read_file` | Low | No | Read file contents |
| `write_file` | Medium | **Yes** | Write to a file |
| `list_directory` | Low | No | List directory contents |
| `delete_file` | **High** | **Yes** | Delete a file |
| `move_file` | Medium | **Yes** | Move/rename a file |
| `create_directory` | Low | No | Create a directory |
| `open_url` | Low | No | Open URL in browser |
| `search_web` | Low | No | Web search |
| `screenshot` | Low | No | Take a screenshot |
| `run_shell` | **High** | **Yes** | Run a shell command |
| `shutdown` | **High** | **Yes** | Shutdown the PC |
| `restart` | **High** | **Yes** | Restart the PC |
| `lock_screen` | Low | No | Lock the workstation |
| `get_system_info` | Low | No | System information |
| `get_running_processes` | Low | No | List processes |
| `kill_process` | Medium | **Yes** | Kill a process |

---

## Threat Model

### What NeonAgent will NOT do

| Threat | Mitigation |
|--------|-----------|
| **Remote access** | All services bind to `127.0.0.1`; no public endpoints |
| **Arbitrary code execution** | Shell commands require confirmation + pattern block list |
| **Credential capture / keylogging** | Explicitly blocked in policy patterns; tool not registered |
| **Stealth operation** | UI overlay always visible; all actions logged to audit DB |
| **Persistence / autostart** | Registry Run key and schtasks creation are blocked patterns |
| **Privilege escalation** | No UAC bypass; no `net user /add`; no service installation |
| **Data exfiltration** | No outbound data tools beyond web search (user-visible browser) |
| **File system damage** | System paths (Windows, Program Files, /usr, /etc) are blocked |
| **Encoded/obfuscated commands** | PowerShell `-enc` and download-execute chains are blocked |
| **Unbounded execution** | Shell commands length-capped (default: 500 chars) |
| **Secret leakage** | API keys from env vars only; never logged or exposed via API |

### Blocked Shell Patterns

The following patterns are **always denied**, even with user confirmation:

- `rm -rf /` – destructive root wipe
- `format <drive>:` – drive formatting
- `mimikatz`, `lazagne` – credential extraction tools
- `keylog*`, `screen*capture*stealth` – surveillance tools
- `net user ... /add` – OS user creation
- `reg add/delete ...\\Run` – persistence via registry
- `schtasks /create` – scheduled task creation
- `powershell -enc` – encoded PowerShell commands
- `Invoke-WebRequest ... | iex` – download-and-execute

### Trust Boundary

```
┌─────────────────────────────────────────────┐
│              User's Local Machine            │
│                                              │
│  ┌──────────┐  All traffic   ┌───────────┐  │
│  │ NeonAgent│◄──localhost───▶│  User's   │  │
│  │  API     │   only         │  Browser  │  │
│  └────┬─────┘                └───────────┘  │
│       │                                      │
│       │ HTTPS (outbound only)                │
│       ▼                                      │
│  ┌──────────┐                                │
│  │ Gemini / │  API keys via env vars         │
│  │ Groq API │  No user data sent beyond      │
│  └──────────┘  the natural language prompt    │
└─────────────────────────────────────────────┘
```

---

## Configuration

All configuration is via environment variables (`.env` file):

| Variable | Default | Description |
|----------|---------|-------------|
| `GEMINI_API_KEY` | *(required)* | Google Gemini API key |
| `GROQ_API_KEY` | *(required)* | Groq API key |
| `GEMINI_MODEL` | `gemini-2.0-flash` | Gemini model to use |
| `GROQ_MODEL` | `llama-3.3-70b-versatile` | Groq model (fallback) |
| `WHISPER_MODEL` | `base` | Whisper model size |
| `TTS_ENGINE` | `pyttsx3` | TTS engine (`pyttsx3` or `edge-tts`) |
| `HOST` | `127.0.0.1` | API bind address (**keep localhost!**) |
| `PORT` | `9300` | API port |
| `DRY_RUN` | `false` | Simulate tool calls without side effects |
| `MAX_SHELL_CMD_LEN` | `500` | Max shell command length |
| `LOG_LEVEL` | `INFO` | Logging level |
| `LOG_FORMAT` | `json` | Log format (`json` or `console`) |
| `AUDIT_DB_PATH` | `audit.db` | SQLite audit database path |

---

## Development

```powershell
# Install dev dependencies
pip install -e ".[dev]"

# Run linter
ruff check neonagent/

# Auto-format
ruff format neonagent/

# Type check
mypy neonagent/

# Run all tests
pytest neonagent/tests/ -v
```

---

## License

MIT
