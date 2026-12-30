import json

from test_tdp_guard_rpc import plugin  # noqa: F401
from test_upscalers import steam, fake_catalog, proc  # noqa: F401

import game_force_close as gfc
from upscalers import game_session
from upscalers.game_session import GameSessions


class Clock:
    def __init__(self):
        self.now = 0.0

    def __call__(self):
        return self.now


def tracker(clock, records, *, injections=None, probe=None, runtime=None):
    return GameSessions(
        injections=injections or (lambda appid: {}), runtime=runtime or (lambda appid: {}),
        probe=probe or (lambda appid: {"reaper": True, "processes": 3, "names": ["game.exe"]}),
        emit=records.append, submit=lambda job: job(), submit_later=lambda delay, job: later(delay, job),
        clock=clock, wall=clock)


pending = []
cancelled = []


class Timer:
    def __init__(self, delay):
        self.delay = delay

    def cancel(self):
        cancelled.append(self.delay)


def later(delay, job):
    pending.append(job)
    return Timer(delay)


def setup_function():
    pending.clear()
    cancelled.clear()


def test_relaunch_does_not_inherit_the_previous_frame_generator():
    clock, records = Clock(), []
    clock.now = 100
    sessions = tracker(clock, records, injections=lambda _: {"mako": {"fg": True}},
                       runtime=lambda _: {"observed": False, "last_run": {
                           "role": "frame-generation", "writer_lock": "released",
                           "updated_unix_ms": 190000, "active": True, "error": False}})
    for _ in range(2):
        sessions.transition(None, "42", launch=True)
        clock.now += 100
        sessions.transition("42", None)
    assert list(map(game_session.runtime_signal, records)) == ["mako_active", "mako_unobserved"]


SESSIONS = [(596079.9, 597101.6, 'vanilla'), (597298.5, 597351.0, 'optiscaler+mako'),
                 (597381.2, 597405.6, 'vanilla'), (597435.7, 597512.3, 'vanilla')]


def test_sessions_are_classified_with_the_injections_active_at_launch():
    clock, records = Clock(), []
    injections = {
        'vanilla': {},
        'optiscaler+mako': {'mako': {'spatial': False, 'fg': True, 'engine': 5, 'multiplier': 2},
                            'optiscaler': {'build': 'fsr-4.1.2-beta', 'proxy': 'dxgi.dll', 'fg': 'off', 'quality': 'native'}},
    }
    current = {}
    sessions = tracker(clock, records, injections=lambda appid: injections[current['kind']])
    previous = None
    for start, end, kind in SESSIONS:
        current['kind'] = kind
        clock.now = start
        sessions.transition(previous, '1222140', launch=True)
        clock.now = end
        sessions.transition('1222140', None)
        previous = None
    assert [(r['outcome'], r['injections']) for r in records] == [
        ('normal', {}), ('short', injections['optiscaler+mako']), ('short', {}), ('short', {})]
    assert [r['seconds'] for r in records] == [1021.7, 52.5, 24.4, 76.6]
    assert all(r['process'] == [{'at': 'finish', 'reaper': True, 'processes': 3, 'names': ['game.exe']}] for r in records)


def test_process_probe_runs_only_while_the_session_is_still_open():
    clock, records = Clock(), []
    sessions = tracker(clock, records)
    sessions.transition(None, '4162040')
    clock.now = 30
    pending.pop(0)()
    pending.pop(0)()
    sessions.transition('4162040', None)
    sessions.transition(None, '4162040')
    clock.now = 40
    sessions.transition('4162040', None)
    for stale in list(pending):
        stale()
    first, second = records
    sample = {'reaper': True, 'processes': 3, 'names': ['game.exe']}
    assert first['process'] == [{'at': 5} | sample, {'at': 20} | sample]
    assert second['process'] == [{'at': 'finish'} | sample]


def test_a_game_that_dies_before_the_first_probe_is_still_sampled_at_finish():
    clock, records = Clock(), []
    sessions = tracker(clock, records, probe=lambda appid: {'reaper': False, 'processes': 0, 'names': []})
    sessions.transition(None, '4162040', launch=True)
    clock.now = 3
    sessions.transition('4162040', None)
    assert records[0]['process'] == [{'at': 'finish', 'reaper': False, 'processes': 0, 'names': []}]
    assert cancelled == [5, 20]


