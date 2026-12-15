import os

from hud_v2.screenshots import LIMIT, ScreenshotLibrary


def _shot(home, user, app, name, mtime, size=10):
    folder = home / ".local/share/Steam/userdata" / user / "760/remote" / app / "screenshots"
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / name
    path.write_bytes(b"\xff\xd8" + b"x" * size)
    os.utime(path, (mtime, mtime))
    return path


def _library(tmp_path, run=None, find=lambda: None):
    return ScreenshotLibrary(str(tmp_path), str(tmp_path / "cache"), find=find, run=run or (lambda *a: 1))


def test_lists_every_account_newest_first_and_ignores_the_rest(tmp_path):
    _shot(tmp_path, "111", "570", "a.jpg", 100)
    _shot(tmp_path, "222", "730", "b.jpg", 300)
    _shot(tmp_path, "111", "570", "c.jpg", 200)
    _shot(tmp_path, "111", "570", "notes.txt", 400)
    folder = tmp_path / ".local/share/Steam/userdata/111/760/remote/570/screenshots/thumbnails"
    folder.mkdir()
    (folder / "a.jpg").write_bytes(b"x")
    listed = _library(tmp_path).listing()
    assert [s["id"] for s in listed] == ["222/730/b.jpg", "111/570/c.jpg", "111/570/a.jpg"]
    assert listed[0]["appid"] == 730


def test_listing_is_limited_and_empty_without_steam(tmp_path):
    assert _library(tmp_path).listing() == []
    for i in range(LIMIT + 5):
        _shot(tmp_path, "111", "570", f"{i}.jpg", 1000 + i)
    listed = _library(tmp_path).listing()
    assert len(listed) == LIMIT and listed[0]["id"] == f"111/570/{LIMIT + 4}.jpg"


def test_refuses_ids_that_leave_the_screenshot_folders(tmp_path):
    _shot(tmp_path, "111", "570", "a.jpg", 100)
    (tmp_path / "secret.jpg").write_bytes(b"x")
    library = _library(tmp_path)
    assert library.image("../../../secret.jpg") is None
    assert library.image("111/570/../../../../../../../secret.jpg") is None
    assert library.image("111/570/a.jpg") is not None


def test_without_an_encoder_only_light_originals_are_served(tmp_path):
    _shot(tmp_path, "111", "570", "small.jpg", 100, size=1000)
    _shot(tmp_path, "111", "570", "big.jpg", 200, size=2_000_000)
    library = _library(tmp_path)
    assert library.image("111/570/small.jpg").startswith("data:image/jpeg;base64,")
    assert library.image("111/570/big.jpg") is None


def test_reduced_copy_is_cached_by_path_and_version(tmp_path):
    path = _shot(tmp_path, "111", "570", "a.jpg", 100, size=2_000_000)
    calls = []

    def run(command, cancel, timeout):
        calls.append(command)
        with open(command[-1], "wb") as out:
            out.write(b"small")
        return 0

    library = _library(tmp_path, run=run, find=lambda: "/usr/bin/ffmpeg")
    first = library.image("111/570/a.jpg")
    assert first and len(calls) == 1 and "scale='min(1280,iw)'" in " ".join(calls[0])
    assert library.image("111/570/a.jpg") == first and len(calls) == 1
    library.image("111/570/a.jpg", 320)
    assert len(calls) == 2
    path.write_bytes(b"\xff\xd8" + b"y" * 50)
    os.utime(path, (999, 999))
    library.image("111/570/a.jpg")
    assert len(calls) == 3


def test_reductions_run_side_by_side_but_never_beyond_the_slots(tmp_path):
    import threading
    import time

    from hud_v2.screenshots import ENCODE_SLOTS

    for i in range(8):
        _shot(tmp_path, "111", "570", f"{i}.jpg", 100 + i, size=2_000_000)
    lock = threading.Lock()
    state = {"now": 0, "peak": 0}

    def run(command, cancel, timeout):
        with lock:
            state["now"] += 1
            state["peak"] = max(state["peak"], state["now"])
        time.sleep(0.05)
        with open(command[-1], "wb") as out:
            out.write(b"small")
        with lock:
            state["now"] -= 1
        return 0

    library = _library(tmp_path, run=run, find=lambda: "/usr/bin/ffmpeg")
    assert library.warm([f"111/570/{i}.jpg" for i in range(8)], 320) == 8
    assert 1 < state["peak"] <= ENCODE_SLOTS


def test_the_same_reduction_asked_by_many_is_encoded_once(tmp_path):
    import threading
    import time

    _shot(tmp_path, "111", "570", "a.jpg", 100, size=2_000_000)
    calls = []

    def run(command, cancel, timeout):
        calls.append(1)
        time.sleep(0.05)
        with open(command[-1], "wb") as out:
            out.write(b"small")
        return 0

    library = _library(tmp_path, run=run, find=lambda: "/usr/bin/ffmpeg")
    results = []
    threads = [threading.Thread(target=lambda: results.append(library.image("111/570/a.jpg", 320))) for _ in range(6)]
    for thread in threads:
        thread.start()
    for thread in threads:
        thread.join()
    assert len(calls) == 1 and len(results) == 6 and all(results)
