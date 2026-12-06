"""Transactional, allowlisted Windows prerequisites for native Steam installations."""
from __future__ import annotations

import json
import os
import pwd
import re
import shutil
import signal
import stat
import subprocess
import tempfile
import time
from pathlib import Path

from launch import proton_caps
from steam_cleaner import vdf

from . import games, pe, skyrim

_ALLOWED = {'vcrun2022', 'msvcrt40'}
_DLLS = {'vcrun2022': ('system32/msvcp140.dll', 'system32/vcruntime140.dll'), 'msvcrt40': ('syswow64/msvcrt40.dll',)}
_FLATPAK = 'com.github.Matoking.protontricks'
_FLATHUB = 'https://dl.flathub.org/repo/flathub.flatpakrepo'
_PROCESS_SETTLE_S = 5.0
_MIN_MSVCP140 = (14, 44)
_MARKER = 'pdc-components.json'
_REDIST_DIR = 'steamapps/common/Steamworks Shared/_CommonRedist/vcredist/2022'
# 1638: a newer Visual C++ runtime is already there; 3010: installed, a reboot is only advisory inside a prefix.
_REDIST_OK = (0, 1638, 3010)
_REDIST_TIMEOUT_S = 300


class DependencyError(RuntimeError):
    def __init__(self, code: str, detail: str = ''):
        self.code = code
        self.detail = detail
        self.exit_code = None
        super().__init__(code)


def _last_output(stream, home):
    """The tool's closing lines, for the log: the only clue to why winetricks gave up."""
    try:
        stream.seek(max(0, stream.seek(0, os.SEEK_END) - 4096))
        lines = [line.strip() for line in stream.read().decode('utf-8', 'replace').splitlines() if line.strip()]
    except (OSError, ValueError):
        return ''
    text = ' | '.join(lines[-3:])
    return (text.replace(str(home), '~') if home else text)[:300]


def _execute(command, env, uid, gid, timeout, capture=False, ok_codes=(0,)):
    if os.geteuid() != 0 and os.geteuid() != uid:
        raise DependencyError('prefix_user_unavailable')
    with tempfile.TemporaryFile() as errors:
        kwargs = {'env': env, 'stdin': subprocess.DEVNULL, 'stdout': subprocess.PIPE if capture else subprocess.DEVNULL,
                  'stderr': errors, 'start_new_session': True}
        if os.geteuid() == 0:
            kwargs.update(user=uid, group=gid, extra_groups=[])
        try:
            process = subprocess.Popen(command, **kwargs)
            try:
                code = process.wait(timeout=timeout)
            except subprocess.TimeoutExpired:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
                process.wait(timeout=10)
                raise DependencyError('prefix_timeout', _last_output(errors, env.get('HOME'))) from None
        except OSError:
            raise DependencyError('prefix_tool_unavailable') from None
        if code not in ok_codes:
            failure = DependencyError('prefix_install_failed', _last_output(errors, env.get('HOME')))
            failure.exit_code = code
            raise failure
        if capture:
            return process.stdout.read(16384).decode('utf-8')


def _session(home, proc):
    owner = Path(home).stat().st_uid
    account = pwd.getpwuid(owner)
    if owner == 0:
        raise DependencyError('prefix_user_unavailable')
    env = {'HOME': home, 'USER': account.pw_name, 'LOGNAME': account.pw_name,
           'PATH': '/usr/local/bin:/usr/bin:/bin', 'XDG_RUNTIME_DIR': f'/run/user/{owner}',
           'DBUS_SESSION_BUS_ADDRESS': f'unix:path=/run/user/{owner}/bus'}
    for process in Path(proc).iterdir():
        if not process.name.isdecimal():
            continue
        try:
            if process.stat().st_uid != owner:
                continue
            values = dict(item.split(b'=', 1) for item in (process / 'environ').read_bytes().split(b'\0') if b'=' in item)
            display = values.get(b'DISPLAY', b'').decode()
            if re.fullmatch(r':[0-9]+(?:\.[0-9]+)?', display):
                env['DISPLAY'] = display
                auth = values.get(b'XAUTHORITY', b'').decode()
                if auth and Path(auth).is_file() and Path(auth).stat().st_uid == owner:
                    env['XAUTHORITY'] = auth
                return owner, account.pw_gid, env
        except (OSError, UnicodeError):
            continue
    raise DependencyError('prefix_display_unavailable')


