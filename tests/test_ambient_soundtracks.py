import threading
import urllib.request

from ambient.adapters.soundtracks import candidates, Soundtracks
from ambient.core.settings import normalize_settings
from ambient.service import AmbientService


def test_downloads_require_opt_in_and_keep_shortcuts():
    assert normalize_settings({})["background"]["soundtracks"] == "off"
    bg = normalize_settings({"background": {"soundtracks": "selected", "soundtrackIds": ["4100000000", "../1", "4100000000"]}})["background"]
    assert bg["soundtracks"] == "selected"
    assert bg["soundtrackIds"] == ["4100000000"]


def test_search_prefers_matching_original_track():
    rows = [{"id": f"{i:011}", "title": title, "duration": 180} for i, title in enumerate([
        "Another game OST", "Silent Hill II piano cover", "Silent Hill 2 OST - Theme of Laura", "Silent Hill 2 Official Trailer",
    ])]
    assert [r["id"] for r in candidates("Silent Hill 2", rows)] == ["00000000002"]
    rows = [{"id": f"{i:011}", "title": f"Stardew Valley OST - {title}", "duration": 120}
            for i, title in enumerate(["Fair Theme", "Overture"])]
    assert candidates("Stardew Valley", rows)[0]["title"].endswith("Overture")
    rows = [{"id": "abcdefghijk", "title": "Pokémon Red & Blue Music: Opening Theme", "duration": 115}]
    assert candidates("Pokémon Blue", rows)
    assert not candidates("Pokémon Yellow", rows)
    rows[0]["title"] = "Silent Hill II OST"
    assert not candidates("Silent Hill", rows)


def test_cached_track_only_serves_valid_audio(tmp_path):
    songs = Soundtracks(str(tmp_path), str(tmp_path))
    assert not songs.path("../123")
    assert not songs.path("123")
    songs.root.mkdir()
    (songs.root / "123.m4a").symlink_to(__file__)
    assert not songs.path("123")


def test_game_launch_preserves_manual_choice_over_automatic_queue(tmp_path, monkeypatch):
    songs = Soundtracks(str(tmp_path), str(tmp_path))
    choices = []
    started = threading.Event()
    done = threading.Event()

    def download(appid, name, video, cancel):
        choices.append((appid, video))
        if len(choices) == 1:
            started.set()
            cancel.wait(2)
        else:
            done.set()
        return ""

    monkeypatch.setattr(songs, "_download", download)
    songs.sync({}, False)
    songs.enqueue("123", "Game", "abcdefghijk")
    assert started.wait(2)
    songs.stop(resume=True)
    songs.sync({"123": "Game"}, False)
    assert done.wait(2)
    assert choices == [("123", "abcdefghijk")] * 2
    songs.stop()


def test_offline_soundtrack_and_interrupted_replacement(tmp_path, monkeypatch):
    service = AmbientService(str(tmp_path / "settings"), str(tmp_path / "cache"), str(tmp_path))
    songs = service.soundtracks
    appid = "4200000000"
    audio = b"\0\0\0\x18ftypdash" + bytes(3000)
    started = threading.Event()
    release = threading.Event()

    def run(args, output, cancel):
        output.write(audio)
        if started.is_set():
            release.set()
            cancel.wait(2)
        started.set()

    monkeypatch.setattr(songs, "_run", run)
    monkeypatch.setattr(songs, "search", lambda query, title, cancel: [{"id": "abcdefghijk"}] if title == "Game" else [])
    try:
        assert service.soundtrack(appid, "Game") is None
        assert not started.is_set()
        service.save_settings({"background": {"soundtracks": "focus", "gameThemes": True}})
        songs.sync({}, False)
        assert service.soundtrack(appid, "Game (USA).zip") is None
        assert started.wait(2)
        worker = songs.worker
        if worker:
            worker.join(2)
        url = service.soundtrack(appid, "Game")
        with urllib.request.urlopen(urllib.request.Request(url, headers={"Range": "bytes=4-7"})) as response:
            assert response.status == 206 and response.read() == b"ftyp"
        assert not release.is_set()
        songs.enqueue(appid, "Game", "12345678901")
        assert release.wait(2)
        worker = songs.worker
        service.cancel_jobs()
        worker.join(2)
        assert not worker.is_alive()
        assert (songs.root / f"{appid}.m4a").read_bytes() == audio
        assert songs.status()["files"] == {appid: len(audio)}
        songs.remove(appid)
        assert not songs.path(appid)
    finally:
        service.close()
