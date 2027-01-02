import re
import json
import os
import types
from pathlib import Path

from pdc_report import collector as report_collector
from decky_diagnostics import MAX_DECKY_PLUGINS
from pdc_report.collector import (
    build_bundle,
    capabilities_from,
    controller_daemon_cmds,
    decky_plugins,
    frontend_crash_diagnostics,
    theme_diagnostic_lines,
    kernel_logs,
    redact_obj,
    redact_text,
    steam_client_diagnostics,
    sysfs_snapshot,
    tail_logs,
)


def test_kernel_logs_redacts_and_caps():
    def run(cmd):
        return "error /home/deck/x failed" if "dmesg" in cmd[0] else None
    out = kernel_logs(run, cap=1000)
    assert "~/x" in out["dmesg"] and "/home/deck" not in out["dmesg"]
    assert out["journal"] is None  # runner returned None → honest null


def test_kernel_logs_runner_raising_is_null():
    def run(cmd):
        raise OSError("boom")
    out = kernel_logs(run)
    assert out["dmesg"] is None and out["journal"] is None


def test_kernel_logs_captures_power_daemon_journal():
    def run(cmd):
        if "steamos-manager" in cmd:
            return "steamos_manager::power: Failed to set TDP limit /home/deck/x"
        return None
    out = kernel_logs(run)
    assert "Failed to set TDP limit" in out["power_daemons"]
    assert "/home/deck" not in out["power_daemons"]


def test_power_daemon_journal_covers_known_tdp_writers():
    cmd = report_collector._KERNEL_CMDS["power_daemons"]
    for identifier in (
        "steamos-manager", "powerstation", "power-profiles-daemon", "tuned", "armada-powerd",
    ):
        assert identifier in cmd


def test_controller_daemon_cmds_hhd():
    cmd = controller_daemon_cmds("hhd")["controller"]
    assert "journalctl" in cmd[0] and "hhd.service" in cmd
    assert "hhd@*.service" in cmd
    assert "hhd_local@*.service" in cmd


def test_controller_daemon_cmds_inputplumber():
    cmd = controller_daemon_cmds("inputplumber")["controller"]
    assert "inputplumber.service" in cmd


def test_controller_daemon_cmds_none_is_empty():
    assert controller_daemon_cmds("none") == {}
    assert controller_daemon_cmds(None) == {}


def test_kernel_logs_captures_extra_controller_journal():
    def run(cmd):
        return "HHD woke up /home/deck/x" if "hhd.service" in cmd else None
    out = kernel_logs(run, extra=controller_daemon_cmds("hhd"))
    assert "~/x" in out["controller"] and "/home/deck" not in out["controller"]


def test_build_bundle_includes_kernel():
    b = build_bundle(
        app="a", categories=[], text="", environment={}, capabilities={},
        state={}, stores={}, logs=[], kernel={"dmesg": "x", "journal": None},
    )
    assert b["kernel"] == {"dmesg": "x", "journal": None}


def test_capabilities_from_distils_backends():
    caps = capabilities_from({
        "tdp": {"backend": "asus-armoury", "supported": True},
        "fan_curve": {"source": "asus_custom_fan_curve", "supported": True},
        "battery": {"charge_limit": {"supported": True, "adjustable": False}},
        "gpu": {"supported": False},
        "color": {"supported": True},
        "controller": {
            "manager": "hhd",
            "kind": "settings",
            "magic_modules": {"supported": True, "source": "hhd"},
        },
    })
    assert caps["tdp_backend"] == "asus-armoury"
    assert caps["fan_source"] == "asus_custom_fan_curve"
    assert caps["charge_limit_supported"] is True
    assert caps["charge_limit_adjustable"] is False
    assert caps["gpu_clock_supported"] is False
    assert caps["controller_manager"] == "hhd"
    assert caps["magic_modules_supported"] is True
    assert caps["magic_modules_source"] == "hhd"


def test_capabilities_from_tolerates_missing():
    caps = capabilities_from({})
    assert caps["tdp_backend"] is None
    assert caps["tdp_supported"] is False
    assert caps["auto_tdp_supported"] is None
    assert caps["auto_tdp_active"] is None


def test_capabilities_from_surfaces_the_autotdp_triage_summary():
    caps = capabilities_from({
        "auto_tdp": {
            "supported": True,
            "enabled": True,
            "active": True,
            "state": "recovering",
            "reason": "fps_below_target",
            "target_fps": 60,
            "fps": 52.5,
            "setpoint_w": 18,
            "applied_w": 18,
        },
    })

    assert caps["auto_tdp_supported"] is True
    assert caps["auto_tdp_enabled"] is True
    assert caps["auto_tdp_active"] is True
    assert caps["auto_tdp_state"] == "recovering"
    assert caps["auto_tdp_reason"] == "fps_below_target"
    assert caps["auto_tdp_target_fps"] == 60
    assert caps["auto_tdp_fps"] == 52.5
    assert caps["auto_tdp_setpoint_w"] == 18
    assert caps["auto_tdp_applied_w"] == 18


def test_capabilities_from_includes_cpu_gpu_backends():
    caps = capabilities_from({
        "cpu_gpu_diagnostics": {
            "cpu": {
                "backend": "cpufreq",
                "supported": True,
                "handoff_pending": True,
                "durable_state_reason": "ownership_state_invalid",
            },
            "gpu": {
                "backend": "amdgpu",
                "supported": True,
                "handoff_pending": True,
            },
            "steamdeck_ppt": {"supported": True},
        }
    })
    assert caps["cpu_frequency_backend"] == "cpufreq"
    assert caps["cpu_frequency_supported"] is True
    assert caps["cpu_frequency_handoff_pending"] is True
    assert caps["cpu_frequency_durable_state_reason"] == "ownership_state_invalid"
    assert caps["gpu_clock_backend"] == "amdgpu"
    assert caps["gpu_clock_handoff_pending"] is True
    assert caps["steamdeck_ppt_supported"] is True


def test_capabilities_from_includes_hud_summary():
    caps = capabilities_from({
        "hud_diagnostics": {
            "capability": "ready",
            "apply_status": "reload_requested",
            "enabled": True,
            "steam_overlay": {
                "master_enabled": False,
                "read_available": True,
                "last_activation": {"outcome": "readback_timeout"},
            },
        }
    })

    assert caps["hud_capability"] == "ready"
    assert caps["hud_apply_status"] == "reload_requested"
    assert caps["hud_enabled"] is True
    assert caps["hud_steam_overlay_master_enabled"] is False
    assert caps["hud_steam_overlay_read_available"] is True
    assert caps["hud_steam_overlay_last_activation"] == "readback_timeout"


# ---- redact_text ----------------------------------------------------------
def test_redact_text_home_paths():
    assert redact_text("/home/deck/homebrew/x.log") == "~/homebrew/x.log"
    assert redact_text("error at /home/juandi/foo") == "error at ~/foo"


def test_redact_text_custom_home_prefix():
    # A home not under /home (unusual) is still scrubbed when passed explicitly.
    assert redact_text("/var/lib/me/f", home="/var/lib/me") == "~/f"


def test_redact_text_hostname_word_boundary():
    assert redact_text("host steamdeck up", hostname="steamdeck") == "host HOST up"
    # Short/empty hostname is ignored (too risky to blanket-replace).
    assert redact_text("a b c", hostname="") == "a b c"


def test_redact_text_keeps_device_names():
    # The username 'deck' must NOT nuke 'Steam Deck' - we only scrub PATHS.
    assert redact_text("Steam Deck OLED") == "Steam Deck OLED"


def test_redact_text_scrubs_bluez_mac_with_underscore_separators():
    out = redact_text("bluez_output.AA_BB_CC_DD_EE_FF.1")

    assert out == "bluez_output.[mac].1"


def test_redact_text_scrubs_labeled_serials():
    # DMI/dmesg serial lines: keep the label for context, drop the value.
    out = redact_text("board_serial: ABCD1234EFGH")
    assert "ABCD1234EFGH" not in out and "[serial]" in out and "board_serial" in out
    out = redact_text("product_serial=XYZ98765QP")
    assert "XYZ98765QP" not in out and "[serial]" in out
    out = redact_text("System Info: Serial Number: 9F8E7D6C5B")
    assert "9F8E7D6C5B" not in out and "[serial]" in out


def test_redact_text_scrubs_standalone_serial_run():
    # A long mixed alphanumeric token anywhere is scrubbed...
    assert "XJ8KD93MABZ" not in redact_text("unit XJ8KD93MABZ online")


def test_redact_text_serial_run_leaves_words_and_numbers():
    # ...but pure words and pure numbers (timestamps) are left intact.
    assert redact_text("steamdeck up at 1700000000") == "steamdeck up at 1700000000"


def test_redact_text_passes_non_strings():
    assert redact_text(42) == 42
    assert redact_text(None) is None


# ---- redact_obj -----------------------------------------------------------
def test_redact_obj_scrubs_serial_like_keys():
    out = redact_obj({"product_serial": "ABC123", "board_uuid": "x", "model": "Ally"})
    assert out["product_serial"] == "[redacted]"
    assert out["board_uuid"] == "[redacted]"
    assert out["model"] == "Ally"


def test_redact_obj_scrubs_session_username_keys():
    out = redact_obj({"audio": {"session": {"user": "alice", "uid": 1000}}})

    assert out == {"audio": {"session": {"user": "[redacted]", "uid": 1000}}}


def test_redact_obj_recurses_and_redacts_paths():
    out = redact_obj({"logs": [{"p": "/home/deck/a"}], "n": 1})
    assert out["logs"][0]["p"] == "~/a"
    assert out["n"] == 1


# ---- tail_logs ------------------------------------------------------------
def _write(path, text):
    with open(path, "w") as f:
        f.write(text)


def test_tail_logs_missing_dir_is_empty():
    assert tail_logs("/no/such/dir") == []


def test_tail_logs_newest_first_and_redacts(tmp_path):
    d = str(tmp_path)
    _write(os.path.join(d, "old.log"), "old /home/deck/x\n")
    _write(os.path.join(d, "new.log"), "new line\n")
    # Make new.log newer.
    os.utime(os.path.join(d, "new.log"), (2_000_000_000, 2_000_000_000))
    os.utime(os.path.join(d, "old.log"), (1_000_000_000, 1_000_000_000))
    logs = tail_logs(d, max_files=2)
    assert [x["name"] for x in logs] == ["new.log", "old.log"]
    assert "~/x" in logs[1]["text"] and "/home/deck" not in logs[1]["text"]


def test_tail_logs_caps_bytes_and_drops_partial_first_line(tmp_path):
    d = str(tmp_path)
    _write(os.path.join(d, "a.log"), "AAAA\nBBBB\nCCCC\n")
    logs = tail_logs(d, max_bytes=6)  # only the tail fits
    assert logs[0]["text"].endswith("CCCC\n")
    assert "AAAA" not in logs[0]["text"]  # partial leading line dropped


def test_frontend_crash_diagnostics_keeps_equal_current_and_previous_quotas(tmp_path):
    current = tmp_path / "cef_log.txt"
    previous = tmp_path / "cef_log.previous.txt"
    _write(
        current,
        "x" * 200 + "\nRenderer process crashed while loading Steam UI\n",
    )
    _write(
        previous,
        "x" * 200 + "\nDecky PluginLoader: SP died after loading plugin\n",
    )

    diagnostics = frontend_crash_diagnostics(
        [str(current), str(previous)],
        max_bytes=160,
    )

    assert [entry["name"] for entry in diagnostics["files"]] == [
        "cef_log.txt",
        "cef_log.previous.txt",
    ]
    assert all(entry["status"] == "captured" for entry in diagnostics["files"])
    assert all(entry["bytes_read"] <= 80 for entry in diagnostics["files"])
    assert {signal["source"] for signal in diagnostics["signals"]} == {
        "cef_log.txt",
        "cef_log.previous.txt",
    }


def test_frontend_crash_diagnostics_names_plugin_and_crash(tmp_path):
    previous = tmp_path / "cef_log.previous.txt"
    _write(
        previous,
        "Decky PluginLoader: Error loading plugin Panel de Control "
        "(v0.54.1) TypeError: broken API\n"
        "Decky PluginLoader: SP died after loading plugin. Restarting webhelper.\n",
    )

    diagnostics = frontend_crash_diagnostics([str(previous)])

    assert diagnostics["crash_detected"] is True
    assert diagnostics["plugin_load_error"] is True
    assert diagnostics["plugin_load_errors"] == [
        {
            "error_type": "TypeError",
            "source": "cef_log.previous.txt",
            "origin": "panel",
        }
    ]
    assert {signal["kind"] for signal in diagnostics["signals"]} == {
        "plugin_load_error",
        "shared_context_crash",
    }


