"""Claude tool-use loop used by the AI assistants (manual loop: every tool call is validated and logged here).

* Tools are read-only Python functions chosen by us; the model only picks a tool and its arguments.
* Tool input is validated by the caller-supplied executor before anything runs.
* Thinking blocks and tool_use blocks are passed back unchanged between turns.
* Server-side refusal fallback (beta) is enabled for the first-party Claude API unless LLM_FALLBACKS=false.
"""

from __future__ import annotations

import json
import logging
import time
from collections.abc import Callable
from dataclasses import dataclass, field

from app.ai.providers import DEFAULT_ANTHROPIC_MODEL, ProviderError
from app.core.config import get_settings

log = logging.getLogger("bathinda360.ai")
FALLBACK_BETA = "server-side-fallback-2026-07-01"


@dataclass
class ToolCall:
    name: str
    input: dict
    ok: bool
    summary: str


@dataclass
class AgentResult:
    text: str
    model: str
    tool_calls: list[ToolCall] = field(default_factory=list)
    input_tokens: int = 0
    output_tokens: int = 0
    latency_ms: int = 0


def agent_enabled() -> bool:
    s = get_settings()
    return s.llm_provider == "anthropic" and bool(s.llm_api_key)


def model_id() -> str:
    return get_settings().llm_model or DEFAULT_ANTHROPIC_MODEL


def _client():
    import anthropic  # lazy: only needed when configured

    s = get_settings()
    return anthropic.Anthropic(api_key=s.llm_api_key, timeout=s.llm_agent_timeout_seconds, max_retries=2)


# Executor returns (content_for_model, ok, short_summary_for_the_trace)
Executor = Callable[[str, dict], tuple[str, bool, str]]


def run(system: str, user_text: str, tools: list[dict], executor: Executor, *, max_steps: int = 6,
        max_tokens: int = 8000) -> AgentResult:
    import anthropic

    s = get_settings()
    if not agent_enabled():
        raise ProviderError("Claude is not configured (LLM_PROVIDER=anthropic and LLM_API_KEY)")
    client = _client()
    model = model_id()
    messages: list[dict] = [{"role": "user", "content": user_text}]
    result = AgentResult(text="", model=model)
    started = time.monotonic()
    extra: dict = {}
    betas: list[str] = []
    if s.llm_fallbacks:
        betas.append(FALLBACK_BETA)
        extra["fallbacks"] = "default"
    for step in range(max_steps + 1):
        final_step = step == max_steps
        try:
            response = client.beta.messages.create(
                model=model,
                max_tokens=max_tokens,
                system=system,
                messages=messages,
                tools=tools,
                # On the last allowed step, tools are withdrawn so the model must answer from what it has.
                tool_choice={"type": "none"} if final_step else {"type": "auto"},
                thinking={"type": "adaptive"},
                output_config={"effort": s.llm_effort},
                cache_control={"type": "ephemeral"},
                betas=betas or anthropic.NOT_GIVEN,
                **extra,
            )
        except anthropic.APIConnectionError as e:
            raise ProviderError(f"connection error: {e.__class__.__name__}") from e
        except anthropic.RateLimitError as e:
            raise ProviderError("rate limited by the AI provider") from e
        except anthropic.APIStatusError as e:
            raise ProviderError(f"AI provider error {e.status_code}") from e
        usage = getattr(response, "usage", None)
        if usage:
            result.input_tokens += (usage.input_tokens or 0) + (getattr(usage, "cache_read_input_tokens", 0) or 0)
            result.output_tokens += usage.output_tokens or 0
        result.model = getattr(response, "model", model) or model
        if response.stop_reason == "refusal":
            raise ProviderError("the AI model declined this request")
        if response.stop_reason == "max_tokens":
            raise ProviderError("the AI response was cut off")
        if response.stop_reason == "pause_turn":
            messages.append({"role": "assistant", "content": response.content})
            continue
        tool_uses = [b for b in response.content if b.type == "tool_use"]
        if response.stop_reason != "tool_use" or not tool_uses:
            result.text = "\n".join(b.text for b in response.content if b.type == "text").strip()
            if not result.text:
                raise ProviderError("empty answer from the AI model")
            result.latency_ms = int((time.monotonic() - started) * 1000)
            return result
        messages.append({"role": "assistant", "content": response.content})
        results = []
        for tu in tool_uses:
            tool_input = tu.input if isinstance(tu.input, dict) else {}
            try:
                content, ok, summary = executor(tu.name, tool_input)
            except Exception as e:  # a failing tool must not crash the conversation
                log.exception("tool %s failed", tu.name)
                content, ok, summary = f"Error: the {tu.name} tool failed ({e.__class__.__name__}).", False, "failed"
            result.tool_calls.append(ToolCall(tu.name, tool_input, ok, summary))
            results.append({"type": "tool_result", "tool_use_id": tu.id, "content": content, **({} if ok else {"is_error": True})})
        messages.append({"role": "user", "content": results})
    raise ProviderError("the AI model did not finish within the step limit")


def to_json(data) -> str:
    return json.dumps(data, default=str, ensure_ascii=False)
