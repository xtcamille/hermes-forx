"""A tool's own timeout outlives the generic executor deadline."""

import threading
import time
from types import SimpleNamespace

from agent import tool_executor
from agent.tool_executor_deadline import batch_deadline, declared_deadline_floor
from tools.registry import registry


def test_sequential_runner_waits_for_declared_tool_budget(monkeypatch):
    name = "spec_slow_tool"
    registry.register(
        name=name, toolset="testing",
        schema={"name": name, "parameters": {"type": "object", "properties": {}}},
        handler=lambda args: "unused", deadline_floor=lambda args: 0.3,
    )
    agent = SimpleNamespace(
        _tool_worker_threads=set(), _tool_worker_threads_lock=threading.Lock(),
        _interrupt_requested=False, _touch_activity=lambda message: None,
    )
    monkeypatch.setattr(tool_executor, "_resolve_sequential_tool_timeout", lambda: 0.1)
    monkeypatch.setattr(tool_executor, "_emit_terminal_post_tool_call", lambda *a, **kw: None)

    def run_tool(agent_arg, **kwargs):
        time.sleep(0.25)
        return tool_executor._ManagedToolResult("finished", {}, [], False, True)

    monkeypatch.setattr(tool_executor, "_run_agent_tool_execution_middleware", run_tool)
    try:
        result = tool_executor._run_sequential_tool_execution_middleware(
            agent, function_name=name, function_args={}, effective_task_id="t",
            tool_call_id="call", execute=None,
        )
        assert result.result == "finished"
        assert not isinstance(result.result, tool_executor._ToolTimeoutResult)
    finally:
        registry.deregister(name)


def test_terminal_and_process_floors_leave_other_tools_and_background_calls_alone(monkeypatch):
    from tools.process_registry_wait import process_deadline_floor
    from tools.terminal_tool import _terminal_deadline_floor

    monkeypatch.setenv("TERMINAL_TIMEOUT", "600")
    assert declared_deadline_floor("terminal", {"command": "build", "timeout": 600}) > 600
    assert _terminal_deadline_floor({"command": "build", "background": True, "timeout": 600}) is None
    assert process_deadline_floor({"action": "wait", "timeout": 900}) == 600
    assert process_deadline_floor({"action": "poll"}) is None
    assert registry.get_deadline_floor("spec_missing_plugin_tool", {}) is None
    calls = [
        SimpleNamespace(name="terminal", args={"command": "build", "timeout": 600}, parse_error=None),
        SimpleNamespace(name="spec_missing_plugin_tool", args={}, parse_error=None),
    ]
    assert batch_deadline(420.0, calls) > 600
    assert batch_deadline(None, calls) is None
