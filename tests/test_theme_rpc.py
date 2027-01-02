import json
import asyncio
import importlib
import pathlib
import sys
import types

import pytest


ROOT = pathlib.Path(__file__).resolve().parent.parent


@pytest.fixture
def theme_rpc(tmp_path, monkeypatch):
    fake = types.ModuleType("decky")
    fake.DECKY_PLUGIN_SETTINGS_DIR = str(tmp_path / "settings")
    fake.DECKY_USER_HOME = str(tmp_path / "home")
    fake.DECKY_USER = "deck"
    fake.logger = types.SimpleNamespace(
        info=lambda *args, **kwargs: None,
        warning=lambda *args, **kwargs: None,
        error=lambda *args, **kwargs: None,
    )
    monkeypatch.setitem(sys.modules, "decky", fake)
    monkeypatch.syspath_prepend(str(ROOT / "py_modules"))
    monkeypatch.syspath_prepend(str(ROOT))
    main = importlib.reload(importlib.import_module("main"))
    plugin = main.Plugin()
    plugin._init = lambda: None
    return main, plugin, fake


def test_bundled_theme_prepare_rpc_is_not_exposed(theme_rpc):
    _, plugin, _ = theme_rpc

    assert not hasattr(plugin, "prepare_bundled_theme_install")


def test_remote_service_uses_the_fixed_pages_channel_and_dedicated_cache(
    theme_rpc,
    monkeypatch,
):
    main, plugin, fake = theme_rpc
    captured = {}

    class Transport:
        def __init__(self, pages_base_url, *, logger, stopping):
            assert logger is fake.logger
            captured["transport_url"] = pages_base_url
            captured["stopping"] = stopping

    class Service:
        def __init__(self, channel, **options):
            captured["channel"] = channel
            captured.update(options)

    monkeypatch.setattr(main.theme_transport, "ThemeHttpTransport", Transport)
    monkeypatch.setattr(main.theme_remote, "ThemeRemoteService", Service)

    plugin._new_theme_remote_service()

    assert captured["transport_url"] == "https://hooandee.github.io/panel-de-control"
    assert captured["stopping"]() is False
    plugin._theme_accepting_work = False
    assert captured["stopping"]() is True
    assert captured["channel"] == main.theme_remote.OfficialThemeChannel(
        pages_base_url="https://hooandee.github.io/panel-de-control",
        catalog_path="themes/v1/catalog.json",
    )
    assert isinstance(captured["cache"], main.theme_remote.ThemeCatalogCacheStore)
    captured["cache"].save(b'{"schemaVersion":1,"themes":[]}', 25.0)
    expected_cache = pathlib.Path(
        fake.DECKY_PLUGIN_SETTINGS_DIR
    ) / "theme-catalog-cache.json"
    assert expected_cache.is_file()


def test_commit_and_rollback_theme_rpcs_use_the_opaque_transaction_token(theme_rpc, monkeypatch):
    main, plugin, fake = theme_rpc
    calls = []

    monkeypatch.setattr(
        main.theme_packages,
        "commit_theme_install",
        lambda token, root, *, receipts_path: calls.append(
            ("commit", token, root, receipts_path)
        ) or {"ok": True, "code": "committed"},
    )
    monkeypatch.setattr(
        main.theme_packages,
        "rollback_theme_install",
        lambda token, root, *, receipts_path: calls.append(
            ("rollback", token, root, receipts_path)
        ) or {"ok": True, "code": "rolled_back"},
    )

    assert asyncio.run(plugin.commit_theme_install("opaque-token"))["code"] == "committed"
    assert asyncio.run(plugin.rollback_theme_install("opaque-token"))["code"] == "rolled_back"
    themes_root = pathlib.Path(fake.DECKY_USER_HOME) / "homebrew" / "themes"
    receipts_path = pathlib.Path(fake.DECKY_PLUGIN_SETTINGS_DIR) / "theme-extension-receipts.json"
    assert calls == [
        ("commit", "opaque-token", themes_root, receipts_path),
        ("rollback", "opaque-token", themes_root, receipts_path),
    ]


def test_discard_theme_receipt_rpc_uses_only_backend_derived_paths(theme_rpc, monkeypatch):
    main, plugin, fake = theme_rpc
    calls = []
    monkeypatch.setattr(
        main.theme_packages,
        "discard_orphaned_theme_receipt",
        lambda catalog_id, root, receipts_path: calls.append(
            (catalog_id, root, receipts_path)
        ) or {"ok": True, "code": "discarded"},
    )

    result = asyncio.run(plugin.discard_theme_extension_receipt("example-theme"))

    assert result == {"ok": True, "code": "discarded"}
    assert calls == [(
        "example-theme",
        pathlib.Path(fake.DECKY_USER_HOME) / "homebrew" / "themes",
        pathlib.Path(fake.DECKY_PLUGIN_SETTINGS_DIR) / "theme-extension-receipts.json",
    )]


