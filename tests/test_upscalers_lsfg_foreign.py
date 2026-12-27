import json
from pathlib import Path
from unittest.mock import patch

import pytest

from test_upscalers_lsfg_update import installed, payload
from upscalers import lsfg

FIXTURE = json.loads((Path(__file__).parent / 'fixtures/issue_2002_lsfg.json').read_text())
OLD = b'version = 1\n[global]\ncurrent_profile = "decky-lsfg-vk"\n# before Panel\n'
NEW = b'version = 1\n[global]\ncurrent_profile = "decky-lsfg-vk"\n# after Panel\n'
CONFIG = '.config/lsfg-vk/conf.toml'


@pytest.fixture
def reported(tmp_path):
    """The other tool rewrote its config after Panel had put the first one aside, and was then removed."""
    state = tmp_path / 'state'
    backup = state / 'lsfg-foreign'
    (backup / CONFIG).parent.mkdir(parents=True)
    (backup / CONFIG).write_bytes(OLD)
    manifest = json.loads(json.dumps(FIXTURE['manifest']))
    manifest['foreign_backup']['dir'] = str(backup)
    (state / 'lsfg.json').write_text(json.dumps(manifest))
    engine = lsfg.Lsfg(str(tmp_path / 'home'), state, arm=False)
    engine.config_path.parent.mkdir(parents=True)
    engine.config_path.write_bytes(NEW)
    assert {key: engine.status()[key] for key in FIXTURE['status']} == FIXTURE['status']
    return engine, payload(tmp_path / 'layer', b'layer')


def stored(engine):
    return sorted(path.read_bytes() for path in engine.manifest_path.parent.glob('lsfg-foreign*/' + CONFIG))


def test_reported_lock_can_be_adopted_and_every_copy_comes_back(reported):
    engine, layer = reported
    adopted = engine.adopt_foreign()
    assert not adopted['foreign'] and adopted['foreign_backup']
    assert adopted['saved_profiles'] == FIXTURE['manifest']['saved_profiles']
    assert engine.install(layer, 'lsfg-vk-2.1.0')['installed']
    assert stored(engine) == sorted([OLD, NEW])
    assert engine.switch_to_foreign()['foreign_backup']
    assert engine.config_path.read_bytes() == NEW
    engine.switch_to_foreign()
    assert engine.config_path.read_bytes() == OLD
    assert stored(engine) == [NEW]
    assert engine.status()['saved_profiles'] == FIXTURE['manifest']['saved_profiles']


def test_going_back_over_newer_files_swaps_them_and_never_drops_one(reported):
    engine, _ = reported
    for current, kept in ((OLD, NEW), (NEW, OLD), (OLD, NEW)):
        engine.switch_to_foreign()
        assert engine.config_path.read_bytes() == current
        assert stored(engine) == [kept]


def test_going_back_to_an_identical_config_ends_the_backup(reported):
    engine, _ = reported
    engine.config_path.write_bytes(OLD)
    assert not engine.switch_to_foreign()['foreign_backup']
    assert engine.config_path.read_bytes() == OLD


@pytest.mark.parametrize('failing', [1, 2])
def test_failed_swap_leaves_both_copies_where_they_were(reported, failing):
    engine, _ = reported
    before = engine.manifest_path.read_bytes()
    move, calls = lsfg.shutil.move, []

    def fail(source, target):
        calls.append(source)
        if len(calls) == failing:
            raise OSError('disk error')
        return move(source, target)

    with patch.object(lsfg.shutil, 'move', side_effect=fail), pytest.raises(OSError, match='disk error'):
        engine.restore_foreign()
    assert engine.config_path.read_bytes() == NEW
    assert stored(engine) == [OLD]
    assert json.loads(engine.manifest_path.read_bytes()) == json.loads(before)
    engine.restore_foreign()
    assert engine.config_path.read_bytes() == OLD
    assert len(list(engine.manifest_path.parent.glob('lsfg-foreign*'))) == 1


def test_backup_without_its_files_is_not_a_successful_return(reported):
    engine, _ = reported
    (engine.manifest_path.parent / 'lsfg-foreign' / CONFIG).unlink()
    assert not engine.status()['foreign_backup']
    with pytest.raises(lsfg.LsfgError, match='lsfg_no_backup'):
        engine.switch_to_foreign()
    assert engine.config_path.read_bytes() == NEW
    assert engine.adopt_foreign()['foreign_backup']


def test_copies_outlive_a_lost_manifest(reported):
    engine, _ = reported
    engine.manifest_path.write_text('{')
    engine.adopt_foreign()
    assert stored(engine) == sorted([OLD, NEW])
    engine.switch_to_foreign()
    engine.switch_to_foreign()
    assert engine.config_path.read_bytes() == OLD


def test_adopting_a_rewritten_config_keeps_panels_own_layer_and_profiles(installed):
    engine, _ = installed
    before = engine.status()
    engine.config_path.write_bytes(NEW)
    engine.adopt_foreign()
    assert engine.repair_config()['installed']
    assert engine.status()['profiles'] == before['profiles']
    engine.switch_to_foreign()
    assert engine.config_path.read_bytes() == NEW
    assert not any((engine.local / name).exists() for name in lsfg.LAYER_FILES)


def test_report_tells_which_files_clash_and_who_wrote_them(reported):
    engine, _ = reported
    report = engine.report()['foreign_files']
    config = report['present'][CONFIG]
    assert config['writer'] == 'decky-lsfg-vk' and config['modified'] > 0
    assert report['backups'] == [{'items': [CONFIG], 'clashing': [CONFIG]}]
    engine.restore_foreign()
    assert engine.exchange == {'action': 'restore', 'state': 'done', 'returned': [CONFIG], 'set_aside': [CONFIG]}
