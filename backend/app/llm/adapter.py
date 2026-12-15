"""LLM adapter supporting Google Gemini Interactions API (primary) + OpenAI / Ollama fallback.

- Gemini models route through the official `google-genai` Interactions API
  (`client.interactions.create`) with native JSON schema structured outputs,
  automatic upgrade of deprecated Gemini 1.5/2.0/2.5 specs, and a fast
  circuit-breaker fallback chain (`gemini-4-hydrogen` -> `gemini-3.5-flash-lite`)
  so temporary 503 high-demand spikes never degrade VERITY into offline fallbacks.
- OpenAI and local Ollama models route through `httpx` `/chat/completions`.
"""

from __future__ import annotations

import json
import logging
import os
import re
import time
from dataclasses import dataclass
from typing import Any, Protocol, TypeVar

import httpx
from pydantic import BaseModel, ValidationError

from app.config import Settings, settings as default_settings

logger = logging.getLogger(__name__)

T = TypeVar("T", bound=BaseModel)

_JSON_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL)

_DEPRECATED_GEMINI_PREFIXES = (
    "gemini-2.5-",
    "gemini-2.0-",
    "gemini-1.5-",
    "gemini-1.0-",
)
_DEFAULT_GEMINI_CHAIN: tuple[str, ...] = (
    "gemini-4-hydrogen",
    "gemini-3.5-flash-lite",
)

# Short in-memory cooldown when a Gemini model returns transient 503/429/timeout
_MODEL_COOLDOWN_UNTIL: dict[str, float] = {}
_TRANSIENT_COOLDOWN_SECONDS = 60.0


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
    provider: str = "openai"


def resolve_provider_endpoint(
    model_spec: str,
    *,
    default_provider: str = "gemini",
) -> ProviderEndpoint:
    """Resolve provider base URL, API key, and wire model name from a spec like 'gemini/gemini-4-hydrogen'."""
    if "/" in model_spec:
        provider, wire_model = model_spec.split("/", 1)
    else:
        provider, wire_model = default_provider, model_spec

    provider = provider.strip().lower()
    wire_model = wire_model.strip()

    if provider == "gemini":
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not api_key:
            raise LLMError("GEMINI_API_KEY is not set in environment.")
        return ProviderEndpoint(
            base_url="https://generativelanguage.googleapis.com/v1beta/openai",
            api_key=api_key,
            model_name=wire_model,
            provider="gemini",
        )

    if provider == "openai":
        api_key = os.getenv("OPENAI_API_KEY", "").strip()
        if not api_key:
            raise LLMError("OPENAI_API_KEY is not set in environment.")
        return ProviderEndpoint(
            base_url=os.getenv("OPENAI_API_BASE", "https://api.openai.com/v1").rstrip("/"),
            api_key=api_key,
            model_name=wire_model,
            provider="openai",
        )

    if provider == "ollama":
        base = os.getenv("OLLAMA_API_BASE", "http://localhost:11434").rstrip("/")
        if not base.endswith("/v1"):
            base = f"{base}/v1"
        return ProviderEndpoint(
            base_url=base,
            api_key="ollama",
            model_name=wire_model,
            provider="ollama",
        )

    raise LLMError(
        f"Unsupported LLM provider '{provider}'. Supported providers: gemini, openai, ollama."
    )


def normalize_gemini_model_chain(wire_model: str) -> list[str]:
    """Build an ordered, non-deprecated Gemini model chain with automatic fast fallback."""
    clean = wire_model.strip()
    if clean.startswith("models/"):
        clean = clean[len("models/") :]

    if not clean or any(clean.lower().startswith(p) for p in _DEPRECATED_GEMINI_PREFIXES):
        if clean:
            logger.info(
                "Auto-upgrading deprecated Gemini model '%s' to %s",
                clean,
                " -> ".join(_DEFAULT_GEMINI_CHAIN),
            )
        return list(_DEFAULT_GEMINI_CHAIN)

    chain = [clean]
    for fallback in _DEFAULT_GEMINI_CHAIN:
        if fallback not in chain:
            # Only cascade downward (e.g., gemini-4-hydrogen -> gemini-3.5-flash-lite);
            # if caller explicitly chose gemini-3.5-flash-lite, keep it fast without adding slower primary ahead of it.
            if clean == "gemini-3.5-flash-lite" and fallback == "gemini-4-hydrogen":
                continue
            chain.append(fallback)
    return chain