@pytest.mark.parametrize("catalog_id", ["../theme", "", None])
def test_discard_theme_receipt_rpc_rejects_invalid_identity_before_offload(
    theme_rpc,
    catalog_id,
):
    _, plugin, _ = theme_rpc

    async def fail_if_offloaded(_call):
        pytest.fail("invalid identity reached theme offload")

    plugin._offload_theme_call = fail_if_offloaded

    result = asyncio.run(plugin.discard_theme_extension_receipt(catalog_id))

    assert result == {"ok": False, "code": "unsupported_theme"}


def test_discard_theme_receipt_rpc_sanitizes_typed_errors(theme_rpc, monkeypatch):
    main, plugin, _ = theme_rpc

    def fail(*_args):
        raise main.theme_packages.ThemePackageError(
            "theme_present",
            "/private/theme/path is still present",
        )

    monkeypatch.setattr(main.theme_packages, "discard_orphaned_theme_receipt", fail)

    result = asyncio.run(plugin.discard_theme_extension_receipt("example-theme"))

    assert result == {"ok": False, "code": "theme_present"}


def test_discard_theme_receipt_rpc_sanitizes_unexpected_errors_and_warns(
    theme_rpc,
    monkeypatch,
):
    main, plugin, fake = theme_rpc
    warnings = []
    fake.logger.warning = lambda *args: warnings.append(args)

    def fail(*_args):
        raise RuntimeError("/private/theme/path failed")

    monkeypatch.setattr(main.theme_packages, "discard_orphaned_theme_receipt", fail)

    result = asyncio.run(plugin.discard_theme_extension_receipt("example-theme"))

    assert result == {"ok": False, "code": "discard_failed"}
    assert len(warnings) == 1
    assert "/private/theme/path" not in repr(warnings)


def test_theme_root_prefers_decky_home(theme_rpc, monkeypatch):
    _, plugin, _ = theme_rpc
    monkeypatch.setenv("DECKY_HOME", "/srv/decky")

    assert plugin._themes_root() == pathlib.Path("/srv/decky/themes")


def test_extension_rpcs_return_the_exact_backend_contract(theme_rpc, monkeypatch):
    main, plugin, fake = theme_rpc
    themes_root = pathlib.Path(fake.DECKY_USER_HOME) / "homebrew" / "themes"
    receipts_path = (
        pathlib.Path(fake.DECKY_PLUGIN_SETTINGS_DIR)
        / "theme-extension-receipts.json"
    )
    descriptor = {
        "catalogId": "example-theme",
        "cssLoaderName": "Example Theme",
        "version": "1.2.3",
        "abiVersion": 1,
        "entrypoint": "panel-extension.js",
        "size": 42,
        "sha256": "a" * 64,
    }
    loaded = {
        key: value for key, value in descriptor.items() if key not in ("entrypoint", "size")
    } | {"source": "module.exports=extension"}
    calls = []
    monkeypatch.setattr(
        main.theme_packages,
        "list_theme_extensions",
        lambda root, receipts: calls.append(("list", root, receipts)) or [descriptor],
    )
    monkeypatch.setattr(
        main.theme_packages,
        "load_theme_extension",
        lambda catalog_id, version, root, receipts: calls.append(
            ("load", catalog_id, version, root, receipts)
        ) or loaded,
    )

    assert asyncio.run(plugin.list_theme_extensions()) == [{
        "catalogId": "example-theme",
        "cssLoaderName": "Example Theme",
        "version": "1.2.3",
        "abiVersion": 1,
        "sha256": "a" * 64,
    }]
    assert asyncio.run(plugin.load_theme_extension("example-theme", "1.2.3")) == loaded
    assert calls == [
        ("list", themes_root, receipts_path),
        ("load", "example-theme", "1.2.3", themes_root, receipts_path),
    ]


@pytest.mark.parametrize(
    ("catalog_id", "version"),
    [
        ("../theme", "1.2.3"),
        ("example-theme", "v1.2.3"),
        ("example-theme", "1.2.3-beta.1"),
    ],
)
def test_load_extension_rejects_invalid_identity_before_offloading(
    theme_rpc,
    monkeypatch,
    catalog_id,
    version,
):
    main, plugin, _ = theme_rpc
    monkeypatch.setattr(
        main.theme_packages,
        "load_theme_extension",
        lambda *_args: pytest.fail("invalid identity reached storage"),
    )

    with pytest.raises(RuntimeError, match="extension_unavailable"):
        asyncio.run(plugin.load_theme_extension(catalog_id, version))


def test_load_extension_sanitizes_backend_failures(theme_rpc, monkeypatch):
    main, plugin, _ = theme_rpc

    def fail(*_args):
        raise main.theme_packages.ThemePackageError(
            "extension_unavailable",
            "/private/theme/path changed",
        )

    monkeypatch.setattr(main.theme_packages, "load_theme_extension", fail)

    with pytest.raises(RuntimeError) as error:
        asyncio.run(plugin.load_theme_extension("example-theme", "1.2.3"))

    assert str(error.value) == "extension_unavailable"


