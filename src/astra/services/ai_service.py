import base64
import json
import os
import threading
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

try:
    from openai import OpenAI
except ImportError:  # pragma: no cover - optional dependency
    OpenAI = None

from ..config.settings import (
    AI_PROVIDER,
    MAX_HISTORY_ITEMS,
    OLLAMA_HOST,
    OLLAMA_KEEP_ALIVE,
    OLLAMA_MODEL,
    OPENAI_MODEL,
    PLACEHOLDER_KEYS,
)


def _describe_ollama_http_error(error):
    """Best-effort extraction of Ollama's actual error message from an HTTPError's
    response body - Ollama sometimes double-encodes it as a JSON string nested inside
    another JSON string (confirmed live, e.g. its "image input is not supported" error
    for a non-vision model). Falls back to the raw body, then the exception's own
    string form, rather than ever raising."""
    try:
        body = error.read().decode("utf-8", errors="ignore")
    except Exception:
        return str(error)

    text = body
    for _ in range(2):  # unwrap up to two levels of nested JSON-encoded error text
        try:
            parsed = json.loads(text)
        except (ValueError, TypeError):
            break
        inner = parsed.get("error") if isinstance(parsed, dict) else None
        if isinstance(inner, str):
            text = inner
            continue
        if isinstance(inner, dict):
            text = inner.get("message", text)
        break
    return text or str(error)


