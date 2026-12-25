"""Configurable tool-calling LLM providers with genuine SSE streaming (Gemini & OpenAI-compatible)."""

from __future__ import annotations

import asyncio
import json
import os
from collections.abc import AsyncGenerator
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Protocol

import httpx
from dotenv import load_dotenv

from mcp_client import MCPToolSpec

_ENV_PATH = Path(__file__).resolve().parents[1] / ".env"
if _ENV_PATH.exists():
    load_dotenv(_ENV_PATH, override=False)


@dataclass
class ToolCallRequest:
    id: str
    name: str
    arguments: dict[str, Any]
    thought_signature: str | None = None


@dataclass
class LLMResponse:
    text: str
    tool_calls: list[ToolCallRequest] = field(default_factory=list)
    prompt_tokens: int = 0
    completion_tokens: int = 0
    estimated_cost_usd: float = 0.0
    model: str = ""


@dataclass
class LLMStreamEvent:
    type: str  # "delta" or "response"
    delta: str = ""
    response: LLMResponse | None = None


class LLMProviderError(RuntimeError):
    """Raised when the configured LLM provider is missing credentials or fails."""


class LLMProvider(Protocol):
    model_name: str

    async def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[MCPToolSpec],
    ) -> LLMResponse: ...

    def stream_generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[MCPToolSpec],
    ) -> AsyncGenerator[LLMStreamEvent, None]: ...


def _estimate_cost(model: str, prompt_tokens: int, completion_tokens: int) -> float:
    m = model.lower()
    if "gemini-2.5-flash" in m or "flash" in m:
        in_rate, out_rate = 0.15 / 1_000_000, 0.60 / 1_000_000
    elif "gemini-2.5-pro" in m or "pro" in m:
        in_rate, out_rate = 1.25 / 1_000_000, 10.00 / 1_000_000
    elif "gpt-4o-mini" in m:
        in_rate, out_rate = 0.15 / 1_000_000, 0.60 / 1_000_000
    else:
        in_rate, out_rate = 0.50 / 1_000_000, 1.50 / 1_000_000
    return (prompt_tokens * in_rate) + (completion_tokens * out_rate)


def _strip_unsupported_schema_keys(schema: Any) -> Any:
    """Gemini functionDeclarations reject JSON Schema keywords like $schema, additionalProperties, title, default."""
    if isinstance(schema, list):
        return [_strip_unsupported_schema_keys(item) for item in schema]
    if isinstance(schema, dict):
        skip_keys = {
            "$schema",
            "$defs",
            "additionalProperties",
            "default",
            "title",
            "exclusiveMinimum",
            "exclusiveMaximum",
            "minimum",
            "maximum",
            "minLength",
            "maxLength",
        }
        cleaned: dict[str, Any] = {}
        for k, v in schema.items():
            if k in skip_keys:
                continue
            if k == "anyOf" and isinstance(v, list):
                non_null = [item for item in v if not (isinstance(item, dict) and item.get("type") == "null")]
                if len(non_null) == 1:
                    cleaned.update(_strip_unsupported_schema_keys(non_null[0]))
                    cleaned["nullable"] = True
                    continue
            cleaned[k] = _strip_unsupported_schema_keys(v)
        return cleaned
    return schema