def test_recovery_rpcs_keep_rollback_pending_until_css_loader_acknowledges_it(
    theme_rpc,
    monkeypatch,
):
    main, plugin, _ = theme_rpc
    pending = [{
        "transaction": "opaque-token",
        "theme_name": "Example Theme",
        "previous_version": "0.5.0",
    }]
    def ack(token, root, *, receipts_path):
        return {"ok": True, "code": "acknowledged"}
    monkeypatch.setattr(
        main.theme_packages,
        "recover_theme_transactions",
        lambda root, *, receipts_path: pending,
    )
    monkeypatch.setattr(main.theme_packages, "acknowledge_theme_rollback", ack)

    result = asyncio.run(plugin.get_theme_install_recoveries())
    confirmed = asyncio.run(plugin.acknowledge_theme_install_rollback("opaque-token"))

    assert result == {"ok": True, "code": "ready", "recoveries": pending}
    assert confirmed == {"ok": True, "code": "acknowledged"}


def test_activation_recovery_rpcs_persist_before_mutation_and_acknowledge_exactly(
    theme_rpc,
    monkeypatch,
):
    main, plugin, fake = theme_rpc
    path = pathlib.Path(fake.DECKY_PLUGIN_SETTINGS_DIR) / "theme-activation-recovery.json"
    snapshot = {
        "status": "ready",
        "pluginVersion": "2.1.2",
        "backendVersion": 9,
        "themes": [],
    }
    calls = []
    monkeypatch.setattr(
        main.theme_activation,
        "begin_theme_activation",
        lambda value, journal_path: calls.append(("begin", value, journal_path)) or {
            "ok": True,
            "code": "prepared",
            "transaction": "token",
        },
    )
    monkeypatch.setattr(
        main.theme_activation,
        "get_theme_activation_recovery",
        lambda journal_path: calls.append(("pending", journal_path)) or {
            "transaction": "token",
            "snapshot": snapshot,
            "recoverable": False,
        },
    )
    monkeypatch.setattr(
        main.theme_activation,
        "mark_theme_activation_settled",
        lambda transaction, journal_path: calls.append(
            ("settle", transaction, journal_path)
        ) or {"ok": True, "code": "settled"},
    )
    monkeypatch.setattr(
        main.theme_activation,
        "acknowledge_theme_activation",
        lambda transaction, journal_path: calls.append(
            ("acknowledge", transaction, journal_path)
        ) or {"ok": True, "code": "acknowledged"},
    )

    prepared = asyncio.run(plugin.begin_theme_activation(snapshot))
    pending = asyncio.run(plugin.get_theme_activation_recovery())
    settled = asyncio.run(plugin.settle_theme_activation("token"))
    acknowledged = asyncio.run(plugin.acknowledge_theme_activation("token"))

    assert prepared == {"ok": True, "code": "prepared", "transaction": "token"}
    assert pending == {
        "ok": True,
        "code": "ready",
        "recovery": {
            "transaction": "token",
            "snapshot": snapshot,
            "recoverable": False,
        },
    }
    assert settled == {"ok": True, "code": "settled"}
    assert acknowledged == {"ok": True, "code": "acknowledged"}
    assert calls == [
        ("begin", snapshot, path),
        ("pending", path),
        ("settle", "token", path),
        ("acknowledge", "token", path),
    ]


def test_remote_discovery_delegates_to_the_theme_service(theme_rpc):
    _, plugin, _ = theme_rpc
    calls = []
    plugin._theme_remote_service = types.SimpleNamespace(
        check_releases=lambda force: calls.append(force) or {"status": "disabled"}
    )

    result = asyncio.run(plugin.check_theme_releases(False))

    assert result == {"status": "disabled"}
    assert calls == [False]


def test_remote_discovery_without_css_loader_keeps_catalog_visible(theme_rpc):
    _, plugin, fake = theme_rpc
    plugins = pathlib.Path(fake.DECKY_USER_HOME) / "homebrew" / "plugins"
    assert not plugins.exists()

    def check_releases(_force):
        return {
            "status": "published",
            "checkedAt": 100.0,
            "themes": [
                {
                    "catalogId": "example-theme",
                    "compatibility": "compatible",
                }
            ],
        }

    plugin._theme_remote_service = types.SimpleNamespace(
        check_releases=check_releases
    )

    result = asyncio.run(plugin.check_theme_releases(False))

    assert result["themes"] == [
        {
            "catalogId": "example-theme",
            "compatibility": "compatible",
        }
    ]


def test_remote_install_does_not_require_css_loader_version_metadata(theme_rpc):
    _, plugin, _ = theme_rpc
    expected = {
        "ok": True,
        "code": "prepared",
        "theme_id": "example-theme",
        "theme_name": "Example Theme",
        "version": "1.2.3",
        "transaction": "token",
    }
    plugin._theme_remote_service = types.SimpleNamespace(
        prepare_install=lambda *_args: expected
    )

    result = asyncio.run(
        plugin.prepare_remote_theme_install("example-theme", "1.2.3")
    )

    assert result == expected