def test_a_session_ends_as_game_stopped_only_when_no_game_follows():
    clock, records = Clock(), []
    sessions = tracker(clock, records)
    sessions.transition(None, '1', launch=True)
    sessions.transition('1', '2')
    sessions.transition('2', None)
    assert [record['ended_by'] for record in records] == ['context_change', 'game_stopped']


def test_sessions_not_seen_starting_claim_no_outcome():
    clock, records = Clock(), []
    sessions = tracker(clock, records)
    sessions.transition(None, '1222140')
    clock.now = 12
    sessions.transition('1222140', None)
    assert records[0]['start'] == 'attached' and 'outcome' not in records[0]
    sessions.transition(None, '1222140', launch=True)
    clock.now = 20
    sessions.transition('1222140', None)
    assert records[1]['start'] == 'launch' and records[1]['outcome'] == 'short'


def test_unknown_injections_are_null_with_a_reason_not_empty():
    clock, records = Clock(), []
    sessions = tracker(clock, records, injections=lambda appid: None)
    sessions.transition(None, '1222140', launch=True)
    clock.now = 100
    sessions.transition('1222140', None)
    assert records[0]['injections'] is None and records[0]['injections_reason'] == 'service_unavailable'
    queued = []
    sessions = GameSessions(injections=lambda a: {}, runtime=lambda a: {}, probe=lambda a: {}, emit=records.append,
                            submit=queued.append, submit_later=lambda d, j: None, clock=clock, wall=clock)
    sessions.transition(None, '7', launch=True)
    sessions.transition('7', None)
    queued[-1]()
    assert records[1]['injections'] is None and records[1]['injections_reason'] == 'not_captured'


def test_duration_is_taken_when_the_transition_happens_not_when_the_job_runs():
    clock, records = Clock(), []
    queued = []
    sessions = GameSessions(injections=lambda a: {}, runtime=lambda a: {}, probe=lambda a: {}, emit=records.append,
                            submit=queued.append, submit_later=lambda d, j: None, clock=clock, wall=clock)
    sessions.transition(None, '1', launch=True)
    clock.now = 10
    sessions.transition('1', None)
    clock.now = 500
    for job in queued:
        job()
    assert records[0]['seconds'] == 10 and records[0]['outcome'] == 'short'


def test_close_emits_the_open_session_without_probing_and_cancels_timers():
    clock, records = Clock(), []
    probes = []
    sessions = tracker(clock, records, probe=lambda appid: probes.append(appid))
    sessions.transition(None, '1222140', launch=True)
    clock.now = 42
    sessions.close()
    assert probes == [] and cancelled == [5, 20]
    assert records[0]['ended_by'] == 'plugin_unload' and records[0]['seconds'] == 42
    assert records[0]['mako_runtime'] == 'not_collected'
    sessions.close()
    assert len(records) == 1


def test_a_failing_snapshot_never_hides_the_session():
    clock, records = Clock(), []

    def broken(appid):
        raise OSError('boom')
    sessions = tracker(clock, records, injections=broken, runtime=broken)
    sessions.transition(None, '4162040', launch=True)
    clock.now = 31
    sessions.transition('4162040', None)
    assert records[0]['injections'] is None and records[0]['injections_reason'] == 'error:OSError'
    assert records[0]['mako_runtime'] == {'error': 'OSError'}
    assert records[0]['outcome'] == 'short'
    json.dumps(records[0])


def test_unchanged_game_context_does_not_split_a_session():
    clock, records = Clock(), []
    sessions = tracker(clock, records)
    sessions.transition(None, '1222140')
    sessions.transition('1222140', '1222140')
    assert records == []


def test_process_summary_reports_reaper_and_game_executables_only():
    def process(pid, ppid, name, argv=()):
        return gfc.Process(pid=pid, ppid=ppid, uid=1000, name=name, state='S', start=pid, argv=tuple(argv))
    table = {p.pid: p for p in [
        process(10, 1, 'reaper', ['reaper', 'SteamLaunch', 'AppId=1222140', '--', 'proton']),
        process(11, 10, 'wineserver'), process(12, 10, 'detroit.exe'), process(13, 12, 'crashhandler.exe')]}
    summary = game_session.process_summary(table, '1222140', gfc.game_tree)
    assert summary == {'reaper': True, 'processes': 4, 'names': ['detroit.exe', 'crashhandler.exe']}
    assert game_session.process_summary(table, '999', gfc.game_tree) == {'reaper': False, 'processes': 0, 'names': []}


