import device_registry
import pytest


def pytest_addoption(parser):
    parser.addoption("--report", type=int, help="run only what reproduces this user report")


def pytest_configure(config):
    config.addinivalue_line("markers", "report(*numbers): fails in the version those users reported")


def pytest_collection_modifyitems(config, items):
    number = config.getoption("--report")
    if number is not None:
        items[:] = [
            item for item in items
            if any(number in mark.args for mark in item.iter_markers("report"))
        ]


@pytest.fixture(autouse=True)
def _host_is_not_a_desktop(monkeypatch):
    # Unrecognised hardware falls back to the desktop profile when the host has
    # no battery, and CI runners are battery-less VMs. Tests that need that path
    # pass their own fake sysfs root, which still goes through the real check.
    real = device_registry._is_desktop_host
    monkeypatch.setattr(
        device_registry,
        "_is_desktop_host",
        lambda root: False if root == "/" else real(root),
    )


@pytest.fixture(autouse=True)
def _no_release_lookups(monkeypatch):
    # Tests install the catalog's pinned assets; the newest-release lookup never reaches the network here.
    from upscalers import latest

    def offline(url):
        raise OSError("offline in tests")

    monkeypatch.setattr(latest, "_fetch", offline)


@pytest.fixture(autouse=True)
def _isolated_steam_libraries(monkeypatch):
    # Library discovery looks at the host's mounted drives; tests only see the folders they build.
    from upscalers import games

    monkeypatch.setattr(games, "MOUNT_ROOTS", ())
    monkeypatch.setattr(games, "_steam_reported", {})
    monkeypatch.setattr(games, "_discovered", None)


@pytest.fixture(autouse=True)
def _own_spare_power_record(monkeypatch, tmp_path_factory):
    # Outside tests it lives in the running system's memory, shared by every instance of the plugin.
    run = tmp_path_factory.mktemp("run")
    for module in ("tdp_profiles", "settings_store"):
        monkeypatch.setattr(f"{module}.SPARE_PATH", str(run / f"{module}.json"))
