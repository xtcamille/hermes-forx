import base64
import json
import os
import time

from agent.image_replay import RECEIPT, cleanup_retained_images
from agent.session_persistence import _db_flush_row
from agent.turn_context import build_api_messages
from hermes_state import SessionDB


PNG = bytes.fromhex("89504e470d0a1a0a0000000d49484452000000010000000108020000009077"
                    "53de0000000c4944415408d763f8cfc0f00f00050201ff2ecf3ca10000000049454e44ae426082")


class Agent:
    provider, model, api_mode = "custom", "vision-fixture", "chat_completions"
    _compression_warning = ephemeral_system_prompt = None
    _current_turn_timestamp = 1000
    _copy_reasoning_content_for_api = staticmethod(lambda msg, target: None)
    _should_sanitize_tool_calls = staticmethod(lambda: False)

    def __init__(self, db, sid):
        self._session_db, self.session_id = db, sid


def wire(agent, history):
    request, _ = build_api_messages(agent, history + [{"role": "user", "content": "Look again"}],
                                    current_turn_user_idx=len(history), ext_prefetch_cache="", plugin_user_context="",
                                    moa_config=None, active_system_prompt="")
    return [m["content"] for m in request if m["role"] == "user"]


def test_restart_restores_only_the_owner_native_bytes_and_leaves_history_textual(tmp_path, monkeypatch):
    from hermes_constants import reset_hermes_home_override, set_hermes_home_override
    homes = [tmp_path / name for name in ("a", "b")]
    for home in homes:
        home.mkdir()
        (home / "config.yaml").write_text(json.dumps({"agent": {"image_input_mode": "native"}}), encoding="utf-8")
    parts = [{"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(PNG).decode(),
                                                "detail": "high"}}, {"type": "text", "text": "caption"}]
    sid = "same-session"
    monkeypatch.setenv("HERMES_HOME", str(homes[0]))
    monkeypatch.setenv("FORX_HOME", str(homes[0]))
    token = set_hermes_home_override(homes[0])
    try:
        db = SessionDB(homes[0] / "state.db")
        try:
            db.create_session(sid, source="gui")
            row = _db_flush_row(Agent(db, sid), {"role": "user", "content": parts}, False)
            assert (row.get("display_metadata") or {}).get(RECEIPT)
            db.append_messages_batch(sid, [row])
            db.append_message(sid, "assistant", "I saw the chart.")
        finally:
            db.close()
        db = SessionDB(homes[0] / "state.db")
        try:
            history = db.get_messages_as_conversation(sid)
            assert history[0]["content"] == "[screenshot]\ncaption"
            resumed = Agent(db, sid)
            rebuilt = wire(resumed, history)[0]
            assert rebuilt == parts, (resumed.__dict__.get("_image_replay_window"), history[0].get("display_metadata"))
            assert history[0]["content"] == "[screenshot]\ncaption"
            assert all("base64" not in str(m.get("display_metadata")) for m in history)
            for n, expected_images in ((5, 5), (6, 3)):
                result = wire(Agent(db, sid), history * n)[:-1]
                assert result == [history[0]["content"]] * (n - expected_images) + [parts] * expected_images
            other = set_hermes_home_override(homes[1])
            try:
                assert isinstance(wire(Agent(None, sid), history)[0], str)
            finally:
                reset_hermes_home_override(other)
            assert wire(Agent(db, sid), history)[0] == parts
            image, = (homes[0] / "cache/native-images").glob("*-image-*")
            image.write_bytes(b"changed")
            assert wire(resumed, history)[0] == parts  # The in-flight turn retains its exact request prefix.
            assert isinstance(wire(Agent(db, sid), history)[0], str)
            os.utime(image, (time.time() - 90000,) * 2)
            assert cleanup_retained_images() >= 1
            assert not image.exists()
        finally:
            db.close()
    finally:
        reset_hermes_home_override(token)


def test_text_and_remote_links_do_not_mint_replay_receipts():
    agent = Agent(None, "s")
    for content in ("[Image attached at: some.png]\n[screenshot]",
                    [{"type": "image_url", "image_url": {"url": "https://example.test/chart.png"}}]):
        row = _db_flush_row(agent, {"role": "user", "content": content}, False)
        assert RECEIPT not in (row.get("display_metadata") or {})
