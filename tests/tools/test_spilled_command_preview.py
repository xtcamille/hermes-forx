import json
from pathlib import Path

import pytest

from tools.budget_config import BudgetConfig
from tools.tool_result_storage import extract_persisted_path, maybe_persist_tool_result


@pytest.mark.parametrize("tool", ["execute_code", "terminal", "__budget_enforcement__"])
def test_spilled_command_exposes_status_and_tail_while_retaining_full_json(tool):
    log = "START compile\n" + ("ordinary line\n" * 600) + "FAILED: final diagnostic"
    content = json.dumps({"output": log, "exit_code": 3, "error": None})
    block = maybe_persist_tool_result(content, tool, "build", threshold=100, config=BudgetConfig(preview_size=400))
    assert "START compile" in block and "FAILED: final diagnostic" in block and '"exit_code": 3' in block
    assert Path(extract_persisted_path(block)).read_text(encoding="utf-8") == content
