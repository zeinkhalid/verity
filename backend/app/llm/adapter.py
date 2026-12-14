"""Lightweight OpenAI-compatible LLM adapter (Gemini primary + Ollama optional fallback).

Uses `httpx` directly against standard `/chat/completions` endpoints so VERITY
works seamlessly with Gemini, OpenAI, and local Ollama without heavy SDK bloat.
"""

from __future__ import annotations

import json
import os
import re
from dataclasses import dataclass
from typing import Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings, settings as default_settings

T = TypeVar("T", bound=BaseModel)

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)


class LLMError(RuntimeError):
    """Raised when an LLM request fails or returns invalid structured output."""


class StructuredLLMClient(Protocol):
    """Protocol implemented by real and fake LLM adapters."""

    def complete_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        temperature: float = 0.0,
    ) -> str: ...

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        model: str | None = None,
        temperature: float = 0.0,
    ) -> T: ...


@dataclass(frozen=True)
class ProviderEndpoint:
    base_url: str
    api_key: str
    model_name: str


def resolve_provider_endpoint(
    model_spec: str,
    *,
    default_provider: str = "gemini",
) -> ProviderEndpoint:
    """Resolve provider base URL, API key, and wire model name from a spec like 'gemini/gemini-2.5-flash'."""
    if "/" in model_spec:
        provider, wire_model = model_spec.split("/", 1)
    else:
        provider, wire_model = default_provider, model_spec

    provider = provider.strip().lower()

    if provider == "gemini":
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set in environment.")
        return ProviderEndpoint(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            api_key=api_key,
            model_name=wire_model,
        )

    if provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise LLMError("OPENAI_API_KEY is not set in environment.")
        return ProviderEndpoint(
            base_url=os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1").rstrip("/"),
            api_key=api_key,
            model_name=wire_model,
        )

    if provider == "ollama":
        base = os.getenv("OLLAMA_API_BASE", "http://localhost:11434").rstrip("/")
        if not base.endswith("/v1"):
            base = f"{base}/v1"
        return ProviderEndpoint(
            base_url=base,
            api_key="ollama",
            model_name=wire_model,
        )

    raise LLMError(
        f"Unsupported LLM provider '{provider}'. Supported providers: gemini, openai, ollama."
    )


def _extract_json_payload(raw_text: str) -> str:
    stripped = raw_text.strip()
    fence = _JSON_FENCE_RE.search(stripped)
    if fence:
        return fence.group(1).strip()
    # Fallback: slice from first '{' or '[' to matching last '}' or ']'
    start_obj = stripped.find("{")
    start_arr = stripped.find("[")
    starts = [i for i in (start_obj, start_arr) if i != -1]
    if not starts:
        return stripped
    start = min(starts)
    end = max(stripped.rfind("}"), stripped.rfind("]"))
    if end > start:
        return stripped[start : end + 1]
    return stripped


class OpenAICompatibleAdapter:
    """Calls Gemini, OpenAI, or Ollama via OpenAI-compatible chat completions."""

    def __init__(
        self,
        config: Settings = default_settings,
        timeout_seconds: float = 45.0,
        max_json_retries: int = 1,
    ) -> None:
        self.config = config
        self.timeout_seconds = timeout_seconds
        self.max_json_retries = max_json_retries

    def _post_chat(
        self,
        *,
        endpoint: ProviderEndpoint,
        messages: list[dict[str, str]],
        temperature: float,
        json_mode: bool,
    ) -> str:
        payload: dict[str, object] = {
            "model": endpoint.model_name,
            "messages": messages,
            "temperature": temperature,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}

        headers = {
            "Authorization": f"Bearer {endpoint.api_key}",
            "Content-Type": "application/json",
        }
        url = f"{endpoint.base_url}/chat/completions"

        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.post(url, json=payload, headers=headers)
        except httpx.HTTPError as exc:
            raise LLMError(f"LLM transport error calling {url}: {exc}") from exc

        if resp.status_code >= 400:
            raise LLMError(
                f"LLM endpoint returned HTTP {resp.status_code}: {resp.text[:400]}"
            )

        data = resp.json()
        try:
            content = data["choices"][0]["message"]["content"]
        except (KeyError, IndexError, TypeError) as exc:
            raise LLMError(f"Unexpected LLM response shape: {data}") from exc

        if not isinstance(content, str) or not content.strip():
            raise LLMError("LLM returned empty content.")
        return content.strip()

    def complete_text(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        model: str | None = None,
        temperature: float = 0.0,
    ) -> str:
        endpoint = resolve_provider_endpoint(
            model or self.config.llm_model,
            default_provider=self.config.llm_provider,
        )
        return self._post_chat(
            endpoint=endpoint,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            temperature=temperature,
            json_mode=False,
        )

    def complete_json(
        self,
        *,
        system_prompt: str,
        user_prompt: str,
        response_model: type[T],
        model: str | None = None,
        temperature: float = 0.0,
    ) -> T:
        endpoint = resolve_provider_endpoint(
            model or self.config.llm_model,
            default_provider=self.config.llm_provider,
        )
        schema_hint = json.dumps(response_model.model_json_schema(), indent=2)
        enriched_system = (
            f"{system_prompt}\n\n"
            "Return ONLY a valid JSON object matching this exact schema:\n"
            f"{schema_hint}"
        )

        last_error: Exception | None = None
        messages = [
            {"role": "system", "content": enriched_system},
            {"role": "user", "content": user_prompt},
        ]

        for attempt in range(self.max_json_retries + 1):
            raw = self._post_chat(
                endpoint=endpoint,
                messages=messages,
                temperature=temperature,
                json_mode=True,
            )
            cleaned = _extract_json_payload(raw)
            try:
                return response_model.model_validate_json(cleaned)
            except ValidationError as exc:
                last_error = exc
                if attempt < self.max_json_retries:
                    messages.append({"role": "assistant", "content": raw})
                    messages.append(
                        {
                            "role": "user",
                            "content": (
                                f"Your JSON failed schema validation: {exc}. "
                                "Fix the JSON and return ONLY the valid JSON object."
                            ),
                        }
                    )

        raise LLMError(f"Failed to parse valid {response_model.__name__}: {last_error}")
