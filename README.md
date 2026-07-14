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
`.env` to a smaller, non-reasoning model to keep classification fast — chat can still use
your preferred model. Classification latency scales with your hardware and prompt size;
on modest local hardware, expect a few seconds for natural-language commands that aren't
covered by the instant regex fast path (`NLU_CLASSIFY_TIMEOUT` defaults to 18s to absorb this).

## System control and productivity actions

Astra can control macOS directly and manage lightweight productivity data, on top of
opening sites/apps/files:

- **Volume**: `volume up`, `volume down`, `mute`, `unmute`, `set volume to 40`
- **Screen/display**: `take a screenshot` (saved to Desktop, revealed in Finder), `lock the
  screen`, `sleep display`
- **Power actions** (destructive — always confirmed first): `restart`, `shut down`, `log out`
- **Apps**: `quit <app>` / `close <app>`, `open wifi settings` (and bluetooth/sound/display/
  battery/general panes)
- **Trash** (destructive — confirmed first): `empty the trash`
- **Notes**: `note <text>` / `take a note that <text>`, `show my notes`, `clear notes`
  (destructive — confirmed first). Stored at `~/.astra/notes.txt`.
- **Clipboard**: `copy that` copies Astra's last reply
- **Web search**: `search google for <query>`, `search youtube for <query>`, `look up <query>`

Destructive actions (restart/shutdown/log out, emptying the Trash, clearing notes) always
ask "Are you sure? Say yes to confirm or no to cancel." before running — Astra never acts
on these without an explicit confirmation, whether typed or spoken.

### Opening any installed app

`open <app>` and `quit <app>` aren't limited to a hardcoded list. A small set of common apps
with tricky official names (e.g. `code` → Visual Studio Code, `chrome` → Google Chrome) are
mapped directly in [settings.py](src/astra/config/settings.py) for speed and correct
capitalization, but anything not in that list falls back to
[`app_discovery.py`](src/astra/services/app_discovery.py), which scans `/Applications`,
`/System/Applications`, and `~/Applications` for every `.app` actually installed on your
Mac and fuzzy-matches your request against the real list — so `open facetime`, `open app
store`, or any other installed app just works, with typo tolerance (`calculater` →
Calculator) and "did you mean" suggestions when nothing matches closely enough. The
match-confidence bar is deliberately picky: unrelated apps that happen to share the same
letters (e.g. an installed "Codex" vs. a request for "xcode") won't be silently opened —
they show up as a suggestion instead. When both a native app and a website exist for the
same name (WhatsApp, Spotify), the installed app always wins.

