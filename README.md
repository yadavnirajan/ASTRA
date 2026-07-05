# Astra

Astra is a desktop assistant prototype built with Python, Eel, and a web-based interface.

## Project structure

- [main.py](main.py) – application entry point
- [src/astra](src/astra) – reorganized Python package
- [frontend](frontend) – web assets and UI files
- [engine](engine) – compatibility wrapper for older imports

## Run

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python main.py
```

## AI Chat Setup

Astra can answer normal questions with either OpenAI or a local Ollama model.

### OpenAI

```bash
export OPENAI_API_KEY="your_api_key_here"
export OPENAI_MODEL="gpt-5.5"
export AI_PROVIDER="openai"
python main.py
```

### Ollama (local)

Make sure Ollama is installed and running locally, then set:

```bash
export AI_PROVIDER="ollama"
export OLLAMA_MODEL="llama3.2"
export OLLAMA_HOST="http://127.0.0.1:11434"
python main.py
```

You can also copy `.env.example` to `.env`. Astra will load the AI configuration from that file when it exists.

You can switch providers at runtime with commands like `use ollama` or `use openai`.

## Smart command understanding

Astra parses commands in two layers:

1. **Deterministic regex/alias matching** (instant, free) — handles exact phrasing like
   `open youtube`, `open insta`, `what time is it`, `clear chat`. Common shorthand is
   expanded automatically (`insta` → `instagram`, `code` → `vscode`, etc. — see
   `ALIASES` in [src/astra/config/settings.py](src/astra/config/settings.py)).
2. **LLM intent classification** (`src/astra/services/nlu_service.py`) — anything the
   regex layer can't confidently resolve (e.g. "could you open youtube for me", "remind
   me to call mom tomorrow at 5pm") is sent to the active AI provider (OpenAI or Ollama)
   with a strict JSON schema, extracting the intent, target, and — for reminders — the
   task text and time phrase. Low-confidence or failed classifications fall straight
   back to normal chat, so a flaky network or an unreachable Ollama server never breaks
   the assistant.

If your `OLLAMA_MODEL` is a "thinking"/reasoning model (e.g. `deepseek-r1`), it will be
slow and less consistent for structured classification. Set `OLLAMA_NLU_MODEL` in your
`.env` to a smaller, non-reasoning model to keep classification fast (~2-3s) — chat can
still use your preferred model.

## Current Features

- Opens the Astra desktop interface with Eel
- Plays a startup sound
- Shows an animated assistant orb
- Handles starter text commands through Python
- Answers normal questions with an OpenAI model when `OPENAI_API_KEY` is set
- Keeps short conversation history during the current app session
- Supports browser speech recognition when available
- Opens common websites and selected macOS apps
- Includes starter chat history and settings panels

## Starter Commands

- `help`
- `time`
- `date`
- `system`
- `open youtube`
- `open google`
- `open github`
- `open calculator`
- `open notes`
- `clear chat`
- Any normal question, once AI chat is configured
