"""A display-only estimate of the current session's provider cache window."""

from __future__ import annotations

import math
import time

from agent.usage_pricing import _usage_field


# Positive writes in multiple tiers cover the whole prefix only until the shortest expires.
_WRITE_TIERS = (
    (300, ("cache_creation", "ephemeral_5m_input_tokens")),
    (1800, ("input_tokens_details", "cache_write_tokens_details", "ttl_30m_tokens")),
    (3600, ("cache_creation", "ephemeral_1h_input_tokens")),
    (43200, ("input_tokens_details", "cache_write_tokens_details", "ttl_12h_tokens")),
)


def _identity(agent):
    return (
        getattr(agent, "session_id", None), getattr(agent, "provider", None),
        getattr(agent, "base_url", None), getattr(agent, "model", None), getattr(agent, "api_mode", None),
        getattr(getattr(agent, "context_compressor", None), "compression_count", None),
        getattr(agent, "_cached_system_prompt", None),
    )


def mark_cache_attempt(agent) -> None:
    agent._prompt_cache_attempt = (_identity(agent), time.time())


def finish_cache_attempt(agent, usage, counts) -> None:
    sent = getattr(agent, "_prompt_cache_attempt", None)
    agent._prompt_cache_attempt = None
    if not isinstance(sent, tuple) or sent[0] != _identity(agent) or getattr(agent, "provider", "") == "moa":
        agent._prompt_cache_observation = None
        return
    record_cache_window(agent, usage, counts, sent[1])


def record_cache_window(agent, usage, counts, sent_at: float) -> None:
    """Only the reply serving this request can establish a deadline. A proxy hit alone has no TTL."""
    seconds = next((ttl for ttl, path in _WRITE_TIERS if _usage_field(usage, *path)), None)
    if seconds is None and counts and (counts.cache_read_tokens or counts.cache_write_tokens):
        # A native Anthropic read renews at least the five-minute default. Compatible
        # gateways, including New API, are free to use a different retention policy.
        if getattr(agent, "provider", "") == "anthropic" and getattr(agent, "api_mode", "") == "anthropic_messages":
            base = getattr(agent, "base_url", "") or ""
            if not base or (isinstance(base, str) and (base.rstrip("/") == "https://api.anthropic.com"
                                                       or base.startswith("https://api.anthropic.com/"))):
                seconds = 300
        if seconds is None and counts.cache_read_tokens and not counts.cache_write_tokens:
            previous = cache_window_until(agent)
            if previous is not None and previous > sent_at:
                return  # A read confirms the hit, but a proxy may not renew this tier.
    agent._prompt_cache_observation = (_identity(agent), sent_at + seconds) if seconds else None


def cache_window_until(agent) -> float | None:
    observed = getattr(agent, "_prompt_cache_observation", None)
    return observed[1] if isinstance(observed, tuple) and observed[0] == _identity(agent) else None


def format_cache_window(deadline: float | None, now: float | None = None) -> str:
    if not isinstance(deadline, (int, float)) or not math.isfinite(deadline):
        return "unknown"
    remaining = math.ceil(deadline - (time.time() if now is None else now))
    if remaining <= 0:
        return "cold (estimated window expired)"
    minutes, seconds = divmod(remaining, 60)
    return f"live (estimated {minutes}m {seconds}s remaining)"