def _tool(env, uid, gid, logger=None):
    executable = shutil.which('flatpak', path=env['PATH'])
    if not executable:
        raise DependencyError('prefix_tool_unavailable', 'no_flatpak')
    try:
        _execute([executable, 'info', _FLATPAK], env, uid, gid, 15)
        return executable
    except DependencyError:
        pass
    scope = None
    for candidate in ('--user', '--system'):
        try:
            _execute([executable, 'remote-info', candidate, 'flathub', _FLATPAK], env, uid, gid, 30)
        except DependencyError as error:
            if logger:
                logger.warning('Upscaler prerequisite tool probe: scope=%s code=%s', candidate, error.code)
            continue
        scope = candidate
        break
    if scope is None:
        # No Flathub remote in either scope: add it for this user and try once more.
        try:
            _execute([executable, 'remote-add', '--user', '--if-not-exists', 'flathub', _FLATHUB], env, uid, gid, 60)
            _execute([executable, 'remote-info', '--user', 'flathub', _FLATPAK], env, uid, gid, 30)
        except DependencyError as error:
            if logger:
                logger.warning('Upscaler prerequisite tool remote: code=%s', error.code)
            raise DependencyError('prefix_tool_unavailable', f'no_flathub; {error.detail}'.rstrip('; ')) from None
        if logger:
            logger.info('Upscaler prerequisite tool remote: added flathub for the user')
        scope = '--user'
    install_env, install_uid, install_gid = env, uid, gid
    if scope == '--system':
        if os.geteuid() != 0:
            raise DependencyError('prefix_tool_unavailable')
        install_env = {'PATH': env['PATH'], 'HOME': pwd.getpwuid(0).pw_dir, 'USER': 'root', 'LOGNAME': 'root'}
        install_uid = install_gid = 0
    if logger:
        logger.info('Upscaler prerequisite tool install: scope=%s app=%s', scope, _FLATPAK)
    try:
        _execute([executable, 'install', scope, '--noninteractive', '--assumeyes', 'flathub', _FLATPAK],
                 install_env, install_uid, install_gid, 600)
        _execute([executable, 'info', _FLATPAK], env, uid, gid, 15)
    except DependencyError as error:
        if logger:
            logger.warning('Upscaler prerequisite tool install failed: scope=%s code=%s', scope, error.code)
        raise
    return executable


_RUNTIME_QUERY = """
import json, sys
from pathlib import Path
from protontricks.steam import get_steam_apps, get_steam_lib_paths, find_proton_app
root = Path(sys.argv[1])
apps = get_steam_apps(steam_root=root, steam_path=root, steam_lib_paths=get_steam_lib_paths(root))
proton = find_proton_app(steam_path=root, steam_apps=apps, appid=int(sys.argv[2]))
if not proton or not proton.is_proton_ready:
    raise SystemExit(2)
paths = [str(proton.install_path)]
if proton.required_tool_appid:
    if not proton.required_tool_app:
        raise SystemExit(3)
    paths.append(str(proton.required_tool_app.install_path))
print(json.dumps(paths))
"""


