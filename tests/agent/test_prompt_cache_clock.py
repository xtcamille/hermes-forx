from types import SimpleNamespace

from agent.prompt_cache_clock import cache_window_until, finish_cache_attempt, format_cache_window, mark_cache_attempt, record_cache_window


def test_reported_window_follows_route_and_compression():
    route = SimpleNamespace(provider="latticecode", model="m", base_url="https://example.test/v1",
                            context_compressor=SimpleNamespace(compression_count=0))
    counts = SimpleNamespace(cache_read_tokens=0, cache_write_tokens=30)
    raw = {"cache_creation": {"ephemeral_1h_input_tokens": 10, "ephemeral_5m_input_tokens": 20}}
    record_cache_window(route, raw, counts, 1000)
    assert format_cache_window(cache_window_until(route), 1100) == "live (estimated 3m 20s remaining)"
    assert format_cache_window(cache_window_until(route), 1300).startswith("cold")
    route.model = "other"
    assert cache_window_until(route) is None
    record_cache_window(route, raw, counts, 1400)
    route.context_compressor.compression_count += 1
    assert cache_window_until(route) is None


def test_compatible_gateway_hit_without_ttl_reports_unknown():
    agent = SimpleNamespace(provider="anthropic", api_mode="anthropic_messages", model="m",
                            base_url="https://new-api.example/v1")
    counts = SimpleNamespace(cache_read_tokens=500, cache_write_tokens=0)
    record_cache_window(agent, {}, counts, 1000)
    assert format_cache_window(cache_window_until(agent)) == "unknown"
    mark_cache_attempt(agent)
    agent.model = "switched-during-request"
    finish_cache_attempt(agent, {"cache_creation": {"ephemeral_1h_input_tokens": 500}}, counts)
    assert cache_window_until(agent) is None