def _is_transient_gemini_error(exc: Exception) -> bool:
    msg = str(exc).lower()
    name = type(exc).__name__.lower()
    transient_markers = (
        "503",
        "429",
        "service_unavailable",
        "high demand",
        "overloaded",
        "resource_exhausted",
        "rate limit",
        "timeout",
        "timed out",
    )
    return any(m in msg or m in name for m in transient_markers)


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
    """Unified LLM adapter: Gemini Interactions API (primary) + OpenAI/Ollama chat completions."""

    def __init__(
        self,
        config: Settings = default_settings,
        timeout_seconds: float = 30.0,
        max_json_retries: int = 1,
    ) -> None:
        self.config = config
        self.timeout_seconds = timeout_seconds
        self.max_json_retries = max_json_retries
        self.last_used_model: str | None = None
        self._genai_clients: dict[str, Any] = {}

    def _get_genai_client(self, api_key: str) -> Any:
        client = self._genai_clients.get(api_key)
        if client is None:
            from google import genai
            from google.genai import types

            # Use attempts=1 so transient 503 high-demand errors fail fast (~2s)
            # and immediately cascade to the fallback model instead of stalling for 60s.
            client = genai.Client(
                api_key=api_key,
                http_options=types.HttpOptions(
                    retry_options=types.HttpRetryOptions(attempts=1)
                ),
            )
            self._genai_clients[api_key] = client
        return client

    def _call_gemini_interaction(
        self,
        *,
        endpoint: ProviderEndpoint,
        system_prompt: str,
        user_input: str | list[dict[str, Any]],
        temperature: float,
        response_schema: dict[str, Any] | None = None,
    ) -> str:
        client = self._get_genai_client(endpoint.api_key)
        chain = normalize_gemini_model_chain(endpoint.model_name)

        now = time.monotonic()
        active_models = [m for m in chain if _MODEL_COOLDOWN_UNTIL.get(m, 0.0) <= now]
        if not active_models:
            # All models in cooldown; try the fastest/last fallback first, then the rest
            active_models = list(reversed(chain))

        last_exc: Exception | None = None
        for idx, model_name in enumerate(active_models):
            kwargs: dict[str, Any] = {
                "model": model_name,
                "system_instruction": system_prompt,
                "input": user_input,
                "store": False,
                "timeout": min(self.timeout_seconds, 18.0 if idx == 0 and len(active_models) > 1 else self.timeout_seconds),
                "generation_config": {"temperature": temperature},
            }
            if response_schema is not None:
                kwargs["response_format"] = response_schema

            try:
                interaction = client.interactions.create(**kwargs)
                text = (getattr(interaction, "output_text", None) or "").strip()
                if not text:
                    raise LLMError(f"Gemini model '{model_name}' returned empty content.")
                self.last_used_model = f"gemini/{model_name}"
                return text
            except Exception as exc:
                last_exc = exc
                if _is_transient_gemini_error(exc):
                    _MODEL_COOLDOWN_UNTIL[model_name] = time.monotonic() + _TRANSIENT_COOLDOWN_SECONDS
                logger.warning(
                    "Gemini Interactions call failed for '%s': %s: %s",
                    model_name,
                    type(exc).__name__,
                    str(exc)[:240],
                )
                continue

        raise LLMError(
            f"All Gemini models in chain {chain} failed. Last error: {last_exc}"
        ) from last_exc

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
        self.last_used_model = f"{endpoint.provider}/{endpoint.model_name}"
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
        if endpoint.provider == "gemini":
            return self._call_gemini_interaction(
                endpoint=endpoint,
                system_prompt=system_prompt,
                user_input=user_prompt,
                temperature=temperature,
                response_schema=None,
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

        if endpoint.provider == "gemini":
            schema = response_model.model_json_schema()
            last_error: Exception | None = None
            prompt = user_prompt
            for attempt in range(self.max_json_retries + 1):
                raw = self._call_gemini_interaction(
                    endpoint=endpoint,
                    system_prompt=system_prompt,
                    user_input=prompt,
                    temperature=temperature,
                    response_schema=schema,
                )
                cleaned = _extract_json_payload(raw)
                try:
                    return response_model.model_validate_json(cleaned)
                except ValidationError as exc:
                    last_error = exc
                    logger.warning(
                        "Gemini JSON validation failed (attempt %d/%d) for %s: %s",
                        attempt + 1,
                        self.max_json_retries + 1,
                        response_model.__name__,
                        str(exc)[:240],
                    )
                    if attempt < self.max_json_retries:
                        prompt = (
                            f"{user_prompt}\n\n"
                            f"PREVIOUS INVALID JSON:\n{raw}\n\n"
                            f"VALIDATION ERROR: {exc}\n"
                            "Fix the JSON and return ONLY a valid JSON object matching the schema."
                        )
            raise LLMError(f"Failed to parse valid {response_model.__name__}: {last_error}")

        schema_hint = json.dumps(response_model.model_json_schema(), indent=2)
        enriched_system = (
            f"{system_prompt}\n\n"
            "Return ONLY a valid JSON object matching this exact schema:\n"
            f"{schema_hint}"
        )

        last_error = None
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
