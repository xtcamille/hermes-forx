from types import SimpleNamespace

from agent.prompt_cache_scope import resolve_prompt_cache_scope
from agent.transports.chat_completions import _add_prompt_cache_key
from agent.transports.codex import _cache_scope_from_session_id
from cron.scheduler import _CronRunScope
from cron.scheduler_provider import _profile_cron_scope
from hermes_state import SessionDB


def test_recurring_inbox_fires_reuse_only_the_owning_job_and_profile_key(tmp_path):
    def fire(home, job, run):
        sid = f"cron_{job}_20261204_120000_{run:032x}"
        with _profile_cron_scope(home):
            scope = _CronRunScope({"id": job}, job, str(run))
            try:
                scope.enter(sid, job)
                agent = SimpleNamespace(session_id=sid, platform="cron")
                resolved = resolve_prompt_cache_scope(agent)
                assert _cache_scope_from_session_id(sid) == resolved
                assert _cache_scope_from_session_id("child-run") == "child-run"
                args = {}
                _add_prompt_cache_key(args, messages=[{"role": "system", "content": "Weekly report"}],
                                      tools=[], supports_prompt_cache_key=True, session_id=sid, cache_scope_id=resolved)
            finally:
                scope.exit()
            assert _cache_scope_from_session_id(sid) == sid
        return args["prompt_cache_key"]

    a, b = tmp_path / "a", tmp_path / "b"
    a.mkdir()
    b.mkdir()
    first = fire(a, "weekly", 1)
    assert fire(b, "weekly", 1) != first
    assert fire(a, "weekly", 2) == first
    assert fire(a, "daily", 3) != first


def test_compression_rotation_reuses_the_job_key_only_until_the_fire_exits(tmp_path):
    root = "cron_daily_20261204_120000_01"
    with _profile_cron_scope(tmp_path):
        db = SessionDB(tmp_path / "state.db")
        try:
            db.create_session(root, source="cron")
            db.end_session(root, "compression")
            db.create_session("rotated", source="cron", parent_session_id=root)
            agent = SimpleNamespace(session_id="rotated", _session_db=db)
            assert resolve_prompt_cache_scope(agent) == root
            scope = _CronRunScope({"id": "daily"}, "daily", "01")
            try:
                scope.enter(root, "daily")
                assert resolve_prompt_cache_scope(agent) == _cache_scope_from_session_id(root) != root
            finally:
                scope.exit()
            assert resolve_prompt_cache_scope(agent) == root
        finally:
            db.close()
