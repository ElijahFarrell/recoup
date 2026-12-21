"""One worker process runs several cases at once, and one failing pass doesn't stop it."""

import threading
import time

from sqlalchemy import func, select

from recoup.constants import InboxStatus
from recoup.models import InboxItem
from recoup.testing import make_case

CASE_COUNT = 4


def wait_until(condition, timeout_seconds: float = 5) -> bool:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if condition():
            return True
        time.sleep(0.02)
    return False


def test_cases_run_at_the_same_time(database, make_worker, monkeypatch):
    """Every run waits for all the others to start, so this only passes if they overlap."""
    all_running = threading.Barrier(CASE_COUNT, timeout=5)
    monkeypatch.setattr("recoup.worker.run_input", lambda *args, **kwargs: all_running.wait())
    for number in range(CASE_COUNT):
        make_case(database, title=f"case {number}", first_message="hello")
    worker = make_worker([])
    threading.Thread(target=worker.run_forever, args=(CASE_COUNT,), daemon=True).start()

    def every_input_is_done() -> bool:
        with database.transaction() as session:
            done = select(func.count()).select_from(InboxItem).where(InboxItem.status == InboxStatus.DONE)
            return session.scalar(done) == CASE_COUNT

    assert wait_until(every_input_is_done)


def test_a_failing_pass_does_not_stop_the_loop(make_worker):
    worker = make_worker([])
    passes = []

    def fail_once() -> bool:
        passes.append(1)
        if len(passes) == 1:
            raise RuntimeError("database is locked")
        return False

    threading.Thread(target=worker._repeat, args=(fail_once,), daemon=True).start()
    assert wait_until(lambda: len(passes) > 2)