def test_plugin_load_error_names_a_known_plugin_by_fixed_origin(tmp_path):
    # PDC-AHYE: 17 load errors under Decky 4.0.0-pre1 without saying whether CSS Loader was one.
    current = tmp_path / "cef_log.txt"
    _write(
        current,
        "Decky PluginLoader: Error loading plugin CSS Loader (v2.1.3) TypeError: boom\n"
        "Decky PluginLoader: Error loading plugin CSS Loader (v2.1.3) TypeError: boom\n",
    )

    diagnostics = frontend_crash_diagnostics([str(current)])

    assert diagnostics["plugin_load_errors"] == [
        {"error_type": "TypeError", "source": "cef_log.txt", "origin": "css_loader"},
    ]


def test_frontend_crash_diagnostics_does_not_parse_error_from_plugin_name(tmp_path):
    previous = tmp_path / "cef_log.previous.txt"
    _write(
        previous,
        "Decky PluginLoader: Error loading plugin Error Toolkit (v1) "
        "typeerror: boom\n"
        "Decky PluginLoader: Error loading plugin SyntaxError Helper (v2) "
        "ReferenceError: boom\n",
    )

    diagnostics = frontend_crash_diagnostics([str(previous)])

    assert diagnostics["plugin_load_errors"] == [
        {"error_type": "TypeError", "source": "cef_log.previous.txt", "origin": "other_plugin"},
        {"error_type": "ReferenceError", "source": "cef_log.previous.txt", "origin": "other_plugin"},
    ]


def test_steam_react_invalid_child_is_visible_without_a_decky_url(tmp_path):
    log = tmp_path / "cef_log.txt"
    log.write_text('[48613:48613:1216/145441.906249:INFO:CONSOLE(46)] "Uncaught Error: '
                   'Minified React error #31; private", source: https://steamloopback.host/libraries/libraries~00299a408.js (46)\n')
    assert frontend_crash_diagnostics([str(log)])["signals"] == [
        {"source": "cef_log.txt", "kind": "react_invalid_child", "cef_time": "12-16 14:54:41"},
    ]


def test_frontend_crash_diagnostics_recognizes_cef_killing_a_tab(tmp_path):
    log = tmp_path / "cef_log.txt"
    log.write_text(
        "[43470:43470:1216/145128.317723:ERROR:bad_message.cc(29)] "
        "Terminating renderer for bad IPC message, reason 213\n"
        "[43470:43470:1216/145128.321273:WARNING:sad_tab.cc(255)] Tab Killed: private-url\n"
        "[43470:43470:1216/145130.321273:INFO:CONSOLE(0)] Tab Killed: example\n"
    )
    result = frontend_crash_diagnostics([str(log)])
    assert result["crash_detected"]
    assert result["signals"] == [
        {"source": "cef_log.txt", "kind": "renderer_bad_ipc", "cef_time": "12-16 14:51:28"},
        {"source": "cef_log.txt", "kind": "tab_killed", "cef_time": "12-16 14:51:28"},
    ]


def test_frontend_crash_diagnostics_ignores_generic_steam_noise(tmp_path):
    current = tmp_path / "cef_log.txt"
    _write(
        current,
        '"Uncaught (in promise) #<Object>", '
        "source: https://steamloopback.host/routes/library/home\n",
    )

    diagnostics = frontend_crash_diagnostics([str(current)])

    assert diagnostics["status"] == "no_relevant_signals"
    assert diagnostics["crash_detected"] is False
    assert diagnostics["plugin_load_error"] is False
    assert diagnostics["plugin_load_errors"] == []
    assert diagnostics["signals"] == []


def test_frontend_crash_diagnostics_never_includes_free_form_cef_text(tmp_path):
    previous = tmp_path / "cef_log.previous.txt"
    _write(
        previous,
        "Decky PluginLoader: Error loading plugin Panel de Control (v0.54.1) "
        "TypeError at https://example.test/plugin.js?token=secret#private "
        "Bearer eyJhbGciOiJIUzI1NiJ9.payload.signature "
        "sessionid=keep-me-secret user@example.com 76561198276602736 "
        "192.168.50.62 2001:db8::1234 /home/deck/private "
        "password=hunter2 api_key=sk_live_private "
        "client_secret=client-private steamLoginSecure=steam-private\n"
        "Decky PluginLoader: Error loading plugin password=hunter2 (v1) "
        "TypeError: hidden\n"
        "Decky PluginLoader: Error loading plugin sk_live_private (v1) "
        "ReferenceError: hidden\n",
    )

    diagnostics = frontend_crash_diagnostics([str(previous)])
    serialized = str(diagnostics)

    for secret in (
        "token=secret",
        "#private",
        "eyJhbGciOiJIUzI1NiJ9",
        "keep-me-secret",
        "user@example.com",
        "76561198276602736",
        "192.168.50.62",
        "2001:db8::1234",
        "/home/deck",
        "hunter2",
        "sk_live_private",
        "client-private",
        "steam-private",
    ):
        assert secret not in serialized
    assert diagnostics["plugin_load_errors"] == [
        {"error_type": "TypeError", "source": "cef_log.previous.txt", "origin": "panel"},
        {"error_type": "TypeError", "source": "cef_log.previous.txt", "origin": "other_plugin"},
        {"error_type": "ReferenceError", "source": "cef_log.previous.txt", "origin": "other_plugin"},
    ]
    assert all("line" not in signal for signal in diagnostics["signals"])


def test_frontend_exception_names_only_the_error_type_and_a_fixed_origin(tmp_path):
    current = tmp_path / "cef_log.txt"
    _write(
        current,
        '[0927/140000.000:INFO:CONSOLE(2)] "Uncaught TypeError: x is not a function", '
        "source: http://localhost:1337/plugins/Panel%20de%20Control/dist/index.js?v=1 (2)\n"
        '[0927/140001.000:INFO:CONSOLE(9)] "Uncaught (in promise) ReferenceError: y", '
        "source: http://127.0.0.1:1337/plugins/SteamGridDB/dist/index.js (9)\n"
        '[0927/140002.000:INFO:CONSOLE(3)] "Uncaught TypeError: z", '
        "source: http://localhost:1337/plugins/password=hunter2/dist/index.js (3)\n"
        '[0927/140003.000:INFO:CONSOLE(4)] "Uncaught SyntaxError: w", '
        "source: http://localhost:1337/frontend/index.js (4)\n",
    )

    diagnostics = frontend_crash_diagnostics([str(current)])

    assert diagnostics["signals"] == [
        {"source": "cef_log.txt", "kind": "decky_frontend_exception",
         "error_type": "TypeError", "origin": "panel", "line": 2, "cef_time": "09-27 14:00:00"},
        {"source": "cef_log.txt", "kind": "decky_frontend_exception",
         "error_type": "ReferenceError", "origin": "steamgriddb", "cef_time": "09-27 14:00:01"},
        {"source": "cef_log.txt", "kind": "decky_frontend_exception",
         "error_type": "TypeError", "origin": "other_plugin", "cef_time": "09-27 14:00:02"},
        {"source": "cef_log.txt", "kind": "decky_frontend_exception",
         "error_type": "SyntaxError", "origin": "decky", "cef_time": "09-27 14:00:03"},
    ]
    assert "hunter2" not in str(diagnostics)


def test_frontend_crash_clocks_distinguish_the_reported_panel_typeerror_from_decky(tmp_path):
    fixture = json.loads((Path(__file__).parent / "fixtures/issue_1118_frontend.json").read_text())
    paths = {"panel": "plugins/Panel%20de%20Control/dist/index.js", "decky": "frontend/index.js"}
    lines = [
        f'[1104/17220{index}.123456:INFO:CONSOLE(9)] "Uncaught {signal["error_type"]}: private", '
        f'source: http://localhost:1337/{paths[signal["origin"]]} (9)\n'
        for index, signal in enumerate(fixture["signals"])
    ]
    current = tmp_path / "cef_log.txt"
    previous = tmp_path / "cef_log.previous.txt"
    _write(previous, "".join(lines))
    _write(current, "")
    diagnostics = frontend_crash_diagnostics([str(current), str(previous)])
    assert [signal["origin"] for signal in diagnostics["signals"]] == ["decky"] * 4 + ["panel"]
    assert [signal["cef_time"] for signal in diagnostics["signals"]] == [f"11-04 17:22:0{i}" for i in range(5)]
    assert all(signal["source"] == previous.name for signal in diagnostics["signals"])
    assert "private" not in str(diagnostics)


def test_steam_ui_exception_names_type_property_and_script_once(tmp_path):
    current = tmp_path / "cef_log.txt"
    line = (
        '[1110/112413.343200:INFO:CONSOLE(16)] "Uncaught TypeError: Cannot read properties of undefined '
        "(reading 'values')\", source: https://steamloopback.host/libraries/libraries~00299a408.js (16)\n"
    )
    _write(
        current,
        line * 29 + line.replace("112413", "112414")
        + '[1110/112413.496642:INFO:CONSOLE(1)] "TypeError: Cannot read properties of undefined '
        "(reading 'values')\", source: https://steamloopback.host/library.js (1)\n"
        + '[1110/112414.000000:INFO:CONSOLE(1)] "Uncaught TypeError: user@example.com is not a function", '
        "source: https://steamloopback.host/routes/library/app/123?token=secret (1)\n",
    )

    diagnostics = frontend_crash_diagnostics([str(current)])

    assert diagnostics["signals"] == [
        {"source": "cef_log.txt", "kind": "steam_ui_exception", "error_type": "TypeError",
         "script": "libraries", "reading": "values", "count": 30,
         "first_cef_time": "11-10 11:24:13", "last_cef_time": "11-10 11:24:14"},
        {"source": "cef_log.txt", "kind": "steam_ui_exception", "error_type": "TypeError",
         "script": "library", "reading": "values", "count": 1,
         "first_cef_time": "11-10 11:24:13", "last_cef_time": "11-10 11:24:13"},
        {"source": "cef_log.txt", "kind": "steam_ui_exception", "error_type": "TypeError",
         "script": "other", "count": 1, "first_cef_time": "11-10 11:24:14", "last_cef_time": "11-10 11:24:14"},
    ]
    assert "user@example.com" not in str(diagnostics)
    assert "secret" not in str(diagnostics)


def test_steam_ui_exception_keeps_names_fixed_and_trusts_only_the_source(tmp_path):
    current = tmp_path / "cef_log.txt"
    _write(
        current,
        '[1] "Uncaught TypeError: Cannot read properties of undefined (reading \'JoséMaría\')", '
        "source: https://steamloopback.host/sp.js?contenthash=1 (1)\n"
        '[2] "Uncaught TypeError: x https://steamloopback.host/chunk~1.js", '
        "source: https://store.steampowered.com/app/1?u=https://steamloopback.host/chunk~1.js (1)\n"
        '[3] "Uncaught TypeError: y", source: https://steamloopback.host/routes/wsp.js (1)\n',
    )

    diagnostics = frontend_crash_diagnostics([str(current)])

    assert diagnostics["signals"] == [
        {"source": "cef_log.txt", "kind": "steam_ui_exception", "error_type": "TypeError",
         "script": "sp", "reading": "other", "count": 1},
        {"source": "cef_log.txt", "kind": "steam_ui_exception", "error_type": "TypeError",
         "script": "other", "count": 1},
    ]
    assert "José" not in str(diagnostics)


def test_steam_ui_exceptions_leave_room_for_plugin_signals(tmp_path):
    current = tmp_path / "cef_log.txt"
    names = ["values", "keys", "entries", "get", "has", "set", "size", "length", "map", "filter", "find", "some"]
    noisy = "".join(
        f'[{i}] "Uncaught TypeError: Cannot read properties of undefined (reading \'{name}\')", '
        "source: https://steamloopback.host/library.js (1)\n"
        for i, name in enumerate(names * 3)
    )
    _write(
        current,
        noisy + '[9] "Uncaught TypeError: w", '
        "source: http://localhost:1337/plugins/Panel%20de%20Control/dist/index.js (9)\n",
    )

    signals = frontend_crash_diagnostics([str(current)])["signals"]

    assert sum(s["kind"] == "steam_ui_exception" for s in signals) == 8
    assert {"source": "cef_log.txt", "kind": "decky_frontend_exception",
            "error_type": "TypeError", "origin": "panel", "line": 9} in signals