class GeminiProvider:
    """Google Gemini API provider using native function calling & streamGenerateContent SSE."""

    def __init__(
        self,
        api_key: str | None = None,
        model_name: str | None = None,
        *,
        timeout_seconds: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_key = (
            api_key if api_key is not None else os.environ.get("GEMINI_API_KEY", "")
        ).strip()
        self.model_name = (model_name or os.environ.get("LLM_MODEL", "gemini-3.5-flash-lite")).strip()
        self.timeout_seconds = timeout_seconds
        self._transport = transport
        self._clients: dict[int, httpx.AsyncClient] = {}

    def _get_client(self) -> tuple[httpx.AsyncClient, bool]:
        if self._transport is not None:
            return httpx.AsyncClient(timeout=self.timeout_seconds, transport=self._transport), True
        loop_id = id(asyncio.get_running_loop())
        client = self._clients.get(loop_id)
        if client is None or client.is_closed:
            client = httpx.AsyncClient(
                timeout=self.timeout_seconds,
                limits=httpx.Limits(max_keepalive_connections=10, max_connections=20),
            )
            self._clients[loop_id] = client
        return client, False

    def _build_request_body(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[MCPToolSpec],
    ) -> dict[str, Any]:
        if not self.api_key or "CHANGE_ME" in self.api_key:
            raise LLMProviderError(
                "GEMINI_API_KEY is not configured. Set GEMINI_API_KEY in .env to enable live Gemini tool calling."
            )

        contents: list[dict[str, Any]] = []
        for msg in messages:
            role = msg["role"]
            if role == "user":
                contents.append({"role": "user", "parts": [{"text": str(msg.get("content", ""))}]})
            elif role == "assistant":
                parts: list[dict[str, Any]] = []
                if msg.get("content"):
                    parts.append({"text": str(msg["content"])})
                for tc in msg.get("tool_calls") or []:
                    fc_part: dict[str, Any] = {
                        "functionCall": {
                            "name": tc["name"],
                            "args": tc.get("arguments") or {},
                        }
                    }
                    if tc.get("thought_signature"):
                        fc_part["thoughtSignature"] = tc["thought_signature"]
                    parts.append(fc_part)
                if parts:
                    contents.append({"role": "model", "parts": parts})
            elif role == "tool":
                contents.append(
                    {
                        "role": "user",
                        "parts": [
                            {
                                "functionResponse": {
                                    "name": msg["name"],
                                    "response": {"result": msg.get("content", "")},
                                }
                            }
                        ],
                    }
                )

        declarations = [
            {
                "name": t.name,
                "description": t.description,
                "parameters": _strip_unsupported_schema_keys(t.input_schema),
            }
            for t in tools
        ]
        body: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": {"temperature": 0.1},
        }
        if declarations:
            body["tools"] = [{"functionDeclarations": declarations}]
        return body

    async def stream_generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[MCPToolSpec],
    ) -> AsyncGenerator[LLMStreamEvent, None]:
        body = self._build_request_body(system_prompt=system_prompt, messages=messages, tools=tools)

        text_chunks: list[str] = []
        tool_calls: list[ToolCallRequest] = []
        prompt_tokens = 0
        completion_tokens = 0
        active_model = self.model_name

        transient_statuses = {429, 500, 502, 503, 504}
        candidate_models = [self.model_name]
        if self._transport is None:
            for fb in ("gemini-2.5-flash", "gemini-2.5-flash-lite"):
                if fb not in candidate_models:
                    candidate_models.append(fb)

        try:
            client, should_close = self._get_client()
            try:
                last_error: LLMProviderError | None = None
                succeeded = False
                for model_idx, candidate_model in enumerate(candidate_models):
                    url = f"https://generativelanguage.googleapis.com/v1beta/models/{candidate_model}:streamGenerateContent"
                    max_attempts = 2 if model_idx == 0 else 1
                    for attempt in range(max_attempts):
                        text_chunks.clear()
                        tool_calls.clear()
                        prompt_tokens = 0
                        completion_tokens = 0
                        async with client.stream(
                            "POST",
                            url,
                            params={"key": self.api_key, "alt": "sse"},
                            json=body,
                        ) as resp:
                            if resp.status_code >= 400:
                                err_body = (await resp.aread()).decode("utf-8", errors="ignore")
                                last_error = LLMProviderError(
                                    f"Gemini API error ({resp.status_code}): {err_body[:300]}"
                                )
                                if resp.status_code in transient_statuses and not text_chunks:
                                    if attempt + 1 < max_attempts:
                                        await asyncio.sleep(0.5 * (attempt + 1))
                                        continue
                                    break
                                raise last_error

                            async for line in resp.aiter_lines():
                                if not line or not line.startswith("data:"):
                                    continue
                                payload = line[5:].strip()
                                if not payload or payload == "[DONE]":
                                    continue
                                try:
                                    chunk = json.loads(payload)
                                except ValueError:
                                    continue

                                usage = chunk.get("usageMetadata") or {}
                                if "promptTokenCount" in usage:
                                    prompt_tokens = int(usage["promptTokenCount"])
                                if "candidatesTokenCount" in usage:
                                    completion_tokens = int(usage["candidatesTokenCount"])

                                candidates = chunk.get("candidates") or []
                                parts = candidates[0].get("content", {}).get("parts", []) if candidates else []
                                for part in parts:
                                    if "text" in part and part["text"]:
                                        delta = str(part["text"])
                                        text_chunks.append(delta)
                                        yield LLMStreamEvent(type="delta", delta=delta)
                                    if "functionCall" in part:
                                        fc = part["functionCall"]
                                        tool_calls.append(
                                            ToolCallRequest(
                                                id=f"call_{len(tool_calls)}_{fc.get('name', 'tool')}",
                                                name=fc.get("name", ""),
                                                arguments=fc.get("args") or {},
                                                thought_signature=part.get("thoughtSignature"),
                                            )
                                        )
                            active_model = candidate_model
                            succeeded = True
                            break
                    if succeeded:
                        break
                if not succeeded and last_error is not None:
                    raise last_error
            finally:
                if should_close:
                    await client.aclose()
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"Gemini stream interrupted: {exc}") from exc

        yield LLMStreamEvent(
            type="response",
            response=LLMResponse(
                text="".join(text_chunks).strip(),
                tool_calls=tool_calls,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                estimated_cost_usd=_estimate_cost(active_model, prompt_tokens, completion_tokens),
                model=active_model,
            ),
        )

    async def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[MCPToolSpec],
    ) -> LLMResponse:
        final_resp: LLMResponse | None = None
        async for ev in self.stream_generate(system_prompt=system_prompt, messages=messages, tools=tools):
            if ev.type == "response" and ev.response is not None:
                final_resp = ev.response
        return final_resp or LLMResponse(text="", model=self.model_name)