class AIService:
    def __init__(self):
        self.conversation_history = []
        self.provider = AI_PROVIDER.lower() if AI_PROVIDER else "ollama"
        self._cancel_event = threading.Event()

    def reset_cancel(self):
        self._cancel_event.clear()

    def cancel(self):
        self._cancel_event.set()

    def _reply(self, message, action=None, ok=True):
        return {"ok": ok, "message": message, "action": action}

    def _remember(self, role, content):
        self.conversation_history.append({"role": role, "content": content})
        del self.conversation_history[:-MAX_HISTORY_ITEMS]

    def set_provider(self, provider):
        normalized = (provider or "").strip().lower()
        if normalized not in {"openai", "ollama"}:
            return self._reply("Use either openai or ollama as the AI provider.", ok=False)

        self.provider = normalized
        os.environ["AI_PROVIDER"] = normalized
        return self.get_status()

    def _get_ollama_model(self):
        return os.getenv("OLLAMA_MODEL", OLLAMA_MODEL)

    def _get_ollama_host(self):
        return os.getenv("OLLAMA_HOST", OLLAMA_HOST)

    def set_model(self, model_name):
        normalized = (model_name or "").strip()
        if not normalized:
            return self._reply("Choose a valid Ollama model name.", ok=False)

        os.environ["OLLAMA_MODEL"] = normalized
        return self._reply(f"Ollama model set to {normalized}.", action="model_changed")

    def get_model(self):
        return self._get_ollama_model()

    def get_provider(self):
        return self.provider

    def get_available_models(self):
        if self.provider != "ollama":
            return []

        request = Request(
            f"{self._get_ollama_host()}/api/tags",
            headers={"Content-Type": "application/json"},
            method="GET",
        )

        try:
            with urlopen(request, timeout=15) as response:
                content = response.read().decode("utf-8")
                payload = json.loads(content) if content else {}
        except (HTTPError, URLError, TimeoutError, ValueError):
            return []

        models = payload.get("models", [])
        return [model.get("name", "") for model in models if model.get("name")]

    def is_configured(self):
        if self.provider == "ollama":
            return True

        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        return api_key not in PLACEHOLDER_KEYS and OpenAI is not None

    def _build_messages(self, user_message):
        return [
            {
                "role": "system",
                "content": (
                    "You are Astra, a concise, friendly desktop assistant. "
                    "Help the user directly. Keep answers clear and useful."
                ),
            },
            *self.conversation_history,
            {"role": "user", "content": user_message},
        ]

    def _call_openai(self, messages):
        if OpenAI is None:
            return self._reply("Install the OpenAI package first: pip install -r requirements.txt", ok=False)

        if not self.is_configured():
            return self._reply(
                "AI chat is ready, but OPENAI_API_KEY is not set to a real key yet. Add your API key and restart Astra.",
                ok=False,
            )

        client = OpenAI()

        try:
            response = client.responses.create(model=OPENAI_MODEL, input=messages)
        except Exception as error:
            return self._reply(f"OpenAI request failed: {error}", ok=False)

        answer = getattr(response, "output_text", "") or "I did not receive a text answer."
        return self._reply(answer, action="ai_chat")

    def _call_ollama(self, messages, timeout=30):
        if not self.is_configured():
            return self._reply(
                "Ollama is selected, but the local Ollama server is not available. Start Ollama and ensure the model is installed.",
                ok=False,
            )

        payload = {
            "model": self.get_model(),
            "messages": messages,
            "stream": False,
            "keep_alive": OLLAMA_KEEP_ALIVE,
        }
        request = Request(
            f"{self._get_ollama_host()}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=timeout) as response:
                content = response.read().decode("utf-8")
                result = json.loads(content) if content else {}
        except HTTPError as error:
            return self._reply(f"Ollama request failed: {_describe_ollama_http_error(error)}", ok=False)
        except (URLError, TimeoutError, ValueError) as error:
            return self._reply(f"Ollama request failed: {error}", ok=False)

        answer = result.get("message", {}).get("content", "") or "I did not receive a text answer."
        return self._reply(answer, action="ai_chat")

    def _ask_openai(self, user_message):
        response = self._call_openai(self._build_messages(user_message))
        if response["ok"]:
            self._remember("user", user_message)
            self._remember("assistant", response["message"])
        return response

    def _ask_ollama(self, user_message):
        response = self._call_ollama(self._build_messages(user_message))
        if response["ok"]:
            self._remember("user", user_message)
            self._remember("assistant", response["message"])
        return response

    def complete(self, system_prompt, user_message, timeout=60):
        """One-off completion that does not touch conversation history — for tasks
        like document summarization where the input shouldn't pollute chat memory."""
        messages = [
            {"role": "system", "content": system_prompt},
            {"role": "user", "content": user_message},
        ]
        if self.provider == "ollama":
            return self._call_ollama(messages, timeout=timeout)
        return self._call_openai(messages)

    def describe_image(self, image_path, prompt="Describe what's visible on this screen in a few clear, concise sentences."):
        """One-off vision completion (same "don't pollute chat memory" reasoning as
        complete()) - builds the provider-appropriate message shape for an image and
        forwards it to the existing _call_ollama/_call_openai, which are generic
        message forwarders with no assumption that content is a plain string."""
        try:
            image_bytes = Path(image_path).read_bytes()
        except OSError as error:
            return self._reply(f"Could not read the screenshot: {error}", ok=False)

        b64 = base64.b64encode(image_bytes).decode("ascii")

        if self.provider == "ollama":
            messages = [{"role": "user", "content": prompt, "images": [b64]}]
            response = self._call_ollama(messages, timeout=90)
            # Confirmed live: a non-vision model (e.g. deepseek-r1) fails this request
            # with an unhelpful generic "HTTP Error 500" unless _call_ollama's error
            # detail extraction surfaces Ollama's real message - give a clean,
            # actionable message instead of whatever raw text made it through.
            if not response["ok"] and "image" in response["message"].lower():
                return self._reply(
                    f"The current model ({self.get_model()}) does not support images. "
                    "Switch to a vision-capable model and try again.",
                    ok=False,
                )
            return response

        messages = [{
            "role": "user",
            "content": [
                {"type": "input_text", "text": prompt},
                {"type": "input_image", "image_url": f"data:image/png;base64,{b64}"},
            ],
        }]
        return self._call_openai(messages)

    def ask_stream(self, user_message, chunk_callback):
        if not self.is_configured():
            chunk_callback("Ollama is selected, but the local Ollama server is not available. Start Ollama and ensure the model is installed.")
            return self._reply("Ollama is selected, but the local Ollama server is not available. Start Ollama and ensure the model is installed.", ok=False)

        payload = {
            "model": self.get_model(),
            "messages": self._build_messages(user_message),
            "stream": True,
            "keep_alive": OLLAMA_KEEP_ALIVE,
        }
        request = Request(
            f"{self._get_ollama_host()}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        stopped = False
        try:
            with urlopen(request, timeout=60) as response:
                buffer = []
                for line in response:
                    if self._cancel_event.is_set():
                        stopped = True
                        break
                    if not line:
                        continue
                    try:
                        event = json.loads(line.decode("utf-8"))
                    except ValueError:
                        continue
                    content = event.get("message", {}).get("content", "")
                    if content:
                        buffer.append(content)
                        chunk_callback(content)
                        if content and content[-1] not in {" ", "\n"}:
                            import time
                            time.sleep(0.03)
        except (HTTPError, URLError, TimeoutError, ValueError) as error:
            chunk_callback(f"Ollama request failed: {error}")
            return self._reply(f"Ollama request failed: {error}", ok=False)

        answer = "".join(buffer).strip()
        if stopped:
            answer = answer or "Stopped."
            self._remember("user", user_message)
            self._remember("assistant", answer)
            return self._reply(answer, action="ai_chat_stopped")

        answer = answer or "I did not receive a text answer."
        self._remember("user", user_message)
        self._remember("assistant", answer)
        return self._reply(answer, action="ai_chat")

    def ask(self, user_message):
        if self.provider == "ollama":
            return self._ask_ollama(user_message)
        return self._ask_openai(user_message)

    def clear_history(self):
        self.conversation_history.clear()

    def get_status(self):
        if self.provider == "ollama":
            return self._reply(
                f"AI chat is using Ollama with model {self.get_model()} at {self._get_ollama_host()}.",
                action="status",
            )

        if self.is_configured():
            return self._reply(f"AI chat is connected using {OPENAI_MODEL}.", action="status")

        if OpenAI is None:
            return self._reply("OpenAI package is not installed yet.", action="status", ok=False)

        return self._reply("AI chat is waiting for a real OPENAI_API_KEY.", action="status", ok=False)
