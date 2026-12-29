import subprocess
import threading
import time
import types

import pytest

from audio.changes import AudioChanges


@pytest.fixture
def server():
    """A stand-in for `pactl subscribe` that prints what the test writes to it."""
    spawned = []

    def spawn(_argv):
        spawned.append(subprocess.Popen(["cat"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True))
        return spawned[-1]

    changes = AudioChanges(spawn)
    yield changes, spawned
    changes.stop()
    for proc in spawned:
        proc.stdin.close()
        proc.wait(5)


def announce(proc, line):
    proc.stdin.write(line + "\n")
    proc.stdin.flush()


def eventually(check):
    deadline = time.monotonic() + 5
    while not (found := check()) and time.monotonic() < deadline:
        time.sleep(0.01)
    return found


def test_only_a_change_in_the_output_asks_for_a_new_look(server):
    changes, spawned = server
    assert changes.pending() is True
    assert changes.pending() is False
    announce(spawned[0], "Event 'new' on client #91")
    announce(spawned[0], "Event 'change' on sink #56")
    assert eventually(changes.pending)
    assert changes.pending() is False
    assert len(spawned) == 1


def test_panels_own_queries_do_not_count_as_a_change(server):
    changes, spawned = server
    changes.pending()
    announce(spawned[0], "Event 'new' on client #91")
    announce(spawned[0], "Event 'remove' on client #91")
    spawned[0].stdin.close()
    assert eventually(lambda: all(thread.name != "audio-changes" for thread in threading.enumerate()))
    assert not changes._changed.is_set()


def test_a_listener_that_died_is_replaced_and_counts_as_a_change(server):
    changes, spawned = server
    changes.pending()
    spawned[0].kill()
    spawned[0].wait(5)
    assert changes.pending() is True
    assert changes.pending() is False
    assert len(spawned) == 2


def test_without_a_listener_every_look_is_due():
    def missing(_argv):
        raise FileNotFoundError("pactl")

    changes = AudioChanges(missing)
    assert [changes.pending(), changes.pending()] == [True, True]


def test_a_change_announced_while_it_looks_is_not_lost(monkeypatch):
    changes = AudioChanges(None)
    changes._proc = types.SimpleNamespace(poll=lambda: None)
    look = changes._changed.is_set

    def announced_meanwhile():
        seen = look()
        changes._changed.set()
        return seen

    with monkeypatch.context() as patch:
        patch.setattr(changes._changed, "is_set", announced_meanwhile)
        first = changes.pending()
    assert first or changes.pending()


def test_closing_while_the_listener_starts_leaves_nothing_running(server):
    changes, spawned = server
    spawn = changes._spawn

    def closed_meanwhile(argv):
        proc = spawn(argv)
        changes.stop()
        return proc

    changes._spawn = closed_meanwhile
    changes.pending()
    assert spawned[0].wait(5) is not None
    assert changes._proc is None
