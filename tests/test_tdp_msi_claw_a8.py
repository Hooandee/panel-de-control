import json
from pathlib import Path

import pytest

from device_profiles import DEVICE_TABLE
from tdp.msi_claw_a8 import MsiClawA8FirmwareBackend
from tdp.types import TdpLimits
from test_tdp_control_rpc import Plugin as Plugin


REPORT = json.loads(
    (Path(__file__).parent / 'fixtures/msi_claw_a8_ownership.json').read_text()
)
ATTRS = ('ppt_pl1_spl', 'ppt_pl2_sppt', 'ppt_pl3_fppt')


@pytest.fixture
def reported_a8(tmp_path, monkeypatch):
    def put(path, value):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(str(value))

    put(tmp_path / 'sys/class/dmi/id/board_name', REPORT['board_name'])
    paths = []
    for attr, lo, hi, value in zip(
        ATTRS, REPORT['rail_min'], REPORT['rail_max'], REPORT['current_levels'],
    ):
        folder = tmp_path / 'sys/class/firmware-attributes/msi-wmi-platform/attributes' / attr
        for leaf, item in [('min_value', lo), ('max_value', hi), ('current_value', value)]:
            put(folder / leaf, item)
        paths.append(folder / 'current_value')
    put(tmp_path / 'sys/firmware/acpi/platform_profile', REPORT['platform_profile'])
    put(tmp_path / 'sys/firmware/acpi/platform_profile_choices', REPORT['platform_profile_choices'])
    ownership = tmp_path / 'ownership.lock'
    ownership.write_text(json.dumps(REPORT['ownership']))
    transaction = tmp_path / 'transaction.lock'
    writes = []

    def create():
        backend = MsiClawA8FirmwareBackend(
            TdpLimits(6, 17, 35, 35), root=str(tmp_path),
            ownership_lock_path=str(ownership), safety_lock_path=str(transaction),
        )
        real_write = backend._write

        def write(path, value):
            writes.append((Path(path), value))
            if Path(path) in paths:
                folder = Path(path).parent
                if not int((folder / 'min_value').read_text()) <= value <= int((folder / 'max_value').read_text()):
                    backend._last_write_error = 'EINVAL'
                    return False
            return real_write(path, value)

        monkeypatch.setattr(backend, '_write', write)
        return backend

    return create, paths, ownership, transaction, writes


def _plugin(Plugin, backend):
    plugin = Plugin()
    plugin._init()
    plugin._device = next(p for p in DEVICE_TABLE if p.key == 'msi_claw_a8')
    plugin._os_id = 'bazzite'
    plugin._tdp_backend = backend
    plugin._tdp_external_owner = False
    plugin._settings['tdp_control_enabled'] = True
    return plugin


@pytest.mark.parametrize('control', (True, False))
def test_panel_goes_on_after_a_restart_that_found_the_unset_limits(Plugin, reported_a8, control):
    create, paths, ownership, transaction, writes = reported_a8
    transaction.write_text(json.dumps({**REPORT['ownership'], 'state': 'transaction_pending'}))
    backend = create()
    plugin = _plugin(Plugin, backend)
    plugin._settings['tdp_control_enabled'] = control

    assert plugin._recover_tdp_runtime_transaction() is True
    assert plugin._tdp_supported() is True
    assert writes == [] and not ownership.exists() and not transaction.exists()
    assert backend.set_levels(18, 21, 25, ac=True).ok
    assert [int(p.read_text()) for p in paths] == [18, 21, 25]


def test_a_first_write_refused_halfway_leaves_the_models_power(Plugin, reported_a8, monkeypatch):
    create, paths, ownership, transaction, writes = reported_a8
    ownership.unlink()
    for path in paths:
        path.write_text('0')
    backend = create()
    write = backend._write

    def reject_pl2(path, value):
        if Path(path) == paths[1] and value == 21:
            backend._last_write_error = 'EINVAL'
            return False
        return write(path, value)

    monkeypatch.setattr(backend, '_write', reject_pl2)
    result = backend.set_levels(18, 21, 25, ac=True)
    assert result.ok is False
    assert 'rollback confirmed' in result.detail
    assert [int(p.read_text()) for p in paths] == [17, 17, 17]
    assert not transaction.exists()
    assert all(value != 0 for _path, value in writes)


def test_valid_original_ownership_still_restores_normally(Plugin, reported_a8):
    create, paths, ownership, _transaction, _writes = reported_a8
    payload = {**REPORT['ownership'], 'snapshot': {
        'msi-claw-a8-firmware/pl1': 15,
        'msi-claw-a8-firmware/pl2': 18,
        'msi-claw-a8-firmware/pl3': 22,
    }}
    ownership.write_text(json.dumps(payload))
    plugin = _plugin(Plugin, create())
    assert plugin._recover_tdp_runtime_transaction() is True
    assert [int(p.read_text()) for p in paths] == [15, 18, 22]
    assert not ownership.exists()


def test_turning_control_off_puts_back_the_models_power_instead_of_the_zeros(Plugin, reported_a8):
    import asyncio

    create, paths, ownership, _transaction, writes = reported_a8
    ownership.unlink()
    for path in paths:
        path.write_text('0')
    plugin = _plugin(Plugin, create())
    assert asyncio.run(plugin.set_tdp_watts(10, 'global'))['ok']
    writes.clear()
    assert asyncio.run(plugin.set_tdp_control_enabled(False)) is False
    assert plugin._tdp_reason == 'control_disabled'
    assert [int(p.read_text()) for p in paths] == [17, 17, 17]
    assert all(value for _path, value in writes) and not ownership.exists()
    assert asyncio.run(plugin.set_tdp_control_enabled(True)) is True
    assert [int(p.read_text()) for p in paths] == [10, 10, 10]