def test_frontend_crash_diagnostics_reports_missing_unreadable_and_symlink(
    tmp_path,
    monkeypatch,
):
    missing = tmp_path / "cef_log.txt"
    previous = tmp_path / "cef_log.previous.txt"
    target = tmp_path / "real-cef.log"
    _write(target, "Decky PluginLoader: SP died after loading plugin\n")
    previous.symlink_to(target)

    diagnostics = frontend_crash_diagnostics([str(missing), str(previous)])
    assert [entry["status"] for entry in diagnostics["files"]] == [
        "missing",
        "rejected",
    ]
    assert diagnostics["signals"] == []

    previous.unlink()
    _write(previous, "Decky PluginLoader: SP died after loading plugin\n")
    real_reader = report_collector._tail_regular_file

    def deny_previous(path, size):
        if path == str(previous):
            raise PermissionError(path)
        return real_reader(path, size)

    monkeypatch.setattr(report_collector, "_tail_regular_file", deny_previous)
    diagnostics = frontend_crash_diagnostics([str(previous)])
    assert diagnostics["files"][0]["status"] == "unreadable"
    assert diagnostics["signals"] == []


# ---- steam_client_diagnostics ---------------------------------------------
def _steam_package(tmp_path, beta=None, manifests=None):
    package = tmp_path / "Steam" / "package"
    package.mkdir(parents=True)
    if beta is not None:
        (package / "beta").write_text(beta)
    for name, version in (manifests or {}).items():
        # Real manifests list every package after the version, so it sits far from the tail.
        packages = "".join(f'\t"pkg{i}"\n\t{{\n\t\t"file"\t\t"x.zip"\n\t}}\n' for i in range(400))
        (package / f"steam_client_{name}.manifest").write_text(
            f'"ubuntu12"\n{{\n\t"version"\t\t"{version}"\n{packages}}}\n'
        )
    return str(tmp_path / "Steam")


def test_steam_client_names_branch_slug_and_its_manifest_version(tmp_path):
    root = _steam_package(
        tmp_path,
        beta="steamdeck_publicbeta\n",
        manifests={
            "steamdeck_stable_ubuntu12": "1788652215",
            "steamdeck_publicbeta_ubuntu12": "1790000000",
        },
    )

    assert steam_client_diagnostics(root) == {
        "status": "captured",
        "branch": "beta",
        "version": 1790000000,
    }


def test_steam_client_classifies_branches_into_fixed_slugs(tmp_path):
    cases = {
        "steamdeck_stable": "stable",
        "steamdeck_beta": "beta",
        "publicbeta": "beta",
        "steamdeck_preview": "preview",
        "": "default",
        "password=hunter2": "other",
    }
    for index, (raw, slug) in enumerate(cases.items()):
        root = _steam_package(tmp_path / str(index), beta=raw)
        diagnostics = steam_client_diagnostics(root)
        assert diagnostics["branch"] == slug
        assert "hunter2" not in str(diagnostics)


def test_steam_client_without_beta_file_is_the_default_branch(tmp_path):
    root = _steam_package(tmp_path, manifests={"ubuntu12": "1788652215"})

    assert steam_client_diagnostics(root) == {
        "status": "captured",
        "branch": "default",
        "version": 1788652215,
    }


def test_steam_client_is_unavailable_without_a_package_dir(tmp_path):
    assert steam_client_diagnostics(str(tmp_path / "missing")) == {
        "status": "unavailable",
        "branch": "unknown",
        "version": None,
    }
    assert steam_client_diagnostics(None)["status"] == "unavailable"


def test_steam_client_ignores_ambiguous_or_malformed_manifests(tmp_path):
    ambiguous = _steam_package(
        tmp_path / "a",
        beta="steamdeck_stable",
        manifests={"one_ubuntu12": "1", "two_ubuntu12": "2"},
    )
    assert steam_client_diagnostics(ambiguous)["version"] is None

    malformed = _steam_package(tmp_path / "b", beta="steamdeck_stable")
    (tmp_path / "b" / "Steam" / "package" / "steam_client_steamdeck_stable_ubuntu12.manifest"
     ).write_text('"version" "not-a-number"')
    assert steam_client_diagnostics(malformed)["version"] is None


def test_steam_client_does_not_follow_a_symlinked_beta_file(tmp_path):
    root = _steam_package(tmp_path)
    secret = tmp_path / "secret"
    secret.write_text("steamdeck_beta")
    (tmp_path / "Steam" / "package" / "beta").symlink_to(secret)

    assert steam_client_diagnostics(root)["branch"] == "unknown"



def test_steam_client_rejects_a_fifo_without_blocking(tmp_path):
    root = _steam_package(tmp_path)
    os.mkfifo(tmp_path / "Steam" / "package" / "beta")

    assert steam_client_diagnostics(root)["branch"] == "unknown"

# ---- build_bundle ---------------------------------------------------------
def test_build_bundle_shape_and_redaction():
    b = build_bundle(
        app="panel-de-control",
        categories=["tdp", "fans"],
        text="falla /home/deck/thing",
        environment={"product_name": "Ally", "product_serial": "S3CR3T"},
        capabilities={"tdp": "asus-armoury"},
        state={"tdp": {"watts": 15}},
        stores={"profiles": {}},
        logs=[{"name": "x.log", "text": "boom"}],
    )
    assert b["schema"] == 7
    assert b["app"] == "panel-de-control"
    assert b["kind"] == "bug"
    assert b["categories"] == ["tdp", "fans"]
    assert b["text"] == "falla ~/thing"  # path redacted in free text too
    assert b["environment"]["product_serial"] == "[redacted]"
    assert b["capabilities"]["tdp"] == "asus-armoury"


def test_build_bundle_marks_feature_without_changing_logs():
    logs = [{"name": "x.log", "text": "context"}]
    common = {
        "app": "panel-de-control",
        "categories": ["themes"],
        "text": "please add this",
        "environment": {},
        "capabilities": {},
        "state": {},
        "stores": {},
        "logs": logs,
    }

    feature = build_bundle(**common, kind="feature")
    bug = build_bundle(**common, kind="bug")

    assert feature["kind"] == "feature"
    assert feature["logs"] == bug["logs"] == logs


def test_build_bundle_keeps_the_measured_window_and_drops_the_rest():
    bundle = build_bundle(
        app="panel-de-control", categories=["ui"], text="",
        environment={}, capabilities={}, state={}, stores={}, logs=[],
        report_ui={"surface": "steam_qam", "width": 947, "height": True, "scale": 2.0299, "panel_width": "x", "url": "y", "title_padding": 0},
    )
    assert bundle["report_ui"] == {"surface": "steam_qam", "width": 947, "scale": 2.03, "title_padding": 0}


def test_build_bundle_keeps_only_the_known_report_surface():
    bundle = build_bundle(
        app="panel-de-control",
        categories=["ui"],
        text="The form needs an interface category",
        environment={}, capabilities={}, state={}, stores={}, logs=[],
        report_ui={
            "surface": "steam_qam",
            "text": "private report text",
            "username": "private-user",
        },
    )

    assert bundle["categories"] == ["ui"]
    assert bundle["report_ui"] == {"surface": "steam_qam"}
    assert bundle["schema"] == 7
    assert "private report text" not in json.dumps(bundle)
    assert "private-user" not in json.dumps(bundle)


def test_build_bundle_truncates_long_text():
    b = build_bundle(
        app="a", categories=[], text="x" * 9000,
        environment={}, capabilities={}, state={}, stores={}, logs=[],
    )
    assert len(b["text"]) <= 4000


def test_build_bundle_tolerates_none_categories():
    b = build_bundle(
        app="a", categories=None, text=None,
        environment={}, capabilities={}, state={}, stores={}, logs=[],
    )
    assert b["categories"] == []
    assert b["text"] == ""


def test_build_bundle_includes_sysfs():
    b = build_bundle(
        app="a", categories=[], text="", environment={}, capabilities={},
        state={}, stores={}, logs=[], sysfs={"hwmon": [{"name": "asus"}]},
    )
    assert b["sysfs"] == {"hwmon": [{"name": "asus"}]}


def test_build_bundle_defaults_sysfs_empty():
    b = build_bundle(
        app="a", categories=[], text="", environment={}, capabilities={},
        state={}, stores={}, logs=[],
    )
    assert b["sysfs"] == {}


# ---- sysfs_snapshot -------------------------------------------------------
def _mk(path, text=""):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w") as f:
        f.write(text)


def _build_fake_sysfs(root):
    # hwmon0 = a vendor fan chip with pwm + fan + temp label nodes.
    _mk(os.path.join(root, "sys/class/hwmon/hwmon0/name"), "asus\n")
    _mk(os.path.join(root, "sys/class/hwmon/hwmon0/pwm1"), "128\n")
    _mk(os.path.join(root, "sys/class/hwmon/hwmon0/pwm1_enable"), "2\n")
    _mk(os.path.join(root, "sys/class/hwmon/hwmon0/fan1_input"), "3200\n")
    _mk(os.path.join(root, "sys/class/hwmon/hwmon0/temp1_label"), "Tctl\n")
    # hwmon1 = a temp-only chip.
    _mk(os.path.join(root, "sys/class/hwmon/hwmon1/name"), "k10temp\n")
    _mk(os.path.join(root, "sys/class/hwmon/hwmon1/temp1_label"), "Tctl\n")
    # firmware-attributes: vendor WMI TDP attributes.
    _mk(os.path.join(root, "sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/current_value"), "17\n")
    _mk(os.path.join(root, "sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl1_spl/max_value"), "150\n")
    _mk(os.path.join(root, "sys/class/firmware-attributes/asus-armoury/attributes/ppt_pl2_sppt/current_value"), "25\n")
    # legacy asus-nb-wmi PL1 interface (direct value files) = the second interface.
    _mk(os.path.join(root, "sys/devices/platform/asus-nb-wmi/ppt_pl1_spl"), "35\n")
    _mk(os.path.join(root, "sys/devices/platform/asus-nb-wmi/ppt_fppt"), "49\n")
    # power_supply: a battery with a charge threshold + a charger without one.
    _mk(os.path.join(root, "sys/class/power_supply/BAT0/energy_full"), "1\n")
    _mk(os.path.join(root, "sys/class/power_supply/BAT0/cycle_count"), "38\n")
    _mk(os.path.join(root, "sys/class/power_supply/BAT0/charge_control_end_threshold"), "80\n")
    _mk(os.path.join(root, "sys/class/power_supply/ADP0/online"), "1\n")
    # platform_profile: the ACPI single-file interface + a vendor class profile
    # (Legion's lenovo-wmi-gamezone with its firmware modes).
    _mk(os.path.join(root, "sys/firmware/acpi/platform_profile"), "balanced\n")
    _mk(os.path.join(root, "sys/firmware/acpi/platform_profile_choices"), "quiet balanced performance custom\n")
    _mk(os.path.join(root, "sys/class/platform-profile/platform-profile-0/name"), "lenovo-wmi-gamezone\n")
    _mk(os.path.join(root, "sys/class/platform-profile/platform-profile-0/profile"), "balanced\n")
    _mk(os.path.join(root, "sys/class/platform-profile/platform-profile-0/choices"), "quiet balanced performance custom\n")


def test_go_s_backlight_snapshot_keeps_driver_units(tmp_path):
    panel = tmp_path / "sys/class/backlight/amdgpu_bl0"
    for name, value in (("brightness", "24247"), ("actual_brightness", "24247"), ("max_brightness", "65535")):
        _mk(str(panel / name), value)
    assert sysfs_snapshot(root=str(tmp_path))["backlight"] == [{
        "name": "amdgpu_bl0", "brightness": "24247", "actual_brightness": "24247", "max_brightness": "65535",
    }]


def test_sysfs_snapshot_hwmon(tmp_path):
    _build_fake_sysfs(str(tmp_path))
    snap = sysfs_snapshot(root=str(tmp_path))
    chips = {c["name"]: c["nodes"] for c in snap["hwmon"]}
    assert set(chips["asus"]) == {"pwm1", "pwm1_enable", "fan1_input", "temp1_label"}
    assert chips["k10temp"] == ["temp1_label"]