def test_remote_discovery_sanitizes_an_unexpected_service_failure(theme_rpc):
    _, plugin, _ = theme_rpc

    def fail(_force):
        raise RuntimeError("private transport detail")

    plugin._theme_remote_service = types.SimpleNamespace(check_releases=fail)

    result = asyncio.run(plugin.check_theme_releases(False))

    assert result == {
        "status": "recoverable-failure",
        "code": "invalid_descriptor",
        "retryable": True,
    }


@pytest.mark.parametrize(
    ("theme_id", "version", "code"),
    [
        ("../theme", "1.2.3", "unsupported_theme"),
        ("example-theme", "v1.2.3", "invalid_descriptor"),
        ("example-theme", "1.2.3-beta.1", "invalid_descriptor"),
        ("example-theme", "1.1٢.3", "invalid_descriptor"),
    ],
)
def test_remote_prepare_rejects_invalid_identity_before_scheduling(
    theme_rpc,
    theme_id,
    version,
    code,
):
    _, plugin, _ = theme_rpc
    calls = []
    plugin._theme_remote_service = types.SimpleNamespace(
        prepare_install=lambda *args: calls.append(args)
    )

    result = asyncio.run(plugin.prepare_remote_theme_install(theme_id, version))

    assert result == {"ok": False, "code": code, "theme_id": theme_id}
    assert calls == []


def test_remote_prepare_uses_only_the_confirmed_identity_and_version(theme_rpc):
    _, plugin, fake = theme_rpc
    calls = []
    prepared = {
        "ok": True,
        "code": "prepared",
        "theme_id": "example-theme",
        "theme_name": "Example Theme",
        "version": "1.2.3",
        "transaction": "opaque-token",
    }
    plugin._theme_remote_service = types.SimpleNamespace(
        prepare_install=lambda *args: calls.append(args) or prepared
    )

    result = asyncio.run(
        plugin.prepare_remote_theme_install("example-theme", "1.2.3")
    )

    assert result == prepared
    assert calls == [
        (
            "example-theme",
            "1.2.3",
            pathlib.Path(fake.DECKY_USER_HOME) / "homebrew" / "themes",
            pathlib.Path(fake.DECKY_PLUGIN_SETTINGS_DIR)
            / "theme-extension-receipts.json",
        )
    ]


def test_remote_prepare_sanitizes_service_failures(theme_rpc):
    main, plugin, _ = theme_rpc
    signals = []
    plugin._health_signal = signals.append

    def fail(*_args):
        raise main.theme_remote.ThemeRemoteError("publication_changed", "private detail")

    plugin._theme_remote_service = types.SimpleNamespace(prepare_install=fail)

    result = asyncio.run(
        plugin.prepare_remote_theme_install("example-theme", "1.2.3")
    )

    assert result == {
        "ok": False,
        "code": "publication_changed",
        "theme_id": "example-theme",
    }
    assert signals == ["theme_publication_changed"]


def test_remote_prepare_names_the_package_check_that_failed(theme_rpc):
    """PDC-TM74: the log said only unsafe_archive; the validator's own sentence named the cause."""
    main, plugin, _ = theme_rpc

    def fail(*_args):
        raise main.theme_packages.ThemePackageError(
            "unsafe_archive", "Remote theme manifest profile is invalid"
        )

    plugin._theme_remote_service = types.SimpleNamespace(prepare_install=fail)

    result = asyncio.run(plugin.prepare_remote_theme_install("example-theme", "1.2.3"))

    assert result == {
        "ok": False,
        "code": "unsafe_archive",
        "theme_id": "example-theme",
        "reason": "Remote theme manifest profile is invalid",
    }


def test_remote_prepare_reason_never_carries_a_file_name(theme_rpc):
    main, plugin, _ = theme_rpc

    def fail(*_args):
        raise main.theme_packages.ThemePackageError(
            "unsafe_archive", "Unsupported theme file: secret-name.exe"
        )

    plugin._theme_remote_service = types.SimpleNamespace(prepare_install=fail)

    result = asyncio.run(plugin.prepare_remote_theme_install("example-theme", "1.2.3"))

    assert result["reason"] == "Unsupported theme file"


def test_report_diagnostics_expose_theme_quarantine_without_identifiers(theme_rpc, monkeypatch):
    main, plugin, _ = theme_rpc
    monkeypatch.setattr(main.theme_health, "internal_panel_mode", lambda: {"width": 1280, "height": 800})
    themes_root = plugin._themes_root()
    themes_root.mkdir(parents=True)
    work = themes_root.parent / f".panel-theme-transaction-{'r' * 43}"
    work.mkdir()
    (work / "transaction.json").write_text("broken", encoding="utf-8")
    main.theme_packages.recover_theme_transactions(
        themes_root,
        receipts_path=plugin._theme_receipts_path(),
    )
    activation = plugin._theme_activation_recovery_path()
    activation.parent.mkdir(parents=True, exist_ok=True)
    activation.with_name(f"{activation.name}.quarantined").write_text("{}", encoding="utf-8")

    diagnostics = plugin._theme_report_diagnostics()

    assert diagnostics == {
        "early_themes": [],
        "transactions": {
            "pending": [],
            "quarantined": 1,
            "last_quarantine": {"reason": "unreadable_journal"},
            "set_aside": 0,
        },
        "activation_phase": None,
        "activation_quarantined": True,
        "recent_failures": [],
        "unreadable_theme_folders": 0,
        "installed": [],
        "other_active_themes": 0,
        "other_active_targets": {},
        "catalog": {"checked": False},
        "channels": {
                "listed": False, "revision": None, "read_ago_s": None, "failure": None, "linked": False, "themes": {},
            },
        "health": {
            "folders": {},
            "cleanup": {"available": False, "moved": 0, "disabled": 0},
            "panel": {"width": 1280, "height": 800},
        },
    }


