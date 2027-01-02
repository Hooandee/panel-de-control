import base64
import hashlib
import io
import logging
import os
from collections import namedtuple

import pytest

from upscalers import assets
from upscalers.assets import AssetCache, AssetError
from upscalers.catalog import Asset

PAYLOAD = bytes(range(256)) * 4096
VALID_7Z = base64.b64decode(
    "N3q8ryccAAP+etsgDwAAAAAAAABsAAAAAAAAAHcvIH0AOByKIZXeU/5f//zN0AABBAYAAQkPAAcLAQABIwMBAQVdAACAAAwFAAgKASpvXtcAAAUBERcAZQBuAGcAaQBuAGUALgB0AHgAdAAAABQKAQCAd9jp7IPdARIKAQCAd9jp7IPdARMKAQAPddjp7IPdARUGAQAggKSBAAA="
)


def test_valid_7z_extracts_with_reduced_path_and_logs_the_extractor(tmp_path, monkeypatch, caplog):
    from pdc_platform.host_env import resolve_bin

    if not any(os.path.isabs(resolve_bin(name)) for name in ("bsdtar", "7z")):
        pytest.skip("no system 7z extractor")
    digest = hashlib.sha256(VALID_7Z).hexdigest()
    asset = Asset("probe", "representative.7z", digest, len(VALID_7Z), ("http://invalid",), archive=True)
    for path in ("/usr/bin:/bin", ""):
        monkeypatch.setenv("PATH", path)
        cache = AssetCache(tmp_path / ("normal" if path else "reduced"), logger=logging.getLogger(__name__))
        cache.file(asset).parent.mkdir(parents=True)
        cache.file(asset).write_bytes(VALID_7Z)
        with caplog.at_level(logging.INFO):
            unpacked = cache.ensure(asset, lambda _: None, lambda: False)
        assert (unpacked / "engine.txt").read_bytes() == b"probe"
    assert "asset=probe" in caplog.text
    assert "tool=" in caplog.text
    assert "rc=0" in caplog.text


def test_archive_extraction_tries_7z_after_bsdtar_failure_with_clean_env(tmp_path, monkeypatch, caplog):
    digest = hashlib.sha256(VALID_7Z).hexdigest()
    asset = Asset("probe", "representative.7z", digest, len(VALID_7Z), ("http://invalid",), archive=True)
    cache = AssetCache(tmp_path / "cache", logger=logging.getLogger(__name__))
    cache.file(asset).parent.mkdir(parents=True)
    cache.file(asset).write_bytes(VALID_7Z)
    monkeypatch.setattr(assets, "resolve_bin", lambda name: f"/usr/bin/{name}")
    monkeypatch.setenv("LD_LIBRARY_PATH", "/frozen")
    monkeypatch.delenv("LD_LIBRARY_PATH_ORIG", raising=False)
    calls = []

    def run(command, **kwargs):
        calls.append((command, kwargs))
        if command[0].endswith("bsdtar"):
            staging = command[command.index("-C") + 1]
            (assets.Path(staging) / "stale.txt").write_bytes(b"partial")
            return assets.subprocess.CompletedProcess(command, 2, b"private-member-name", b"/home/user/private/archive.7z: secret")
        staging = next(arg[2:] for arg in command if arg.startswith("-o"))
        (assets.Path(staging) / "engine.txt").write_bytes(b"probe")
        return assets.subprocess.CompletedProcess(command, 0, b"", b"")

    monkeypatch.setattr(assets.subprocess, "run", run)
    with caplog.at_level(logging.INFO):
        unpacked = cache.ensure(asset, lambda _: None, lambda: False)
    assert (unpacked / "engine.txt").read_bytes() == b"probe"
    assert not (unpacked / "stale.txt").exists()
    assert [call[0][0] for call in calls] == ["/usr/bin/bsdtar", "/usr/bin/7z"]
    assert all(call[1]["env"].get("LD_LIBRARY_PATH") is None for call in calls)
    assert all(call[1]["stdin"] == assets.subprocess.DEVNULL for call in calls)
    assert "tool=bsdtar result=exit_nonzero rc=2" in caplog.text
    assert "tool=7z result=success rc=0" in caplog.text
    assert "result=recovered tool=7z" in caplog.text
    assert "private-member-name" not in caplog.text
    assert "/home/user/private" not in caplog.text
    assert "secret" not in caplog.text


