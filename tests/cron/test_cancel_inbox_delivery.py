import asyncio
import threading

from cron import executions, jobs, scheduler
from cron.scheduler_provider import _profile_cron_scope
from hermes_cli.web_routers.cron import cancel_cron_job, cron_inbox, list_cron_job_runs


def test_stop_targets_its_profile_and_execution_before_inbox_delivery(tmp_path, monkeypatch):
    from agent import secret_scope

    monkeypatch.setenv("FORX_HOME", str(tmp_path))
    monkeypatch.setenv("HERMES_HOME", str(tmp_path))
    monkeypatch.setattr(secret_scope, "_MULTIPLEX_ACTIVE", True)
    a, b = (tmp_path / "profiles" / name for name in ("first", "second"))
    for home in (a, b):
        home.mkdir(parents=True)
        (home / "config.yaml").write_text("{}\n", encoding="utf-8")
    with _profile_cron_scope(a):
        job = jobs.create_job("weekly", "every 1h", deliver="inbox")
        attempt = executions.create_execution(job["id"], source="builtin")["id"]
    with _profile_cron_scope(b):
        jobs.save_jobs([dict(job)])
        other = executions.create_execution(job["id"], source="builtin")["id"]
        executions.mark_execution_running(other)

    running, release = threading.Event(), threading.Event()
    def inference(_job, *, cancel_event, **_kw):
        running.set()
        assert release.wait(15)
        assert cancel_event.is_set()
        return True, "output", "This cancelled report must not be delivered.", None

    monkeypatch.setattr(scheduler, "run_job", inference)
    result = []
    def worker():
        with _profile_cron_scope(a):
            result.append(scheduler._run_one_job_body(dict(job, execution_id=attempt)))

    thread = threading.Thread(target=worker)
    thread.start()
    try:
        assert running.wait(15)
        assert not asyncio.run(cancel_cron_job(job["id"], profile="second", execution_id=attempt))["cancelled"]
        assert asyncio.run(cancel_cron_job(job["id"], profile="first", execution_id=attempt))["cancelled"]
    finally:
        release.set()
        thread.join(20)
    assert result == [True]
    with _profile_cron_scope(a):
        saved = jobs.get_job(job["id"])
        assert saved["enabled"] and saved["last_status"] == "cancelled" and saved["failure_streak"] == 0
        assert asyncio.run(cron_inbox(profile="first"))["items"] == []
        history = asyncio.run(list_cron_job_runs(job["id"], profile="first", include_outcomes=True))
        assert [(x["id"], x["status"]) for x in history["outcomes"]] == [(attempt, "cancelled")]
    with _profile_cron_scope(b):
        assert executions.get_execution(other)["status"] == "running"
        from cron.cancellation import cancel_requested
        assert not cancel_requested(other)