def _runtime_paths(home, appid, executable, env, uid, gid):
    roots = games.steam_roots(home)
    if len(roots) != 1:
        raise DependencyError('prefix_runtime_ambiguous')
    libraries = games.library_paths(home)
    command = [executable, 'run', *[f'--filesystem={library}:ro' for library in libraries],
               '--command=python3', _FLATPAK, '-c', _RUNTIME_QUERY, str(roots[0]), appid]
    try:
        paths = json.loads(_execute(command, env, uid, gid, 30, capture=True))
        if not isinstance(paths, list) or not 1 <= len(paths) <= 2:
            raise ValueError()
        allowed = [library.resolve() / 'steamapps/common' for library in libraries]
        allowed += [roots[0].resolve() / 'compatibilitytools.d',
                    Path('/usr/share/steam/compatibilitytools.d'),
                    Path('/usr/local/share/steam/compatibilitytools.d')]
        result = []
        for raw in paths:
            path = Path(raw).resolve(strict=True)
            if not path.is_dir() or not any(path.is_relative_to(base) and path != base for base in allowed):
                raise ValueError()
            result.append(path)
        if not (result[0] / 'proton').is_file():
            raise ValueError()
        return result
    except (DependencyError, OSError, ValueError, TypeError):
        raise DependencyError('prefix_runtime_unavailable') from None


def _guard(root, proc):
    if games.running_under(Path(root), proc):
        raise DependencyError('running')


def _guard_transaction(transaction, proc='/proc'):
    if not Path(proc).is_dir():
        raise DependencyError('prefix_process_state_unavailable')
    needle = str(transaction).encode()
    owner = transaction.stat().st_uid
    for process in Path(proc).iterdir():
        if not process.name.isdecimal():
            continue
        try:
            if process.stat().st_uid != owner:
                continue
            environment = (process / 'environ').read_bytes()
            command = (process / 'cmdline').read_bytes()
            if needle in environment or needle in command:
                name = Path(os.fsdecode(command.split(b'\0', 1)[0])).name
                kind = ('wineserver' if name == 'wineserver' else 'wine' if name in ('wine', 'wine64', 'wine-preloader', 'wine64-preloader')
                        else 'protontricks' if name == 'protontricks' else 'runtime' if name in ('bwrap', 'pressure-vessel-wrap', 'steam-runtime-launcher-service')
                        else 'other')
                source = 'environment' if needle in environment else 'command'
                raise DependencyError('prefix_process_running', f'process={kind}; match={source}')
        except PermissionError:
            raise DependencyError('prefix_process_state_unavailable') from None
        except (FileNotFoundError, ProcessLookupError):
            # Gone, or a zombie with nothing left to read: it cannot be holding the staged prefix.
            continue


def _paths(receipt):
    appid = str(receipt.get('appid', ''))
    compat = Path(receipt.get('compatdata', ''))
    transaction = Path(receipt.get('transaction', ''))
    if (not appid.isdecimal() or compat.name != appid or compat.parent.name != 'compatdata'
            or transaction != compat.parent / f'.pdc-dependencies-{appid}'
            or transaction.is_symlink() or compat.is_symlink()):
        raise DependencyError('prefix_receipt_invalid')
    return compat, transaction


def _save(receipt):
    _, transaction = _paths(receipt)
    temporary = transaction / 'receipt.tmp'
    with temporary.open('w') as stream:
        json.dump(receipt, stream)
        stream.flush()
        os.fsync(stream.fileno())
    temporary.replace(transaction / 'receipt.json')


def _msvcp140_text(pfx):
    path = str(pfx / 'drive_c/windows/system32/msvcp140.dll')
    return '' if pe.is_wine_builtin(path) else pe.file_version(path)


def _numbers(version):
    return tuple(int(part) for part in re.findall(r'\d+', version)[:4])


def _allowed(verb, installed):
    return verb in _ALLOWED or (
        verb == 'd3dcompiler_47' and installed is not None and installed.appid == skyrim.APPID
    )


def _dlls_ready(pfx, verb):
    if verb == 'd3dcompiler_47':
        compiler = pfx / 'drive_c/windows/system32/d3dcompiler_47.dll'
        return compiler.is_file() and not pe.is_wine_builtin(str(compiler)) and bool(pe.fixed_file_version(str(compiler)))
    return all((pfx / 'drive_c/windows' / name).is_file() and (pfx / 'drive_c/windows' / name).stat().st_size > 2
               and not (verb == 'vcrun2022' and pe.is_wine_builtin(str(pfx / 'drive_c/windows' / name)))
               for name in _DLLS[verb])


