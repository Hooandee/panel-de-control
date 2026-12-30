import threading
import time

import pytest

from shared_reading import SharedReading


def test_callers_waiting_share_one_reading_started_after_they_asked():
    entered, release = threading.Event(), threading.Event()
    readings = []

    def read():
        readings.append(None)
        number = len(readings)
        if number == 1:
            entered.set()
            assert release.wait(5)
        return {"number": number}

    shared, results = SharedReading(read), []
    first = threading.Thread(target=lambda: results.append(shared()))
    first.start()
    assert entered.wait(5)
    waiting = [threading.Thread(target=lambda: results.append(shared())) for _ in range(3)]
    for thread in waiting:
        thread.start()
    deadline = time.monotonic() + 5
    while len(shared._turn._waiters) < 3 and time.monotonic() < deadline:
        time.sleep(0.01)
    release.set()
    for thread in (first, *waiting):
        thread.join(5)

    assert sorted(result["number"] for result in results) == [1, 2, 2, 2]
    results[-1]["number"] = "edited"
    assert shared() == {"number": 3}


def test_a_failed_reading_does_not_block_the_next():
    outcomes = iter([OSError("disk"), {"ok": True}])

    def read():
        outcome = next(outcomes)
        if isinstance(outcome, Exception):
            raise outcome
        return outcome

    shared = SharedReading(read)
    with pytest.raises(OSError):
        shared()
    assert shared() == {"ok": True}
