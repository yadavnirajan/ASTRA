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
- Add richer app-launching and automation actions
- Expand system controls for common productivity tasks

## Phase 3 — Scheduling and reminders
- Add reminder creation and notification support
- Support recurring tasks and calendar-style reminders

## Phase 4 — File and document management
- Add file browsing, opening, and document summarization support

## Phase 5 — Email and communication
- Add draft and send email flows with user confirmation
- Support contact and message helpers

## Phase 6 — Cross-platform productivity
- Make the assistant usable across desktop and mobile contexts
- Package and polish the experience for final-year demo use