def _verify(pfx, dependencies, appid=None):
    """The runtime files themselves: Steam's own first-launch install leaves no winetricks log or marker."""
    try:
        if 'vcrun2022' in dependencies:
            if appid == skyrim.APPID:
                if not skyrim.vc_runtime_ready(pfx / 'drive_c/windows/system32'):
                    return False
            elif _numbers(_msvcp140_text(pfx)) < _MIN_MSVCP140:
                return False
        return all(_dlls_ready(pfx, verb) for verb in dependencies)
    except OSError:
        return False


def _note(trace, logger, via, code, detail=''):
    """Every way tried leaves a line in the log and in the report: the only evidence a reporter can send."""
    if trace is not None:
        trace.append({'via': via, 'result': code, **({'detail': detail[:300]} if detail else {})})
    if logger:
        (logger.info if code == 'ok' else logger.warning)('Upscaler Windows prerequisites attempt: via=%s result=%s%s',
                                                           via, code, f' ({detail[:300]})' if detail else '')


def _mapped_tool(home, appid):
    """The compatibility tool Steam's config names for this game alone."""
    for root in games.steam_roots(home):
        try:
            mapping = (vdf.read_text(root / 'config/config.vdf').get('installconfigstore') or {}) \
                .get('software', {}).get('valve', {}).get('steam', {}).get('compattoolmapping', {})
        except (OSError, ValueError, AttributeError):
            continue
        entry = mapping.get(appid) if isinstance(mapping, dict) else None
        name = entry.get('name', '') if isinstance(entry, dict) else ''
        if name:
            return name
    return ''


def _prefix_proton(home, appid):
    """(proton script or None, whether the prefix was ever run) from the config_info Proton leaves in compatdata."""
    ran = False
    for library in games.library_paths(home):
        try:
            lines = (library / 'steamapps/compatdata' / appid / 'config_info').read_text(errors='replace').splitlines()
        except OSError:
            continue
        ran = True
        for line in lines[1:]:
            path = Path(line.strip())
            if path.is_absolute() and 'files' in path.parts:
                script = Path(*path.parts[:path.parts.index('files')]) / 'proton'
                if script.is_file():
                    return script, True
    return None, ran


def _game_proton(home, appid):
    """The Proton the game's prefix belongs to: running another one would rewrite the prefix version."""
    own = _mapped_tool(home, appid)
    found = proton_caps._find_proton_script(own, home, proton_caps.SYSTEM_COMPAT_DIRS) if own else None
    ran = True
    if not found:
        found, ran = _prefix_proton(home, appid)
    return (Path(found) if found else None), ran


def _redist_plan(home, appid):
    """(proton, steam root, {arch: installer}) for the Visual C++ runtime Steam ships, or why there is none."""
    found, old = {}, False
    minimum = skyrim.MIN_VC_RUNTIME if appid == skyrim.APPID else _MIN_MSVCP140
    for library in games.library_paths(home):
        for arch in ('x64', 'x86'):
            path = library / _REDIST_DIR / f'VC_redist.{arch}.exe'
            if arch in found or path.is_symlink() or not path.is_file():
                continue
            if _numbers(pe.file_version(str(path))) < minimum:
                old = True
                continue
            found[arch] = path
    if 'x64' not in found:
        raise DependencyError('prefix_tool_unavailable', 'steam_redist_old' if old else 'steam_redist_missing')
    roots = games.steam_roots(home)
    proton, ran = _game_proton(home, appid)
    if proton is None:
        raise DependencyError('prefix_tool_unavailable', 'steam_redist_proton_missing' if ran else 'steam_redist_proton_unknown')
    if len(roots) != 1:
        raise DependencyError('prefix_tool_unavailable', 'steam_redist_proton_missing')
    return proton, roots[0], found


