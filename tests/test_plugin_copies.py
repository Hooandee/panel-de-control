import signal

import pytest

from plugin_copies import freeze_older_copies, frozen_leftovers, holds_file_lock, older_copies

TITLE = b"Panel de Control (/home/deck/homebrew/plugins/Panel de Control/main.py)"


def _process(root, pid, started, title=TITLE, parent=1977, state=b"S"):
    folder = root / str(pid)
    folder.mkdir()
    (folder / "cmdline").write_bytes(title + b"\0\0")
    fields = [state, str(parent).encode()] + [b"0"] * 17 + [str(started).encode(), b"0"]
    (folder / "stat").write_bytes(str(pid).encode() + b" (Panel de Contro) " + b" ".join(fields))


def test_finds_only_the_copy_decky_lost(tmp_path):
    # MSI Claw 8 AI+: 101249 (0.111.0) was still writing TDP and fans beside 110616 (0.117.0).
    _process(tmp_path, 110616, 900)
    _process(tmp_path, 101249, 500)
    _process(tmp_path, 120000, 950)
    _process(tmp_path, 2043, 100, b"Colores (/home/deck/homebrew/plugins/Colores/main.py)")
    _process(tmp_path, 2044, 100, parent=1)
    _process(tmp_path, 2045, 100, state=b"T")
    _process(tmp_path, 2046, 100, parent=1, state=b"T")
    assert older_copies(str(tmp_path), 110616) == {101249: 500}
    assert older_copies(str(tmp_path), 101249) == {}
    assert frozen_leftovers(str(tmp_path), 110616) == [2046]


def test_a_lost_copy_is_frozen_and_never_closed():
    sent = []
    outcome = freeze_older_copies(
        leftovers=list, find=lambda: {7: 500}, locked=lambda _pid: False,
        kill=lambda pid, number: sent.append((pid, number)), sleep=lambda _s: None,
    )
    assert outcome == {7: "frozen"}
    assert sent == [(7, signal.SIGSTOP)]


def test_a_copy_that_is_already_leaving_is_not_touched():
    seen = iter([{7: 500}])
    sent = []
    assert freeze_older_copies(
        leftovers=list, find=lambda: next(seen, {}), kill=lambda *args: sent.append(args), sleep=lambda _s: None,
    ) == {}
    assert sent == []


def test_a_reused_pid_is_left_alone():
    seen = iter([{7: 500}])
    sent = []
    assert freeze_older_copies(
        leftovers=list, find=lambda: next(seen, {7: 999}), kill=lambda *args: sent.append(args), sleep=lambda _s: None,
    ) == {}
    assert sent == []


@pytest.mark.parametrize("busy, outcome", [(2, "frozen"), (999, "frozen_with_lock")])
def test_a_copy_holding_a_lock_is_let_go_until_it_releases_it(busy, outcome):
    answers = iter([True] * busy)
    sent = []
    assert freeze_older_copies(
        leftovers=list, find=lambda: {7: 500}, locked=lambda _pid: next(answers, False),
        kill=lambda _pid, number: sent.append(number), sleep=lambda _s: None,
    ) == {7: outcome}
    assert sent[-1] == signal.SIGSTOP


def test_reads_the_owner_of_a_file_lock(tmp_path):
    locks = tmp_path / "locks"
    locks.write_text("1: FLOCK  ADVISORY  WRITE 61818 00:1f:42 0 EOF\n1: -> FLOCK  ADVISORY  WRITE 99 00:1f:42 0 EOF\n")
    assert holds_file_lock(61818, str(locks)) is True
    assert holds_file_lock(61819, str(locks)) is False


def test_copies_frozen_under_a_previous_decky_are_removed():
    sent = []
    assert freeze_older_copies(
        find=dict, leftovers=lambda: [9], kill=lambda *args: sent.append(args),
    ) == {9: "removed"}
    assert sent == [(9, signal.SIGKILL)]