def test_patch_labels_rpc_reads_the_installed_theme_and_never_raises(theme_rpc, monkeypatch):
    main, plugin, fake = theme_rpc
    themes_root = pathlib.Path(fake.DECKY_USER_HOME) / "homebrew" / "themes"
    calls = []
    monkeypatch.setattr(
        main.theme_packages,
        "theme_patch_labels",
        lambda root, catalog_id, name: calls.append((root, catalog_id, name)) or {"A": {"name": {"en": "B"}}},
    )

    assert asyncio.run(plugin.get_theme_patch_labels("example-theme", "Example Theme")) == {"A": {"name": {"en": "B"}}}
    assert calls == [(themes_root, "example-theme", "Example Theme")]

    def fail(*_args):
        raise OSError("disk")

    monkeypatch.setattr(main.theme_packages, "theme_patch_labels", fail)
    assert asyncio.run(plugin.get_theme_patch_labels("example-theme", "Example Theme")) == {}


def test_theme_failures_reach_the_log_and_report_bounded_and_sanitized(theme_rpc):
    main, plugin, fake = theme_rpc
    warnings = []
    fake.logger.warning = lambda message, *args: warnings.append(message % args)

    assert asyncio.run(plugin.record_theme_failure(
        "installing", "verification_failed", "CSS Loader changed another theme\nduring reload",
    )) is True
    assert asyncio.run(plugin.record_theme_failure(
        "installing", "verification_failed", "CSS Loader changed another theme\nduring reload",
    )) is True
    assert asyncio.run(plugin.record_theme_failure("<script>", "Bad Code!", "x" * 5000)) is True
    for index in range(10):
        asyncio.run(plugin.record_theme_failure("recovering", f"code_{index}", "again"))

    assert len(warnings) == 12
    assert warnings[0] == (
        'Theme operation failed {"operation":"installing","code":"verification_failed",'
        '"message":"CSS Loader changed another theme during reload"}'
    )
    assert '"operation":"unknown","code":"unknown"' in warnings[1]
    assert len(warnings[1]) < 400
    failures = plugin._theme_report_diagnostics()["recent_failures"]
    assert len(failures) == 5
    assert failures[-1] == {"operation": "recovering", "code": "code_9", "count": 1}


def test_theme_failure_counts_repeats_without_logging_them_again(theme_rpc):
    _, plugin, fake = theme_rpc
    warnings = []
    fake.logger.warning = lambda message, *args: warnings.append(message % args)

    for _ in range(3):
        asyncio.run(plugin.record_theme_failure("recovering", "verification_failed", "same"))

    assert len(warnings) == 1
    assert plugin._theme_report_diagnostics()["recent_failures"] == [
        {"operation": "recovering", "code": "verification_failed", "count": 3},
    ]


def test_report_counts_unreadable_theme_folders_without_naming_them(theme_rpc):
    _, plugin, _ = theme_rpc
    root = plugin._themes_root()
    for name, manifest in (
        ("Good", '{"name":"Good"}'),
        ("Private Broken Name", "{ not json"),
        ("List Manifest", "[]"),
    ):
        (root / name).mkdir(parents=True)
        (root / name / "theme.json").write_text(manifest, encoding="utf-8")
    (root / "No Manifest").mkdir()
    (root / "STORE").write_text("x", encoding="utf-8")

    diagnostics = plugin._theme_report_diagnostics()

    assert diagnostics["unreadable_theme_folders"] == 2
    assert "Private Broken Name" not in str(diagnostics)