def _run_redist(plan, dependencies, staged, env, uid, gid, trace, logger, appid=None):
    """Steam's own VC_redist inside the staged prefix, run by the game's Proton as the desktop user."""
    proton, steam_root, installers = plan
    run_env = {**env, 'STEAM_COMPAT_DATA_PATH': str(staged), 'STEAM_COMPAT_CLIENT_INSTALL_PATH': str(steam_root)}
    if 'vcrun2022' in dependencies:
        for arch in ('x64', 'x86'):
            if arch not in installers:
                continue
            via = 'steam-redist' if arch == 'x64' else 'steam-redist-x86'
            try:
                _execute([str(proton), 'run', str(installers[arch]), '/install', '/quiet', '/norestart'],
                         run_env, uid, gid, _REDIST_TIMEOUT_S, ok_codes=_REDIST_OK)
            except DependencyError as error:
                detail = f'steam_redist_failed:{error.exit_code if error.exit_code is not None else error.code}'
                if error.detail:
                    detail += f'; {error.detail}'
                _note(trace, logger, via, error.code, detail)
                if arch == 'x64':
                    raise DependencyError('prefix_install_failed', detail) from None
                continue
            if arch != 'x64':
                _note(trace, logger, via, 'ok')
    pfx = staged / 'pfx'
    ready = [verb for verb in dependencies if _verify(pfx, (verb,), appid)]
    (pfx / _MARKER).write_text(json.dumps({'via': 'steam-redist', 'verbs': ready}))
    if os.geteuid() == 0:
        os.chown(pfx / _MARKER, uid, gid)
    if not _verify(pfx, dependencies, appid):
        _note(trace, logger, 'steam-redist', 'prefix_readback_failed',
              f'msvcp140={_msvcp140_text(pfx) or "absent"}; ready={",".join(ready)}')
        raise DependencyError('prefix_readback_failed')


def _await_quiet(transaction, proc, cancelled):
    """Nothing from an earlier attempt may still hold the staged prefix when a second wineserver would start."""
    started = time.monotonic()
    while True:
        if cancelled():
            raise DependencyError('cancelled')
        try:
            return _guard_transaction(transaction, proc)
        except DependencyError as error:
            if error.code != 'prefix_process_running':
                raise
            if time.monotonic() - started >= _PROCESS_SETTLE_S:
                raise DependencyError('prefix_tool_unavailable', f'steam_redist_prefix_busy; {error.detail}') from None
            time.sleep(0.1)


def _settle_transaction(receipt, proc, cancelled, logger, trace):
    compat, transaction = _paths(receipt)
    paths = (transaction, compat / 'pfx', transaction / 'compat/pfx')

    def identity():
        values = [path.stat(follow_symlinks=False) for path in paths]
        if any(not stat.S_ISDIR(value.st_mode) for value in values):
            raise DependencyError('prefix_transaction_failed')
        return [(value.st_dev, value.st_ino) for value in values]

    started = time.monotonic()
    detail = 'process=unknown; match=unknown'
    waited = False
    try:
        original = identity()
        while True:
            if cancelled():
                raise DependencyError('cancelled')
            if identity() != original:
                raise DependencyError('prefix_transaction_failed')
            try:
                _guard_transaction(transaction, proc)
            except DependencyError as error:
                if error.code != 'prefix_process_running':
                    raise
                detail = error.detail
                remaining = _PROCESS_SETTLE_S - (time.monotonic() - started)
                if remaining <= 0:
                    raise
                waited = True
                time.sleep(min(0.1, remaining))
                continue
            if not _verify(transaction / 'compat/pfx', receipt['dependencies'], receipt['appid']):
                raise DependencyError('prefix_readback_failed')
            break
    except (DependencyError, OSError) as error:
        _note(trace, logger, 'prefix-settle', getattr(error, 'code', 'prefix_transaction_failed'),
              f'phase=prepared; elapsed_ms={round((time.monotonic() - started) * 1000)}; {detail}')
        if isinstance(error, OSError):
            raise DependencyError('prefix_transaction_failed') from None
        raise
    if waited:
        _note(trace, logger, 'prefix-settle', 'ok',
              f'phase=prepared; elapsed_ms={round((time.monotonic() - started) * 1000)}; {detail}')


