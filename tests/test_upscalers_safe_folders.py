import os

import pytest

from upscalers import safe_move


def test_only_roots_folders_towards_the_file_are_given_back_and_a_link_stops_it(tmp_path, monkeypatch):
    home, outside = tmp_path / "home", tmp_path / "outside"
    (home / ".local/share").mkdir(parents=True)
    (outside / "share").mkdir(parents=True)
    real, given = os.fstat, []
    monkeypatch.setattr(os, "geteuid", lambda: 0)
    monkeypatch.setattr(os, "fchown", lambda fd, uid, gid: given.append(real(fd).st_ino))

    class Root:
        def __init__(self, info):
            self.info, self.st_uid = info, 0

        def __getattr__(self, name):
            return getattr(self.info, name)

    monkeypatch.setattr(safe_move.os, "fstat", lambda fd: Root(real(fd)))
    safe_move.own_folders(home / ".local/share/new/file", home)
    assert given == [(home / ".local").stat().st_ino, (home / ".local/share").stat().st_ino]

    given.clear()
    (home / "link").symlink_to(outside, target_is_directory=True)
    with pytest.raises(safe_move.UnsafePath):
        safe_move.own_folders(home / "link/share/file", home)
    with pytest.raises(safe_move.UnsafePath):
        safe_move.own_folders(outside / "share/file", home)
    assert given == []
