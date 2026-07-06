# Astra Implementation Roadmap

## Phase 1 — Core command understanding
- [x] Regex/alias-based intent parsing for exact phrasing (fast path)
- [x] LLM-backed intent classifier (`IntentEngine`) as a fallback for natural,
      loosely-phrased commands the regex misses, with graceful degradation to
      plain chat when the LLM is unavailable/unsure
- [x] Route commands to the right action reliably
- [x] Tests around parsing, classification, and intent routing
      (`tests/test_intent_parser.py`, `tests/test_nlu_service.py`, `tests/test_intent_engine.py`)

## Phase 2 — Desktop automation
- [x] Richer app-launching/automation: quit/close apps, jump to System Settings panes
      (wifi/bluetooth/sound/display/battery/general)
- [x] System controls: volume (set/up/down/mute/unmute), screenshots (auto-revealed in
      Finder), lock screen, sleep display, restart/shut down/log out, empty Trash
- [x] Confirmation flow for destructive actions (`CommandHandler.pending_confirmation`) —
      restart/shutdown/log out, empty Trash, and clear notes always ask "are you sure?"
      first, whether triggered by exact phrase or natural language via the NLU layer
- [x] Productivity: quick notes (add/list/clear, persisted to `~/.astra/notes.txt`),
      copy-last-reply to clipboard, web search with engine selection (google/youtube/
      github/amazon/bing/duckduckgo)
- [x] Enriched `system` intent: battery %, free disk space, uptime
- [x] Dynamic app discovery (`app_discovery.py`): scans /Applications, /System/Applications,
      and ~/Applications so `open`/`quit` work for any installed app, not just a hardcoded
      list — typo-tolerant fuzzy matching with a confidence bar tuned high enough to avoid
      false matches between unrelated apps that share letters (e.g. "xcode" vs "Codex"),
      "did you mean" suggestions on no match, and installed-app-over-website priority when
      both exist (WhatsApp, Spotify)
- [x] Tests: `tests/test_system_control.py`, `tests/test_notes_service.py`,
      `tests/test_phase2_intents.py`, `tests/test_app_discovery.py`, `tests/test_open_app.py`,
      plus confirmation-flow coverage in `tests/test_command_handler.py`

## Phase 3 — Scheduling and reminders
- [x] Natural-language due-time parsing via `dateparser` (`remind me to call mom at 5pm`,
      `in 30 minutes`, `next monday at 9am`), with a custom fix for a dateparser bug where
      combined weekday+time phrases (e.g. "monday at 9am") resolve months off
- [x] Persisted reminders (`~/.astra/reminders.json`) that survive app restarts
- [x] Background scheduler thread (`reminder_service.start_scheduler`, checks every 20s)
      that fires native macOS notifications when reminders are due
- [x] Recurring reminders: `daily`/`weekly`, auto-rescheduled after firing; one-off
      reminders are dropped after firing
- [x] List (`show my reminders`) and cancel (`cancel reminder for <text>`) support
- [x] Tests: `tests/test_reminder_service.py` (parsing, persistence, due-check/recurrence
      logic), plus dispatch coverage in `tests/test_command_handler.py`
- [ ] Known limitation: macOS notification permission for the Python process running
      Astra must be granted once in System Settings → Notifications (documented in
      README) — without it, reminders still fire and are logged, just silently

## Phase 4 — File and document management
- [x] File opening (already existed): `open file`/`open folder`/`reveal in finder` with
      fuzzy resolution and suggestions
- [x] Folder browsing: `list files in <folder>`, `what's in my <folder>`, `browse <folder>`,
      reusing the same fuzzy resolution/suggestion logic (`document_service.list_folder`)
- [x] Document summarization: `summarize <file>` reads `.txt`/`.md`/`.csv`/`.json`/`.log`
      (plain text), `.pdf` (via `pypdf`), and `.docx` (via `python-docx`), truncates long
      documents (~12k chars), and summarizes via a one-off AI call that doesn't pollute
      chat history (`AIService.complete`)
- [x] Tests: `tests/test_document_service.py`, `tests/test_phase4_intents.py`, plus
      dispatch coverage in `tests/test_command_handler.py`

## Phase 5 — Email and communication
- [x] Gmail API integration (`email_service.py`) via OAuth 2.0 — `gmail.compose`/
      `gmail.send` scopes only, no inbox read access. Token cached at
      `~/.astra/gmail_token.json` after a one-time browser consent flow
- [x] `send_email` (always confirmed first — irreversible) and `draft_email` (no
      confirmation — safe, just saves a draft in Gmail for review)
- [x] NLU-driven slot extraction for recipient/subject/body (`email_subject`,
      `email_body` added to the classifier schema) since natural email phrasing has too
      much variation for regex; deterministic regex isn't used for these two intents
- [x] Local contact book (`contacts_service.py`, `~/.astra/contacts.json`): `add contact
      <name> as <email>`, `show my contacts` — resolves names to addresses so you don't
      have to say the recipient's email out loud every time
- [x] Tests: `tests/test_email_service.py`, `tests/test_contacts_service.py`,
      `tests/test_phase5_intents.py`, plus confirmation-flow/dispatch coverage in
      `tests/test_command_handler.py`
- [ ] Known limitation: requires the user to create their own Google Cloud OAuth
      credentials (documented in README) — this can't be provisioned automatically since
      it needs the user's own Google account

## Phase 6 — Cross-platform productivity
- Make the assistant usable across desktop and mobile contexts
- Package and polish the experience for final-year demo use