def prepare(home: str, installed: games.Installed, dependencies, logger=None, proc='/proc', trace=None, *, cancelled=None):
    cancelled = cancelled or (lambda: False)
    if cancelled():
        raise DependencyError('cancelled')
    dependencies = tuple(dependencies)
    if not dependencies or any(not _allowed(verb, installed) for verb in dependencies):
        raise DependencyError('prefix_unsupported')
    if installed.shortcut or installed.native or not installed.appid.isdecimal():
        raise DependencyError('prefix_unavailable')
    _guard(installed.root, proc)
    candidates = []
    for library in games.library_paths(home):
        compat = library / 'steamapps/compatdata' / installed.appid
        if (compat / 'pfx').is_dir():
            candidates.append(compat)
    # A game moved between libraries can leave its old prefix behind; Steam uses the one beside the game.
    beside = [compat for compat in candidates if Path(installed.root).is_relative_to(compat.parent.parent.parent)]
    if len(candidates) > 1 and len(beside) == 1:
        candidates = beside
    if len(candidates) != 1:
        raise DependencyError('prefix_ambiguous' if candidates else 'prefix_unavailable')
    compat = candidates[0]
    transaction = compat.parent / f'.pdc-dependencies-{installed.appid}'
    receipt = {'appid': installed.appid, 'compatdata': str(compat), 'transaction': str(transaction),
               'dependencies': list(dependencies), 'state': 'preparing', 'verified': False}
    _paths(receipt)
    if (compat / 'pfx').is_symlink():
        raise DependencyError('prefix_unsafe')
    if transaction.exists():
        stale = _recovered(compat, transaction)
        if stale.get('state') == 'published':
            raise DependencyError('prefix_recovery_required')
        _guard_transaction(transaction, proc)
        shutil.rmtree(transaction)
    if _verify(compat / 'pfx', dependencies, installed.appid):
        return None
    uid, gid, env = _session(home, proc)
    native = shutil.which('protontricks', path=env.get('PATH', os.defpath))
    executable, runtimes = None, []
    try:
        executable = _tool(env, uid, gid, logger)
        runtimes = _runtime_paths(home, installed.appid, executable, env, uid, gid)
    except DependencyError as error:
        _note(trace, logger, 'flatpak-setup', error.code, error.detail)
        executable = None
        if not native:
            _note(trace, logger, 'native', 'prefix_tool_unavailable', 'no_native')
    redist = None
    if 'vcrun2022' in dependencies or not (executable or native):
        try:
            redist = _redist_plan(home, installed.appid)
        except DependencyError as error:
            if not (executable or native):
                _note(trace, logger, 'steam-redist', error.code, error.detail)
                raise
    try:
        transaction.mkdir(mode=0o700)
    except FileExistsError:
        raise DependencyError('prefix_recovery_required') from None
    try:
        _save(receipt)
    except OSError:
        for name in ('receipt.tmp', 'receipt.json'):
            (transaction / name).unlink(missing_ok=True)
        transaction.rmdir()
        raise DependencyError('prefix_transaction_failed') from None
    try:
        staged = transaction / 'compat'
        shutil.copytree(compat, staged, symlinks=True)
        # Absolute links into the live prefix would escape staging and mutate originals.
        for directory, dirs, files in os.walk(staged, followlinks=False):
            for name in dirs + files:
                path = Path(directory) / name
                if path.is_symlink():
                    if path.resolve().is_relative_to(compat.resolve()):
                        raise DependencyError('prefix_unsafe')
                if os.geteuid() == 0:
                    os.chown(path, uid, gid, follow_symlinks=False)
            if os.geteuid() == 0:
                os.chown(directory, uid, gid)
        if os.geteuid() == 0:
            os.chown(transaction, uid, gid)
        env['STEAM_COMPAT_DATA_PATH'] = str(staged)
        plans = []
        if executable:
            # Protontricks finds the game's Proton through every library's manifests: one on another drive (an SD card)
            # that the sandbox cannot see ends in "Could not find configured Proton installation".
            sandbox = [executable, 'run', *[f'--filesystem={library}:ro' for library in games.library_paths(home)],
                       f'--filesystem={compat.parent.parent.parent}',
                       *[f'--filesystem={runtime}:rw' for runtime in runtimes],
                       f'--env=STEAM_COMPAT_DATA_PATH={staged}', f'--env=DISPLAY={env["DISPLAY"]}']
            verbs = [_FLATPAK, installed.appid, '-q', *dependencies]
            # winetricks keeps what it downloaded: the same run again gets past a dropped connection.
            plans += [('flatpak', sandbox + verbs), ('flatpak-again', sandbox + verbs)]
            if runtimes:
                plans.append(('flatpak-named-proton', sandbox + [f'--env=PROTON_VERSION={runtimes[0].name}'] + verbs))
        if native:
            plans.append(('native', [native, installed.appid, '-q', *dependencies]))
        failure = DependencyError('prefix_tool_unavailable')
        done = False
        for via, command in plans:
            if failure.code == 'prefix_timeout' and via.startswith('flatpak'):
                continue
            _guard(installed.root, proc)
            try:
                _execute(command, env, uid, gid, 600)
                if _verify(staged / 'pfx', dependencies, installed.appid):
                    _note(trace, logger, via, 'ok')
                    done = True
                    break
                failure = DependencyError('prefix_readback_failed')
            except DependencyError as error:
                failure = error
            _note(trace, logger, via, failure.code, failure.detail)
        if not done:
            if redist is None:
                raise failure
            _guard(installed.root, proc)
            _await_quiet(transaction, proc, cancelled)
            _run_redist(redist, dependencies, staged, env, uid, gid, trace, logger, installed.appid)
            _note(trace, logger, 'steam-redist', 'ok')
        if not _verify(staged / 'pfx', dependencies, installed.appid):
            raise DependencyError('prefix_readback_failed')
        # Protontricks can return before its background Wine keepalive exits.
        _settle_transaction(receipt, proc, cancelled, logger, trace)
        _guard(installed.root, proc)
        receipt.update(state='prepared', verified=True)
        if 'vcrun2022' in dependencies:
            receipt['msvcp140'] = _msvcp140_text(staged / 'pfx')
        _save(receipt)
        if logger:
            logger.info('Upscaler Windows prerequisites prepared: appid=%s', installed.appid)
        return receipt
    except Exception as error:
        receipt['state'] = 'failed'
        _save(receipt)
        if logger:
            logger.warning('Upscaler Windows prerequisites failed: %s%s', getattr(error, 'code', type(error).__name__),
                           f" ({error.detail})" if getattr(error, 'detail', '') else '')
        # Retain failed staging: Flatpak services may outlive their command after a timeout.
        raise