def test_service_snapshot_lists_scalers_configured_for_the_game(steam, fake_catalog, proc, monkeypatch):
    from test_upscalers import APPID, _service
    service = _service(steam, fake_catalog, proc)
    monkeypatch.setattr(service.mako, 'status', lambda: {'v5': {'version': '5.5.0'}, 'profiles': {APPID: {'enabled': True, 'engine': 5, 'multiplier': 2}}})
    service.state['games'][APPID] = {'install': {'engine': 'optiscaler', 'build': 'fsr-4.1.2-beta', 'proxy': 'dxgi.dll',
                                                  'options': {'fg': 'off', 'quality': 'native'}}}
    assert service.session_injections(APPID) == {
        'mako': {'spatial': False, 'fg': True, 'engine': 5, 'version': '5.5.0', 'multiplier': 2},
        'optiscaler': {'build': 'fsr-4.1.2-beta', 'proxy': 'dxgi.dll', 'fg': 'off', 'quality': 'native'}}
    assert service.session_injections('1') == {}
    assert service.session_mako_runtime('missing') == {}


def _plugin_records(plugin, monkeypatch, act):
    records = []
    import main
    monkeypatch.setattr(main.decky.logger, 'info', lambda message, *args: records.append(message % args))
    act()
    plugin._game_session_executor.shutdown(wait=True)
    return [json.loads(line.split(' ', 1)[1]) for line in records if line.startswith('GAME_SESSION ')]


def test_plugin_records_a_session_when_the_game_context_changes(plugin, monkeypatch):
    def act():
        plugin._set_current_appid('1222140', True)
        plugin._set_current_appid(None)
    (record,) = _plugin_records(plugin, monkeypatch, act)
    assert record['appid'] == '1222140' and record['outcome'] == 'short' and record['start'] == 'launch'
    assert 'process_last' not in record
    assert record['injections'] is None and record['injections_reason'] == 'service_unavailable'


def test_profile_editors_do_not_claim_a_launch(plugin, monkeypatch):
    def act():
        plugin._set_current_appid('1222140')
        plugin._set_current_appid(None)
    (record,) = _plugin_records(plugin, monkeypatch, act)
    assert record['start'] == 'attached' and 'outcome' not in record


def test_plugin_unload_emits_the_open_session(plugin, monkeypatch):
    def act():
        plugin._set_current_appid('1222140', True)
        plugin._close_upscalers_sync()
    (record,) = _plugin_records(plugin, monkeypatch, act)
    assert record['ended_by'] == 'plugin_unload'


def test_only_a_report_after_an_observed_idle_counts_as_a_launch(plugin, monkeypatch):
    import asyncio

    def act():
        asyncio.run(plugin.set_current_game('1222140'))
        asyncio.run(plugin.set_current_game(None))
        asyncio.run(plugin.set_current_game('1222140'))
        asyncio.run(plugin.set_current_game(None))
    first, second = _plugin_records(plugin, monkeypatch, act)
    assert (first['start'], second['start']) == ('attached', 'launch')


class _Service:
    def __init__(self):
        self.records = []

    def session_outcome(self, record):
        self.records.append(record)


def test_the_tracker_hands_each_finished_session_to_the_upscaler_service(plugin, monkeypatch):
    service = _Service()
    plugin._upscaler_service = service

    def act():
        plugin._set_current_appid('1', True)
        plugin._set_current_appid('2')
        plugin._set_current_appid(None)
    _plugin_records(plugin, monkeypatch, act)
    assert [(item['appid'], item['ended_by']) for item in service.records] == [('1', 'context_change'), ('2', 'game_stopped')]
    assert service.records[0]['start'] == 'launch'


def test_a_context_change_after_an_idle_report_does_not_open_a_launch(plugin, monkeypatch):
    import asyncio

    def act():
        asyncio.run(plugin.set_current_game(None))
        asyncio.run(plugin.set_current_game('1'))
        asyncio.run(plugin.set_current_game('2'))
        asyncio.run(plugin.set_current_game(None))
    first, second = _plugin_records(plugin, monkeypatch, act)
    assert (first['start'], second['start']) == ('launch', 'attached')


