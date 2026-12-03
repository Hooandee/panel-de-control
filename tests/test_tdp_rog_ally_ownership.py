import json
from pathlib import Path

import pytest

from device_profiles import DEVICE_TABLE
from tdp.factory import select_backend
from test_tdp_control_rpc import Plugin as Plugin


REPORT = json.loads(
    (Path(__file__).parent / "fixtures/rog_ally_anatase_ownership.json").read_text()
)
ATTRS = {"pl1": "ppt_pl1_spl", "pl2": "ppt_pl2_sppt", "pl3": "ppt_pl3_fppt"}
LEGACY = {"pl1": "ppt_pl1_spl", "pl2": "ppt_pl2_sppt", "pl3": "ppt_fppt"}
ALLY = next(profile for profile in DEVICE_TABLE if profile.key == "rog_ally")


def _put(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(str(value))


@pytest.fixture
def ally(tmp_path, monkeypatch):
    primary = {}
    for rail, attr in ATTRS.items():
        folder = tmp_path / "sys/class/firmware-attributes/asus-armoury/attributes" / attr
        _put(folder / "min_value", REPORT["rail_min"][rail])
        _put(folder / "max_value", REPORT["rail_max"][rail])
        _put(folder / "current_value", REPORT["current_levels"][rail])
        primary[rail] = folder / "current_value"
    legacy = {}
    for rail, leaf in LEGACY.items():
        legacy[rail] = tmp_path / "sys/devices/platform/asus-nb-wmi" / leaf
        _put(legacy[rail], REPORT["legacy_levels"][rail])
    _put(tmp_path / "sys/class/dmi/id/board_name", REPORT["board_name"])
    ownership = tmp_path / "run/panel-de-control/ownership-asus-armoury.lock"
    writes = []
    rejected = set()

    def create():
        backend = select_backend(
            ALLY, root=str(tmp_path), ryzenadj_resolve=lambda: None,
            os_id=REPORT["os_id"],
        )
        assert backend.name == "firmware-attr:asus-armoury"
        real_write = backend._write

        def write(path, value):
            path = Path(path)
            writes.append((path, value))
            if path in primary.values():
                folder = path.parent
                lo = int((folder / "min_value").read_text())
                hi = int((folder / "max_value").read_text())
                # armoury_attr_uint_store: out-of-range values are -EINVAL.
                if path in rejected or not lo <= value <= hi:
                    backend._last_write_error = "EINVAL"
                    return False
            return real_write(path, value)

        monkeypatch.setattr(backend, "_write", write)
        return backend

    def levels(paths):
        return {rail: int(path.read_text()) for rail, path in paths.items()}

    return {
        "create": create, "primary": primary, "legacy": legacy,
        "ownership": ownership, "writes": writes, "rejected": rejected,
        "levels": levels,
    }


def _plugin(Plugin, backend):
    plugin = Plugin()
    plugin._init()
    plugin._device = ALLY
    plugin._os_id = REPORT["os_id"]
    plugin._tdp_backend = backend
    plugin._tdp_external_owner = False
    plugin._settings["tdp_control_enabled"] = True
    return plugin


def test_report_reinstall_restores_out_of_range_snapshot_and_resumes(Plugin, ally):
    _put(ally["ownership"], json.dumps(REPORT["ownership"]))
    backend = ally["create"]()
    plugin = _plugin(Plugin, backend)
    assert backend.safety_locked is True

    assert plugin._recover_tdp_runtime_transaction() is True
    assert not ally["ownership"].exists()
    assert backend.safety_locked is False
    assert plugin._tdp_supported() is True
    # Snapshot taken on AC (armoury defaults) restored on battery: closest accepted value.
    assert ally["levels"](ally["primary"]) == REPORT["rail_max"]
    assert ally["levels"](ally["legacy"]) == REPORT["legacy_levels"]

    requested = REPORT["requested"]
    result = backend.set_levels(requested["pl1"], requested["pl2"], requested["pl3"], ac=False)
    assert result.ok is True
    assert ally["levels"](ally["primary"]) == REPORT["current_levels"]


def test_report_recovery_detail_names_the_clamped_rails(ally):
    _put(ally["ownership"], json.dumps(REPORT["ownership"]))
    backend = ally["create"]()

    result = backend.recover_runtime_transaction()

    assert result["ok"] is True
    assert result["detail"] == (
        "firmware ownership recovered; snapshot clamped to live bounds: "
        "firmware-attr:asus-armoury/pl3=53->35, "
        "firmware-attr:asus-armoury/pl2=43->30, "
        "firmware-attr:asus-armoury/pl1=30->25"
    )


def test_first_claim_persists_a_snapshot_the_firmware_accepts_back(ally):
    for rail, path in ally["primary"].items():
        _put(path, REPORT["rail_max"][rail] + 10)
    backend = ally["create"]()
    requested = REPORT["requested"]

    assert backend.set_levels(requested["pl1"], requested["pl2"], requested["pl3"], ac=False).ok
    saved = json.loads(ally["ownership"].read_text())["snapshot"]
    assert {
        rail: saved[f"firmware-attr:asus-armoury/{rail}"] for rail in ATTRS
    } == REPORT["rail_max"]
    assert {
        rail: saved[f"asus-nb-wmi/{rail}"] for rail in ATTRS
    } == REPORT["legacy_levels"]

    assert backend.release() is True
    assert not ally["ownership"].exists()
    assert ally["levels"](ally["primary"]) == REPORT["rail_max"]


def test_snapshot_still_rejected_is_abandoned_and_control_resumes(Plugin, ally):
    _put(ally["ownership"], json.dumps(REPORT["ownership"]))
    backend = ally["create"]()
    ally["rejected"].update(ally["primary"].values())
    plugin = _plugin(Plugin, backend)

    assert plugin._recover_tdp_runtime_transaction() is True
    assert not ally["ownership"].exists()
    assert backend.safety_locked is False
    assert plugin._tdp_supported() is True

    ally["rejected"].clear()
    assert backend.set_levels(8, 8, 8, ac=False).ok is True
    assert ally["levels"](ally["primary"]) == REPORT["current_levels"]


def test_release_that_abandons_the_snapshot_is_not_reported_as_handed_back(ally):
    backend = ally["create"]()
    assert backend.set_levels(10, 15, 15, ac=False).ok
    ally["rejected"].update(ally["primary"].values())

    assert backend.release() is False
    assert not ally["ownership"].exists()
    assert backend.safety_locked is False