def test_snapshot_keeps_amd_temperatures_per_card(tmp_path):
    for idx, values in enumerate(([48000], [53000, 76000, 72000])):
        chip = tmp_path / "sys/class/hwmon" / f"hwmon{idx}"
        _mk(str(chip / "name"), "amdgpu\n")
        for n, value in enumerate(values, 1):
            _mk(str(chip / f"temp{n}_label"), ("edge", "junction", "mem")[n - 1])
            _mk(str(chip / f"temp{n}_input"), str(value))
    chips = sysfs_snapshot(root=str(tmp_path))["hwmon"]
    assert [c["temperatures_mc"] for c in chips] == [
        {"edge": 48000}, {"edge": 53000, "junction": 76000, "mem": 72000},
    ]


def test_snapshot_keeps_cpu_and_acpi_temperatures(tmp_path):
    for idx, (name, values) in enumerate((("acpitz", [49000, 71000]), ("k10temp", [49125]))):
        chip = tmp_path / "sys/class/hwmon" / f"hwmon{idx}"
        _mk(str(chip / "name"), f"{name}\n")
        for n, value in enumerate(values, 1):
            _mk(str(chip / f"temp{n}_input"), str(value))
    _mk(str(tmp_path / "sys/class/hwmon/hwmon1/temp1_label"), "Tctl\n")
    chips = sysfs_snapshot(root=str(tmp_path))["hwmon"]
    assert [c["temperatures_mc"] for c in chips] == [{"temp1": 49000, "temp2": 71000}, {"Tctl": 49125}]


def test_sysfs_snapshot_captures_deck_ppt_values_and_permissions(tmp_path):
    root = str(tmp_path)
    chip = os.path.join(root, "sys/class/hwmon/hwmon7")
    _mk(os.path.join(chip, "name"), "amdgpu\n")
    for name, value in {
        "power1_label": "slowPPT\n",
        "power1_cap": "15000000\n",
        "power1_cap_min": "3000000\n",
        "power1_cap_max": "29000000\n",
        "power2_label": "fastPPT\n",
        "power2_cap": "16000000\n",
        "power2_cap_min": "3000000\n",
        "power2_cap_max": "30000000\n",
    }.items():
        _mk(os.path.join(chip, name), value)
    os.chmod(os.path.join(chip, "power2_cap"), 0o444)

    deck = sysfs_snapshot(root=root)["hwmon"][0]["ppt_nodes"]

    assert deck["power1_label"] == {"value": "slowPPT", "writable": True}
    assert deck["power1_cap_max"] == {"value": "29000000", "writable": True}
    assert deck["power2_cap"] == {"value": "16000000", "writable": False}


def test_sysfs_snapshot_firmware_attributes(tmp_path):
    _build_fake_sysfs(str(tmp_path))
    snap = sysfs_snapshot(root=str(tmp_path))
    assert snap["firmware_attributes"]["asus-armoury"] == ["ppt_pl1_spl", "ppt_pl2_sppt"]


def test_sysfs_snapshot_asus_ppt_captures_both_interfaces_with_values(tmp_path):
    # The two ASUS PL1 interfaces + their live values, so a report shows a bogus firmware
    # ceiling (150) and whether the legacy interface exists + what it holds — the signal
    # the plain listings miss.
    _build_fake_sysfs(str(tmp_path))
    ppt = sysfs_snapshot(root=str(tmp_path))["asus_ppt"]
    assert ppt["asus_armoury"]["ppt_pl1_spl"]["current"] == "17"
    assert ppt["asus_armoury"]["ppt_pl1_spl"]["max"] == "150"
    assert ppt["asus_nb_wmi"]["ppt_pl1_spl"] == "35"
    assert ppt["asus_nb_wmi"]["ppt_fppt"] == "49"


def test_sysfs_snapshot_asus_ppt_captures_the_legacy_thermal_policy(tmp_path):
    legacy = tmp_path / "sys/devices/platform/asus-nb-wmi"
    legacy.mkdir(parents=True)
    (legacy / "throttle_thermal_policy").write_text("0\n")
    ppt = sysfs_snapshot(root=str(tmp_path))["asus_ppt"]
    assert ppt["asus_nb_wmi"]["throttle_thermal_policy"] == "0"


def test_sysfs_snapshot_asus_ppt_absent_is_empty(tmp_path):
    snap = sysfs_snapshot(root=str(tmp_path))
    assert snap["asus_ppt"] == {"asus_armoury": {}, "asus_nb_wmi": {}}


def test_sysfs_snapshot_power_supply(tmp_path):
    _build_fake_sysfs(str(tmp_path))
    snap = sysfs_snapshot(root=str(tmp_path))
    assert "charge_control_end_threshold" in snap["power_supply"]["BAT0"]
    assert "cycle_count" in snap["power_supply"]["BAT0"]
    assert "charge_control_end_threshold" not in snap["power_supply"]["ADP0"]


def test_sysfs_snapshot_platform_profile(tmp_path):
    _build_fake_sysfs(str(tmp_path))
    snap = sysfs_snapshot(root=str(tmp_path))
    pp = snap["platform_profile"]
    assert pp["acpi"]["current"] == "balanced"
    assert pp["acpi"]["choices"] == "quiet balanced performance custom"
    cls = pp["class"]["platform-profile-0"]
    assert cls["name"] == "lenovo-wmi-gamezone"
    assert cls["profile"] == "balanced"
    assert cls["choices"] == "quiet balanced performance custom"


def test_sysfs_snapshot_platform_profile_absent(tmp_path):
    snap = sysfs_snapshot(root=str(tmp_path))
    assert snap["platform_profile"] == {"acpi": {}, "class": {}}


def test_sysfs_snapshot_acpi_present_and_writable(tmp_path):
    _mk(os.path.join(str(tmp_path), "proc/acpi/call"), "")
    snap = sysfs_snapshot(root=str(tmp_path))
    assert snap["acpi"]["call_present"] is True
    assert snap["acpi"]["call_writable"] is True


def test_sysfs_snapshot_records_kernel_lockdown(tmp_path):
    _mk(
        os.path.join(str(tmp_path), "sys/kernel/security/lockdown"),
        "none [integrity] confidentiality",
    )
    snap = sysfs_snapshot(root=str(tmp_path))
    assert snap["acpi"]["kernel_lockdown"] == "none [integrity] confidentiality"


def test_sysfs_snapshot_records_amdgpu_power_draw(tmp_path):
    chip = os.path.join(str(tmp_path), "sys/class/hwmon/hwmon3")
    _mk(os.path.join(chip, "name"), "amdgpu")
    _mk(os.path.join(chip, "power1_label"), "PPT")
    _mk(os.path.join(chip, "power1_average"), "70000000")
    snap = sysfs_snapshot(root=str(tmp_path))
    nodes = snap["hwmon"][0]["ppt_nodes"]
    assert nodes["power1_average"]["value"] == "70000000"


def test_sysfs_snapshot_acpi_absent(tmp_path):
    snap = sysfs_snapshot(root=str(tmp_path))
    assert snap["acpi"]["call_present"] is False
    assert snap["acpi"]["call_writable"] is False


def test_sysfs_snapshot_modules_lists_acpi_call(tmp_path):
    _mk(
        os.path.join(str(tmp_path), "proc/modules"),
        "amdgpu 12288 3 - Live 0x0000000000000000\n"
        "acpi_call 16384 0 - Live 0x0000000000000000\n",
    )
    snap = sysfs_snapshot(root=str(tmp_path))
    assert "acpi_call" in snap["modules"] and "amdgpu" in snap["modules"]


def test_sysfs_snapshot_modules_without_acpi_call(tmp_path):
    _mk(os.path.join(str(tmp_path), "proc/modules"), "amdgpu 12288 3 - Live 0x0\n")
    snap = sysfs_snapshot(root=str(tmp_path))
    assert "acpi_call" not in snap["modules"]


def test_sysfs_snapshot_captures_cpu_gpu_and_rapl_selection_surfaces(tmp_path):
    root = str(tmp_path)
    policy = os.path.join(root, "sys/devices/system/cpu/cpufreq/policy0")
    _mk(os.path.join(policy, "scaling_driver"), "intel_pstate\n")
    _mk(os.path.join(policy, "affected_cpus"), "0 1 2 3\n")
    _mk(os.path.join(policy, "cpuinfo_min_freq"), "400000\n")
    _mk(os.path.join(policy, "cpuinfo_max_freq"), "4800000\n")
    _mk(os.path.join(policy, "scaling_min_freq"), "1200000\n")
    _mk(os.path.join(policy, "scaling_max_freq"), "3000000\n")
    xe = os.path.join(root, "sys/class/drm/card0/device/tile0/gt0/freq0")
    for name, value in {
        "min_freq": "300\n",
        "max_freq": "2000\n",
        "rpn_freq": "300\n",
        "rp0_freq": "2000\n",
    }.items():
        _mk(os.path.join(xe, name), value)
    rapl = os.path.join(
        root,
        "sys/devices/virtual/powercap/intel-rapl-mmio/intel-rapl-mmio:0",
    )
    _mk(os.path.join(rapl, "name"), "package-0\n")
    _mk(os.path.join(rapl, "constraint_0_power_limit_uw"), "20000000\n")
    _mk(os.path.join(rapl, "constraint_1_power_limit_uw"), "31000000\n")

    surfaces = sysfs_snapshot(root=root)["cpu_gpu_power"]

    assert surfaces["cpufreq"] == [{
        "policy": "policy0",
        "affected_cpus": "0 1 2 3",
        "driver": "intel_pstate",
        "hardware_min_khz": "400000",
        "hardware_max_khz": "4800000",
        "applied_min_khz": "1200000",
        "applied_max_khz": "3000000",
        "current_khz": None, "governor": None, "available_khz": None, "boost_khz": None,
    }]
    assert surfaces["gpu"] == [{
        "backend": "xe",
        "card": "card0",
        "tile": "tile0",
        "gt": "gt0",
        "min_mhz": "300",
        "max_mhz": "2000",
        "hardware_min_mhz": "300",
        "hardware_max_mhz": "2000",
    }]
    assert surfaces["rapl"] == [{
        "surface": "intel-rapl-mmio:0",
        "name": "package-0",
        "pl1_uw": "20000000",
        "pl2_uw": "31000000",
    }]


def test_sysfs_snapshot_captures_amdgpu_od_range_and_write_permissions(tmp_path):
    root = str(tmp_path)
    device = os.path.join(root, "sys/class/drm/card0/device")
    od = os.path.join(device, "pp_od_clk_voltage")
    level = os.path.join(device, "power_dpm_force_performance_level")
    _mk(od, "OD_SCLK:\n0: 800Mhz\n1: 2000Mhz\nOD_RANGE:\nSCLK: 200Mhz 2700Mhz\n")
    _mk(level, "auto\n")
    os.chmod(level, 0o444)

    gpu = sysfs_snapshot(root=root)["cpu_gpu_power"]["gpu"]

    assert gpu == [{
        "backend": "amdgpu",
        "card": "card0",
        "overdrive_present": True,
        "overdrive_writable": True,
        "performance_level": "auto",
        "performance_level_writable": False,
        "od_range": {"min_mhz": "200", "max_mhz": "2700"},
    }]


def test_sysfs_snapshot_empty_root_never_raises(tmp_path):
    snap = sysfs_snapshot(root=str(tmp_path))
    assert snap == {
        "hwmon": [],
        "firmware_attributes": {},
        "power_supply": {},
        "platform_profile": {"acpi": {}, "class": {}},
        "acpi": {"call_present": False, "call_writable": False},
        "modules": [],
        "asus_ppt": {"asus_armoury": {}, "asus_nb_wmi": {}},
        "dmi": {},
        "leds": [],
        "pstore": [],
        "pstore_archive": [],
        "cpu_gpu_power": {"cpufreq": [], "gpu": [], "rapl": [], "boost": None, "devfreq": []},
        "desktop": {
            "board_fans": {"available": [], "loaded": [], "channels": 0},
            "power_supplies": [],
            "rapl": [],
            "amdgpu": [],
            "cpu": {"amd_pstate": None, "governors": None, "epp": None},
            "acpi_enforce_resources": None,
            "ppfeaturemask": None,
        },
        "ec": {
            "debugfs_present": False,
            "ec_sys_loaded": False,
            "ec_sys_write_support": None,
            "ec_sys_module_available": False,
            "oxpec_module_available": False,
            "dump": None,
        },
        "arm": {"arch": "x86"},
        "ps5": {},
        "platform": {"drivers": [], "misc": []},
        "connected_devices": {
            "usb": [], "hid": [], "input": [], "pci": [], "thunderbolt": [],
            "bluetooth_adapters": [],
        },
    }


