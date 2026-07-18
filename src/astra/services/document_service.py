import os
from pathlib import Path

from .system_service import _format_suggestions, _resolve_path, _search_related_paths

# Keep well within local-model context budgets; long documents get a truncation note.
MAX_CHARS_FOR_SUMMARY = 12000
TEXT_EXTENSIONS = {".txt", ".md", ".markdown", ".csv", ".json", ".log", ".py", ".js", ".html", ".css"}

SUMMARY_SYSTEM_PROMPT = (
    "You are a precise summarization assistant. Summarize documents clearly and concisely "
    "in plain language, using a few sentences or short bullet points. Do not add information "
    "that is not present in the document."
)


def _reply(message, action=None, ok=True, **kwargs):
    payload = {"ok": ok, "message": message, "action": action}
    payload.update(kwargs)
    return payload


def _read_pdf(path):
    from pypdf import PdfReader

    reader = PdfReader(path)
    pages = [page.extract_text() or "" for page in reader.pages]
    return "\n".join(page for page in pages if page)


def _read_docx(path):
    import docx

    document = docx.Document(path)
    return "\n".join(paragraph.text for paragraph in document.paragraphs)


def _read_text_file(path):
    return Path(path).read_text(encoding="utf-8", errors="ignore")


def extract_text(path):
    ext = Path(path).suffix.lower()
    try:
        if ext == ".pdf":
            return _read_pdf(path), None
        if ext == ".docx":
            return _read_docx(path), None
        if ext in TEXT_EXTENSIONS or not ext:
            return _read_text_file(path), None
        return None, f"I do not know how to read {ext} files yet. I can read .txt, .md, .csv, .json, .pdf, and .docx."
    except Exception as error:
        return None, f"Could not read the file: {error}"


def _find_or_suggest(query, path_type):
    resolved = _resolve_path(query, path_type=path_type, allow_fuzzy=False)
    if resolved:
        return resolved, None

    suggestions = _search_related_paths(query, path_type=path_type, limit=5)
    if suggestions:
        items = "\n".join(f"- {os.path.basename(item[2])}" for item in suggestions)
        return None, _reply(
            f"I could not find that exact {path_type}. Did you mean one of these?\n{items}",
            action="search_results",
            ok=False,
            suggestions=_format_suggestions(suggestions),
        )

    return None, _reply(f"Could not find {path_type}: {query}", ok=False)


def summarize_file(query, ai_service):
    p = (query or "").strip()
    if not p:
        return _reply("Tell me which file to summarize.", ok=False)

    resolved, error_reply = _find_or_suggest(p, "file")
    if not resolved:
        return error_reply

    text, error = extract_text(resolved)
    if error:
        return _reply(error, ok=False)

    text = (text or "").strip()
    if not text:
        return _reply(f"{os.path.basename(resolved)} does not seem to have any readable text in it.", ok=False)

    truncated = text[:MAX_CHARS_FOR_SUMMARY]
    was_truncated = len(text) > MAX_CHARS_FOR_SUMMARY

    prompt = (
        "Summarize the following document in a few clear, concise sentences or bullet points, "
        f"focused on what a busy reader needs to know:\n\n{truncated}"
    )
    response = ai_service.complete(SUMMARY_SYSTEM_PROMPT, prompt, timeout=90)
    if not response["ok"]:
        return response

    suffix = " (based on the first portion of a long document)" if was_truncated else ""
    summary_text = response["message"].strip()
    return _reply(
        f"Summary of {os.path.basename(resolved)}{suffix}:\n\n{summary_text}",
        action="summarize_file",
    )


def summarize_screen(ai_service):
    from .system_control import capture_screen_to_temp

    path, error = capture_screen_to_temp()
    if error:
        return error

    try:
        response = ai_service.describe_image(path)
    finally:
        Path(path).unlink(missing_ok=True)

    if not response["ok"]:
        return response
    return _reply(response["message"].strip(), action="summarize_screen")


def list_folder(query, limit=25):
    p = (query or "").strip()
    if not p or p in {".", "here", "current folder", "current directory"}:
        resolved = os.getcwd()
    else:
        resolved, error_reply = _find_or_suggest(p, "folder")
        if not resolved:
            return error_reply

    if not os.path.isdir(resolved):
        return _reply(f"{resolved} is not a folder.", ok=False)

    try:
        entries = sorted(e for e in os.listdir(resolved) if not e.startswith("."))
    except OSError as error:
        return _reply(f"Could not read folder: {error}", ok=False)

    folder_label = os.path.basename(resolved.rstrip(os.sep)) or resolved
    if not entries:
        return _reply(f"{folder_label} is empty.", action="list_folder")

    shown = entries[:limit]
    lines = []
    for name in shown:
        is_dir = os.path.isdir(os.path.join(resolved, name))
        lines.append(f"- {name}{'/' if is_dir else ''}")

    suffix = f"\n...and {len(entries) - limit} more" if len(entries) > limit else ""
    count = len(entries)
    item_word = "item" if count == 1 else "items"
    return _reply(
        f"Contents of {folder_label}:\n" + "\n".join(lines) + suffix,
        action="list_folder",
        speech=f"{folder_label} has {count} {item_word}. I've listed them in the chat.",
    )