def test_theme_interaction_survives_a_restart_and_a_late_report(theme_rpc, tmp_path, monkeypatch):
    import time
    from pdc_report.collector import build_bundle

    main, plugin, _ = theme_rpc
    directory = str(tmp_path / "journal")
    yesterday = time.time() - 2 * 86400
    diary = main.journal.Journal(directory, clock=lambda: yesterday)
    monkeypatch.setattr(main.journal, "active", diary)
    detail = json.dumps({"attempt": 1, "operation": "installing", "theme": "hooandee-duo",
                         "phase": "input_frame", "surface": "main", "elapsedMs": 3976,
                         "focusChanged": True, "documentHidden": False, "duoHome": "hidden",
                         "steamHome": "hidden", "nativeHomeMasked": True, "focus": "hidden",
                         "launchCover": "absent", "accountCover": "absent"}, separators=(",", ":"))
    diary.start()
    try:
        asyncio.run(plugin.prepare_early_theme_install("/private-picker-folder/theme.zip"))
        asyncio.run(plugin.begin_theme_activation({"private-profile-name": "private-value"}))
        asyncio.run(plugin.settle_theme_activation("private-transaction"))
        assert asyncio.run(plugin.record_ui_event("themes", "theme_interaction", detail, True))
    finally:
        diary.stop()
    monkeypatch.setattr(main.journal, "active", main.journal.Journal(directory))
    bundle = build_bundle(app="Panel de Control", categories=["themes"], text="", environment={},
                          capabilities={}, state={}, stores={}, logs=[], journal=plugin._journal_report())
    records = bundle["journal"]["older"]
    for rpc in ("prepare_early_theme_install", "begin_theme_activation", "settle_theme_activation"):
        assert any(r["m"] == rpc and r.get("a") is None for r in records)
    assert "private-" not in json.dumps(bundle)
    entry, = (r for r in records if r["m"] == "theme_interaction")
    assert (entry["s"], entry["m"], entry["area"]) == ("ui", "theme_interaction", "themes")
    assert json.loads(entry["detail"]) == json.loads(detail)


def test_ui_diagnostics_reach_the_log_and_report_without_free_text_in_the_report(theme_rpc):
    _, plugin, fake = theme_rpc
    warnings = []
    fake.logger.warning = lambda message, *args: warnings.append(message % args)

    for _ in range(3):
        asyncio.run(plugin.record_ui_diagnostic("cleaner", "coverage_incomplete", "scan"))
    asyncio.run(plugin.record_ui_diagnostic("<script>", "Bad!", "x" * 900))
    for index in range(25):
        asyncio.run(plugin.record_ui_diagnostic("proton", f"code_{index}", ""))

    assert warnings[0] == 'UI diagnostic {"area":"cleaner","code":"coverage_incomplete","detail":"scan"}'
    assert '"area":"unknown","code":"unknown"' in warnings[1] and len(warnings[1]) < 320
    diagnostics = plugin._ui_diagnostics_snapshot()
    assert len(diagnostics) == 20
    assert diagnostics[-1] == {"area": "proton", "code": "code_24", "count": 1}
    assert all("detail" not in entry for entry in diagnostics)


def test_report_lists_hooandee_themes_and_only_counts_other_active_ones(theme_rpc):
    _, plugin, _ = theme_rpc
    root = plugin._themes_root()

    def theme(folder, manifest, config, panel=False, runtime=False):
        (root / folder).mkdir(parents=True)
        (root / folder / "theme.json").write_text(json.dumps(manifest), encoding="utf-8")
        (root / folder / "config_USER.json").write_text(json.dumps(config), encoding="utf-8")
        if panel:
            (root / folder / "panel-theme.json").write_text("{}", encoding="utf-8")
        if runtime:
            (root / folder / "panel-extension.js").write_text("x", encoding="utf-8")

    theme(
        "Hooandee Gallery",
        {"name": "Hooandee Gallery", "version": "0.9.54"},
        {"active": True, "Estilizar Inicio": "No", "Estilizar Descargas": "Yes", "Color de acento": "Salvia"},
        panel=True, runtime=True,
    )
    theme(
        "Hooandee Luminous Atlas",
        {"name": "Hooandee Luminous Atlas", "version": "1.1.1"},
        {"active": False, "Estilizar Inicio": "Yes"},
        panel=True, runtime=True,
    )
    theme("Someone Private.profile", {"name": "Someone Private.profile", "version": "1", "target": "Preset"}, {"active": True})
    theme("Art Hero", {"name": "Art Hero", "version": "2", "target": "Home"}, {"active": False})
    theme("Tilted Home", {"name": "Tilted Home", "version": "3", "target": "Home"}, {"active": True})
    theme("Odd Target", {"name": "Odd Target", "version": "1", "target": "Someone's <home>"}, {"active": True})

    diagnostics = plugin._theme_report_diagnostics()

    assert diagnostics["installed"] == [
        {
            "name": "Hooandee Gallery", "version": "0.9.54", "active": True, "runtime": True, "early": False,
            "sections": {"Estilizar Inicio": "No", "Estilizar Descargas": "Yes"},
        },
        {
            "name": "Hooandee Luminous Atlas", "version": "1.1.1", "active": False, "runtime": True, "early": False,
            "sections": {"Estilizar Inicio": "Yes"},
        },
    ]
    assert diagnostics["other_active_themes"] == 3
    assert diagnostics["other_active_targets"] == {"preset": 1, "home": 1, "other": 1}
    assert "Someone Private" not in str(diagnostics)
    assert "Tilted" not in str(diagnostics)