# ---- new: dmi / leds / ec (Apex fan + LED diagnosis) ----------------------
def test_sysfs_snapshot_dmi(tmp_path):
    d = os.path.join(str(tmp_path), "sys/class/dmi/id")
    _mk(os.path.join(d, "board_vendor"), "ONE-NETBOOK\n")
    _mk(os.path.join(d, "board_name"), "ONEXPLAYER APEX\n")
    _mk(os.path.join(d, "product_name"), "ONEXPLAYER APEX\n")
    snap = sysfs_snapshot(root=str(tmp_path))
    assert snap["dmi"]["board_name"] == "ONEXPLAYER APEX"
    assert snap["dmi"]["product_name"] == "ONEXPLAYER APEX"


def test_sysfs_snapshot_leds_multicolor(tmp_path):
    led = os.path.join(str(tmp_path), "sys/class/leds/oxp:rgb:joystick_rings")
    _mk(os.path.join(led, "max_brightness"), "255\n")
    _mk(os.path.join(led, "multi_index"), "red green blue\n")
    _mk(os.path.join(led, "multi_intensity"), "255 40 0\n")
    snap = sysfs_snapshot(root=str(tmp_path))
    leds = {x["name"]: x for x in snap["leds"]}
    assert "oxp:rgb:joystick_rings" in leds
    assert leds["oxp:rgb:joystick_rings"]["multi_index"] == "red green blue"
    assert leds["oxp:rgb:joystick_rings"]["max_brightness"] == "255"


def test_sysfs_snapshot_ec_write_support_and_dump(tmp_path):
    root = str(tmp_path)
    _mk(os.path.join(root, "sys/kernel/debug/ec/ec0/io"), "")
    # 4 raw EC bytes → the dump is a plain hex string.
    with open(os.path.join(root, "sys/kernel/debug/ec/ec0/io"), "wb") as f:
        f.write(bytes([0x01, 0x80, 0x00, 0x12]))
    _mk(os.path.join(root, "sys/module/ec_sys/parameters/write_support"), "Y\n")
    snap = sysfs_snapshot(root=root)
    ec = snap["ec"]
    assert ec["debugfs_present"] is True
    assert ec["ec_sys_loaded"] is True
    assert ec["ec_sys_write_support"] == "Y"
    assert ec["dump"].startswith("018000")


def test_sysfs_snapshot_ec_dump_survives_serial_redaction(tmp_path):
    # A real hex dump mixes a–f and digits in long runs — the serial scrubber must
    # NOT shred it (it carries hardware register bytes, no PII).
    root = str(tmp_path)
    io = os.path.join(root, "sys/kernel/debug/ec/ec0/io")
    _mk(io, "")
    with open(io, "wb") as f:
        f.write(bytes(range(64)))  # 0x00..0x3f → hex with plenty of a–f runs
    snap = sysfs_snapshot(root=root, home="/home/deck")
    assert snap["ec"]["dump"] == bytes(range(64)).hex()
    assert "[redacted]" not in snap["ec"]["dump"]


def test_sysfs_snapshot_ec_module_available_when_not_loaded(tmp_path):
    root = str(tmp_path)
    _mk(os.path.join(root, "proc/sys/kernel/osrelease"), "6.16.12-valve24.5\n")
    _mk(os.path.join(root, "lib/modules/6.16.12-valve24.5/kernel/drivers/acpi/ec_sys.ko.zst"), "")
    _mk(os.path.join(root, "lib/modules/6.16.12-valve24.5/kernel/drivers/platform/x86/oxpec.ko.zst"), "")
    snap = sysfs_snapshot(root=root)
    assert snap["ec"]["ec_sys_module_available"] is True
    assert snap["ec"]["oxpec_module_available"] is True
    assert snap["ec"]["ec_sys_loaded"] is False


def test_sysfs_snapshot_missing_root_never_raises():
    # A non-existent root must still return the full shape, never throw.
    snap = sysfs_snapshot(root="/no/such/root/xyz")
    assert snap["hwmon"] == [] and snap["modules"] == []


def test_sysfs_snapshot_redacts_serial_in_node_value(tmp_path):
    # A serial leaking through a small node value is scrubbed.
    _mk(os.path.join(str(tmp_path), "sys/class/hwmon/hwmon0/name"), "chipXJ8KD93MABZ\n")
    snap = sysfs_snapshot(root=str(tmp_path), home="/home/deck")
    assert "XJ8KD93MABZ" not in snap["hwmon"][0]["name"]


def test_sysfs_snapshot_is_size_capped(tmp_path):
    # A pathological chip count still yields a bounded, flagged snapshot.
    root = str(tmp_path)
    for i in range(200):
        _mk(os.path.join(root, f"sys/class/hwmon/hwmon{i}/name"), f"chip{i}\n")
    snap = sysfs_snapshot(root=root)
    assert len(snap["hwmon"]) <= 32  # chip cap, no recursive/unbounded sweep


# ---- decky_plugins ---------------------------------------------------------
def _plugin(root, folder, name=None, version=None):
    path = root / folder
    path.mkdir(parents=True)
    if name is not None:
        (path / "plugin.json").write_text(f'{{"name": "{name}", "author": "x"}}')
    if version is not None:
        (path / "package.json").write_text(f'{{"version": "{version}"}}')
    return path


def test_decky_plugins_lists_every_installed_plugin_with_its_version(tmp_path):
    _plugin(tmp_path, "PowerTools", name="PowerTools", version="2.0.3")
    _plugin(tmp_path, "Panel de Control", name="Panel de Control", version="0.57.2")

    assert decky_plugins(str(tmp_path)) == {
        "status": "captured",
        "plugins": [
            {"name": "Panel de Control", "version": "0.57.2"},
            {"name": "PowerTools", "version": "2.0.3"},
        ],
        "related": [],
        "truncated": False,
    }


def test_decky_plugins_falls_back_to_folder_name_and_unknown_version(tmp_path):
    _plugin(tmp_path, "SimpleDeckyTDP")
    (tmp_path / "SimpleDeckyTDP" / "plugin.json").write_text("{not json")

    assert decky_plugins(str(tmp_path))["plugins"] == [
        {"name": "SimpleDeckyTDP", "version": None},
    ]


def test_decky_plugins_names_the_folder_of_a_second_copy(tmp_path):
    _plugin(tmp_path, "Panel de Control", name="Panel de Control", version="0.108.0")
    _plugin(tmp_path, "panel-de-control", name="Panel de Control", version="0.81.3")

    assert decky_plugins(str(tmp_path))["plugins"] == [
        {"name": "Panel de Control", "version": "0.108.0"},
        {"name": "Panel de Control", "version": "0.81.3", "folder": "panel-de-control"},
    ]


def test_decky_plugins_skips_files_and_symlinks(tmp_path):
    real = _plugin(tmp_path / "elsewhere", "Real", name="Real", version="1")
    plugins = tmp_path / "plugins"
    plugins.mkdir()
    (plugins / "stray.txt").write_text("x")
    os.symlink(real, plugins / "Linked")

    assert decky_plugins(str(plugins))["plugins"] == []


def test_decky_plugins_caps_the_list(tmp_path):
    for index in range(MAX_DECKY_PLUGINS + 3):
        _plugin(tmp_path, f"p{index:03d}", name=f"p{index:03d}", version="1")

    result = decky_plugins(str(tmp_path))

    assert len(result["plugins"]) == MAX_DECKY_PLUGINS
    assert result["truncated"] is True


def test_decky_plugins_keeps_related_plugins_beyond_the_cap(tmp_path):
    for index in range(MAX_DECKY_PLUGINS + 3):
        _plugin(tmp_path, f"p{index:03d}", name=f"p{index:03d}", version="1")
    _plugin(tmp_path, "zz-Decky-Framegen", name="Decky-Framegen", version="0.9.1")
    _plugin(tmp_path, "zz-renamed", name="MAKO - Frame Generation", version="1.2.3")

    result = decky_plugins(str(tmp_path))

    assert result["related"] == [{"name": "framegen", "version": "0.9.1"}, {"name": "mako", "version": "1.2.3"}]
    assert len(result["plugins"]) == MAX_DECKY_PLUGINS


def test_decky_plugins_missing_dir_is_unavailable():
    assert decky_plugins("/nonexistent/plugins") == {
        "status": "unavailable",
        "plugins": [],
        "related": [],
        "truncated": False,
    }
    assert decky_plugins(None)["status"] == "unavailable"


def test_sysfs_snapshot_captures_fan_control_values(tmp_path):
    root = str(tmp_path)
    chip = os.path.join(root, "sys/class/hwmon/hwmon3")
    for name, value in {
        "name": "amdgpu\n",
        "pwm1": "46\n",
        "pwm1_enable": "1\n",
        "fan1_input": "1180\n",
        "temp1_label": "edge\n",
    }.items():
        _mk(os.path.join(chip, name), value)
    os.chmod(os.path.join(chip, "fan1_input"), 0o444)

    fans = sysfs_snapshot(root=root)["hwmon"][0]["fan_nodes"]

    assert fans == {
        "fan1_input": {"value": "1180", "writable": False},
        "pwm1": {"value": "46", "writable": True},
        "pwm1_enable": {"value": "1", "writable": True},
    }


def test_sysfs_snapshot_dmi_includes_chassis_type(tmp_path):
    _mk(os.path.join(str(tmp_path), "sys/class/dmi/id/chassis_type"), "3\n")
    assert sysfs_snapshot(root=str(tmp_path))["dmi"]["chassis_type"] == "3"


def test_sysfs_snapshot_reports_desktop_control_surfaces(tmp_path):
    root = str(tmp_path)
    _mk(os.path.join(root, "proc/cmdline"), "quiet acpi_enforce_resources=lax splash\n")
    _mk(os.path.join(root, "sys/module/nct6775/refcnt"), "0\n")
    pad = os.path.join(root, "sys/class/power_supply/ps-controller-battery-aa:bb")
    _mk(os.path.join(pad, "type"), "Battery\n")
    _mk(os.path.join(pad, "scope"), "Device\n")
    rapl = os.path.join(root, "sys/devices/virtual/powercap/intel-rapl/intel-rapl:0")
    _mk(os.path.join(rapl, "name"), "package-0\n")
    _mk(os.path.join(rapl, "enabled"), "1\n")
    _mk(os.path.join(rapl, "constraint_0_name"), "long_term\n")
    _mk(os.path.join(rapl, "constraint_0_power_limit_uw"), "95000000\n")
    _mk(os.path.join(rapl, "constraint_0_max_power_uw"), "65000000\n")
    card = os.path.join(root, "sys/class/drm/card1/device")
    _mk(os.path.join(card, "vendor"), "0x1002\n")
    _mk(os.path.join(card, "boot_vga"), "1\n")
    _mk(os.path.join(card, "pp_od_clk_voltage"), "OD_SCLK:\n")
    _mk(os.path.join(card, "gpu_od/fan_ctrl/fan_curve"), "")
    _mk(os.path.join(card, "hwmon/hwmon2/power1_cap"), "282000000\n")
    _mk(os.path.join(card, "hwmon/hwmon2/power1_cap_max"), "290000000\n")

    _mk(os.path.join(root, "sys/module/amdgpu/parameters/ppfeaturemask"), "0xfff7bfff\n")
    _mk(os.path.join(root, "sys/module/w83627ehf/refcnt"), "0\n")

    desktop = sysfs_snapshot(root=root)["desktop"]

    assert desktop["ppfeaturemask"] == "0xfff7bfff"
    assert desktop["board_fans"]["loaded"] == ["nct6775", "w83627ehf"]
    assert desktop["acpi_enforce_resources"] == "lax"
    assert desktop["power_supplies"] == [{"type": "Battery", "scope": "Device"}]
    assert "aa:bb" not in str(desktop)
    assert desktop["rapl"][0]["constraints"][0] == {
        "name": "long_term", "limit_uw": "95000000", "max_uw": "65000000", "writable": True}
    gpu = desktop["amdgpu"][0]
    assert gpu["boot_vga"] == "1"
    assert gpu["overdrive"] is True
    assert gpu["fan_ctrl"] == ["fan_curve"]
    assert gpu["power_cap"]["power1_cap_max"] == "290000000"


