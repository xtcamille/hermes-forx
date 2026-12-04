import asyncio

import pytest
from fastapi import HTTPException

from cron import jobs
from cron.scheduler import _deliver_result
from cron.scheduler_preflight import _preflight_check_delivery
from cron.scheduler_provider import _profile_cron_scope
from hermes_cli.web_routers.cron import cron_inbox, open_cron_inbox_item
from hermes_state_registry import acquire, release_or_close


def test_filed_run_is_continuable_idempotent_and_profile_scoped(tmp_path, monkeypatch):
    from agent import secret_scope
    monkeypatch.setenv("FORX_HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setattr(secret_scope, "_MULTIPLEX_ACTIVE", True)
    root = "cron_report_shared"
    tip = "compressed-report"
    job = {"id": "report", "name": "Weekly", "deliver": "inbox", "_inbox_session_id": root}
    homes = [tmp_path / "profiles" / name for name in ("a", "b")]
    for home in homes:
        home.mkdir(parents=True)
        (home / "config.yaml").write_text("{}\n", encoding="utf-8")
        with _profile_cron_scope(home):
            db = acquire()
            try:
                db.create_session(root, source="cron")
                db.append_message(root, "assistant", "Weekly results")
                db.end_session(root, "compression")
                db.create_session(tip, source="cron", parent_session_id=root)
                db.append_message(tip, "assistant", "Follow-up context")
            finally:
                release_or_close(db)
    with _profile_cron_scope(homes[0]):
        assert _preflight_check_delivery(job) is None
        assert _deliver_result(job, "Weekly results") is None
        item, = asyncio.run(cron_inbox(profile="a"))["items"]
        assert item["session_id"] == root and item["unread"] and item["preview"] == "Weekly results"
        assert asyncio.run(open_cron_inbox_item(root, profile="a")) == {"session_id": tip}
        assert _deliver_result(job, "A delivery retry") is None
    with _profile_cron_scope(homes[1]):
        assert asyncio.run(cron_inbox(profile="b"))["items"] == []
        with pytest.raises(HTTPException) as exc:
            asyncio.run(open_cron_inbox_item(root, profile="b"))
        assert exc.value.status_code == 404
    with _profile_cron_scope(homes[0]):
        reopened, = asyncio.run(cron_inbox(profile="a"))["items"]
        assert reopened == {**item, "unread": False}


def test_script_job_cannot_move_to_inbox(tmp_path):
    with _profile_cron_scope(tmp_path):
        with pytest.raises(ValueError, match="requires an agent"):
            jobs.create_job(schedule="1h", prompt="check", script="check.py", no_agent=True, deliver="inbox")
        job = jobs.create_job(schedule="1h", prompt="check", script="check.py", no_agent=True, deliver="local")
        with pytest.raises(ValueError, match="requires an agent"):
            jobs.update_job(job["id"], {"failure_deliver": "inbox"})
        assert jobs.get_job(job["id"])["deliver"] == "local"