def test_missing_extractors_report_a_closed_reason_without_archive_output(tmp_path, monkeypatch, caplog):
    digest = hashlib.sha256(VALID_7Z).hexdigest()
    asset = Asset("probe", "representative.7z", digest, len(VALID_7Z), ("http://invalid",), archive=True)
    cache = AssetCache(tmp_path / "cache", logger=logging.getLogger(__name__))
    cache.file(asset).parent.mkdir(parents=True)
    cache.file(asset).write_bytes(VALID_7Z)
    monkeypatch.setattr(assets, "resolve_bin", lambda name: name)
    monkeypatch.setattr(assets.shutil, "which", lambda name: None)
    with caplog.at_level(logging.INFO), pytest.raises(AssetError, match="unpack_failed"):
        cache.ensure(asset, lambda _: None, lambda: False)
    assert "tool=bsdtar result=unavailable" in caplog.text
    assert "tool=7z result=unavailable" in caplog.text
    assert "result=failed tool=none reason=no_tool" in caplog.text


def test_missing_7z_member_reports_closed_reason(tmp_path, monkeypatch, caplog):
    from pdc_platform.host_env import resolve_bin

    if not any(os.path.isabs(resolve_bin(name)) for name in ("bsdtar", "7z")):
        pytest.skip("no system 7z extractor")
    digest = hashlib.sha256(VALID_7Z).hexdigest()
    asset = Asset("probe", "representative.7z", digest, len(VALID_7Z), ("http://invalid",), member="secret.dll")
    cache = AssetCache(tmp_path / "cache", logger=logging.getLogger(__name__))
    cache.file(asset).parent.mkdir(parents=True)
    cache.file(asset).write_bytes(VALID_7Z)
    with caplog.at_level(logging.INFO), pytest.raises(AssetError, match="unpack_failed"):
        cache.ensure(asset, lambda _: None, lambda: False)
    assert "asset=probe result=failed reason=member_missing" in caplog.text
    assert "secret.dll" not in caplog.text


def test_7z_members_share_the_verified_unpack_and_keep_exact_paths(tmp_path, monkeypatch):
    cache = AssetCache(tmp_path)
    payload = b"verified archive"
    digest = hashlib.sha256(payload).hexdigest()
    first = Asset("loader", "sdk.7z", digest, len(payload), ("http://invalid",), member="bin/loader.dll")
    second = Asset("provider", "sdk.7z", digest, len(payload), ("http://invalid",), member="bin/provider.dll")
    cache.file(first).parent.mkdir(parents=True)
    cache.file(first).write_bytes(payload)
    unpacked = []
    def unpack(asset):
        unpacked.append(asset.id)
        folder = cache.unpacked(asset)
        (folder / "bin").mkdir(parents=True)
        (folder / "bin/loader.dll").write_bytes(b"loader")
        (folder / "bin/provider.dll").write_bytes(b"provider")
        (folder / ".complete").write_text(digest)
    monkeypatch.setattr(cache, "_unpack", unpack)
    assert cache.ensure(first, lambda _: None, lambda: False).read_bytes() == b"loader"
    assert cache.ensure(second, lambda _: None, lambda: False).read_bytes() == b"provider"
    assert unpacked == ["loader"]


def test_member_rejects_parent_traversal_before_cache_access(tmp_path):
    cache = AssetCache(tmp_path)
    asset = Asset("bad", "sdk.7z", "abc", 1, ("http://invalid",), member="../outside.dll")
    with pytest.raises(AssetError, match="unsafe_archive"):
        cache.ensure(asset, lambda _: None, lambda: False)


def _asset(urls=("http://mirror-a/file", "http://mirror-b/file"), payload=PAYLOAD):
    return Asset("thing", "thing.bin", hashlib.sha256(payload).hexdigest(), len(payload), urls)


class Response(io.BytesIO):
    def __init__(self, data: bytes, status: int = 200, fail_after: int | None = None):
        super().__init__(data)
        self.status = status
        self.fail_after = fail_after

    def read(self, size=-1):
        if self.fail_after is not None and self.tell() >= self.fail_after:
            raise OSError("connection reset")
        return super().read(size)

    def __enter__(self):
        return self

    def __exit__(self, *exc):
        return False


@pytest.fixture(autouse=True)
def no_waits(monkeypatch):
    monkeypatch.setattr(assets, "BACKOFF_S", (0, 0, 0))
    monkeypatch.setattr(assets.shutil, "disk_usage", lambda path: namedtuple("U", "total used free")(0, 0, 10**12))


def test_a_dropped_download_resumes_where_it_stopped(tmp_path, monkeypatch):
    asset = _asset()
    calls = []

    def urlopen(request, timeout, context):
        calls.append((request.full_url, request.get_header("Range")))
        if len(calls) == 1:
            return Response(PAYLOAD, fail_after=300_000)
        start = int(request.get_header("Range").split("=")[1].rstrip("-"))
        return Response(PAYLOAD[start:], status=206)

    monkeypatch.setattr(assets.urllib.request, "urlopen", urlopen)
    seen = []
    path = AssetCache(tmp_path).ensure(asset, seen.append, lambda: False)
    assert path.read_bytes() == PAYLOAD
    assert calls[0][1] is None and calls[1][1].startswith("bytes=")
    assert seen[-1] == len(PAYLOAD)


