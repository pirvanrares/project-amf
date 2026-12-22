"""Zero-dependency OpenAI-compatible HTTP client for open-weight models.

Works with any OpenAI-compatible `/chat/completions` endpoint:
  - Ollama:      http://localhost:11434/v1
  - LM Studio:   http://localhost:1234/v1
  - vLLM:        http://localhost:8000/v1
  - OpenRouter:  https://openrouter.ai/api/v1
  - Groq:        https://api.groq.com/openai/v1
  - Together AI: https://api.together.xyz/v1
"""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any

from amf.config import AgentModelConfig


class LLMClientError(RuntimeError):
    """Raised when an open-weight model endpoint fails or returns invalid data."""


class OpenAICompatClient:
    """Minimal HTTP client using only Python stdlib."""

    def __init__(self, timeout_seconds: int = 120) -> None:
        self.timeout_seconds = timeout_seconds

    def chat(
        self,
        agent_cfg: AgentModelConfig,
        system_prompt: str,
        user_prompt: str,
        json_mode: bool = False,
    ) -> str:
        endpoint = agent_cfg.base_url.rstrip("/") + "/chat/completions"
        payload: dict[str, Any] = {
            "model": agent_cfg.model,
            "temperature": agent_cfg.temperature,
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {"Content-Type": "application/json"}
        if agent_cfg.api_key:
            headers["Authorization"] = f"Bearer {agent_cfg.api_key}"

        req = urllib.request.Request(
            endpoint,
            data=json.dumps(payload).encode("utf-8"),
            headers=headers,
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_seconds) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", errors="replace")
            raise LLMClientError(
                f"HTTP {exc.code} from {endpoint} (model={agent_cfg.model}): {body[:500]}"
            ) from exc
        except urllib.error.URLError as exc:
            raise LLMClientError(
                f"Failed to reach {endpoint} (model={agent_cfg.model}): {exc.reason}"
            ) from exc

        try:
            data = json.loads(raw)
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError, json.JSONDecodeError) as exc:
            raise LLMClientError(f"Malformed response from {endpoint}: {raw[:500]}") from exc

        return str(content)


def extract_json_object(text: str) -> dict[str, Any]:
    """Extract a JSON object from raw model output, stripping Markdown fences."""
    cleaned = text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL)
    if fence_match:
        cleaned = fence_match.group(1).strip()
    else:
        start = cleaned.find("{")
        end = cleaned.rfind("}")
        if start != -1 and end != -1 and end > start:
            cleaned = cleaned[start : end + 1]
    parsed = json.loads(cleaned)
    if not isinstance(parsed, dict):
        raise ValueError("Expected top-level JSON object from model response.")
    return parsed