def test_kernel_logs_capture_how_the_previous_boot_ended():
    kernel = report_collector._KERNEL_CMDS["previous_boot_kernel"]
    ending = report_collector._KERNEL_CMDS["previous_boot_end"]
    assert kernel[kernel.index("-b") + 1] == "-1" and "-k" in kernel
    assert ending[ending.index("-b") + 1] == "-1"
    for identifier in ("systemd", "systemd-logind", "systemd-shutdown", "systemd-sleep"):
        assert identifier in ending
    assert "power key" in ending[ending.index("--grep") + 1]

    def run(cmd):
        if cmd == kernel:
            return "thermal thermal_zone0: critical temperature reached /home/deck/x"
        if cmd == ending:
            return "systemd-logind[1]: Power key pressed short."
        return None

    out = kernel_logs(run)
    assert "critical temperature" in out["previous_boot_kernel"]
    assert "/home/deck" not in out["previous_boot_kernel"]
    assert "Power key pressed" in out["previous_boot_end"]


def test_sysfs_snapshot_records_firmware_version_and_crash_records(tmp_path):
    dmi = tmp_path / "sys/class/dmi/id"
    dmi.mkdir(parents=True)
    (dmi / "bios_version").write_text("S0CN27WW\n")
    (dmi / "bios_date").write_text("06/12/2025\n")
    (dmi / "ec_firmware_release").write_text("1.27\n")
    pstore = tmp_path / "sys/fs/pstore"
    pstore.mkdir(parents=True)
    (pstore / "dmesg-efi-175901234501001").write_text("panic")

    snap = sysfs_snapshot(root=str(tmp_path))

    assert snap["dmi"]["bios_version"] == "S0CN27WW"
    assert snap["dmi"]["bios_date"] == "06/12/2025"
    assert snap["dmi"]["ec_firmware_release"] == "1.27"
    assert snap["pstore"] == ["dmesg-efi-175901234501001"]


def test_firmware_versions_survive_redaction_but_serials_do_not():
    out = report_collector.redact_obj({
        "bios_version": "S0CN27WW",
        "board_name": "PF4ABCD12345",
        "product_serial": "PF4ABCD12345",
        "log": "bios S0CN27WW on PF4ABCD12345",
    })
    assert out["bios_version"] == "S0CN27WW"
    assert out["board_name"] == "[serial]"
    assert out["product_serial"] == "[redacted]"
    assert "PF4ABCD12345" not in out["log"]


def test_capture_command_returns_stdout():
    def run(cmd, **kwargs):
        assert kwargs["timeout"] == 5
        return types.SimpleNamespace(returncode=0, stdout="line\n", stderr="")

    assert report_collector.capture_command(["journalctl"], run=run) == "line\n"


def test_capture_command_keeps_the_reason_a_diagnostic_command_failed():
    def run(cmd, **kwargs):
        return types.SimpleNamespace(
            returncode=1,
            stdout="",
            stderr="Compiled without pattern matching support\n",
        )

    assert report_collector.capture_command(["journalctl"], run=run) == (
        "[exit 1] Compiled without pattern matching support"
    )


def test_capture_command_empty_success_stays_empty():
    def run(cmd, **kwargs):
        return types.SimpleNamespace(returncode=0, stdout="", stderr="")

    assert report_collector.capture_command(["journalctl"], run=run) == ""


def test_capture_command_never_raises():
    def run(cmd, **kwargs):
        raise OSError("missing")

    assert report_collector.capture_command(["journalctl"], run=run) is None


def test_sysfs_snapshot_lists_crash_records_moved_by_systemd_pstore(tmp_path):
    archived = tmp_path / "var/lib/systemd/pstore/1759012345"
    archived.mkdir(parents=True)
    (archived / "dmesg-efi-175901234501001").write_text("panic")

    snap = sysfs_snapshot(root=str(tmp_path))

    assert snap["pstore_archive"] == ["1759012345"]


def _arm_tree(tmp_path):
    regs = tmp_path / "sys/devices/system/cpu/cpu0/regs/identification"
    regs.mkdir(parents=True)
    (regs / "midr_el1").write_text("0x00000000411fd461\n")
    dt = tmp_path / "proc/device-tree"
    dt.mkdir(parents=True)
    (dt / "model").write_bytes(b"AYN Thor\0")
    (dt / "compatible").write_bytes(b"ayn,thor\0qcom,qcs8550\0qcom,sm8550\0")
    soc = tmp_path / "sys/devices/soc0"
    soc.mkdir(parents=True)
    (soc / "family").write_text("Snapdragon\n")
    (soc / "machine").write_text("QCS8550\n")
    (soc / "soc_id").write_text("519\n")
    (soc / "serial_number").write_text("1234567890\n")
    gpu = tmp_path / "sys/class/devfreq/3d00000.gpu"
    gpu.mkdir(parents=True)
    (gpu / "governor").write_text("simple_ondemand\n")
    (gpu / "min_freq").write_text("220000000\n")
    (gpu / "max_freq").write_text("680000000\n")
    (gpu / "cur_freq").write_text("475000000\n")
    (gpu / "available_frequencies").write_text("220000000 475000000 680000000\n")
    for name, brightness, maximum in (("ae94000.dsi.0", "255", "255"), ("ae96000.dsi.0", "112", "4096")):
        bl = tmp_path / "sys/class/backlight" / name
        bl.mkdir(parents=True)
        (bl / "brightness").write_text(brightness + "\n")
        (bl / "max_brightness").write_text(maximum + "\n")
    (tmp_path / "proc/cpuinfo").write_text("vendor_id\t: GenuineIntel\nmodel name\t: Cortex-A510\n")
    return str(tmp_path)


def test_sysfs_snapshot_records_arm_identity_and_emulation(tmp_path):
    arm = sysfs_snapshot(root=_arm_tree(tmp_path))["arm"]
    assert arm["arch"] == "arm"
    assert arm["midr_el1"] == "0x00000000411fd461"
    assert arm["model"] == "AYN Thor"
    assert arm["compatible"] == ["ayn,thor", "qcom,qcs8550", "qcom,sm8550"]
    assert arm["soc"] == {"family": "Snapdragon", "machine": "QCS8550", "soc_id": "519"}
    assert arm["x86_emulated"] is True
    assert arm["devfreq"] == [{
        "name": "3d00000.gpu",
        "governor": "simple_ondemand",
        "available_governors": None,
        "min_hz": "220000000",
        "max_hz": "680000000",
        "cur_hz": "475000000",
        "target_hz": None,
        "available_hz": "220000000 475000000 680000000",
    }]
    assert arm["backlight"] == [
        {"name": "ae94000.dsi.0", "brightness": "255", "max_brightness": "255"},
        {"name": "ae96000.dsi.0", "brightness": "112", "max_brightness": "4096"},
    ]


def test_sysfs_snapshot_marks_x86_hosts_without_arm_detail(tmp_path):
    (tmp_path / "proc").mkdir()
    (tmp_path / "proc/cpuinfo").write_text("vendor_id\t: AuthenticAMD\n")
    assert sysfs_snapshot(root=str(tmp_path))["arm"] == {"arch": "x86"}


def test_kernel_logs_capture_suspend_cycles_wake_reason_and_inhibitors():
    cmds = report_collector._KERNEL_CMDS
    kernel = cmds["sleep_kernel"]
    logind = cmds["sleep_logind"]
    previous = cmds["previous_boot_sleep_kernel"]
    assert kernel[:4] == ["/usr/bin/journalctl", "-b", "-k", "--grep"]
    assert "PM: (suspend|resume)" in kernel[4]
    assert "-t" in logind and "systemd-logind" in logind and "systemd-sleep" in logind
    assert "-k" not in logind
    assert previous[previous.index("-b") + 1] == "-1" and "-k" in previous
    assert cmds["sleep_inhibitors"] == ["/usr/bin/systemd-inhibit", "--list", "--no-pager"]
    assert cmds["pm_wakeup_irq"] == ["/usr/bin/cat", "/sys/power/pm_wakeup_irq"]

    def run(cmd):
        if cmd == kernel:
            return "kernel: PM: suspend entry (s2idle) /home/deck/x"
        if cmd == cmds["sleep_inhibitors"]:
            return "Colores 0 root 1 systemd-inhibit sleep Stop lighting delay"
        if cmd == cmds["pm_wakeup_irq"]:
            return "9"
        if cmd == cmds["power_button_daemon"]:
            return "1855 Ss Wed Dec 23 11:50:04 2026 steamos-powerbuttond"
        return None

    out = kernel_logs(run)
    assert "steamos-powerbuttond" in out["power_button_daemon"]
    assert "suspend entry" in out["sleep_kernel"]
    assert "/home/deck" not in out["sleep_kernel"]
    assert "Stop lighting" in out["sleep_inhibitors"]
    assert out["pm_wakeup_irq"] == "9"
    assert out["sleep_logind"] is None


def test_kernel_logs_keep_the_suspends_of_older_boots():
    cmd = {}

    def run(args):
        if "--since" in args:
            cmd["args"] = args
            return "2026-12-20T12:02:50 host kernel: PM: suspend entry (s2idle)"
        return ""

    out = kernel_logs(run)

    pattern = re.compile(cmd["args"][cmd["args"].index("--grep") + 1])
    for line in ("Linux version 7.2.15-valve", "PM: suspend entry (s2idle)", "PM: suspend exit",
                 "Performing sleep operation 'suspend'...", "System returned from sleep operation 'suspend'."):
        assert pattern.search(line)
    assert not pattern.search("ACPI: PM: (supports S0 S4 S5)")
    assert "-b" not in cmd["args"]
    assert "suspend entry" in out["sleep_history"]


def test_arm_snapshot_records_supplies_and_a_tachless_pwm_fan(tmp_path):
    root = _arm_tree(tmp_path)
    usb = tmp_path / "sys/class/power_supply/qcom-battmgr-usb"
    usb.mkdir(parents=True)
    (usb / "type").write_text("USB\n")
    (usb / "online").write_text("1\n")
    bat = tmp_path / "sys/class/power_supply/battery"
    bat.mkdir(parents=True)
    for name, value in (("type", "Battery"), ("status", "Charging"), ("capacity", "70"), ("temp", "230"),
                        ("charge_control_start_threshold", "95"),
                        ("charge_control_end_threshold", "100"), ("model_name", "SECRET")):
        (bat / name).write_text(value + "\n")
    fan = tmp_path / "sys/class/hwmon/hwmon54"
    fan.mkdir(parents=True)
    (fan / "name").write_text("pwmfan\n")
    (fan / "pwm1").write_text("51\n")
    (fan / "pwm1_enable").write_text("3\n")

    arm = sysfs_snapshot(root=root)["arm"]

    assert arm["power_supplies"]["qcom-battmgr-usb"] == {"type": "USB", "online": "1"}
    assert arm["power_supplies"]["battery"] == {
        "type": "Battery", "status": "Charging", "capacity": "70", "temp": "230",
        "charge_control_start_threshold": "95", "charge_control_end_threshold": "100",
    }
    assert arm["pwm_fans"] == [{"hwmon": "hwmon54", "pwm1": "51", "pwm1_enable": "3",
                                "fan1_input": None}]


def test_kernel_logs_keep_decky_stop_and_earlyoom_evidence_across_a_forced_reboot():
    cmds = report_collector._KERNEL_CMDS
    current, previous = cmds["loader_lifecycle"], cmds["previous_boot_loader"]
    assert previous[previous.index("-b") + 1] == "-1"
    for cmd in (current, previous):
        assert cmd[cmd.index("-u") + 1] == "plugin_loader"
        pattern = cmd[cmd.index("--grep") + 1]
        for token in ("still alive", "SIGKILL", "already loaded", "has been stopped in"):
            assert token in pattern
    oom = cmds["previous_boot_earlyoom"]
    assert oom[oom.index("-b") + 1] == "-1" and oom[oom.index("-t") + 1] == "earlyoom"

    def run(cmd):
        if cmd == previous:
            return ("[plugin][WARNING]: Plugin Panel de Control (v0.75.0) still alive 5 seconds "
                    "after stop request! Sending SIGKILL!")
        if cmd == oom:
            return "earlyoom[921]: sending SIGTERM to process 1369 uid 0 \"PluginLoader\""
        return None

    out = kernel_logs(run)
    assert "Sending SIGKILL" in out["previous_boot_loader"]
    assert "PluginLoader" in out["previous_boot_earlyoom"]