def test_unload_still_emits_the_session_that_was_queued_behind_a_running_job(plugin, monkeypatch):
    import threading
    release = threading.Event()

    def act():
        plugin._game_session_tracker()
        plugin._game_session_executor.submit(release.wait, 5)
        plugin._set_current_appid('1', True)
        plugin._set_current_appid(None)
        plugin._set_current_appid('2', True)
        plugin._close_upscalers_sync()
        release.set()
    records = _plugin_records(plugin, monkeypatch, act)
    assert sorted(record['appid'] for record in records) == ['1', '2']


def test_a_new_session_tells_the_service_before_anything_else():
    seen = []
    sessions = GameSessions(injections=lambda a: {}, runtime=lambda a: {}, probe=lambda a: {}, emit=lambda r: None,
                            submit=lambda job: None, submit_later=lambda d, job: None, on_start=seen.append)
    sessions.transition(None, "7", True)
    assert seen == ["7"]


def test_lsfg_log_window_is_captured_at_transitions_even_when_record_is_queued():
    cursors, queued, records = iter([1, 2, 3, 4]), [], []
    sessions = GameSessions(injections=lambda a: {}, runtime=lambda a: {}, probe=lambda a: {}, emit=records.append,
                            submit=queued.append, submit_later=lambda d, j: None,
                            log_cursor=lambda live: next(cursors),
                            log_window=lambda a, start, end: {'appid': a, 'start': start, 'end': end})
    sessions.transition(None, '1551360', launch=True)
    sessions.transition('1551360', None)
    sessions.transition(None, '1551360', launch=True)
    sessions.transition('1551360', None)
    for job in queued:
        job()
    assert [record['lsfg_log'] for record in records] == [
        {'appid': '1551360', 'start': 1, 'end': 2}, {'appid': '1551360', 'start': 3, 'end': 4}]


def test_a_shortcut_is_looked_up_under_the_appid_steam_runs_it_with():
    records, asked = [], []
    sessions = GameSessions(injections=lambda a: {}, runtime=lambda a: {}, emit=records.append, submit=lambda job: job(),
                            probe=lambda a: asked.append(a) or {"reaper": True, "processes": 2, "names": ["heroic"]},
                            submit_later=later, resolve=lambda a: "3776406476",
                            log_cursor=lambda live: asked.append(live) or 1, log_window=lambda live, start, end: {"appid": live})
    sessions.transition(None, "ns:control", launch=True)
    sessions.transition("ns:control", None)
    assert set(asked) == {"3776406476"}
    assert records[0]["appid"] == "ns:control" and records[0]["lsfg_log"] == {"appid": "3776406476"}
    assert records[0]["process"] == [{"at": "finish", "reaper": True, "processes": 2, "names": [], "shortcut_names": ["heroic"]}]


def test_a_shortcut_running_before_the_service_is_ready_is_found_later():
    records, ready = [], []
    sessions = GameSessions(injections=lambda a: {}, runtime=lambda a: {}, emit=records.append, submit=lambda job: job(),
                            probe=lambda a: {"appid": a}, submit_later=later, resolve=lambda a: "3776406476" if ready else a)
    sessions.transition(None, "ns:control")
    ready.append(True)
    sessions.transition("ns:control", None)
    assert records[0]["process"] == [{"at": "finish", "appid": "3776406476"}]


def test_the_last_process_sample_before_the_game_ends_is_kept():
    clock, records = Clock(), []
    trees = iter([
        {"reaper": True, "processes": 3, "names": ["x86_64-linux-gn"]},
        {"reaper": True, "processes": 28, "names": ["PlayRDR2.exe", "launcher.exe", "rockstarerrorha", "rockstarservice"]},
        {"reaper": True, "processes": 30, "names": ["PlayRDR2.exe", "RDR2.exe", "launcher.exe"]},
        {"reaper": True, "processes": 19, "names": ["PlayRDR2.exe", "launcher.exe", "rockstarerrorha", "rockstarservice"]},
    ])
    sessions = tracker(clock, records, probe=lambda appid: next(trees))
    sessions.transition(None, "1174180", launch=True)
    for now in (5, 20, 50, 80):
        clock.now = now
        pending.pop(0)()
    clock.now = 96
    sessions.transition("1174180", None)
    record = records[0]
    assert [probe["at"] for probe in record["process"]] == [5, 20]
    assert record["process_last"] == {"at": 80, "reaper": True, "processes": 19,
                                      "names": ["PlayRDR2.exe", "launcher.exe", "rockstarerrorha", "rockstarservice"]}
    assert len(pending) == 1
    pending.pop(0)()
    assert len(records) == 1 and pending == []