def test_a_server_that_ignores_range_restarts_cleanly(tmp_path, monkeypatch):
    asset = _asset()
    responses = [Response(PAYLOAD, fail_after=300_000), Response(PAYLOAD, status=200)]
    monkeypatch.setattr(assets.urllib.request, "urlopen", lambda *a, **k: responses.pop(0))
    assert AssetCache(tmp_path).ensure(asset, lambda n: None, lambda: False).read_bytes() == PAYLOAD


def test_a_bad_mirror_is_skipped_for_the_next(tmp_path, monkeypatch):
    asset = _asset()

    def urlopen(request, timeout, context):
        return Response(b"x" * len(PAYLOAD) if "mirror-a" in request.full_url else PAYLOAD)

    monkeypatch.setattr(assets.urllib.request, "urlopen", urlopen)
    assert AssetCache(tmp_path).ensure(asset, lambda n: None, lambda: False).read_bytes() == PAYLOAD


def test_gives_up_after_retries_and_keeps_the_part_for_next_time(tmp_path, monkeypatch):
    asset = _asset(urls=("http://only/file",))
    attempts = []

    def urlopen(request, timeout, context):
        attempts.append(request.get_header("Range"))
        return Response(PAYLOAD, fail_after=100_000 * len(attempts))

    monkeypatch.setattr(assets.urllib.request, "urlopen", urlopen)
    with pytest.raises(AssetError) as error:
        AssetCache(tmp_path).ensure(asset, lambda n: None, lambda: False)
    assert error.value.code == "download_failed"
    assert len(attempts) == assets.RETRIES
    assert AssetCache(tmp_path).partial(asset).stat().st_size > 0


def test_refuses_to_start_without_room_for_it(tmp_path, monkeypatch):
    asset = _asset()
    monkeypatch.setattr(assets.shutil, "disk_usage", lambda path: namedtuple("U", "total used free")(0, 0, 1000))
    monkeypatch.setattr(assets.urllib.request, "urlopen", lambda *a, **k: pytest.fail("must not download"))
    with pytest.raises(AssetError) as error:
        AssetCache(tmp_path).ensure(asset, lambda n: None, lambda: False)
    assert error.value.code == "no_space"


def test_cancel_stops_the_download(tmp_path, monkeypatch):
    asset = _asset()
    monkeypatch.setattr(assets.urllib.request, "urlopen", lambda *a, **k: Response(PAYLOAD))
    with pytest.raises(AssetError) as error:
        AssetCache(tmp_path).ensure(asset, lambda n: None, lambda: True)
    assert error.value.code == "cancelled"


def _tarball(tmp_path, members):
    import tarfile
    path = tmp_path / "layer.tar.xz"
    with tarfile.open(path, "w:xz") as archive:
        for name, data in members.items():
            info = tarfile.TarInfo(name)
            if data is None:
                info.type, info.linkname = tarfile.SYMTYPE, "/etc/passwd"
                archive.addfile(info)
            else:
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))
    payload = path.read_bytes()
    return Asset("layer", "layer.tar.xz", hashlib.sha256(payload).hexdigest(), len(payload), ("http://invalid",), archive=True), payload


def test_a_tarball_unpacks_without_any_system_tool(tmp_path, monkeypatch):
    asset, payload = _tarball(tmp_path, {"lib/layer.so": b"layer", "share/layer.json": b"{}"})
    cache = AssetCache(tmp_path / "cache")
    cache.file(asset).parent.mkdir(parents=True)
    cache.file(asset).write_bytes(payload)
    monkeypatch.setattr(assets.shutil, "which", lambda tool: None)
    unpacked = cache.ensure(asset, lambda _: None, lambda: False)
    assert (unpacked / "lib/layer.so").read_bytes() == b"layer"
    assert (unpacked / "share/layer.json").read_bytes() == b"{}"


@pytest.mark.parametrize("name", ["../escape.so", "/abs.so", "link"])
def test_a_tarball_that_leaves_its_folder_is_rejected(tmp_path, name):
    asset, payload = _tarball(tmp_path, {name: None if name == "link" else b"x"})
    cache = AssetCache(tmp_path / "cache")
    cache.file(asset).parent.mkdir(parents=True)
    cache.file(asset).write_bytes(payload)
    with pytest.raises(AssetError, match="unsafe_archive"):
        cache.ensure(asset, lambda _: None, lambda: False)
    assert not cache.unpacked(asset).exists()