def test_theme_health_rpcs_set_aside_and_restore_leftovers(theme_rpc, monkeypatch):
    main, plugin, _ = theme_rpc
    monkeypatch.setattr(main.theme_health, "internal_panel_mode", lambda: None)
    root = plugin._themes_root()
    (root / "Residue").mkdir(parents=True)
    (root / "Other").mkdir()
    (root / "Other" / "theme.json").write_text(json.dumps({"name": "Other"}), encoding="utf-8")

    health = asyncio.run(plugin.get_theme_health())
    assert {item["folder"]: item["kind"] for item in health["folders"]} == {
        "Other": "third_party",
        "Residue": "leftover",
    }
    assert health["undo"]["available"] is False

    result = asyncio.run(plugin.set_aside_theme_leftovers(["Other"]))
    assert result == {"ok": True, "moved": ["Residue"], "failed": []}
    assert plugin._theme_report_diagnostics()["health"]["cleanup"] == {
        "available": True, "moved": 1, "disabled": 1,
    }

    restored = asyncio.run(plugin.restore_theme_cleanup())
    assert restored == {"ok": True, "restored": ["Residue"], "kept": [], "reenable": ["Other"]}
    assert (root / "Residue").is_dir()
    assert asyncio.run(plugin.acknowledge_theme_cleanup_undo()) == {"ok": True}
    assert plugin._theme_report_diagnostics()["health"]["cleanup"]["available"] is False


def test_report_keeps_other_theme_diagnostics_when_the_health_scan_fails(theme_rpc, monkeypatch):
    main, plugin, _ = theme_rpc
    plugin._themes_root().mkdir(parents=True)

    def broken(_root):
        raise PermissionError("denied")

    monkeypatch.setattr(main.theme_health, "scan", broken)

    diagnostics = plugin._theme_report_diagnostics()

    assert diagnostics["health"] == {"unavailable": "PermissionError"}
    assert diagnostics["installed"] == []


def test_theme_cleanup_rpc_answers_refusals_without_raising(theme_rpc):
    _, plugin, _ = theme_rpc
    plugin._themes_root().mkdir(parents=True)

    assert asyncio.run(plugin.set_aside_theme_leftovers("Other")) == {
        "ok": False, "code": "invalid_request",
    }


def test_report_keeps_only_numeric_theme_display_values(theme_rpc):
    main, _, _ = theme_rpc

    themes = main.Plugin._with_theme_display({"installed": []}, {"theme_display": {
        "scale": 1.25, "auto_scale": 1.0, "using_auto_scale": False, "beta": True,
        "beta_name": "private", "width": float("nan"), "nested": {"x": 1},
    }})

    assert themes == {"installed": [], "display": {
        "scale": 1.25, "auto_scale": 1.0, "using_auto_scale": False, "beta": True,
    }}


def test_report_adds_the_home_surface_geometry_next_to_the_display(theme_rpc):
    main, _, _ = theme_rpc

    themes = main.Plugin._with_theme_display({"installed": []}, {
        "theme_display": {"scale": 1.5},
        "theme_surface": {"vw": 854, "first_overlap": 12, "first_wide": True, "title": "Game", "x" * 40: 1},
    })

    assert themes == {
        "installed": [],
        "display": {"scale": 1.5},
        "surface": {"vw": 854.0, "first_overlap": 12.0, "first_wide": True},
    }
    assert main.Plugin._with_theme_display({"installed": []}, {}) == {"installed": []}


def test_early_rpcs_delegate_to_the_theme_service_and_sanitize_failures(theme_rpc):
    main, plugin, _ = theme_rpc
    calls = []

    def prepare(path, root, receipts, *, catalog_id=None, accepts=None):
        assert accepts("anything", 1, "0" * 64)
        calls.append((path, pathlib.Path(root).name, pathlib.Path(receipts).name, catalog_id))
        if path == "/bad.zip":
            raise main.theme_remote.ThemeRemoteError("unknown_archive", "x")
        if path == "/boom.zip":
            raise RuntimeError("secret detail")
        return {"ok": True, "code": "prepared", "catalogId": "example-theme", "version": "0.3.0"}

    plugin._theme_remote_service = types.SimpleNamespace(
        check_early=lambda force: {"status": "published", "themes": [], "force": force},
        prepare_early_install=prepare,
    )

    assert asyncio.run(plugin.check_theme_early(True)) == {"status": "published", "themes": [], "force": True}
    assert asyncio.run(plugin.check_theme_early("yes"))["code"] == "invalid_descriptor"
    assert asyncio.run(plugin.prepare_early_theme_install("/picked.zip"))["code"] == "prepared"
    assert asyncio.run(plugin.prepare_early_theme_install("/selected.zip", "example-theme"))["code"] == "prepared"
    assert asyncio.run(plugin.prepare_early_theme_install("/bad.zip")) == {"ok": False, "code": "unknown_archive"}
    assert asyncio.run(plugin.prepare_early_theme_install("/boom.zip")) == {"ok": False, "code": "install_failed"}
    assert asyncio.run(plugin.prepare_early_theme_install(7)) == {"ok": False, "code": "invalid_archive"}
    assert asyncio.run(plugin.prepare_early_theme_install("/picked.zip", "../theme")) == {"ok": False, "code": "unsupported_theme"}
    assert [(call[0], call[3]) for call in calls] == [
        ("/picked.zip", None), ("/selected.zip", "example-theme"), ("/bad.zip", None), ("/boom.zip", None),
    ]