def test_tested_proton_requires_both_game_and_runtime_build(tmp_path):
    from dataclasses import replace

    from upscalers import games, proton_runtime

    root = tmp_path / '.local/share/Steam/steamapps/common/Proton - Experimental'
    root.mkdir(parents=True)
    (root / 'proton').touch()
    game = games.Installed('1174180', 'RDR2', root.parent / 'RDR2', 4, build_id='13773296')
    assert not proton_runtime.tested(str(tmp_path), game)['available']
    (root / 'version').write_text('1796831738 experimental-11.0-20261209-x86_64\n')
    assert proton_runtime.tested(str(tmp_path), game)['available']
    assert proton_runtime.tested(str(tmp_path), replace(game, shortcut=True)) is None
    assert proton_runtime.tested(str(tmp_path), replace(game, build_id='1')) is None
    (root / 'version').write_text('1796831738 experimental-11.0-20261210-x86_64\n')
    assert not proton_runtime.tested(str(tmp_path), game)['available']


def test_real_proton_build_is_taken_from_the_game_tree_without_launch_arguments(tmp_path):
    root = tmp_path / 'steamapps/common/Proton - Experimental'
    root.mkdir(parents=True)
    (root / 'version').write_text('1796831738 experimental-11.0-20261209-x86_64\n')
    argv = ('reaper', 'SteamLaunch', 'AppId=1174180', '--', str(root / 'proton'), 'waitforexitandrun', 'private')
    table = {10: gfc.Process(10, 1, 1000, 'reaper', 'S', 10, argv)}
    sample = game_session.process_summary(table, '1174180', gfc.game_tree)
    assert sample['proton'] == {'tool': 'Proton - Experimental', 'build': 'experimental-11.0-20261209-x86_64'}
    assert 'private' not in str(sample) and str(tmp_path) not in str(sample)
    assert 'proton' not in game_session.process_summary(table, '582010', gfc.game_tree)


def test_the_game_executable_is_named_even_behind_the_launcher_browser_threads():
    def process(pid, ppid, name, argv=()):
        return gfc.Process(pid=pid, ppid=ppid, uid=1000, name=name, state='S', start=pid, argv=tuple(argv))
    names = ['srt-bwrap', 'python3', 'xalia.exe', 'playrdr2.exe', 'launcher.exe', 'rockstarerrorha', 'rockstarservice',
             'crbrowsermain', 'crgpumain', 'network.crutili', 'crrenderermain', 'crutilitymain', 'rdr2.exe']
    table = {10: process(10, 1, 'reaper', ['reaper', 'SteamLaunch', 'AppId=1174180', '--', 'proton'])}
    for offset, name in enumerate(names, start=11):
        table[offset] = process(offset, 10, name)
    summary = game_session.process_summary(table, '1174180', gfc.game_tree)
    assert 'rdr2.exe' in summary['names']
    assert not any(name.startswith(('cr', 'network.cr')) for name in summary['names'])
    assert summary['processes'] == len(names) + 1


def test_lossless_next_to_mako_scaling_is_judged_by_its_own_log():
    record = {"ended_by": "game_stopped", "injections": {"lossless": {"multiplier": 2}, "mako": {"spatial": True, "fg": False}},
              "mako_runtime": {"observed": False, "last_run": {"role": "frame-generation", "active": False, "this_session": True}},
              "lsfg_log": {"status": "no_new_lines", "profile_selected": False}}
    assert game_session.runtime_signal(record) == "lsfg_profile_unseen"
    record["lsfg_log"] = {"status": "observed", "profile_selected": True}
    assert game_session.runtime_signal(record) == "lsfg_profile_seen"