All of the above work both as exact phrases (instant, no LLM call) and as natural language
routed through the same NLU fallback described above (e.g. "could you turn the volume up a
little", "can you quit spotify for me").

## Reminders

Astra parses natural-language due times with [`dateparser`](https://pypi.org/project/dateparser/)
and persists reminders to `~/.astra/reminders.json`. A background thread (started in
`astra.main.start()`) checks every 20 seconds and fires a native macOS notification when a
reminder is due, then reschedules recurring ones (`daily`/`weekly`) or drops one-off ones.

- **Create**: `remind me to call mom at 5pm`, `remind me to submit the report tomorrow at
  5pm`, `set a reminder to take vitamins every day at 8am`
- **List**: `show my reminders`
- **Cancel**: `cancel reminder for call mom`

**Required one-time macOS setup**: the Python interpreter running Astra is its own app
identity to macOS, separate from Terminal — it needs its own notification permission. The
first time Astra tries to notify you, macOS creates an entry for it but the toggle may be
off by default. Go to **System Settings → Notifications**, find the Python entry, and
enable "Allow Notifications". Without this, reminders are still scheduled and stored
correctly — they just won't produce a visible banner when due.

## File browsing and document summaries

Astra can list folder contents and summarize documents, reusing the same fuzzy file/folder
resolution as `open file`/`open folder` (exact match first, then suggestions for close
matches).

- **Browse**: `list files in downloads`, `what's in my documents folder`, `browse downloads`
- **Summarize**: `summarize report.pdf`, `summarize the file notes.txt`, `give me a summary
  of quarterly_report.docx` — reads `.txt`/`.md`/`.csv`/`.json`/`.log`/`.pdf`/`.docx` files
  (via [`pypdf`](https://pypi.org/project/pypdf/) and
  [`python-docx`](https://pypi.org/project/python-docx/)) and asks the active AI provider
  for a concise summary. Long documents are truncated to the first ~12,000 characters, noted
  in the reply. Summarization uses a one-off AI call that does not pollute your chat history.

## Email (Gmail)

Astra can draft and send email through the Gmail API. Sending always requires
confirmation first ("Are you sure you want to send an email to X with subject Y? yes/no")
since it's irreversible — drafting does not, since it just saves a draft in Gmail for you
to review.

- **Draft** (safe, no confirmation): `draft an email to sarah@example.com about the
  project update, say we are on track`
- **Send** (requires confirmation): `email mom about the party, tell her it starts at 6pm`
- **Contacts**: `add contact mom as mom@example.com`, `show my contacts` — lets you refer
  to people by name instead of typing their email address every time. Stored at
  `~/.astra/contacts.json`. If a name isn't a saved contact, tell Astra the address
  directly (e.g. "email john@example.com saying...").

**Required one-time setup** (I can't do this part for you — it needs your own Google
account):
1. Go to the [Google Cloud Console](https://console.cloud.google.com/), create a project
   (or use an existing one), and enable the **Gmail API** under APIs & Services → Library.
2. Under APIs & Services → OAuth consent screen, set it up as **External**, and add your
   own Gmail address as a test user (the app won't be published/verified, so only test
   users can authorize it).
3. Under APIs & Services → Credentials, create an **OAuth client ID** of type **Desktop
   app**, and download the resulting JSON.
4. Save that file as `~/.astra/gmail_credentials.json`.
5. The first time you draft or send an email, a browser window opens for you to log in
   and grant access. The resulting token is cached at `~/.astra/gmail_token.json` so you
   won't need to repeat this step.

Until this is set up, draft/send commands reply with a clear "Gmail isn't set up yet"
message rather than failing silently.

## Wake word ("Hey Astra")

Astra listens continuously in the background (via the browser's Web Speech API in
`continuous` mode) for **"Hello Astra"**, **"Hey Astra"**, or bare **"Astra"** at the start
of an utterance — no need to click the mic button first.

- **Wake word + command in one breath** ("Hey Astra, what time is it") — strips the wake
  phrase and sends the rest straight through as a command.
- **Bare wake word alone** ("Astra") — switches into the same "Listening" state as the mic
  button and captures your next sentence as the command.
- **Pauses itself while Astra is speaking**, so it doesn't hear its own replies through the
  speakers and misfire on them, resuming automatically once the reply finishes.
- **Fires a native macOS notification** if the wake word triggers while the Astra window
  doesn't have focus (you're on another tab/app), so you know it heard you even when you
  can't see the window. Only fires when unfocused — if you're already looking at Astra,
  the reply is visible on screen and a banner would just be noise.

Two things worth knowing: mic permission is requested immediately on launch (listening
starts on page load, not just on a button click), and bare "Astra" is the most prone to
false triggers of the three since it's a single common-ish word — "Hey Astra"/"Hello
Astra" are more distinctive if that becomes an issue.

## Stopping a response mid-generation

A stop button appears next to the chat input while Astra is generating a reply, and cancels
the in-flight streaming response when clicked. This required `gevent.monkey.patch_all()`
(called at the very top of [main.py](main.py), before any other imports) — without it, Eel
dispatches each exposed call to its own gevent greenlet, but a blocking network call to
Ollama in one greenlet silently starves every other one, including the "stop" click, until
the whole response finishes. With monkey-patching applied, the stop click is processed
concurrently and `AIService.ask_stream` checks a cancel flag between each streamed chunk.

## Current Features

- Opens the Astra desktop interface with Eel
- Plays a startup sound
- Shows an animated assistant orb
- Handles starter text commands through Python
- Answers normal questions with an OpenAI or Ollama model
- Speaks replies back out loud when the command came from voice input
- Listens continuously for a wake word ("Hey Astra") and notifies you natively if it
  triggers while you're on another tab or app
- Keeps short conversation history during the current app session
- Supports browser speech recognition when available
- Opens common websites and selected macOS apps, with shorthand/alias support
- Controls system volume, screen lock/sleep, and power actions (with confirmation)
- Takes screenshots, manages quick notes, copies replies to the clipboard, and runs web searches
- Creates, lists, and cancels reminders with natural-language due times, and fires native
  macOS notifications when they're due (including recurring daily/weekly reminders)
- Browses folder contents and summarizes documents (.txt/.md/.csv/.json/.pdf/.docx)
- Drafts and sends email via Gmail (with confirmation before sending) and manages a simple
  local contact book
- Lets you stop a response while it's still generating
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
- `volume up` / `mute` / `take a screenshot` / `lock the screen`
- `note <text>` / `show my notes`
- `search google for <query>`
- `clear chat`
- Any normal question, once AI chat is configured
