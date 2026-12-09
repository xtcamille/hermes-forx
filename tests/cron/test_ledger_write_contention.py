"""A short write lock must not turn a completed scheduled run into a failure."""

import sqlite3
import threading
import time

from cron import executions
from cron.jobs import use_cron_store


def test_run_ledger_waits_for_writer_and_preserves_result(tmp_path, monkeypatch):
    with use_cron_store(tmp_path / "cron"):
        path = tmp_path / "cron" / "executions.db"
        monkeypatch.setattr(executions, "EXECUTIONS_FILE", path)
        attempt = executions.create_execution("report", source="test")
        executions.mark_execution_running(attempt["id"])
        holder = sqlite3.connect(path, timeout=0, check_same_thread=False)
        locked = threading.Event()

        def hold_write_lock():
            holder.execute("BEGIN IMMEDIATE")
            locked.set()
            time.sleep(5.5)
            holder.rollback()

        worker = threading.Thread(target=hold_write_lock)
        worker.start()
        try:
            assert locked.wait(2)
            finished = executions.finish_execution(attempt["id"], success=True)
        finally:
            worker.join(10)
            holder.close()
        assert finished["status"] == "completed"
        assert executions.get_execution(attempt["id"])["status"] == "completed"