def test_loader_lifecycle_keeps_update_and_service_failure_in_both_boots():
    messages = (
        "[Updater][INFO]: Setting the executable flag with chcon returned 1",
        "[Updater][INFO]: Updated loader installation.",
        "[Updater][INFO]: Restarting loader for update.",
        "plugin_loader.service: Main process exited, code=exited, status=203/EXEC",
        "Started plugin_loader.service - SteamDeck Plugin Loader.",
    )
    noise = "[Updater][INFO]: Updated remote version information"
    commands = {key: report_collector._KERNEL_CMDS[key]
                for key in ("loader_lifecycle", "previous_boot_loader")}

    def run(cmd):
        if cmd in commands.values():
            pattern = cmd[cmd.index("--grep") + 1]
            return "\n".join(line for line in (*messages, noise) if re.search(pattern, line))
        return None

    logs = kernel_logs(run)
    for key in commands:
        assert logs[key].splitlines() == list(messages)



def test_sysfs_snapshot_ps5_fan_and_gpufreq(tmp_path):
    root = str(tmp_path)
    _mk(os.path.join(root, "sys/bus/platform/devices/ps5-fan/target_temp"), "80\n")
    gpu = os.path.join(root, "sys/class/devfreq/ps5-gpufreq")
    _mk(os.path.join(gpu, "available_frequencies"), "400000000 2230000000\n")
    _mk(os.path.join(gpu, "cur_freq"), "400000000\n")
    snap = sysfs_snapshot(root=root)
    assert snap["ps5"] == {"fan_node": True, "buzzer": False}
    assert snap["cpu_gpu_power"]["devfreq"][0]["name"] == "ps5-gpufreq"
    assert snap["cpu_gpu_power"]["devfreq"][0]["cur_hz"] == "400000000"


def test_sysfs_snapshot_shows_cpu_boost_and_vendor_platform_drivers(tmp_path):
    root = str(tmp_path)
    policy = os.path.join(root, "sys/devices/system/cpu/cpufreq/policy0")
    _mk(os.path.join(policy, "scaling_driver"), "ps5-cpufreq\n")
    _mk(os.path.join(policy, "scaling_cur_freq"), "3500000\n")
    _mk(os.path.join(policy, "scaling_boost_frequencies"), "3500000 3400000 3300000\n")
    _mk(os.path.join(root, "sys/devices/system/cpu/cpufreq/boost"), "1\n")
    driver = os.path.join(root, "sys/bus/platform/drivers/ps5-fan")
    os.makedirs(driver)
    os.symlink("/nonexistent", os.path.join(driver, "ps5-fan"))
    _mk(os.path.join(driver, "uevent"), "")
    os.makedirs(os.path.join(root, "sys/class/misc/ps5_buzzer"))
    snap = sysfs_snapshot(root=root)
    cpu = snap["cpu_gpu_power"]
    assert cpu["boost"] == "1"
    assert cpu["cpufreq"][0]["current_khz"] == "3500000"
    assert cpu["cpufreq"][0]["boost_khz"] == "3500000 3400000 3300000"
    assert snap["platform"] == {"drivers": [{"name": "ps5-fan", "devices": ["ps5-fan"]}], "misc": ["ps5_buzzer"]}


def test_sysfs_snapshot_measures_rapl_package_power(tmp_path, monkeypatch):
    rapl = os.path.join(
        str(tmp_path),
        "sys/devices/virtual/powercap/intel-rapl-mmio/intel-rapl-mmio:0",
    )
    _mk(os.path.join(rapl, "name"), "package-0\n")
    _mk(os.path.join(rapl, "constraint_0_power_limit_uw"), "30000000\n")
    _mk(os.path.join(rapl, "energy_uj"), "999000000\n")
    _mk(os.path.join(rapl, "max_energy_range_uj"), "1000000000\n")

    def elapse(seconds):
        assert seconds == report_collector._RAPL_SAMPLE_S
        _mk(os.path.join(rapl, "energy_uj"), "19000000\n")

    monkeypatch.setattr(report_collector, "_sleep", elapse)

    surfaces = sysfs_snapshot(root=str(tmp_path))["cpu_gpu_power"]["rapl"]

    assert surfaces[0]["power_w"] == round(20 / report_collector._RAPL_SAMPLE_S, 1)


def test_panel_exception_names_the_bundle_line_and_a_fixed_property(tmp_path):
    current = tmp_path / "cef_log.txt"
    _write(
        current,
        '[1104/232900.000:INFO:CONSOLE(41237)] "Uncaught TypeError: Cannot read properties of undefined '
        "(reading 'appid')\", source: http://localhost:1337/plugins/Panel%20de%20Control/dist/index.js?v=0.84.0 (41237)\n"
        '[1104/232901.000:INFO:CONSOLE(7)] "Uncaught TypeError: Cannot read properties of null '
        "(reading 'MyPrivateKey')\", source: http://localhost:1337/plugins/Panel%20de%20Control/dist/index.js (7)\n",
    )
    signals = frontend_crash_diagnostics([str(current)])["signals"]
    assert signals == [
        {"source": "cef_log.txt", "kind": "decky_frontend_exception", "error_type": "TypeError", "origin": "panel",
         "line": 41237, "reading": "appid", "cef_time": "11-04 23:29:00"},
        {"source": "cef_log.txt", "kind": "decky_frontend_exception", "error_type": "TypeError", "origin": "panel",
         "line": 7, "reading": "other", "cef_time": "11-04 23:29:01"},
    ]
    assert "MyPrivateKey" not in str(signals)


def test_launch_diagnostics_cover_all_launchers_without_free_text(tmp_path):
    themes = ["Cromo", "Duo", "Blades", "Vida", "Loop", "Plaza", "Eclipse", "Atlas"]
    (tmp_path / "webhelper_js.txt").write_text(
        "".join(f"[{theme}] launch type=steam from=menu result=window ms=1234\n" for theme in themes)
        + "[Duo] launch type=shortcut from=game result=private ms=0\n"
        + "[Vida] launch type=steam from=game result=sent ms=1 /home/deck/private\n",
        encoding="utf-8")
    lines = theme_diagnostic_lines(str(tmp_path))["lines"]
    assert [line["theme"] for line in lines] == themes + ["Vida"]
    assert "private" not in str(lines)


def test_cromo_launch_diagnostics_keep_only_structured_fields(tmp_path):
    (tmp_path / "webhelper_js.txt").write_text(
        "[2026-12-17 12:00:00] SteamUI: INFO: [Cromo] launch type=shortcut from=home result=sent ms=452\n"
        "[Cromo] launch type=shortcut from=game result=no-actions ms=497 /home/deck/private\n"
        "[Cromo] launch type=steam from=game result=focus-requested ms=3010\n"
        "[Cromo] launch type=shortcut from=game result=private ms=0\n"
        "[Cromo] title Secret\n", encoding="utf-8")
    lines = theme_diagnostic_lines(str(tmp_path))["lines"]
    assert lines[0]["steam_time"] == "2026-12-17 12:00:00"
    assert [(line["theme"], line["detail"]) for line in lines] == [
        ("Cromo", "type=shortcut from=home result=sent ms=452"),
        ("Cromo", "type=shortcut from=game result=no-actions ms=497"),
        ("Cromo", "type=steam from=game result=focus-requested ms=3010"),
    ]


def test_cromo_recovery_and_menu_timeline_excludes_private_data(tmp_path):
    (tmp_path / "webhelper_js.previous.txt").write_text(
        "[2026-12-20 11:43:28] [Cromo] home result=buffer-unavailable\n")
    (tmp_path / "webhelper_js.txt").write_text(
        "[Cromo] home result=recovered /home/deck/private\n"
        "[Cromo] main-menu result=foreground appid=123\n"
        "[Cromo] qam viewport=947x534 sheet=455x509 panel=418 overflow=32 dpr=203 private\n"
        "[Cromo] qam viewport=947x534 sheet=455x509 panel=418 overflow=32 dpr=203-private\n"
        "[Cromo] lock-screen state=active scene=hidden private\n"
        "[Cromo] lock-screen state=inactive scene=visible\n"
        "[Cromo] main-menu result=foreground-private\n"
        "[Cromo] home result=private\n")
    lines = theme_diagnostic_lines(str(tmp_path))["lines"]
    assert lines[0]["steam_time"] == "2026-12-20 11:43:28"
    assert [(line["event"], line["detail"]) for line in lines] == [
        ("home", "result=buffer-unavailable"), ("home", "result=recovered"),
        ("main-menu", "result=foreground"),
        ("qam", "viewport=947x534 sheet=455x509 panel=418 overflow=32 dpr=203"),
        ("lock-screen", "state=active scene=hidden"),
        ("lock-screen", "state=inactive scene=visible"),
    ]


def test_loop_runtime_timeline_survives_log_rotation_without_private_text(tmp_path):
    (tmp_path / "webhelper_js.previous.txt").write_text(
        "[2026-12-20 11:43:28] SteamUI: INFO: [Loop] runtime result=mounted\n")
    (tmp_path / "webhelper_js.txt").write_text(
        "[2026-12-20 11:43:29] SteamUI: WARNING: [Loop] home result=zero-size\n"
        "[2026-12-20 11:43:30] SteamUI: WARNING: [Loop] home result=context-lost\n"
        "[2026-02-31 11:43:31] SteamUI: INFO: [Loop] runtime result=stopped /home/deck/private\n"
        "[Loop] runtime result=mounted-private\n"
        "[Loop] runtime result=failed appid=1790600\n")
    lines = theme_diagnostic_lines(str(tmp_path))["lines"]
    assert [(line.get("steam_time"), line["detail"]) for line in lines] == [
        ("2026-12-20 11:43:28", "result=mounted"),
        ("2026-12-20 11:43:29", "result=zero-size"),
        ("2026-12-20 11:43:30", "result=context-lost"),
        (None, "result=stopped"),
        (None, "result=failed"),
    ]


def test_cromo_main_menu_records_only_the_foreground_decision(tmp_path):
    (tmp_path / "webhelper_js.txt").write_text(
        "[2026-12-21 22:12:02] SteamUI: INFO: [Cromo] main-menu result=foreground /home/deck/private\n"
        "[Cromo] main-menu result=foreground-private\n"
        "[Cromo] main-menu result=private\n", encoding="utf-8")
    lines = theme_diagnostic_lines(str(tmp_path))["lines"]
    assert len(lines) == 1
    assert lines[0]["steam_time"] == "2026-12-21 22:12:02"
    assert lines[0]["event"] == "main-menu"
    assert lines[0]["detail"] == "result=foreground"


def test_cromo_records_the_startup_movie_and_failed_panel_glyphs(tmp_path):
    (tmp_path / "webhelper_js.txt").write_text(
        "[2026-12-21 22:12:02] SteamUI: INFO: [Cromo] startup-movie state=active /home/deck/private\n"
        "[Cromo] startup-movie state=private\n"
        "[Cromo] panel-glyph result=failed section=power\n"
        "[Cromo] panel-glyph result=failed section=/home/deck/private\n"
        "[Cromo] settings-choice state=moved\n"
        "[Cromo] settings-choice state=applied movie=private\n"
        "[Cromo] settings-choice state=private\n"
        "[Cromo] collection-menu result=removed name=private\n"
        "[Cromo] collection-menu result=private\n", encoding="utf-8")
    lines = theme_diagnostic_lines(str(tmp_path))["lines"]
    assert [(line.get("steam_time"), line["event"], line["detail"]) for line in lines] == [
        ("2026-12-21 22:12:02", "startup-movie", "state=active"),
        (None, "panel-glyph", "result=failed section=power"),
        (None, "settings-choice", "state=moved"),
        (None, "settings-choice", "state=applied"),
        (None, "collection-menu", "result=removed"),
    ]


def test_loop_menu_records_only_the_result(tmp_path):
    (tmp_path / "webhelper_js.txt").write_text(
        "SteamUI: INFO: [Loop] game-menu result=requested appid=1790600\n"
        "SteamUI: WARNING: [Loop] game-menu result=missing-component\n"
        "SteamUI: WARNING: [Loop] game-menu result=requested-failed\n"
        "SteamUI: WARNING: [Loop] game-menu result=private\n", encoding="utf-8")
    lines = theme_diagnostic_lines(str(tmp_path))["lines"]
    assert [line["detail"] for line in lines] == ["result=requested", "result=missing-component"]