def publish(receipt, game_root, proc='/proc'):
    compat, transaction = _paths(receipt)
    _guard(game_root, proc)
    if receipt.get('state') != 'prepared' or not _verify(transaction / 'compat/pfx', receipt['dependencies'], receipt['appid']):
        raise DependencyError('prefix_readback_failed')
    _guard_transaction(transaction, proc)
    receipt['state'] = 'publishing'
    _save(receipt)
    (compat / 'pfx').rename(transaction / 'original-pfx')
    try:
        (transaction / 'compat/pfx').rename(compat / 'pfx')
    except OSError:
        (transaction / 'original-pfx').rename(compat / 'pfx')
        raise
    receipt['state'] = 'published'
    _save(receipt)
    return receipt


def rollback(receipt, game_root, proc='/proc'):
    compat, transaction = _paths(receipt)
    _guard(game_root, proc)
    if not transaction.exists() and receipt.get('state') == 'rolled_back':
        return receipt
    _guard_transaction(transaction, proc)
    original = transaction / 'original-pfx'
    if original.is_dir():
        if (compat / 'pfx').exists():
            (compat / 'pfx').rename(transaction / 'rejected-pfx')
        original.rename(compat / 'pfx')
    receipt['state'] = 'rolled_back'
    _save(receipt)
    return receipt