def test_lossless_installs_over_an_unpack_that_only_peeled_the_compression(tmp_path, monkeypatch):
    from upscalers import catalog, lsfg
    from upscalers.service import UpscalerService
    asset, payload = _tarball(tmp_path, {name: b'{"layer": {"library_path": "../../../lib/liblsfg-vk-layer.so"}}' if name.endswith('.json') else name.encode()
                                         for name in lsfg.LAYER_FILES})
    asset = Asset(catalog.LSFG_ARCHIVE, asset.filename, asset.sha256, asset.size, asset.urls, archive=True)
    monkeypatch.setitem(catalog.ASSETS, catalog.LSFG_ARCHIVE, asset)
    (tmp_path / "home").mkdir()
    (tmp_path / "proc").mkdir()
    service = UpscalerService(str(tmp_path / "home"), str(tmp_path / "state"), "rdna2", proc=str(tmp_path / "proc"))
    service.cache.file(asset).parent.mkdir(parents=True)
    service.cache.file(asset).write_bytes(payload)
    stale = service.cache.unpacked(asset)
    stale.mkdir()
    (stale / "layer.tar").write_bytes(b"what 7z leaves behind")
    (stale / ".complete").write_text(asset.sha256)
    assert service.lsfg_install()["installed"]


def test_archive_retries_when_extractor_reports_success_without_files(tmp_path, monkeypatch):
    digest = hashlib.sha256(VALID_7Z).hexdigest()
    asset = Asset("probe", "representative.7z", digest, len(VALID_7Z), ("http://invalid",), archive=True)
    cache = AssetCache(tmp_path)
    cache.file(asset).parent.mkdir(parents=True)
    cache.file(asset).write_bytes(VALID_7Z)
    monkeypatch.setattr(assets, "resolve_bin", lambda name: f"/usr/bin/{name}")

    def run(command, **kwargs):
        if command[0].endswith("7z"):
            staging = next(arg[2:] for arg in command if arg.startswith("-o"))
            (assets.Path(staging) / "engine.txt").write_bytes(b"probe")
        return assets.subprocess.CompletedProcess(command, 0)

    monkeypatch.setattr(assets.subprocess, "run", run)
    unpacked = cache.ensure(asset, lambda _: None, lambda: False)
    assert (unpacked / "engine.txt").read_bytes() == b"probe"


def test_repair_missing_archive_members_keeps_existing_readers_and_extracts_once(tmp_path, monkeypatch):
    asset, payload = _tarball(tmp_path, {"winmm.dll": b"loader", "sub/second.dll": b"second", "other.dll": b"upstream"})
    cache = AssetCache(tmp_path / "cache")
    archive = cache.file(asset)
    archive.parent.mkdir(parents=True)
    archive.write_bytes(payload)
    unpacked = cache.unpacked(asset)
    unpacked.mkdir()
    (unpacked / ".complete").write_text(asset.sha256)
    other = unpacked / "other.dll"
    other.write_bytes(b"reader content")
    member_names = {"winmm.dll", "sub/second.dll"}
    original_unpack = cache._unpack
    extractions = []

    def unpack(asset, destination=None):
        assert other.read_bytes() == b"reader content"
        extractions.append(destination)
        original_unpack(asset, destination)

    monkeypatch.setattr(cache, "_unpack", unpack)
    with other.open("rb") as reader:
        cache.repair_missing_members(asset, member_names, lambda: False)
        assert reader.read() == b"reader content"
    cache.repair_missing_members(asset, member_names, lambda: False)
    assert len(extractions) == 1 and extractions[0] != unpacked
    assert other.read_bytes() == b"reader content"
    assert (unpacked / "winmm.dll").read_bytes() == b"loader"
    assert (unpacked / "sub/second.dll").read_bytes() == b"second"


@pytest.mark.parametrize("race", ["link", "file"])
def test_repair_refuses_a_destination_changed_during_extraction(tmp_path, monkeypatch, race):
    asset, payload = _tarball(tmp_path, {"sub/loader.dll": b"loader"})
    cache = AssetCache(tmp_path / "cache")
    root = cache.unpacked(asset)
    root.mkdir(parents=True)
    cache.file(asset).write_bytes(payload)
    unpack = cache._unpack

    def replace_destination(asset, destination):
        unpack(asset, destination)
        if race == "link":
            (root / "sub").symlink_to(tmp_path)
        else:
            (root / "sub").mkdir()
            (root / "sub/loader.dll").write_bytes(b"other")

    monkeypatch.setattr(cache, "_unpack", replace_destination)
    with pytest.raises(AssetError, match="unsafe_archive"):
        cache.repair_missing_members(asset, {"sub/loader.dll"}, lambda: False)
    assert not (tmp_path / "loader.dll").exists()