def test_theme_diagnostic_lines_read_webhelper_js_without_private_text(tmp_path):
    (tmp_path / "webhelper_js.previous.txt").write_text(
        "[2026-11-14 17:00:00] SteamUI: WARNING: [Duo] login waiting for account\n", encoding="utf-8")
    (tmp_path / "webhelper_js.txt").write_text(
        "[2026-11-14 18:00:00] SteamUI: WARNING: [Duo] home-hidden detached path=/library/home window=1280x800 sheets=3 appid=123 /home/deck/private\n"
        "[2026-11-14 18:00:01] SteamUI: WARNING: [Duo] covers-late 4 user@example.com \u00e9t\u00e9\n"
        "[2026-11-14 18:00:02] SteamUI: unrelated line\n",
        encoding="utf-8",
    )
    result = theme_diagnostic_lines(str(tmp_path))
    lines = result["lines"]
    assert [(line["source"], line["event"]) for line in lines] == [
        ("webhelper_js.previous.txt", "login"), ("webhelper_js.txt", "home-hidden"), ("webhelper_js.txt", "covers-late")]
    assert lines[1]["detail"] == "detached path=/library/home window=1280x800 sheets=3"
    assert "example.com" not in lines[2]["detail"] and "\u00e9" not in lines[2]["detail"]
    assert theme_diagnostic_lines(str(tmp_path / "missing"))["lines"] == []



def test_sysfs_snapshot_preserves_reported_fan_curve_nodes(tmp_path):
    import json
    from pathlib import Path

    fixtures = json.loads((Path(__file__).parent / "data/fan_curve_report_topology.json").read_text())["chips"]
    for index, fixture in enumerate(fixtures):
        chip = tmp_path / f"sys/class/hwmon/hwmon{index}"
        _mk(str(chip / "name"), fixture["name"])
        for name, facts in fixture["nodes"].items():
            # MSI curve values were not captured; ASUS values are a real readback.
            # Empty reads model unknown values without supplying numeric ones.
            _mk(str(chip / name), facts["value"] if facts["value"] is not None else "")
            if facts["writable"] is False:
                os.chmod(chip / name, 0o444)

    chips = {chip["name"]: chip["fan_nodes"] for chip in sysfs_snapshot(root=str(tmp_path))["hwmon"]}

    for fixture in fixtures:
        nodes = chips[fixture["name"]]
        assert set(nodes) == set(fixture["nodes"])
        for name, facts in fixture["nodes"].items():
            assert nodes[name]["value"] == facts["value"]
            if facts["writable"] is not None:
                assert nodes[name]["writable"] is facts["writable"]


def test_hwmon_curve_capture_bounds_indices_and_rejects_non_numeric_values(tmp_path):
    for name, value in {
        "pwm2_auto_point8_pwm": "255",
        "pwm2_auto_point8_temp": "private-path-or-token",
        "pwm1_auto_point1_pwm": "999999999999999999999999",
        "pwm1_auto_point1_temp": "2147483648",
        "pwm3_auto_point1_temp": "40",
        "pwm1_auto_point9_temp": "40",
        "pwm1_auto_point1_extra": "40",
    }.items():
        _mk(str(tmp_path / name), value)

    nodes = report_collector._hwmon_fan_nodes(str(tmp_path))

    assert set(nodes) == {
        "pwm2_auto_point8_pwm", "pwm2_auto_point8_temp",
        "pwm1_auto_point1_pwm", "pwm1_auto_point1_temp",
    }
    assert nodes["pwm2_auto_point8_pwm"]["value"] == "255"
    assert all(nodes[name]["value"] is None for name in nodes if name != "pwm2_auto_point8_pwm")


def test_inputplumber_lifecycle_filter_excludes_per_input_debug():
    import re

    commands = controller_daemon_cmds("inputplumber")
    cmd = commands["controller_lifecycle"]
    assert commands["controller"][-3:] == ["-n", "300", "--no-pager"]
    assert "-b" in cmd and cmd[cmd.index("-n") + 1] == "120"
    pattern = re.compile(cmd[cmd.index("--grep") + 1])
    for message in (
        "Loading device profile `Default` from: /usr/share/inputplumber/profiles/default.yaml",
        "Setting target devices: []", "Setting intercept mode to: Pass",
        "Device added: test", "Device removed: test", "Failed running device test",
        "Found missing input device, adding source device test",
        "POSSIBLE DEADLOCK: timed out waiting for response", "channel closed",
    ):
        assert pattern.search(message), message
    for message in (
        "Send event NativeEvent at sleep time 80",
        "Found matching intercept event: Gamepad(Button(Guide))",
        "More events needed to activate intercept mode.",
        "Output capabilities changed: {LED(Color)}",
    ):
        assert not pattern.search(message), message
    assert "controller_lifecycle" not in controller_daemon_cmds("hhd")


def test_controller_lifecycle_capture_is_byte_bounded_and_reports_limits():
    extra = controller_daemon_cmds("inputplumber")
    text = "\n".join("Loading device profile /home/test/é" for _ in range(120))
    out = kernel_logs(lambda cmd: text, cap=500, extra=extra)
    assert len(out["controller_lifecycle"].encode("utf-8")) <= 500
    assert "/home/test" not in out["controller_lifecycle"]
    assert out["controller_lifecycle_capture"] == {
        "status": "captured", "window": "current_boot_tail",
        "line_limit": 120, "line_limit_reached": True,
        "byte_limit": 500, "byte_truncated": True,
    }


def test_controller_lifecycle_no_entries_and_command_failure_remain_distinct():
    extra = controller_daemon_cmds("inputplumber")
    for value, status in ((None, "unavailable"), ("", "empty"),
                          ("-- No entries --\n", "empty"),
                          ("[exit 1] ", "command_exit"),
                          ("[exit 1] permission denied", "command_exit")):
        out = kernel_logs(lambda cmd: value, extra=extra)
        assert out["controller_lifecycle_capture"]["status"] == status
        assert not out["controller_lifecycle_capture"]["byte_truncated"]
    def broken(cmd):
        raise TimeoutError("journal unavailable")
    out = kernel_logs(broken, extra=extra)
    assert out["controller_lifecycle_capture"]["status"] == "unavailable"
    assert out["controller_lifecycle"] is None


def test_bundle_keeps_only_observed_sleep_events_by_boot():
    messages = [
        "[main][INFO]: CEF has disconnected...",
        "[CSS_Loader] Connected to Steam Browser",
        "[main][INFO]: Loading Decky frontend!",
        "pdc-sleep-cores rc=1 smt_active=unknown",
        "unrelated /home/private-user",
    ]

    def run(cmd):
        if "--output-fields=MESSAGE" not in cmd:
            return None
        if "-1" not in cmd:
            return "-- No entries --"
        assert "--reverse" in cmd
        stamps = [1, 3, 2, 4, 5]  # The wall clock moved back during reconnect.
        return "\n".join(json.dumps({
            "__REALTIME_TIMESTAMP": str(1_000_000 * stamp), "MESSAGE": message,
            "_HOSTNAME": "private-host", "_BOOT_ID": "private-boot",
        }) for stamp, message in reversed(list(zip(stamps, messages))))

    bundle = build_bundle(app="pdc", categories=[], text="", environment={}, capabilities={},
                          state={}, stores={}, logs=[], kernel=kernel_logs(run))
    assert bundle["kernel"]["previous_boot_sleep_userspace"] == [
        {"t": 1, "event": "cef_disconnected"},
        {"t": 3, "event": "steam_browser_connected"},
        {"t": 2, "event": "decky_frontend_loading"},
        {"t": 4, "event": "sleep_core_guard", "ok": False, "smt_active": None},
    ]
    assert bundle["kernel"]["sleep_userspace"] == []
    assert kernel_logs(lambda cmd: None)["sleep_userspace"] is None

    def journalctl(cmd, **_kwargs):
        stderr = "No journal boot entry found for the specified boot (-1)." if "-1" in cmd else ""
        return types.SimpleNamespace(returncode=1, stdout="", stderr=stderr)

    missing = kernel_logs(lambda cmd: report_collector.capture_command(cmd, run=journalctl))
    assert missing["sleep_userspace"] == []
    assert missing["previous_boot_sleep_userspace"] is None


def test_kernel_logs_capture_session_crashes_behind_a_cef_disconnect():
    cmd = report_collector._KERNEL_CMDS["session_crashes"]
    pattern = re.compile(cmd[cmd.index("--grep") + 1])
    assert pattern.search("Process 13440 (gamescope-wl) of user 1000 dumped core.")
    assert pattern.search("steamwebhelper[5120]: segfault at 0 ip 0000 sp 0000 error 4")
    assert pattern.search("traps: gamescope-wl[2211] general protection fault ip:7f1c sp:7ffd error:0 in libc.so.6")
    assert not pattern.search("Process 9001 (MonsterHunterRi) of user 1000 dumped core.")
    assert not pattern.search("wine64-preloader[812]: segfault at 10 ip 0000 sp 0000 error 6")

    def run(argv):
        if argv == cmd:
            return ("systemd-coredump[14702]: Process 13440 (gamescope-wl) of user 1000 "
                    "dumped core.")
        return None

    out = kernel_logs(run)
    assert "gamescope-wl" in out["session_crashes"]


def test_kernel_logs_capture_why_steams_hud_process_is_gone():
    cmd = report_collector._KERNEL_CMDS["mangoapp"]
    pattern = re.compile(cmd[cmd.index("--grep") + 1])
    line = "amdgpu 0000:09:00.0: VM memory stats for proc mangoapp(2593) task mangoapp:cs0(2550) is non-zero when fini"
    assert pattern.search(line)
    assert "mangoapp(2593)" in kernel_logs(lambda argv: line if argv == cmd else None)["mangoapp"]


def test_report_keeps_steam_disconnect_and_crash_before_a_forced_restart():
    def run(argv):
        if "-1" not in argv or "--grep" not in argv:
            return None
        pattern = re.compile(argv[argv.index("--grep") + 1])
        lines = (["[CSS_Loader] Disconnected from tab: QuickAccess_uid2",
                  "[main][INFO]: CEF has disconnected..."]
                 if "plugin_loader" in argv else ["steamwebhelper[5120]: segfault at 0"])
        return "\n".join(line for line in lines if pattern.search(line))

    logs = kernel_logs(run)
    assert "QuickAccess_uid2" in (logs["previous_boot_loader"] or "")
    assert "CEF has disconnected" in logs["previous_boot_loader"]
    assert "steamwebhelper" in logs["previous_boot_session_crashes"]
    assert not logs["session_crashes"]


def test_game_session_process_names_survive_redaction_and_nothing_else_does():
    session = {"t": 1796792620.0, "l": "I", "s": "upscalers", "m": "game_session", "appid": "1174180",
               "process": [{"at": 20, "reaper": True, "processes": 28,
                            "names": ["srt-bwrap", "PlayRDR2.exe", "launcher.exe", "rockstarerrorha"]}],
               "process_last": {"at": 80, "names": ["PlayRDR2.exe", "rockstarservice"], "shortcut_names": ["PlayRDR2.exe"]},
               "note": "unit 8C2AB9F01D"}
    bundle = {"journal": {"recent": [session], "older": [session]},
              "state": {"names": ["PlayRDR2.exe"]}}
    out = redact_obj(bundle)
    for entries in (out["journal"]["recent"], out["journal"]["older"]):
        assert entries[0]["process"][0]["names"] == ["srt-bwrap", "PlayRDR2.exe", "launcher.exe", "rockstarerrorha"]
        assert entries[0]["process_last"]["names"] == ["PlayRDR2.exe", "rockstarservice"]
        assert entries[0]["process_last"]["shortcut_names"] == ["PlayRDR2.exe"]
        assert entries[0]["note"] == "unit [serial]"
    assert out["state"]["names"] == ["[serial].exe"]
    leaked = {"journal": {"recent": [{"process": [{"names": ["C:\\users\\8C2AB9F01D\\a.exe", "SN 8C2AB9F01D"]}]}]}}
    assert "8C2AB9F01D" not in json.dumps(redact_obj(leaked))


def test_theme_launch_tells_a_game_still_starting_from_one_running_or_closed_by_the_player(tmp_path):
    results = ("requested", "sent", "starting", "running", "quit", "private")
    (tmp_path / "webhelper_js.txt").write_text(
        "".join(f"[Cromo] launch type=steam from=home result={result} ms=1229\n" for result in results), encoding="utf-8")
    lines = theme_diagnostic_lines(str(tmp_path))["lines"]
    assert [line["detail"] for line in lines] == [
        f"type=steam from=home result={result} ms=1229" for result in results[:-1]]