class OpenAICompatibleProvider:
    """OpenAI-compatible /chat/completions provider with genuine SSE streaming."""

    def __init__(
        self,
        api_key: str | None = None,
        base_url: str | None = None,
        model_name: str | None = None,
        *,
        timeout_seconds: float = 30.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_key = (
            api_key if api_key is not None else os.environ.get("OPENAI_API_KEY", "")
        ).strip()
        self.base_url = (base_url or os.environ.get("OPENAI_BASE_URL") or "https://api.openai.com/v1").rstrip("/")
        self.model_name = (model_name or os.environ.get("LLM_MODEL", "gpt-4o-mini")).strip()
        self.timeout_seconds = timeout_seconds
        self._transport = transport
        self._clients: dict[int, httpx.AsyncClient] = {}

    def _get_client(self) -> tuple[httpx.AsyncClient, bool]:
        if self._transport is not None:
            return httpx.AsyncClient(timeout=self.timeout_seconds, transport=self._transport), True
        loop_id = id(asyncio.get_running_loop())
        client = self._clients.get(loop_id)
        if client is None or client.is_closed:
            client = httpx.AsyncClient(
                timeout=self.timeout_seconds,
                limits=httpx.Limits(max_keepalive_connections=10, max_connections=20),
            )
            self._clients[loop_id] = client
        return client, False

    def _build_request_body(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[MCPToolSpec],
        stream: bool,
    ) -> dict[str, Any]:
        if not self.api_key:
            raise LLMProviderError(
                "OPENAI_API_KEY is not configured. Set OPENAI_API_KEY in .env to enable OpenAI-compatible tool calling."
            )

        openai_messages: list[dict[str, Any]] = [{"role": "system", "content": system_prompt}]
        for msg in messages:
            role = msg["role"]
            if role == "user":
                openai_messages.append({"role": "user", "content": str(msg.get("content", ""))})
            elif role == "assistant":
                entry: dict[str, Any] = {"role": "assistant", "content": msg.get("content") or ""}
                if msg.get("tool_calls"):
                    entry["tool_calls"] = [
                        {
                            "id": tc["id"],
                            "type": "function",
                            "function": {
                                "name": tc["name"],
                                "arguments": json.dumps(tc.get("arguments") or {}),
                            },
                        }
                        for tc in msg["tool_calls"]
                    ]
                openai_messages.append(entry)
            elif role == "tool":
                openai_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": msg.get("tool_call_id", "call_0"),
                        "name": msg["name"],
                        "content": str(msg.get("content", "")),
                    }
                )

        body: dict[str, Any] = {
            "model": self.model_name,
            "messages": openai_messages,
            "temperature": 0.1,
            "stream": stream,
        }
        if stream:
            body["stream_options"] = {"include_usage": True}
        if tools:
            body["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": t.name,
                        "description": t.description,
                        "parameters": t.input_schema,
                    },
                }
                for t in tools
            ]
        return body

    async def stream_generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[MCPToolSpec],
    ) -> AsyncGenerator[LLMStreamEvent, None]:
        body = self._build_request_body(
            system_prompt=system_prompt,
            messages=messages,
            tools=tools,
            stream=True,
        )
        headers = {"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"}

        text_chunks: list[str] = []
        tc_buffers: dict[int, dict[str, str]] = {}
        prompt_tokens = 0
        completion_tokens = 0

        try:
            client, should_close = self._get_client()
            try:
                async with client.stream(
                    "POST",
                    f"{self.base_url}/chat/completions",
                    headers=headers,
                    json=body,
                ) as resp:
                    if resp.status_code >= 400:
                        err_body = (await resp.aread()).decode("utf-8", errors="ignore")
                        raise LLMProviderError(f"OpenAI-compatible API error ({resp.status_code}): {err_body[:300]}")

                    async for line in resp.aiter_lines():
                        if not line or not line.startswith("data:"):
                            continue
                        payload = line[5:].strip()
                        if payload == "[DONE]":
                            break
                        try:
                            chunk = json.loads(payload)
                        except ValueError:
                            continue

                        usage = chunk.get("usage") or {}
                        if usage:
                            prompt_tokens = int(usage.get("prompt_tokens", prompt_tokens))
                            completion_tokens = int(usage.get("completion_tokens", completion_tokens))

                        choices = chunk.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        if delta.get("content"):
                            piece = str(delta["content"])
                            text_chunks.append(piece)
                            yield LLMStreamEvent(type="delta", delta=piece)

                        for tc in delta.get("tool_calls") or []:
                            idx = int(tc.get("index", 0))
                            buf = tc_buffers.setdefault(idx, {"id": "", "name": "", "arguments": ""})
                            if tc.get("id"):
                                buf["id"] = str(tc["id"])
                            fn = tc.get("function") or {}
                            if fn.get("name"):
                                buf["name"] += str(fn["name"])
                            if fn.get("arguments"):
                                buf["arguments"] += str(fn["arguments"])
            finally:
                if should_close:
                    await client.aclose()
        except httpx.HTTPError as exc:
            raise LLMProviderError(f"OpenAI-compatible stream interrupted: {exc}") from exc

        tool_calls: list[ToolCallRequest] = []
        for idx in sorted(tc_buffers):
            buf = tc_buffers[idx]
            try:
                parsed_args = json.loads(buf["arguments"]) if buf["arguments"] else {}
            except ValueError:
                parsed_args = {}
            tool_calls.append(
                ToolCallRequest(
                    id=buf["id"] or f"call_{idx}_{buf['name'] or 'tool'}",
                    name=buf["name"],
                    arguments=parsed_args,
                )
            )

        yield LLMStreamEvent(
            type="response",
            response=LLMResponse(
                text="".join(text_chunks).strip(),
                tool_calls=tool_calls,
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
                estimated_cost_usd=_estimate_cost(self.model_name, prompt_tokens, completion_tokens),
                model=self.model_name,
            ),
        )

    async def generate(
        self,
        *,
        system_prompt: str,
        messages: list[dict[str, Any]],
        tools: list[MCPToolSpec],
    ) -> LLMResponse:
        final_resp: LLMResponse | None = None
        async for ev in self.stream_generate(system_prompt=system_prompt, messages=messages, tools=tools):
            if ev.type == "response" and ev.response is not None:
                final_resp = ev.response
        return final_resp or LLMResponse(text="", model=self.model_name)


def build_llm_provider() -> LLMProvider:
    provider = os.environ.get("LLM_PROVIDER", "gemini").strip().lower()
    if provider in ("openai", "openai_compatible", "groq", "openrouter"):
        return OpenAICompatibleProvider()
    return GeminiProvider()
