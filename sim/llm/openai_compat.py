from __future__ import annotations

from dataclasses import dataclass
import json
import os
from urllib import error, request


@dataclass(frozen=True)
class ProviderResult:
    ok: bool
    text: str = ""
    model: str = ""
    error: str = ""
    usage: dict[str, int] | None = None


class OpenAICompatProvider:
    """Small, dependency-free adapter for OpenAI-compatible chat gateways."""

    def __init__(self, base_url: str | None = None, api_key: str | None = None, model: str | None = None, timeout: float = 15.0) -> None:
        self.base_url = (base_url or os.getenv("LLM_BASE_URL", "http://127.0.0.1:3001/v1")).rstrip("/")
        self.api_key = api_key if api_key is not None else os.getenv("LLM_API_KEY", "")
        self.model = model or os.getenv("LLM_MODEL", "auto")
        self.timeout = timeout

    def chat(self, messages: list[dict[str, str]], *, model: str | None = None, max_tokens: int = 256, temperature: float = 0.0) -> ProviderResult:
        payload = {"model": model or self.model, "messages": messages, "max_tokens": max_tokens, "temperature": temperature}
        headers = {"Content-Type": "application/json"}
        if self.api_key:
            headers["Authorization"] = f"Bearer {self.api_key}"
        request_obj = request.Request(f"{self.base_url}/chat/completions", data=json.dumps(payload).encode(), headers=headers, method="POST")
        try:
            with request.urlopen(request_obj, timeout=self.timeout) as response:
                body = json.loads(response.read().decode())
            choices = body.get("choices", [])
            text = choices[0].get("message", {}).get("content", "") if choices else ""
            if not text:
                return ProviderResult(False, error="provider returned no message")
            usage = body.get("usage")
            return ProviderResult(True, text=text, model=body.get("model", ""), usage=usage if isinstance(usage, dict) else None)
        except (TimeoutError, error.URLError) as exc:
            return ProviderResult(False, error=f"gateway unavailable: {exc}")
        except (ValueError, KeyError, IndexError) as exc:
            return ProviderResult(False, error=f"invalid gateway response: {exc}")