def test_early_archive_picker_opens_in_downloads_when_it_exists(theme_rpc):
    _, plugin, fake = theme_rpc
    home = pathlib.Path(fake.DECKY_USER_HOME)
    home.mkdir(parents=True, exist_ok=True)
    assert asyncio.run(plugin.early_theme_archive_folder()) == str(home)
    (home / "Downloads").mkdir()
    assert asyncio.run(plugin.early_theme_archive_folder()) == str(home / "Downloads")


def test_report_tells_early_installs_apart_until_another_build_replaces_them(theme_rpc, monkeypatch):
    main, plugin, _ = theme_rpc
    folder = plugin._themes_root() / "Hooandee Duo"
    folder.mkdir(parents=True)
    (folder / "panel-theme.json").write_text("{}", encoding="utf-8")

    def installed(version):
        (folder / "theme.json").write_text(json.dumps({"name": "Hooandee Duo", "version": version}), encoding="utf-8")

    def prepared(transaction, version):
        return {"ok": True, "code": "prepared", "theme_id": "hooandee-duo", "theme_name": "Hooandee Duo",
                "version": version, "transaction": transaction}

    commits = {"early": {"ok": True, "code": "committed"}, "stable": {"ok": True, "code": "committed"},
               "failed": {"ok": False, "code": "commit_failed"}}
    monkeypatch.setattr(main.theme_packages, "commit_theme_install", lambda token, *a, **k: commits[token])
    plugin._theme_remote_service = types.SimpleNamespace(
        prepare_early_install=lambda path, root, receipts, **_: {**prepared("early", "0.3.0"), "catalogId": "hooandee-duo"},
        prepare_install=lambda theme_id, version, root, receipts: prepared("stable", version),
    )

    def early_flags(on=plugin):
        return [theme["early"] for theme in on._theme_report_diagnostics()["installed"]]

    installed("0.2.0")
    assert early_flags() == [False]

    asyncio.run(plugin.prepare_early_theme_install("/picked.zip"))
    installed("0.3.0")
    assert early_flags() == [False]
    asyncio.run(plugin.commit_theme_install("early"))
    assert early_flags() == [True]
    assert plugin._theme_report_diagnostics()["early_themes"] == ["Hooandee Duo"]

    restarted = main.Plugin()
    restarted._init = lambda: None
    assert early_flags(restarted) == [True]

    installed("0.4.0")
    assert early_flags() == [False]
    installed("0.3.0")

    plugin._theme_remote_service.prepare_install = lambda *a: prepared("failed", "0.3.0")
    asyncio.run(plugin.prepare_remote_theme_install("hooandee-duo", "0.3.0"))
    asyncio.run(plugin.commit_theme_install("failed"))
    assert early_flags() == [True]

    plugin._theme_remote_service.prepare_install = lambda *a: prepared("stable", "0.3.0")
    asyncio.run(plugin.prepare_remote_theme_install("hooandee-duo", "0.3.0"))
    asyncio.run(plugin.commit_theme_install("stable"))
    assert early_flags() == [False]


@pytest.mark.parametrize("capture", json.loads((ROOT / "src/themes/fixtures/steam-web-states.json").read_text()))
def test_report_keeps_allowlisted_navigation_from_native_store_trace(theme_rpc, capture):
    main, _, _ = theme_rpc
    surface = {"navigation": capture["want"], **{f"geometry_{n}": n for n in range(30)}}
    result = main.Plugin._with_theme_display({}, {"theme_surface": surface})
    assert result["surface"]["navigation"] == capture["want"]
    assert len([key for key in result["surface"] if key != "navigation"]) == 24


def test_report_rejects_private_or_malformed_navigation_values(theme_rpc):
    main, _, _ = theme_rpc
    result = main.Plugin._with_theme_display({}, {"theme_surface": {"navigation": {
        "route": "/chat/private-account", "expected": "https://example.test/private-secret",
        "requested": ["store"], "loaded": "store", "browser": "ready", "loading": "false",
        "history": {"index": True, "entries": -1, "initial": 1.5, "final": 2, "url": "private-secret"},
        "error": "private-secret", "url": "private-secret", "title": "private-secret",
    }}})
    assert result["surface"]["navigation"] == {
        "route": None, "expected": None, "requested": None, "loaded": "store", "browser": "ready", "loading": None,
        "history": {"index": None, "entries": None, "initial": None, "final": 2}, "error": None,
    }
    assert "private" not in json.dumps(result)


@pytest.mark.parametrize("navigation", [True, None, "private-url", [], 4])
def test_report_only_accepts_navigation_as_a_typed_object(theme_rpc, navigation):
    main, _, _ = theme_rpc
    result = main.Plugin._with_theme_display({}, {"theme_surface": {"navigation": navigation}})
    assert "navigation" not in result["surface"]