def finish(receipt, proc='/proc'):
    _, transaction = _paths(receipt)
    if receipt.get('state') not in ('published', 'rolled_back'):
        raise DependencyError('prefix_recovery_required')
    if transaction.exists():
        _guard_transaction(transaction, proc)
        shutil.rmtree(transaction)


def abandon(home: str, installed: games.Installed, proc='/proc') -> None:
    """Drop a staging that never reached the live prefix. One a process still holds stays for the next attempt to clear."""
    try:
        receipt = recover_pending(home, installed)
        if receipt and receipt.get('state') != 'published':
            finish(rollback(receipt, installed.root, proc), proc)
    except (DependencyError, OSError):
        pass


def recover_pending(home: str, installed: games.Installed):
    for library in games.library_paths(home):
        compat = library / 'steamapps/compatdata' / installed.appid
        transaction = compat.parent / f'.pdc-dependencies-{installed.appid}'
        if not transaction.exists():
            continue
        if transaction.is_symlink():
            raise DependencyError('prefix_recovery_required')
        return _recovered(compat, transaction)
    return None


def _recovered(compat, transaction):
    """The transaction's receipt, or, when it was never written or got lost, the state its folders prove."""
    for name in ('receipt.json', 'receipt.tmp'):
        try:
            receipt = json.loads((transaction / name).read_text())
            if _paths(receipt) == (compat, transaction):
                return receipt
        except (OSError, ValueError, TypeError, AttributeError, DependencyError):
            continue
    appid = compat.name
    receipt = {'appid': appid, 'compatdata': str(compat), 'transaction': str(transaction),
               'dependencies': [], 'verified': False}
    original = transaction / 'original-pfx'
    if original.is_dir() and not original.is_symlink():
        if not (compat / 'pfx').exists():
            original.rename(compat / 'pfx')
            receipt['state'] = 'rolled_back'
        else:
            receipt['state'] = 'published'
    else:
        receipt['state'] = 'rolled_back'
    _save(receipt)
    return receipt


def status(home: str, installed, dependencies) -> dict:
    requested = list(dict.fromkeys(verb if _allowed(verb, installed) else 'unsupported' for verb in dependencies))
    result = {'state': 'unknown', 'dependencies': [{'id': verb, 'state': 'unknown'} for verb in requested]}
    if installed is None or installed.shortcut or installed.native or 'unsupported' in requested:
        return result
    try:
        if recover_pending(home, installed):
            state = 'pending'
        else:
            prefixes = [library / 'steamapps/compatdata' / installed.appid / 'pfx'
                        for library in games.library_paths(home)
                        if (library / 'steamapps/compatdata' / installed.appid / 'pfx').is_dir()]
            if len(prefixes) > 1 or any(path.is_symlink() for path in prefixes):
                return result
            if not prefixes:
                state = 'missing'
            else:
                result['dependencies'] = [{'id': verb, 'state': 'ready' if _verify(prefixes[0], (verb,), installed.appid) else 'missing'}
                                          for verb in requested]
                result['state'] = 'ready' if all(item['state'] == 'ready' for item in result['dependencies']) else 'missing'
                if 'vcrun2022' in requested:
                    result['msvcp140'] = _msvcp140_text(prefixes[0]) or None
                return result
        result['state'] = state
        for item in result['dependencies']:
            item['state'] = state
    except (DependencyError, OSError, ValueError, TypeError):
        pass
    return result
